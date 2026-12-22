"""ci/repo_quality.py 的回归测试。每条对应一次真实事故；只用标准库。"""

import datetime as dt
import importlib.util
import json
import re
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("repo_quality", ROOT / "ci/repo_quality.py")
rq = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rq)

IN_FREEZE = dt.date(2026, 12, 23)
AFTER_14_DAYS = dt.date(2027, 1, 5)
AFTER_ADR007 = dt.date(2027, 6, 19)


class TempRepo(unittest.TestCase):
    """在临时 git 仓库里跑，不碰真仓库。"""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name).resolve()
        patcher = mock.patch.object(rq, "ROOT", self.dir)
        patcher.start()
        self.addCleanup(patcher.stop)

    def git(self, *args):
        subprocess.run(
            ["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false", *args],
            cwd=self.dir, check=True, capture_output=True,
        )

    def write(self, name, data=b"x\n" * 50):
        path = self.dir / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def start(self, *names):
        self.git("init", "-q")
        for name in ("README.md", *names):
            self.write(name)
        self.git("add", "-A")
        self.git("commit", "-qm", "base")
        self.git("tag", "base")

    def pr_errors(self, message="docs: change", today=IN_FREEZE):
        self.git("add", "-A")
        self.git("commit", "-qm", message)
        errors = []
        rq.check_pr_range("base", errors, today=today)
        return errors


class TreeChecks(TempRepo):
    def test_gate_fails_closed_when_git_is_unavailable(self):
        self.assertEqual(rq.tracked_files(), [])  # 临时目录不是 git 仓库
        errors = []
        rq.check_visible([], errors)
        self.assertTrue(errors, "看不到任何文件时必须报错，不能当成 0 error 放行")

    def test_root_clutter_is_rejected(self):  # c468ca2 的 zip、根目录 docx、image-search/
        files = [self.write(n) for n in ("my-17-skills-complete.zip", "队长说明.docx", "image-search/a.jpg", "docs/a.md")]
        errors = []
        rq.check_root_layout(files, errors)
        self.assertEqual(len(errors), 3, errors)

    def test_truncated_office_file_is_rejected(self):  # 65fb46f 把 2.6 MB 的 docx 改成 2 字节
        bad = self.write("docs/report.docx", b"\r\n")
        good = self.write("docs/ok.docx", b"PK\x03\x04rest")
        pdf = self.write("docs/ok.pdf", b"%PDF-1.7")
        errors = []
        rq.check_office_integrity([bad, good, pdf], errors)
        self.assertEqual(len(errors), 1, errors)
        self.assertIn("report.docx", errors[0])


class PullRequestChecks(TempRepo):
    def test_web_upload_commit_is_rejected(self):  # e110903 等 10 次 "Add files via upload"
        self.start()
        self.write("materials/a.txt")
        self.assertTrue(any("Add files via upload" in e for e in self.pr_errors("Add files via upload")))

    def test_new_files_in_frozen_dirs_are_rejected_until_the_date(self):
        self.start()
        for name in ("docs/new.md", "skills/x/SKILL.md", "twin/docs/v3.md", "viz/new.md"):
            self.write(name)
        self.write("docs/evidence/EVID-2026-999_x.md")
        self.assertEqual(len(self.pr_errors()), 4)
        errors = []
        rq.check_pr_range("base", errors, today=AFTER_14_DAYS)
        self.assertEqual(errors, [])

    def test_editing_existing_docs_and_moving_files_in_is_allowed(self):
        self.start("docs/a.md", "HANDOFF.md")
        self.write("docs/a.md", b"edited\n")
        self.git("mv", "HANDOFF.md", "docs/HANDOFF_old.md")
        self.assertEqual(self.pr_errors(), [])

    def test_adr007_code_freeze_outlives_the_14_days(self):  # 96ade25 / 8136e81 自拟豁免
        self.start("twin/src/a.ts")
        self.write("twin/src/a.ts", b"new feature\n")
        self.write("optimization_control/experiments/20270101_new_rl_run/config.yaml")
        self.assertEqual(len(self.pr_errors(today=AFTER_14_DAYS)), 2)
        errors = []
        rq.check_pr_range("base", errors, today=AFTER_ADR007)
        self.assertEqual(errors, [])

    def test_renaming_frozen_code_does_not_hide_an_edit(self):
        self.start("twin/src/a.ts")
        self.git("mv", "twin/src/a.ts", "twin/src/b.ts")
        self.write("twin/src/b.ts", b"x\n" * 45 + b"new feature\n")
        self.assertEqual(len(self.pr_errors()), 1)

    def test_unknown_base_is_an_error_not_a_pass(self):
        self.start()
        errors = []
        rq.check_pr_range("origin/does-not-exist", errors, today=IN_FREEZE)
        self.assertTrue(errors)


class Wiring(unittest.TestCase):
    def test_ruleset_requires_the_job_that_ci_actually_runs(self):
        """分支保护按名字找检查；两边名字不一致，门就是假的。"""
        copies = [ROOT / ".github/workflows/ci.yml", ROOT / "ci/workflow-drafts/ci.yml"]
        texts = [p.read_text(encoding="utf-8") for p in copies if p.exists()]
        self.assertEqual(len({" ".join(text.split()) for text in texts}), 1, "线上工作流与草案不一致")
        ci = texts[0]
        ruleset = json.loads((ROOT / "ci/ruleset-main.json").read_text(encoding="utf-8"))
        rules = {rule["type"]: rule.get("parameters", {}) for rule in ruleset["rules"]}
        contexts = [c["context"] for c in rules["required_status_checks"]["required_status_checks"]]
        job_names = re.findall(r"^    name: (.+)$", ci, re.M)
        self.assertEqual(contexts, job_names)
        self.assertIn("python3 ci/repo_quality.py", ci)
        self.assertEqual(ruleset["enforcement"], "active")
        self.assertEqual(ruleset["bypass_actors"], [])
        self.assertIn("pull_request", rules)

    def test_repo_root_matches_the_allow_list(self):
        errors = []
        files = rq.tracked_files()
        rq.check_root_layout(files, errors)
        self.assertEqual(errors, [])
        stale = rq.ROOT_ALLOWED - {rq.rel(p).split("/")[0] for p in files}
        self.assertEqual(stale, set(), "白名单里有已经不存在的条目")


if __name__ == "__main__":
    unittest.main()
