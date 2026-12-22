"""G1 数据门 I1 的回归测试。

事故：g1_model.py 把 units_and_calibration 写死为 MISSING。谁按文档跑一次 `gate`，
已核实的 g1_data_gate.json 就被打回 FAIL，证据块也被清空。测试只在临时副本里跑。
"""

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
G1 = Path("materials/袁夫达/20261219_G1模型")


def items(gate):
    return {i["item"]: i for i in gate["items"]}


class DataGate(unittest.TestCase):
    def run_gate(self, drop=()):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        copy = Path(tmp.name) / G1
        copy.mkdir(parents=True)
        for name in ("g1_model.py", "g1_data_gate.json", "g1_independent_cp_ct_curve.csv"):
            if name not in drop:
                shutil.copy(ROOT / G1 / name, copy / name)
        run = subprocess.run([sys.executable, str(copy / "g1_model.py"), "gate"], capture_output=True, text=True)
        return run.returncode, json.loads((copy / "g1_data_gate.json").read_text(encoding="utf-8"))

    def setUp(self):
        self.committed = json.loads((ROOT / G1 / "g1_data_gate.json").read_text(encoding="utf-8"))

    def test_rerunning_the_gate_keeps_the_verified_verdict(self):
        code, gate = self.run_gate()
        self.assertEqual((code, gate["gate"], gate["missing"]), (0, "PASS", []))

    def test_rerunning_the_gate_changes_nothing(self):
        """生成器与入库状态是同一份事实；一个字段都不许漂移，证据块不许丢。"""
        _, gate = self.run_gate()
        self.assertEqual(gate, self.committed)

    def test_missing_curve_file_still_fails(self):
        code, gate = self.run_gate(drop=("g1_independent_cp_ct_curve.csv",))
        self.assertEqual((code, gate["gate"]), (3, "FAIL"))

    def test_uncertainty_envelope_equals_table_1(self):
        table1 = items(self.committed)["units_and_calibration"]["evidence"]["table1_check"]["overall_uncertainty"]
        used = items(self.committed)["uncertainty_envelope"]["evidence"]
        self.assertEqual(len(table1), 12)
        self.assertEqual({k: used[k] for k in table1}, table1)


if __name__ == "__main__":
    unittest.main()
