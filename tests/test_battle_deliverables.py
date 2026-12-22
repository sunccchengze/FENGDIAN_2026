"""Regression unit tests for Battle 1/2/3 autonomous audit artifacts (stdlib only)."""
from __future__ import annotations

import json
import math
import subprocess
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
B1 = REPO / "optimization_control/experiments/paper1_baseline_compare"
B2 = REPO / "materials/田铭雨/20261219_方法核查与制造解"
B3 = REPO / "materials/孙承泽/20261219_G1数据保管"


class TestBattleDeliverables(unittest.TestCase):
    def test_battle1_vector_parity_and_tuning(self) -> None:
        parity = json.loads((B1 / "battle1_profile_and_parity.json").read_text(encoding="utf-8"))
        self.assertTrue(parity["parity_pass"])
        self.assertLess(parity["max_abs_score_diff_w"], 1e-3)
        self.assertGreater(parity["speedup_factor"], 10.0)

        s = json.loads((B1 / "battle1_10x120_summary.json").read_text(encoding="utf-8"))
        self.assertTrue(s["init_4x4_at_edge"])
        self.assertFalse(s["expanded_at_edge"])
        self.assertEqual(s["summary_10x120"]["pi_tuned_exp"]["total_episodes"], 1200)
        self.assertEqual(s["summary_20x120"]["pi_tuned_exp"]["total_episodes"], 2400)
        # Tuned PI must strictly improve over untuned default PI on 10x120 and 20x120
        self.assertLess(s["summary_10x120"]["pi_tuned_exp"]["mean_kw"], s["summary_10x120"]["pi_default"]["mean_kw"])
        self.assertEqual(s["summary_10x120"]["pi_tuned_exp"]["seeds_better_than_default"], 10)
        self.assertEqual(s["summary_20x120"]["pi_tuned_exp"]["seeds_better_than_default"], 20)

    def test_battle1_historical_s1_mock_triggered(self) -> None:
        hist = json.loads((B1 / "battle1_historical_reanalysis.json").read_text(encoding="utf-8"))
        self.assertLess(hist["20260922_mixed_vs_pi_tuned"]["pi_mean_kw"], hist["20260922_mixed_vs_pi_tuned"]["rl_mean_kw"])
        self.assertLess(hist["20260922_tracking_vs_pi_tuned"]["pi_mean_kw"], hist["20260922_tracking_vs_pi_tuned"]["rl_mean_kw"])
        self.assertEqual(hist["20261022_pitch_vs_pi_default"]["n_winds_independent"], 9)
        v = json.loads((B1 / "battle1_s1_s4_verdict.json").read_text(encoding="utf-8"))
        self.assertTrue(v["any_triggered"])
        self.assertTrue(v["criteria"]["S1"]["mock_historical_evidence"]["triggered"])

    def test_battle2_bias_closure_and_fd_gci(self) -> None:
        bias = json.loads((B2 / "battle2_bias_decomposition.json").read_text(encoding="utf-8"))
        self.assertEqual(len(bias["case_table"]), 6)
        blk = bias["blockage_analysis"]
        self.assertAlmostEqual(blk["blockage_ratio_beta"], 0.11, places=3)
        self.assertGreater(blk["ct_inflation_pct"], 0.0)  # blockage inflates Ct -> open correction reduces it

        for row in bias["case_table"]:
            if row["case"] == "case_09_komega":
                self.assertAlmostEqual(row["gap_vs_mech_pct"], -9.80, places=1)
            if row["case"] == "case_09_keps":
                self.assertAlmostEqual(row["gap_vs_mech_pct"], -12.21, places=1)

        vv = json.loads((B2 / "battle2_floris_and_fd_gci.json").read_text(encoding="utf-8"))
        self.assertEqual(vv["validator"]["exit_code"], 1)
        self.assertEqual(vv["validator"]["n_fail"], 22)
        fd = vv["fd_3grid_adv_diff_demo"]
        self.assertIn("NOT RANS", fd["LABEL"])
        self.assertTrue(fd["gci_center_deficit"]["verdict"].startswith("PASS"))
        self.assertGreaterEqual(vv["planned_fluent_mesh_ratios"]["v2_1.5_3.3_7.3M"]["r32"], 1.3)
        self.assertGreaterEqual(vv["planned_fluent_mesh_ratios"]["v2_1.5_3.3_7.3M"]["r21"], 1.3)
        self.assertFalse(vv["planned_fluent_mesh_ratios"]["v1_1.5_3.5_6.0M"]["pass_ge_1.3"])

    def test_battle2_forensics_totals(self) -> None:
        foren = json.loads((B2 / "battle2_rotor_wake_forensics.json").read_text(encoding="utf-8"))
        self.assertEqual(foren["total_rotor_pts"], 18 * 648)
        self.assertEqual(foren["total_wake_pts"], 6 * 2304)
        for info in foren["cases"].values():
            self.assertTrue(info["wake_profiles"]["T3_8D_all_128_identical"])

    def test_battle3_g1_independent_audit(self) -> None:
        rep = json.loads((B3 / "g1_independent_audit_report.json").read_text(encoding="utf-8"))
        self.assertTrue(rep["all_evid_008_numbers_verified"])
        self.assertTrue(rep["hashes"]["SEAL_MANIFEST_R1"]["all_ok"])
        self.assertTrue(rep["hashes"]["SEAL_MANIFEST_R2"]["all_ok"])
        self.assertEqual(rep["decision_rules"]["locked_min_gt_delta"]["right"], 3)
        self.assertAlmostEqual(rep["decision_rules"]["locked_min_gt_delta"]["mean_gain_pp"], 1.55, places=1)
        self.assertTrue(rep["robustness"]["delta_0_to_2p8_invariant"])
        self.assertTrue(rep["robustness"]["all_2model_subsets_invariant"])
        # Confirm independent script executes cleanly from scratch
        proc = subprocess.run([sys.executable, str(B3 / "g1_independent_audit.py")], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)

    def test_battle2_vv_pipeline_budget(self) -> None:
        sys.path.insert(0, str(B2))
        try:
            import run_vv_pipeline as vp
            self.assertEqual(sum(s["runs"] for s in vp.STEPS), 7)
            bad_ok, _ = vp.gate_check_summary({"empty_ti_pct": 3.55, "empty_u_drift_pct": 0.1})
            self.assertFalse(bad_ok)
        finally:
            sys.path.pop(0)


if __name__ == "__main__":
    unittest.main()
