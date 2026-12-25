"""偏航指数 p 贝叶斯标定（optimization_control/calibration/yaw_p_bayes.py）回归。

门禁核心：合成恢复——在已知真值 (p=2.7, δ≠0, σ=0.01) 的合成数据上，
后验 90% CI 必须盖住真值 p 且均值误差 < 0.35；先验敏感性（τ 放大）必须
放宽 p 的后验；截断先验必须拒绝界外 p。裸 Python 下通过。
"""

import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from optimization_control.calibration import yaw_p_bayes as yb  # noqa: E402


class SyntheticRecovery(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = yb.simulate_synthetic()
        cls.fit = yb.fit_yaw_p(cls.data["gammas_deg"], cls.data["ratios"],
                               tau_delta=0.05, n_iter=9000, burn_in=3000, seed=11)

    def test_recovers_true_p_within_ci(self):
        s = self.fit["summary"]["p"]
        self.assertLess(abs(s["mean"] - 2.7), 0.35, s)
        self.assertLessEqual(s["ci90"][0], 2.7)
        self.assertLessEqual(2.7, s["ci90"][1])

    def test_sampler_diagnostics_sane(self):
        self.assertGreater(self.fit["acceptance_rate"], 0.05)
        self.assertLess(self.fit["acceptance_rate"], 0.9)
        self.assertEqual(len(self.fit["samples"]), 9000 - 3000)

    def test_ppc_not_extreme_on_well_specified_model(self):
        ppc = yb.posterior_predictive_pvalue(self.fit, self.data["gammas_deg"],
                                             self.data["ratios"], seed=5)
        self.assertGreater(ppc["ppc_p_value"], 0.02)
        self.assertLess(ppc["ppc_p_value"], 0.98)


class PriorSensitivity(unittest.TestCase):
    def test_larger_tau_widens_p_posterior(self):
        data = yb.simulate_synthetic()
        tight = yb.fit_yaw_p(data["gammas_deg"], data["ratios"], tau_delta=0.02,
                             n_iter=7000, burn_in=2500, seed=21)
        loose = yb.fit_yaw_p(data["gammas_deg"], data["ratios"], tau_delta=0.20,
                             n_iter=7000, burn_in=2500, seed=21)
        w_tight = tight["summary"]["p"]["ci90"][1] - tight["summary"]["p"]["ci90"][0]
        w_loose = loose["summary"]["p"]["ci90"][1] - loose["summary"]["p"]["ci90"][0]
        self.assertGreater(w_loose, w_tight)


class PosteriorGuards(unittest.TestCase):
    def test_truncated_prior_rejects_out_of_range_p(self):
        data = yb.simulate_synthetic()
        g = tuple(data["gammas_deg"])
        r = tuple(data["ratios"])
        self.assertEqual(yb.log_posterior((5.0, 0, 0, 0, -4.0), g, r), float("-inf"))
        self.assertEqual(yb.log_posterior((0.1, 0, 0, 0, -4.0), g, r), float("-inf"))
        self.assertGreater(yb.log_posterior((2.0, 0, 0, 0, -4.0), g, r), float("-inf"))

    def test_pure_cos_power_discards_delta(self):
        # δ=0 时预测即 cos^p，γ=0 处恒为 1
        self.assertAlmostEqual(yb.predict_ratio(0.0, 2.7, (0.0, 0.0, 0.0)), 1.0)
        self.assertAlmostEqual(yb.predict_ratio(30.0, 2.0, (0.0, 0.0, 0.0)),
                               math.cos(math.radians(30.0)) ** 2)

    def test_delta_term_shifts_prediction(self):
        base = yb.predict_ratio(20.0, 2.0, (0.0, 0.0, 0.0))
        shifted = yb.predict_ratio(20.0, 2.0, (0.05, 0.0, 0.0))
        self.assertAlmostEqual(shifted - base, 0.05)

    def test_rejects_bad_data(self):
        with self.assertRaises(ValueError):
            yb.fit_yaw_p([0.0, 10.0], [1.0, 0.9], n_iter=100, burn_in=50)


if __name__ == "__main__":
    unittest.main()
