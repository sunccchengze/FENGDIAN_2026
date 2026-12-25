"""共形回退 v2（optimization_control/trust/conformal_v2.py）的纯标准库回归。

覆盖：LACP 归一化分位手工值与异方差自适应、CKR/CQR 修正、LWCP 加权分位、
EnbPI 的 OOB 残差带、SplitCAD p 值、PluginMartingale 手工财富值（对拍
online-cp 上游示例口径）、VilleWrapper 告警与误报界、OnlineDriftGate 的
漂移告警延迟。必须在裸 Python（无 numpy/scipy）下通过。
"""

import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from optimization_control.trust import conformal_v2 as cv2  # noqa: E402


class LACP(unittest.TestCase):
    def test_normalized_quantile_hand_value(self):
        # 分数 |y-p|/σ 依次为 1,2,3,...,10：n=10, α=0.1 → k=ceil(11*0.9)=10 → q=10。
        model = cv2.LocalAdaptiveConformal(alpha=0.1)
        q = model.calibrate(
            points=[0.0] * 10,
            truths=[float(i) for i in range(1, 11)],
            sigmas=[1.0] * 10,
        )
        self.assertEqual(q, 10.0)
        self.assertEqual(model.band(5.0, 2.0), (-15.0, 25.0))

    def test_width_adapts_to_sigma(self):
        model = cv2.LocalAdaptiveConformal(alpha=0.1)
        model.calibrate([0.0] * 9, [float(i) for i in range(1, 10)], [1.0] * 9)
        narrow = model.band(0.0, 0.1)
        wide = model.band(0.0, 10.0)
        self.assertLess(narrow[1] - narrow[0], wide[1] - wide[0])

    def test_exchangeable_coverage_with_varying_sigma(self):
        # 可交换构造：y = σ·z, z 取自与校准相同的离散分布 → 归一化分数同分布，必覆盖。
        zs = [0.5, 1.0, 1.5, 2.0, 4.0, 8.0]
        model = cv2.LocalAdaptiveConformal(alpha=0.1)
        pts, ys, ss = [], [], []
        for rep in range(5):
            for j, z in enumerate(zs):
                sigma = 1.0 + j  # σ 随点变化，但归一化后同分布
                pts.append(0.0)
                ys.append(sigma * z)
                ss.append(sigma)
        q = model.calibrate(pts, ys, ss)
        self.assertTrue(math.isfinite(q))
        for j, z in enumerate(zs):
            sigma = 1.0 + j
            lo, hi = model.band(0.0, sigma)
            self.assertTrue(lo <= sigma * z <= hi)

    def test_rejects_nonpositive_sigma_and_unfitted_band(self):
        model = cv2.LocalAdaptiveConformal()
        with self.assertRaises(ValueError):
            model.calibrate([0.0], [1.0], [0.0])
        with self.assertRaises(RuntimeError):
            model.band(0.0, 1.0)


class KNNResidualScale(unittest.TestCase):
    def test_sigma_grows_in_high_residual_region(self):
        scale = cv2.KNNResidualScale(k=3).fit(
            features=[(0.0,), (0.1,), (0.2,), (10.0,), (10.1,), (10.2,)],
            abs_residuals=[1.0, 1.0, 1.0, 50.0, 50.0, 50.0],
        )
        self.assertAlmostEqual(scale.sigma((0.0,)), 1.0)
        self.assertAlmostEqual(scale.sigma((10.0,)), 50.0)


class CQR(unittest.TestCase):
    def test_correction_and_band_hand_value(self):
        # 每点 lo=y-1, hi=y+1 → E_i=-1 全部；Q=-1 → 带宽不变 [lo+1, hi-1]=[y,y]。
        model = cv2.ConformalizedQuantileRegression(alpha=0.1)
        ys = [float(i) for i in range(1, 10)]
        q = model.calibrate([y - 1 for y in ys], [y + 1 for y in ys], ys)
        self.assertEqual(q, -1.0)
        self.assertEqual(model.band(9.0, 11.0), (10.0, 10.0))

    def test_exchangeable_coverage(self):
        # 分位预测总差 ±2，真值落在带内 → Q=-2 收紧后仍恰覆盖边界点。
        model = cv2.ConformalizedQuantileRegression(alpha=0.1)
        ys = [10.0] * 10
        model.calibrate([8.0] * 10, [12.0] * 10, ys)
        lo, hi = model.band(8.0, 12.0)
        self.assertTrue(lo <= 10.0 <= hi)

    def test_rejects_inverted_quantiles(self):
        model = cv2.ConformalizedQuantileRegression()
        with self.assertRaises(ValueError):
            model.calibrate([5.0], [1.0], [3.0])


