"""共形回退核（optimization_control/trust/conformal_fallback.py）的纯标准库回归。

这些测试必须在 CI 的裸 Python（无 numpy/scipy/sklearn）下通过——这是
“回退规则理论核可独立复算”承诺的一部分。
"""

import importlib.util
import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load(path):
    spec = importlib.util.spec_from_file_location(Path(path).stem, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # @dataclass 需要模块先注册进 sys.modules
    spec.loader.exec_module(module)
    return module


cf = load("optimization_control/trust/conformal_fallback.py")


class ConformalQuantile(unittest.TestCase):
    def test_order_statistic_matches_hand_computation(self):
        # n=9, alpha=0.1 → k=ceil(10*0.9)=10>9？不：k=ceil(9.0)=9 → 第 9 阶 = max。
        scores = list(range(1, 10))
        self.assertEqual(cf.conformal_quantile(scores, 0.1), 9)

    def test_textbook_small_example(self):
        # n=19, alpha=0.1 → k=ceil(20*0.9)=18 → 升序第 18 个。
        scores = list(range(1, 20))
        self.assertEqual(cf.conformal_quantile(scores, 0.1), 18)

    def test_insufficient_calibration_gives_infinite_quantile(self):
        # G1 盲测只有 3 对：n=3, alpha=0.1 → k=ceil(4*0.9)=4 > 3 ⇒ 保证不可用。
        self.assertTrue(math.isinf(cf.conformal_quantile([1.0, 2.0, 3.0], 0.1)))

    def test_three_pairs_can_still_do_seventy_five_percent(self):
        # alpha ≥ 1/(n+1)=0.25 才有有限 q；n=3, alpha=0.25 → k=3 → max。
        self.assertEqual(cf.conformal_quantile([1.0, 2.0, 3.0], 0.25), 3.0)

    def test_min_samples_law(self):
        # α ≥ 1/(n+1)：90% 至少 9 对，95% 至少 19 对，75% 至少 3 对。
        self.assertEqual(cf.conformal_min_samples(0.1), 9)
        self.assertEqual(cf.conformal_min_samples(0.05), 19)
        self.assertEqual(cf.conformal_min_samples(0.25), 3)

    def test_rejects_bad_alpha_and_empty_scores(self):
        for bad in (0.0, 1.0, -0.1, 1.5):
            with self.assertRaises(ValueError):
                cf.conformal_quantile([1.0], bad)
        with self.assertRaises(ValueError):
            cf.conformal_quantile([], 0.1)
        with self.assertRaises(ValueError):
            cf.conformal_quantile([1.0, float("nan")], 0.1)


class CoverageGuarantee(unittest.TestCase):
    def test_guarantee_holds_on_exchangeable_synthetic_data(self):
        """可交换构造：残差取自同一离散分布，覆盖率必须 ≥ 1−α。"""
        alpha = 0.1
        population = [0.5, 1.0, 1.5, 2.0, 4.0, 8.0, 16.0, 32.0, 64.0, 128.0]
        cal = population * 3  # 30 个校准分数，与测试同分布（可交换）
        model = cf.SplitConformalInterval(alpha)
        q = model.calibrate(cal)
        self.assertTrue(math.isfinite(q))
        # 穷举测试点：任何来自同一分布的真值都必须落在 [0−q, 0+q] 内。
        for y in population:
            self.assertTrue(model.covers(0.0, y))
        self.assertEqual(model.empirical_coverage([0.0] * len(population), population), 1.0)

    def test_coverage_can_fail_only_outside_calibration_support(self):
        """q 不是万能的：超出校准支撑的大残差必然漏——这正是漂移检测存在的理由。"""
        model = cf.SplitConformalInterval(0.1)
        model.calibrate([1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0])
        self.assertTrue(model.covers(0.0, 9.0))
        self.assertFalse(model.covers(0.0, 10.0))

    def test_band_requires_calibration(self):
        model = cf.SplitConformalInterval(0.1)
        with self.assertRaises(RuntimeError):
            model.band(1.0)


class ExchangeabilityTest(unittest.TestCase):
    def test_identical_samples_are_not_rejected(self):
        sample = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0]
        d = cf.ks_2sample_statistic(sample, sample)
        self.assertEqual(d, 0.0)
        self.assertEqual(cf.ks_2sample_pvalue(len(sample), len(sample), d), 1.0)

    def test_clearly_shifted_samples_get_tiny_pvalue(self):
        cal = [float(i) for i in range(1, 21)]
        shifted = [float(i) + 100.0 for i in range(1, 21)]
        d = cf.ks_2sample_statistic(cal, shifted)
        self.assertEqual(d, 1.0)
        self.assertLess(cf.ks_2sample_pvalue(20, 20, d), 1e-3)

    def test_partial_shift_is_between(self):
        cal = [float(i) for i in range(1, 21)]
        mixed = [float(i) for i in range(1, 11)] + [float(i) + 50.0 for i in range(11, 21)]
        d = cf.ks_2sample_statistic(cal, mixed)
        self.assertGreater(d, 0.0)
        self.assertLess(d, 1.0)

    def test_binomial_tail(self):
        # P(X ≤ 0), X~Bin(10, 0.9) = 0.1^10。
        self.assertAlmostEqual(cf.binomial_tail_p(0, 10, 0.9), 1e-10, places=18)
        # P(X ≤ 10), X~Bin(10, 0.9) = 1。
        self.assertAlmostEqual(cf.binomial_tail_p(10, 10, 0.9), 1.0, places=12)
        # 中位数附近：P(X ≤ 5), X~Bin(10, 0.5) = 0.623046875。
        self.assertAlmostEqual(cf.binomial_tail_p(5, 10, 0.5), 0.623046875, places=12)


