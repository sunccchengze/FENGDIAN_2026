"""GCI 计算器与三档网格协议的回归测试。"""

import importlib.util
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "docs/research/scripts/gci_calculator.py"
PROTOCOL = ROOT / "docs/research/GCI网格收敛性验证协议.md"
_spec = importlib.util.spec_from_file_location("gci_calculator", TOOL)
gci = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gci)


def exact(cells, order=2.0, truth=100.0):
    """制造解 φ(h) = truth + 8·h^order，网格按 coarse, medium, fine 排列。"""
    return [truth + 8 * n ** (-order / 3) for n in cells]


class Calculator(unittest.TestCase):
    def test_recovers_second_order_with_unequal_ratios(self):
        """旧版写死三档等比 r=1.3，会把协议 v1 网格上的完美二阶解算成 p=3.5。"""
        cells = (1.5, 3.3, 9.0)
        r = gci.gci_three(exact(cells), cells)
        self.assertAlmostEqual(r["p"], 2.0, places=6)
        self.assertAlmostEqual(r["phi_ext"], 100.0, places=6)
        self.assertTrue(r["verdict"].startswith("PASS"), r)

    def test_oscillating_solutions_never_pass(self):
        """旧版对 100 → 101.5 → 100.5 判 PASS（严格 <3%）。"""
        r = gci.gci_three((100.0, 101.5, 100.5), (1.5, 3.3, 7.3))
        self.assertEqual(r["kind"], "振荡")
        self.assertTrue(r["verdict"].startswith("FAIL"), r)
        self.assertIsNone(r["phi_ext"])

    def test_diverging_solutions_never_pass(self):
        r = gci.gci_three((100.0, 101.0, 103.0), (1.5, 3.3, 7.3))
        self.assertEqual(r["kind"], "发散")
        self.assertTrue(r["verdict"].startswith("FAIL"), r)

    def test_too_small_refinement_is_rejected(self):
        cells = (1.5, 3.5, 6.0)  # 协议 v1 的三档：第二级加密比只有 1.197
        self.assertIn("加密比", gci.gci_three(exact(cells), cells)["verdict"])

    def test_two_grid_estimate_uses_the_larger_safety_factor(self):
        self.assertAlmostEqual(gci.gci_two(100.0, 101.0, 7.3, 3.3), 3 * 1 / 101 / ((7.3 / 3.3) ** (2 / 3) - 1) * 100)

    def test_command_line_exit_code_follows_the_verdict(self):
        with tempfile.TemporaryDirectory() as tmp:
            table = Path(tmp) / "grid.csv"
            for values, code in (((103.0, 101.5, 100.6), 0), ((100.0, 101.5, 100.5), 1)):
                lines = [f"{g},{n},{v}" for g, n, v in zip(("coarse", "medium", "fine"), (1.5e6, 3.3e6, 7.3e6), values)]
                table.write_text("grid,cells,P1\n" + "\n".join(lines) + "\n", encoding="utf-8")
                run = subprocess.run([sys.executable, str(TOOL), "--csv", str(table), "--col", "P1"], capture_output=True, text=True)
                self.assertEqual(run.returncode, code, run.stdout + run.stderr)


class Protocol(unittest.TestCase):
    def test_planned_meshes_satisfy_the_refinement_rule(self):
        text = PROTOCOL.read_text(encoding="utf-8")
        cells = [float(re.search(rf"^\| {g} \| ([\d.]+) M", text, re.M)[1]) for g in ("coarse", "medium", "fine")]
        self.assertGreaterEqual((cells[1] / cells[0]) ** (1 / 3), 1.3)
        self.assertGreaterEqual((cells[2] / cells[1]) ** (1 / 3), 1.3)


class AsmeAuditChecks(unittest.TestCase):
    """ASME V&V 20 三档审计加固（吸收 NVlabs/Skill2Env convergence-study 检查项）。"""

    def test_expected_order_match_is_recorded(self):
        cells = (1.5, 3.3, 9.0)
        r = gci.gci_three(exact(cells), cells, expected_order=2.0)
        self.assertEqual(r["convergence_assessment"], "PASS")
        self.assertTrue(r["order_match"])
        self.assertIn("asymptotic_ratio", r)
        self.assertIn("notes", r)

    def test_wrong_expected_order_fails_assessment(self):
        cells = (1.5, 3.3, 9.0)
        r = gci.gci_three(exact(cells), cells, expected_order=1.0)
        self.assertEqual(r["convergence_assessment"], "FAIL")
        self.assertFalse(r["order_match"])
        self.assertTrue(any("渐近" in n or "理论阶" in n for n in r["notes"]))

    def test_constant_refinement_flags_ar_degeneracy(self):
        # 等比加密 r21≈r32：AR 代数退化为 f1/f2，ar_degenerate 必须点名（Skill2Env 陷阱）。
        cells = (1.0, 1.35**3, 1.35**6)  # 两档加密比都恰为 1.35（>1.3 地板）
        vals = [100.0 + 8.0 * n ** (-2.0 / 3.0) for n in cells]
        r = gci.gci_three(vals, cells, expected_order=2.0)
        self.assertTrue(r["ar_degenerate"], r)
        self.assertTrue(any("等比" in n for n in r["notes"]))

    def test_unequal_refinement_not_flagged_degenerate(self):
        cells = (1.5, 3.3, 9.0)
        r = gci.gci_three(exact(cells), cells)
        self.assertFalse(r["ar_degenerate"], r)

    def test_pre_asymptotic_order_mismatch_is_not_pass(self):
        # 一阶解冒充二阶格式：p≈1 与理论阶 2 不匹配 → assessment FAIL（不得误报渐近区）
        cells = (1.5, 3.3, 9.0)
        first_order = [100.0 + 8.0 * n ** (-1.0 / 3.0) for n in cells]
        r = gci.gci_three(first_order, cells, expected_order=2.0)
        self.assertAlmostEqual(r["p"], 1.0, places=5)
        self.assertEqual(r["convergence_assessment"], "FAIL")

    def test_mean_order_over_four_grids(self):
        cells = (1.0, 2.5, 6.2, 15.4)  # 相邻加密比 ≈1.35，两档三元组都过 1.3 地板
        vals = [100.0 + 8.0 * n ** (-2.0 / 3.0) for n in cells]
        out = gci.mean_observed_order(vals, cells)
        self.assertAlmostEqual(out["mean_order"], 2.0, places=5)
        self.assertFalse(out["pre_asymptotic"])
        self.assertEqual(out["convergence_assessment"], "PASS")
        self.assertEqual(len(out["per_triplet"]), 2)

    def test_mean_order_rejects_fewer_than_four_grids(self):
        with self.assertRaises(ValueError):
            gci.mean_observed_order([100.0, 101.0, 101.5], (1.5, 3.3, 7.3))

    def test_spacings_entry_point_matches_cells_entry(self):
        # h 序列入口：r21=h_m/h_f, r32=h_c/h_m；与 cells 入口在等比时一致
        r21_from_h, r32_from_h = gci.refinement_ratios_from_spacings((0.04, 0.02, 0.01))
        self.assertAlmostEqual(r21_from_h, 2.0)
        self.assertAlmostEqual(r32_from_h, 2.0)
        r = gci.gci_three((1.0128, 1.0032, 1.0008), (1.0 / 0.04**3, 1.0 / 0.02**3, 1.0 / 0.01**3),
                          expected_order=2.0)
        self.assertAlmostEqual(r["p"], 2.0, places=4)


if __name__ == "__main__":
    unittest.main()