class WeightedQuantileAndLWCP(unittest.TestCase):
    def test_equal_weights_match_plain_order_statistic(self):
        # 等权、无 test 权重：α=0.25 → 阈值 0.75*4=3 → 第 3 小 = 3。
        self.assertEqual(cv2.weighted_conformal_quantile([1, 2, 3, 4], [1, 1, 1, 1], 0.25), 3)

    def test_heavy_test_weight_widens_to_infinity_when_tail(self):
        # test 权重占总权重 90%：阈值 0.75*(1+9)=7.5 > 校准总权重 1 → ∞（诚实放宽）。
        q = cv2.weighted_conformal_quantile([1.0], [1.0], 0.25, test_weight=9.0)
        self.assertTrue(math.isinf(q))

    def test_lwcp_far_point_gets_wider_band(self):
        xs = [(float(i),) for i in range(10)] + [(100.0 + i,) for i in range(10)]
        scores = [1.0] * 10 + [20.0] * 10
        model = cv2.LocallyWeightedConformal(alpha=0.1, k_neighbors=3).calibrate(xs, scores)
        near = model.band(0.0, (0.0,))
        far = model.band(0.0, (105.0,))
        self.assertLessEqual(near[1] - near[0], far[1] - far[0])


class _MeanPredictor:
    def fit(self, X, y):
        self._m = sum(y) / len(y)
        return self

    def predict(self, x):
        return self._m


class EnbPI(unittest.TestCase):
    def test_band_covers_exchangeable_points(self):
        xs = [(float(i % 5),) for i in range(40)]
        ys = [10.0 + (i % 5) for i in range(40)]  # 确定性“可交换”重复结构
        model = cv2.EnbPI(_MeanPredictor, n_bags=20, seed=1).fit(xs, ys)
        lo, hi = model.band((2.0,), alpha=0.1)
        self.assertTrue(math.isfinite(hi - lo))
        self.assertTrue(lo <= 12.0 <= hi)

    def test_aenbpi_factory_sets_adaptive(self):
        model = cv2.aEnbPI(_MeanPredictor, n_bags=5, seed=2)
        self.assertTrue(model.adaptive)


class SplitCADAndPValue(unittest.TestCase):
    def test_pvalue_extremes(self):
        cal = [1.0, 2.0, 3.0, 4.0]
        self.assertAlmostEqual(cv2.conformal_pvalue(5.0, cal), 1 / 5)
        self.assertAlmostEqual(cv2.conformal_pvalue(0.5, cal), 1.0)
        self.assertAlmostEqual(cv2.conformal_pvalue(3.0, cal), 3 / 5)

    def test_anomaly_flag(self):
        cad = cv2.SplitCAD(alpha=0.1).calibrate([1.0] * 19)
        self.assertTrue(cad.is_anomaly(2.0))   # p=1/20=0.05 ≤ 0.1
        self.assertFalse(cad.is_anomaly(1.0))  # p=1.0


class PluginMartingale(unittest.TestCase):
    def test_matches_upstream_fixed_strategy_example(self):
        # 对拍 online-cp PluginMartingale 文档示例：bet=1.5 (p<0.5) / 0.5：
        # p=0.1 → M=1.5；再 p=0.9 → M=1.5*0.5=0.75。
        strat = cv2.FixedBetting(lambda p: 1.5 if p < 0.5 else 0.5)
        m = cv2.PluginMartingale(strat)
        m.update(0.1)
        self.assertAlmostEqual(m.wealth, 1.5)
        m.update(0.9)
        self.assertAlmostEqual(m.wealth, 0.75)

    def test_linear_betting_integrates_to_one_and_positive(self):
        strat = cv2.LinearBetting(eps=0.8)
        # 数值积分 ≈ 1（梯形 1000 格）
        n = 1000
        s = sum(strat.bet((i + 0.5) / n) for i in range(n)) / n
        self.assertAlmostEqual(s, 1.0, places=3)
        self.assertGreater(strat.bet(1.0), 0.0)

    def test_kde_betting_peaks_near_data(self):
        strat = cv2.GaussianKDEBetting(bandwidth=0.1)
        for p in (0.1, 0.11, 0.09, 0.12, 0.08):
            strat.update(p)
        self.assertGreater(strat.bet(0.1), 1.0)
        self.assertLess(strat.bet(0.9), 1.0)

    def test_no_history_is_uniform(self):
        self.assertEqual(cv2.GaussianKDEBetting().bet(0.3), 1.0)

    def test_invalid_bet_falls_back_to_uniform(self):
        m = cv2.PluginMartingale(cv2.FixedBetting(lambda p: -1.0))
        m.update(0.5)
        self.assertAlmostEqual(m.wealth, 1.0)