class TrustFallbackGate(unittest.TestCase):
    def make_gate(self, **kwargs):
        gate = cf.TrustFallbackGate(alpha=0.1, deadzone=1.0, **kwargs)
        # 校准分数 1.0..10.0：n=10, k=ceil(11*0.9)=10 → q=10.0？升序第10=10.0。
        gate.calibrate([1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0])
        return gate

    def test_trusts_only_when_lower_bound_clears_deadzone(self):
        gate = self.make_gate()  # q = 10.0
        trusted = gate.assess(point=12.0)  # L = 2.0 > 1.0
        self.assertTrue(trusted.trusted)
        self.assertEqual(trusted.reason, "lower_bound_above_deadzone")
        rejected = gate.assess(point=10.5)  # L = 0.5 ≤ 1.0
        self.assertFalse(rejected.trusted)
        self.assertEqual(rejected.reason, "lower_bound_below_deadzone")

    def test_insufficient_calibration_always_falls_back(self):
        gate = cf.TrustFallbackGate(alpha=0.1, deadzone=1.0)
        gate.calibrate([1.0, 2.0, 3.0])  # G1 规模：q = inf
        decision = gate.assess(point=1e9)
        self.assertFalse(decision.trusted)
        self.assertEqual(decision.reason, "calibration_too_small")

    def test_distribution_shift_forces_fallback_even_with_huge_point(self):
        gate = self.make_gate(min_recent_scores=8)
        recent = [1000.0 + i for i in range(12)]  # 与校准分布完全脱节
        decision = gate.assess(point=1e6, recent_scores=recent)
        self.assertFalse(decision.trusted)
        self.assertEqual(decision.reason, "distribution_shift")
        self.assertIsNotNone(decision.shift_pvalue)
        self.assertLess(decision.shift_pvalue, gate.shift_alpha)

    def test_recent_scores_below_threshold_do_not_trigger_shift_check(self):
        gate = self.make_gate(min_recent_scores=8)
        decision = gate.assess(point=12.0, recent_scores=[1.0, 2.0, 3.0])
        self.assertTrue(decision.trusted)
        self.assertIsNone(decision.shift_pvalue)

    def test_width_gate(self):
        gate = self.make_gate(max_interval_width=15.0)  # 2q = 20 > 15
        decision = gate.assess(point=12.0)
        self.assertFalse(decision.trusted)
        self.assertEqual(decision.reason, "interval_too_wide")

    def test_assess_requires_calibration(self):
        gate = cf.TrustFallbackGate()
        with self.assertRaises(RuntimeError):
            gate.assess(point=1.0)

    def test_multi_model_lower_bound_matches_locked_min_rule(self):
        # 锁定规则是 min ĝ；共形版是 min(ĝ_i − q_i)。共享 q 时二者一致。
        points = [3.0, 1.5]
        qs = [0.4, 0.4]
        self.assertAlmostEqual(
            cf.min_conformal_lower_bound(points, qs), min(points) - 0.4
        )
        with self.assertRaises(ValueError):
            cf.min_conformal_lower_bound([1.0], [0.1, 0.2])


if __name__ == "__main__":
    unittest.main()
