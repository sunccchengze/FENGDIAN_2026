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


if __name__ == "__main__":
    unittest.main()
