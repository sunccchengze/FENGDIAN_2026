#!/usr/bin/env python3
"""g1_unblind.py 的合成单元测试（不读取任何 .nc / sealed/ 文件）。

运行：python -m unittest -v test_g1_unblind.py   （需要 numpy）
"""
import math
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import g1_unblind as g  # noqa: E402

FS = 250.0


class SteadyWindowTests(unittest.TestCase):
    def test_discard_is_5s_at_250hz_not_2p5khz(self):
        # 缺陷①回归：5.0 s 在 250 Hz 下为 1250 个样本（2.5 kHz 下为 12500）
        self.assertEqual(g.discard_samples(5.0, 250.0), 1250)
        self.assertNotEqual(g.discard_samples(5.0, 250.0), 12500)

    def test_window_drops_exactly_first_1250_samples(self):
        n = 3000
        p = np.concatenate([np.full(1250, 1000.0), np.full(n - 1250, 10.0)])
        st = g.steady_stats(p, p, FS, 5.0)
        self.assertEqual(st["window"], [1250, n])
        self.assertAlmostEqual(st["P1"], 10.0)
        self.assertAlmostEqual(st["total"], 20.0)
        self.assertEqual(st["n_window"], n - 1250)

    def test_paired_nan_removal_keeps_pairs_aligned(self):
        n = 2000
        p1 = np.arange(n, dtype=float)
        p2 = 2.0 * np.arange(n, dtype=float)
        p2[1300] = np.nan          # 仅 WT2 缺失 → 该对整体剔除
        p2[1301] = np.nan
        p1[1302] = np.nan          # 仅 WT1 缺失 → 该对整体剔除
        st = g.steady_stats(p1, p2, FS, 5.0)
        idx = np.arange(1250, n)
        keep = idx[~np.isin(idx, [1300, 1301, 1302])]
        self.assertEqual(st["n_valid"], keep.size)
        self.assertEqual(st["nan_wt1"], 1)
        self.assertEqual(st["nan_wt2"], 2)
        self.assertAlmostEqual(st["P1"], p1[keep].mean())
        self.assertAlmostEqual(st["P2"], p2[keep].mean())
        self.assertAlmostEqual(st["total"], p1[keep].mean() + p2[keep].mean())
        self.assertTrue(np.all(np.isfinite(st["seq"])))

    def test_nan_in_discarded_region_does_not_matter(self):
        p = np.full(2000, 5.0)
        p[:1250] = np.nan
        st = g.steady_stats(p, p, FS, 5.0)
        self.assertEqual(st["n_valid"], 750)
        self.assertAlmostEqual(st["total"], 10.0)

    def test_empty_window_raises(self):
        with self.assertRaises(ValueError):
            g.steady_stats(np.ones(1250), np.ones(1250), FS, 5.0)

    def test_all_nan_window_raises(self):
        p = np.full(2000, np.nan)
        with self.assertRaises(ValueError):
            g.steady_stats(p, p, FS, 5.0)

    def test_to_float_maps_masked_fill_to_nan(self):
        import numpy.ma as ma
        v = ma.masked_array([1.0, 9.9e36, 3.0], mask=[False, True, False])
        out = g.to_float(v)
        self.assertEqual(out[0], 1.0)
        self.assertTrue(math.isnan(out[1]))
        self.assertEqual(out[2], 3.0)


