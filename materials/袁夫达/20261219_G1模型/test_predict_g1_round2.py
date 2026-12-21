#!/usr/bin/env python3
"""predict_g1_round2 的单测。

- 合成单测（不依赖 FLORIS / py_wake）：公式、反事实、动作规则、覆盖保护、manifest 格式、源码不打开 .nc。
- 集成单测（需要 floris==4.7 与 py-wake）：Round 1 复现（37/42 ĝ ≈ −0.9483）、单位、TI 自检。

运行：python -m unittest -v test_predict_g1_round2.py
"""
import importlib.util
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import predict_g1_round2 as P  # noqa: E402

try:
    import floris  # noqa: F401
    import py_wake  # noqa: F401
    HAVE_PHYSICS = True
except Exception:  # pragma: no cover
    HAVE_PHYSICS = False


def _stub_track(U, ti, shear, yaw):
    # 合成轨道：yaw=0 时总功率 = U；yaw=30 时总功率 = 1.02·U（与 U 线性）
    total = U * (1.02 if yaw else 1.0)
    return dict(WT1_W=U, WT2_W=0.5 * U, Total_W=total, rpm_at_inflow=0.0, yaw_lut_factors={})


class PairDefinitionTests(unittest.TestCase):
    def test_pairs_match_testmatrix(self):
        a, b = P.PAIRS["29_34"], P.PAIRS["52_57"]
        self.assertEqual((a["U_base"], a["U_yaw"]), (5.77, 5.76))
        self.assertEqual((b["U_base"], b["U_yaw"]), (5.74, 5.76))
        self.assertEqual(a["ti"], 0.060)
        self.assertEqual(a["shear"], 0.14)
        self.assertEqual(b["ti"], 0.135)
        self.assertEqual(b["shear"], 0.21)
        self.assertTrue(a["literature_exposure_risk"])
        self.assertFalse(b["literature_exposure_risk"])

    def test_spacing_is_5D_not_7p5D(self):
        self.assertAlmostEqual(P.SPACING / P.D, 5.0, places=9)

    def test_reference_is_round1_spec(self):
        self.assertEqual(P.REF_37_42["U"], 5.73)
        self.assertEqual(P.REF_37_42["ti"], 0.135)
        self.assertEqual(P.REF_37_42["shear"], 0.21)


class FormulaTests(unittest.TestCase):
    def test_g_uses_each_tests_own_U(self):
        res = P.pair_prediction(_stub_track, U_base=5.77, U_yaw=5.76, ti=0.06, shear=0.14)
        expected = 100.0 * (5.76 * 1.02 / 5.77 - 1.0)
        self.assertAlmostEqual(res["g_hat_pp"], expected, places=9)

    def test_counterfactual_shares_baseline_U(self):
        # 等风速反事实：yaw 与 base 都用基线 U（29/34 → 5.77；52/57 → 5.74）
        eq = P.pair_prediction(_stub_track, U_base=5.77, U_yaw=5.77, ti=0.06, shear=0.14)
        self.assertAlmostEqual(eq["g_hat_pp"], 2.0, places=9)
        self.assertEqual(eq["U_yaw_ms"], 5.77)

    def test_action_rule_threshold_is_delta(self):
        self.assertEqual(P.action_from_ghat(1.01), "+30")
        self.assertEqual(P.action_from_ghat(1.0), "0")
        self.assertEqual(P.action_from_ghat(-0.9), "0")

    def test_decision_block_fields(self):
        d = P.decision_block(13.4)
        self.assertEqual(d["action"], "+30")
        self.assertEqual(d["eps_pp"], 2.0)
        self.assertEqual(d["delta_pp"], 1.0)
        self.assertEqual(d["decision_boundary_pp"], [-1.0, 1.0])
        self.assertEqual(d["tolerance_band_pp"], [11.4, 15.4])

    def test_relative_to_reference(self):
        ref = P.pair_prediction(_stub_track, U_base=5.73, U_yaw=5.73, ti=0.135, shear=0.21)
        cur = P.pair_prediction(_stub_track, U_base=5.74, U_yaw=5.76, ti=0.135, shear=0.21)
        rel = P.relative_to(ref, cur)
        self.assertAlmostEqual(rel["delta_g_pp"], cur["g_hat_pp"] - ref["g_hat_pp"], places=6)
        self.assertIn("base_Total_pct_vs_R1", rel)


class SourceAndSealingTests(unittest.TestCase):
    def test_predictor_never_opens_netcdf(self):
        src = (HERE / "predict_g1_round2.py").read_text(encoding="utf-8")
        self.assertNotIn("import netCDF4", src)
        self.assertNotIn("netCDF4.Dataset", src)
        self.assertIsNone(re.search(r"^\s*(import|from)\s+netCDF", src, re.M))

    def test_manifest_text_format(self):
        txt = P.manifest_text("a" * 64, "g1_round2_prediction_sealed.json")
        lines = txt.splitlines()
        self.assertEqual(lines[0], "a" * 64 + "  g1_round2_prediction_sealed.json")
        self.assertEqual(sum(1 for x in lines if x.startswith("# ")), 3)
        self.assertEqual(len(P.MANIFEST_LIMITS), 3)

    def test_refuses_overwrite(self):
        tmp = Path(tempfile.mkdtemp())
        (tmp / P.OUT_NAME).write_text("{}", encoding="utf-8")
        with mock.patch.object(P, "SEALED_R2", tmp):
            self.assertEqual(P.main(), 3)
        self.assertEqual((tmp / P.OUT_NAME).read_text(encoding="utf-8"), "{}")

    def test_limitations_include_required_items(self):
        joined = "\n".join(P.LIMITATIONS)
        self.assertIn("5/647", joined)
        self.assertIn("7.5D", joined)
        self.assertIn("01-Jan-2016", joined)


@unittest.skipUnless(HAVE_PHYSICS, "需要 floris 与 py_wake")
class PhysicsIntegrationTests(unittest.TestCase):
    def test_round1_reproduction(self):
        g = P.reference_37_42("floris_r2")["g_hat_pp"]
        self.assertLess(abs(g - P.AUDIT_R1_GHAT_PP), 1e-3)

    def test_floris_outputs_are_watts(self):
        out = P.floris_power(5.77, 0.060, 0.14, 0.0)
        self.assertGreater(out["WT1_W"], 30.0)
        self.assertLess(out["WT1_W"], 60.0)

    def test_unit_consistency_passes(self):
        res = P.unit_consistency_check()
        self.assertLess(res["rel_diff"], 0.01)

    def test_ti_is_consumed_by_floris_and_explicit_pywake(self):
        res = P.ti_consumption_checks()
        self.assertTrue(res["floris_r2"]["ti_consumed"])
        self.assertTrue(res["pywake_explicit_ti"]["ti_consumed"])
        self.assertFalse(res["pywake_fixed_ti01"]["ti_consumed"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
