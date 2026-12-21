#!/usr/bin/env python3
"""诊断纯函数的合成数据单测（不读取任何 .nc / sealed/）。运行：python -m unittest -v test_diagnostics.py"""
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as c  # noqa: E402


class NanRunTests(unittest.TestCase):
    def test_runs(self):
        m = np.array([0, 1, 1, 0, 1, 0, 1, 1, 1], dtype=bool)
        self.assertEqual(c.nan_runs(m), [2, 1, 3])
        self.assertEqual(c.nan_runs(np.zeros(5, bool)), [])

    def test_clustered_mask_detected(self):
        n, k = 20000, 1373
        m = np.zeros(n, bool)
        m[5000:5000 + k] = True  # 整段聚集
        r = c.cluster_test(m, n_perm=200)
        self.assertTrue(r["clustered"])
        self.assertLess(r["p_longer_max"], 0.05)

    def test_random_mask_not_flagged(self):
        rng = np.random.default_rng(3)
        m = np.zeros(20000, bool)
        m[rng.choice(20000, 1373, replace=False)] = True
        r = c.cluster_test(m, n_perm=200)
        self.assertFalse(r["clustered"])


class TauTests(unittest.TestCase):
    def test_ar1_tau_matches_theory(self):
        # AR(1), phi=0.9：τ = 1/2 + φ/(1−φ) = 9.5 样本
        rng = np.random.default_rng(7)
        phi, n = 0.9, 200000
        e = rng.normal(size=n)
        x = np.empty(n)
        x[0] = e[0]
        for i in range(1, n):
            x[i] = phi * x[i - 1] + e[i]
        r = c.tau_int(x, fs=250.0)
        self.assertAlmostEqual(r["tau_samples"], 9.5, delta=1.0)
        self.assertAlmostEqual(r["tau_s"], 9.5 / 250.0, delta=0.5 / 250.0)

    def test_white_noise_tau_half(self):
        rng = np.random.default_rng(11)
        r = c.tau_int(rng.normal(size=50000), fs=250.0)
        self.assertLess(abs(r["tau_samples"] - 0.5), 0.2)

    def test_nan_input_rejected(self):
        with self.assertRaises(ValueError):
            c.tau_int(np.array([1.0, np.nan, 2.0]), fs=250.0)

    def test_fill_nan_counts(self):
        y, nb = c.fill_nan_linear(np.array([1.0, np.nan, 3.0, np.nan]))
        self.assertEqual(nb, 2)
        self.assertTrue(np.isfinite(y).all())
        self.assertAlmostEqual(y[1], 2.0)


class SplitTests(unittest.TestCase):
    def test_constant_power_gives_zero_range(self):
        p = np.full(855000, 20.0)
        r = c.three_way_split(p, p)
        self.assertEqual(r["part_len"], 285000)
        self.assertAlmostEqual(r["range_pct"], 0.0)
        self.assertAlmostEqual(r["part_s"], 1140.0)

    def test_drift_detected(self):
        p1 = np.concatenate([np.full(285000, 10.0), np.full(285000, 11.0), np.full(285000, 10.0)])
        r = c.three_way_split(p1, np.full(855000, 5.0))
        self.assertGreater(r["range_pct"], 5.0)


class ReconcileTests(unittest.TestCase):
    def test_exact_decimation_match(self):
        meas = np.repeat(np.arange(10.0), 2)   # 250 Hz，成对相同
        ref = np.arange(10.0)                  # 125 Hz
        r = c.reconcile_125(meas, ref)
        self.assertAlmostEqual(r["mean_diff_W"], 0.0)
        self.assertAlmostEqual(r["max_abs_diff_W"], 0.0)

    def test_offset_detected(self):
        meas = np.repeat(np.arange(100.0), 2)
        ref = np.arange(100.0) + 0.5
        r = c.reconcile_125(meas, ref)
        self.assertAlmostEqual(r["mean_diff_W"], 0.5)


if __name__ == "__main__":
    unittest.main(verbosity=2)
