"""EVID-2026-008 / 009 的关键数字必须能从入库数据重新算出来。"""

import importlib.util
import itertools
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load(path):
    spec = importlib.util.spec_from_file_location(Path(path).stem, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


card = load("materials/孙承泽/20261219_G1数据保管/g1_decision_scorecard.py")
rl = load("optimization_control/experiments/paper1_baseline_compare/rl_vs_pi_attribution.py")


class TrustOrFallback(unittest.TestCase):
    def setUp(self):
        self.pairs = card.load()

    def test_locked_rule_is_right_three_times(self):
        result = card.score(self.pairs)
        locked = result["锁定规则：都说赚过死区才偏 (min ĝ>δ)"]
        self.assertEqual((locked["right"], round(locked["mean_gain"], 2)), (3, 1.55))
        self.assertEqual({k: r["right"] for k, r in result.items() if k != "锁定规则：都说赚过死区才偏 (min ĝ>δ)"},
                         {"一律对风": 2, "一律偏航 30°": 1, "只信主模型，说赚就偏 (ĝ>0)": 2,
                          "任一模型说赚就偏 (max ĝ>δ)": 1, "分歧超 ε 就退回 (T-HZM-04 H5)": 2})

    def test_decision_does_not_hinge_on_the_threshold(self):
        for delta in (0.0, 0.5, 1.0, 2.0, 2.8):
            self.assertEqual([min(v["pred"].values()) > delta for v in self.pairs.values()], [False, True, False])

    def test_any_two_sealed_models_give_the_same_decision(self):
        """锁定原文是“两模型 g 均 > δ”；记分卡取全部模型的最小值，两种读法必须一致。"""
        for v in self.pairs.values():
            decisions = {min(two) > card.DELTA for two in itertools.combinations(v["pred"].values(), 2)}
            self.assertEqual(decisions, {min(v["pred"].values()) > card.DELTA})

    def test_instrument_uncertainty_brackets_the_preregistered_scenario(self):
        for v in self.pairs.values():
            independent, worst, offset = card.instrument_pp(v["P"])
            self.assertLess(offset, independent)
            self.assertLess(independent, 2.0)
            self.assertGreater(worst, 2.0)


class ReinforcementLearningVersusPI(unittest.TestCase):
    def test_first_test_has_nine_winds_not_eighteen(self):
        r = rl.analyse("10-22 只学桨距")
        self.assertEqual((r["seeds"], r["winds"]), (3, 9))
        self.assertAlmostEqual(r["pct"], -5.8, places=1)
        self.assertAlmostEqual(r["p_wind"], 0.496, places=3)
        self.assertLess(r["ci"][0], 0)
        self.assertGreater(r["ci"][1], 0)

    def test_most_of_the_advantage_is_pi_bias(self):
        for name, now, after in (("11-05 转速接管 C", -16.9, -2.6), ("11-05 偏航接管 Y", -13.1, -0.4)):
            bias = rl.analyse(name)["bias"]
            self.assertGreater(bias["share_from_bias"], 0.5)
            self.assertAlmostEqual(bias["now_pct"], now, places=1)
            self.assertAlmostEqual(bias["if_pi_unbiased_pct"], after, places=1)

    def test_tuned_pi_sits_on_the_edge_of_its_grid(self):
        gains = [r["gain_pct"] for r in rl.pi_tuning().values()]
        self.assertEqual([round(g, 1) for g in gains], [-11.5, -19.5])
        self.assertTrue(all(r["ki_at_edge"] for r in rl.pi_tuning().values()))

    def test_exact_test_floor_with_three_seeds(self):
        self.assertEqual(rl.wilcoxon_exact([-1.0, -2.0, -3.0]), 0.25)


if __name__ == "__main__":
    unittest.main()