class BlockTests(unittest.TestCase):
    def test_floor_block_counts_match_ledger(self):
        # 台账 D5 口径：floor(n/L)，L = 30 s→7,500 样本；60 s→15,000 样本
        self.assertEqual(len(g.make_blocks(np.zeros(284877), 1 / FS, 30.0)), 37)
        self.assertEqual(len(g.make_blocks(np.zeros(284877), 1 / FS, 60.0)), 18)
        self.assertEqual(len(g.make_blocks(np.zeros(855000), 1 / FS, 30.0)), 114)
        self.assertEqual(len(g.make_blocks(np.zeros(855000), 1 / FS, 60.0)), 57)

    def test_blocks_are_equal_length_and_drop_tail(self):
        x = np.arange(284877, dtype=float)
        blocks = g.make_blocks(x, 1 / FS, 30.0)
        self.assertTrue(all(len(b) == 7500 for b in blocks))
        self.assertTrue(np.array_equal(np.concatenate(blocks), x[: 37 * 7500]))

    def test_too_short_raises(self):
        with self.assertRaises(ValueError):
            g.make_blocks(np.zeros(10000), 1 / FS, 30.0)

    def test_bootstrap_is_seeded_and_reports_blocks(self):
        rng = np.random.default_rng(1)
        a = 50 + rng.normal(0, 1, 100000)
        b = 50 * 0.98 + rng.normal(0, 1, 100000)
        old_b = g.B_BOOT
        g.B_BOOT = 200  # 仅为测试提速
        try:
            r1 = g.block_bootstrap(a, b, 30.0, 1 / FS)
            r2 = g.block_bootstrap(a, b, 30.0, 1 / FS)
        finally:
            g.B_BOOT = old_b
        self.assertEqual(r1["L"], r2["L"])
        self.assertEqual(r1["H"], r2["H"])
        self.assertLess(r1["L"], r1["H"])
        self.assertEqual(r1["n_blocks"], (13, 13))
        self.assertEqual(r1["n_blocks_double"], (6, 6))
        self.assertTrue(all(math.isfinite(r1[k]) for k in ("L", "H", "L_double", "H_double")))


SYS_NOMINAL = {"instrument_pp": 0.5, "drift_pp": 0.5, "correlated_pp": 1.0}


class DecisionTests(unittest.TestCase):
    """判据规则回归（数值仅用于检验规则分支，不涉及任何原始数据）。"""

    def test_nan_is_invalid_not_silent_no_go(self):
        v, _, _ = g.decide(float("nan"), -0.948251, -3.0, -1.0, SYS_NOMINAL, "0")
        self.assertTrue(v.startswith("INVALID"))

    def test_locked_numbers_give_hold_under_nominal_envelope(self):
        # 文档口径：g_meas=-2.3015, g_hat=-0.9483, 30 s CI [-3.1176, -1.1944], nominal ±2.0 pp
        v, Lc, Hc = g.decide(-2.3015, -0.948251, -3.1176, -1.1944, SYS_NOMINAL, "0")
        self.assertTrue(v.startswith("HOLD"), v)
        self.assertAlmostEqual(Lc, -5.1176, places=4)
        self.assertAlmostEqual(Hc, 0.8056, places=4)

    def test_go_when_envelope_separated_and_policy_matches(self):
        sysz = {"instrument_pp": 0.0, "drift_pp": 0.0, "correlated_pp": 0.0}
        v, _, _ = g.decide(-5.0, -4.5, -6.0, -4.0, sysz, "0")
        self.assertEqual(v, "GO")

    def test_no_go_when_separated_but_policy_wrong(self):
        sysz = {"instrument_pp": 0.0, "drift_pp": 0.0, "correlated_pp": 0.0}
        v, _, _ = g.decide(-5.0, -4.5, -6.0, -4.0, sysz, "30")
        self.assertTrue(v.startswith("NO-GO"))
        self.assertIn("策略选错", v)

    def test_no_go_on_direction_mismatch(self):
        sysz = {"instrument_pp": 0.0, "drift_pp": 0.0, "correlated_pp": 0.0}
        v, _, _ = g.decide(-5.0, +4.5, -6.0, -4.0, sysz, "0")
        self.assertTrue(v.startswith("NO-GO"))
        self.assertIn("方向错误", v)


class InterlockTests(unittest.TestCase):
    def test_missing_sealed_is_refused_without_touching_sealed_dir(self):
        errs = g.check_interlocks(Path("/nonexistent/prediction.json"), SYS_NOMINAL)
        self.assertTrue(any(e.startswith("I2") for e in errs))


if __name__ == "__main__":
    unittest.main(verbosity=2)
