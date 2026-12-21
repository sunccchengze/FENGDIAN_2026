#!/usr/bin/env python3
"""g1_unblind_r2 的合成单测（不读取任何 .nc，不写入访问日志，不触碰 sealed/）。

运行：python -m unittest -v test_g1_unblind_r2.py
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import g1_unblind as core  # noqa: E402
import g1_unblind_r2 as r2  # noqa: E402

SYS_OK = {"instrument_pp": 0.5, "drift_pp": 0.5, "correlated_pp": 1.0}


def _sealed_doc(pairs=("29_34", "52_57"), action="+30", g=13.4):
    return {
        "status": "SEALED", "schema": r2.SCHEMA,
        "pairs": {p: {"tracks": {r2.PRIMARY_TRACK: {"primary": {"g_hat_pp": g, "action": action}}}} for p in pairs},
    }


class PairTests(unittest.TestCase):
    def test_pairs_are_base_then_yaw(self):
        self.assertEqual(r2.PAIRS["29_34"], dict(base=29, yaw=34))
        self.assertEqual(r2.PAIRS["52_57"], dict(base=52, yaw=57))

    def test_rule_choice_maps_action(self):
        self.assertEqual(r2.sealed_rule_choice(_sealed_doc(action="+30"), "29_34"), "30")
        self.assertEqual(r2.sealed_rule_choice(_sealed_doc(action="0"), "52_57"), "0")


class InterlockTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self._patches = [
            mock.patch.object(r2, "MANIFEST", self.tmp / "SEAL_MANIFEST_R2.sha256"),
            mock.patch.object(core, "LOG", self.tmp / "access_log.csv"),
            mock.patch.object(r2, "git_tracked", return_value=(True, "ok")),
        ]
        for p in self._patches:
            p.start()

    def tearDown(self):
        for p in self._patches:
            p.stop()

    def _write_sealed(self, doc):
        path = self.tmp / "g1_round2_prediction_sealed.json"
        path.write_text(json.dumps(doc), encoding="utf-8")
        return path

    def _write_manifest(self, sealed: Path, extra=""):
        digest = core.sha256(sealed)
        r2.MANIFEST.write_text(f"{digest}  {sealed.name}\n{extra}", encoding="utf-8")

    def test_refuses_when_sealed_missing(self):
        errs = r2.check_interlocks(self.tmp / "none.json", "29_34", SYS_OK)
        self.assertTrue(any("I2 封存件不存在" in e for e in errs))

    def test_refuses_when_hash_not_in_manifest(self):
        sealed = self._write_sealed(_sealed_doc())
        r2.MANIFEST.write_text("0" * 64 + "  other.json\n", encoding="utf-8")
        errs = r2.check_interlocks(sealed, "29_34", SYS_OK)
        self.assertTrue(any("未在 SEAL_MANIFEST_R2 登记" in e for e in errs))

    def test_manifest_comment_lines_do_not_break_hash_check(self):
        sealed = self._write_sealed(_sealed_doc())
        self._write_manifest(sealed, extra="# L1 文献暴露风险\n# L2 同间距换测线\n# L3 时间占位符\n")
        errs = r2.check_interlocks(sealed, "29_34", SYS_OK)
        self.assertFalse(any("SHA256" in e for e in errs), errs)

    def test_refuses_when_pair_absent_from_sealed(self):
        sealed = self._write_sealed(_sealed_doc(pairs=("52_57",)))
        self._write_manifest(sealed)
        errs = r2.check_interlocks(sealed, "29_34", SYS_OK)
        self.assertTrue(any("不含 pair=29_34" in e for e in errs))

    def test_refuses_when_sealed_not_git_tracked(self):
        sealed = self._write_sealed(_sealed_doc())
        self._write_manifest(sealed)
        with mock.patch.object(r2, "git_tracked", return_value=(False, "未被 git 跟踪")):
            errs = r2.check_interlocks(sealed, "29_34", SYS_OK)
        self.assertTrue(any("未被 git 跟踪" in e for e in errs))

    def test_one_shot_blocks_second_run_of_same_pair_only(self):
        sealed = self._write_sealed(_sealed_doc())
        self._write_manifest(sealed)
        core.LOG.write_text(
            "timestamp_utc,actor,role,action,path,purpose,label_contacted,note\n"
            '2026-12-20T09:00:00+00:00,孙承泽,数据保管人,unblind,UNBLIND-END,"pair=29_34 verdict=HOLD g_meas=-1.0pp report=x.json",是,一次性开盲（Round 2）\n',
            encoding="utf-8")
        self.assertTrue(r2.already_completed("29_34"))
        self.assertFalse(r2.already_completed("52_57"))
        self.assertTrue(any("已有 UNBLIND-END" in e for e in r2.check_interlocks(sealed, "29_34", SYS_OK)))
        self.assertFalse(any("已有 UNBLIND-END" in e for e in r2.check_interlocks(sealed, "52_57", SYS_OK)))

    def test_missing_systematics_refused(self):
        sealed = self._write_sealed(_sealed_doc())
        self._write_manifest(sealed)
        errs = r2.check_interlocks(sealed, "29_34", {"instrument_pp": 0.5})
        self.assertTrue(any("I4 系统误差 drift_pp 缺数值" in e for e in errs))

    def test_main_refuses_without_reading_power(self):
        """联锁未过 → 返回 4，且绝不调用 read_power_pair。"""
        with mock.patch.object(core, "read_power_pair", side_effect=AssertionError("must not read")):
            rc = r2.main(["--pair", "29_34", "--nc-dir", str(self.tmp),
                          "--sealed", str(self.tmp / "none.json"), "--out", str(self.tmp / "out")])
        self.assertEqual(rc, 4)

    def test_hold_reuses_locked_decide(self):
        # 与 Round 1 数值结构一致的合成输入：区间跨 [−δ, δ] → HOLD（判据未改）
        verdict, _, _ = core.decide(-2.3, -0.95, -3.1, -1.2, SYS_OK, "0")
        self.assertTrue(verdict.startswith("HOLD"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
