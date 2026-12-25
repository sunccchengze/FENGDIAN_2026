"""RL 评估统计（optimization_control/evaluation/rliable_stats.py）纯标准库回归。

对拍口径：IQM 手工值、分层自助 CI 包含真值、PoI 对称性与恒等校验、
性能剖面单调性、种子可复现性。必须在裸 Python 下通过。
"""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from optimization_control.evaluation import rliable_stats as rs  # noqa: E402


class IQM(unittest.TestCase):
    def test_hand_value_1_to_100(self):
        # 1..100 排序后取中间 50%（值 26..75），均值 = (26+75)/2 = 50.5
        self.assertAlmostEqual(rs.iqm(range(1, 101)), 50.5)

    def test_small_n_degrades_to_mean(self):
        self.assertAlmostEqual(rs.iqm([1.0, 2.0, 3.0]), 2.0)
        self.assertAlmostEqual(rs.iqm([4.0]), 4.0)

    def test_iqm_ignores_outlier_run(self):
        # 排序 [0,99,99,100,100,100,100,100,101,101]，n=10 去两端各 2 个 →
        # 中间六个 [99,100,100,100,100,100] 均值 = 599/6 ≈ 99.833（离群 0 已被修剪）。
        col = [[100.0], [101.0], [99.0], [100.0], [100.0],
               [101.0], [99.0], [100.0], [100.0], [0.0]]
        self.assertAlmostEqual(rs.aggregate_iqm(col), 599.0 / 6.0)
        self.assertLess(rs.aggregate_mean(col), 95.0)

    def test_rejects_empty_and_ragged(self):
        with self.assertRaises(ValueError):
            rs.iqm([])
        with self.assertRaises(ValueError):
            rs.aggregate_iqm([[1.0, 2.0], [3.0]])


class BootstrapCI(unittest.TestCase):
    def _matrix(self, n_runs=20, n_tasks=4, centre=50.0):
        # 确定性分数（无随机）：run i、task t 的值 = centre + ((i*7+t*3)%5)-2
        return [[centre + ((i * 7 + t * 3) % 5) - 2 for t in range(n_tasks)]
                for i in range(n_runs)]

    def test_ci_brackets_point_and_is_narrower_than_range(self):
        m = self._matrix()
        out = rs.stratified_bootstrap_ci(m, n_boot=500, seed=42)
        self.assertLess(out["ci_low"], out["point_estimate"])
        self.assertGreater(out["ci_high"], out["point_estimate"])
        self.assertLess(out["ci_high"] - out["ci_low"], 4.0)

    def test_seed_reproducible(self):
        m = self._matrix()
        a = rs.stratified_bootstrap_ci(m, n_boot=200, seed=7)
        b = rs.stratified_bootstrap_ci(m, n_boot=200, seed=7)
        self.assertEqual(a, b)

    def test_more_runs_narrower_ci(self):
        small = rs.stratified_bootstrap_ci(self._matrix(n_runs=10), n_boot=500, seed=1)
        big = rs.stratified_bootstrap_ci(self._matrix(n_runs=80), n_boot=500, seed=1)
        self.assertLess(big["ci_high"] - big["ci_low"], small["ci_high"] - small["ci_low"])


class ProbabilityOfImprovement(unittest.TestCase):
    def test_identical_distributions_give_poi_half(self):
        # X、Y 同一固定矩阵：两次独立重采样的均值差对称 → PoI≈0.5（容差放宽到 CI 宽度量级）
        m = [[50.0 + (i % 5) - 2, 60.0 + ((i * 3) % 5) - 2] for i in range(20)]
        out = rs.probability_of_improvement(m, m, n_boot=800, seed=3)
        self.assertAlmostEqual(out["probability_of_improvement"], 0.5, delta=0.08)

    def test_clearly_better_gives_poi_near_one(self):
        good = [[110.0, 210.0]] * 10
        bad = [[100.0, 200.0]] * 10
        out = rs.probability_of_improvement(good, bad, n_boot=200, seed=0)
        self.assertEqual(out["probability_of_improvement"], 1.0)
        self.assertGreater(out["mean_diff"], 0)

    def test_task_mismatch_rejected(self):
        with self.assertRaises(ValueError):
            rs.probability_of_improvement([[1.0, 2.0]], [[1.0]], n_boot=50)


class PerformanceProfile(unittest.TestCase):
    def test_monotone_and_endpoints(self):
        # 任务 1：A 最优；任务 2：B 最优且 A 落后 20% → τ=1 时 A 占 1/2，τ≥1.25 时 A 占满。
        a = [[100.0, 80.0]] * 5
        b = [[90.0, 100.0]] * 5
        prof = rs.performance_profile({"A": a, "B": b}, taus=(1.0, 1.1, 1.25, 2.0))
        self.assertEqual(prof["A"][1.0], 0.5)
        self.assertEqual(prof["B"][1.0], 0.5)
        self.assertEqual(prof["A"][1.25], 1.0)
        seq = [prof["A"][t] for t in (1.0, 1.1, 1.25, 2.0)]
        self.assertEqual(seq, sorted(seq))

    def test_nonpositive_scores_rejected(self):
        with self.assertRaises(ValueError):
            rs.performance_profile({"A": [[0.0]]})


if __name__ == "__main__":
    unittest.main()