class VilleWrapper(unittest.TestCase):
    def test_false_alarm_bound(self):
        w = cv2.VilleWrapper(cv2.PluginMartingale(cv2.LinearBetting(0.0)), threshold=20.0)
        self.assertAlmostEqual(w.false_alarm_bound, 0.05)

    def test_persistent_small_p_alarms(self):
        # 恒定押小 p 的线性赌注 + p 流全为 0.05：每步 ×(1+0.5*0.45)=1.225，~15 步破 20。
        w = cv2.VilleWrapper(cv2.PluginMartingale(cv2.LinearBetting(0.5)), threshold=20.0)
        t = None
        for i in range(1, 200):
            if w.update(0.05):
                t = i
                break
        self.assertIsNotNone(t)
        self.assertEqual(w.rejection_time, t)
        self.assertTrue(w.alarm())

    def test_uniform_betting_never_alarms(self):
        w = cv2.VilleWrapper(cv2.PluginMartingale(cv2.LinearBetting(0.0)), threshold=20.0)
        for _ in range(100):
            self.assertFalse(w.update(0.01))
        self.assertIsNone(w.rejection_time)


class OnlineDriftGate(unittest.TestCase):
    CAL = [float(i) for i in range(1, 21)]  # 校准分数 1..20

    def test_drift_stream_alarms_with_delay(self):
        # 前 10 个与校准同分布（循环取校准值本身），其后全是 100（远超校准支撑）。
        stream = self.CAL[:10] + [100.0] * 60
        t = cv2.first_alarm_index(stream, self.CAL, threshold=20.0)
        self.assertIsNotNone(t)
        self.assertGreater(t, 10)        # 漂移前不告警
        # 漂移后有限延迟内告警：KDE 赌注需先学到 p≈1/21 的集中密度，实测延迟 32 步（t=42）。
        self.assertLessEqual(t, 45)

    def test_in_distribution_stream_does_not_alarm(self):
        stream = (self.CAL * 3)[:50]
        t = cv2.first_alarm_index(stream, self.CAL, threshold=20.0)
        self.assertIsNone(t)

    def test_observe_returns_alarm_state(self):
        gate = cv2.OnlineDriftGate(self.CAL, threshold=20.0, strategy=cv2.LinearBetting(0.5))
        alarms = [gate.observe(100.0) for _ in range(30)]
        self.assertTrue(any(alarms))
        self.assertEqual(gate.alarm_time, alarms.index(True) + 1)


class EvaluateBands(unittest.TestCase):
    def test_coverage_width_and_false_trust(self):
        bands = [(0.0, 10.0), (5.0, 15.0), (20.0, 30.0)]
        truths = [5.0, 100.0, 0.0]  # 第 3 个：下界 20>死区 1 但真值 0 ≤1 → 假信
        out = cv2.evaluate_bands(bands, truths, deadzone=1.0)
        self.assertEqual(out["covered"], 1)
        self.assertAlmostEqual(out["coverage"], 1 / 3)
        self.assertAlmostEqual(out["mean_width_kw"], 10.0)
        self.assertEqual(out["false_trust"], 1)

    def test_infinite_width_is_json_safe(self):
        out = cv2.evaluate_bands([(0.0, math.inf)], [0.0])
        self.assertIsNone(out["mean_width_kw"])
        self.assertTrue(out["width_infinite"])


if __name__ == "__main__":
    unittest.main()
