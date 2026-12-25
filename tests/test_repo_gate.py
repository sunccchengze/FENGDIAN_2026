"""ci/repo_quality.py 的回归测试。每条对应一次真实事故；只用标准库。"""

import datetime as dt
import hashlib
import importlib.util
import json
import re
import subprocess
import sys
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

    def test_absolute_and_broken_symlinks_are_rejected(self):
        self.start("docs/real.csv")
        abs_link = self.dir / "docs/abs_link.csv"
        abs_link.symlink_to((self.dir / "docs/real.csv").resolve())
        broken_link = self.dir / "docs/broken_link.csv"
        broken_link.symlink_to("missing.csv")
        ok_link = self.dir / "docs/rel_link.csv"
        ok_link.symlink_to("real.csv")
        self.git("add", "-A")
        errors = []
        rq.check_symlinks(errors)
        self.assertEqual(len(errors), 2, errors)
        self.assertTrue(any("absolute-path symlink" in e for e in errors), errors)
        self.assertTrue(any("broken symlink" in e for e in errors), errors)

    def test_hidden_and_bidi_unicode_are_rejected(self):
        bad_py = self.write("tools/bad.py", "x = 'ok\u202ehidden'\n".encode("utf-8"))
        bad_md = self.write("docs/bad.md", "zero\u200bwidth\n".encode("utf-8"))
        bad_csv = self.write("docs/bad.csv", "a,b\n1,\u2066bad\n".encode("utf-8"))
        bad_html = self.write("docs/bad.html", "<p>text\u202ehidden</p>\n".encode("utf-8"))
        bad_bom = self.write("docs/midbom.md", "line1\n\ufeffline2\n".encode("utf-8"))
        good = self.write("docs/good.md", "\ufeffnormal bom at start\n".encode("utf-8"))
        good_html_emoji = self.write("docs/emoji.html", "<p>\U0001f468\u200d\U0001f52c</p>\n".encode("utf-8"))
        errors, warnings = [], []
        rq.check_text_hygiene([bad_py, bad_md, bad_csv, bad_html, bad_bom, good, good_html_emoji], errors, warnings)
        self.assertEqual(len(errors), 5, errors)


class PullRequestChecks(TempRepo):
    def test_web_upload_commit_is_rejected(self):  # e110903 等 10 次 "Add files via upload"
        self.start()
        self.write("materials/a.txt")
        self.assertTrue(any("Add files via upload" in e for e in self.pr_errors("Add files via upload")))

    def test_freezes_are_abolished_for_dirs_and_code(self):
        self.assertEqual(rq.FREEZES, ())
        self.start("twin/src/a.ts")
        self.write("twin/src/a.ts", b"updated feature\n")
        for name in ("docs/new.md", "skills/x/SKILL.md", "twin/docs/v3.md", "viz/new.md",
                     "optimization_control/experiments/20270101_new_rl_run/config.yaml"):
            self.write(name)
        self.assertEqual(self.pr_errors(), [])

    def test_unknown_base_is_an_error_not_a_pass(self):
        self.start()
        errors = []
        rq.check_pr_range("origin/does-not-exist", errors, today=IN_FREEZE)
        self.assertTrue(errors)


class ChecksumManifests(TempRepo):
    def _manifest(self, text, extra_files=()):
        d = self.dir / "pkg"
        d.mkdir(parents=True, exist_ok=True)
        manifest = d / "SHA256SUMS.txt"
        manifest.write_text(text, encoding="utf-8")
        files = [manifest]
        for name, data in extra_files:
            p = d / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data)
            files.append(p)
        return files

    def test_external_manifest_tolerates_absent_release_assets(self):
        # ADR-2026-003: 条目是仓外 Release 资产，仓内缺失不报错，未列同级文件不告警
        text = "# external-release-assets: tag 1225\n" + "0" * 64 + "  Diamond_grid.zip\n"
        files = self._manifest(text, [("notes.md", b"hello\n" * 10)])
        errors, warnings = [], []
        self.assertEqual(rq.check_checksums(files, errors, warnings), 1)
        self.assertEqual(errors, [])
        self.assertEqual(warnings, [])

    def test_external_manifest_still_verifies_present_files(self):
        data = b"payload\n" * 20
        good = hashlib.sha256(data).hexdigest()
        files = self._manifest(
            f"# external-release-assets\n{good}  Diamond_grid.zip\n",
            [("Diamond_grid.zip", data)],
        )
        errors, warnings = [], []
        rq.check_checksums(files, errors, warnings)
        self.assertEqual(errors, [])
        bad = self._manifest(
            f"# external-release-assets\n{'0' * 64}  Diamond_grid.zip\n",
            [("Diamond_grid.zip", data)],
        )
        errors2 = []
        rq.check_checksums(bad, errors2, [])
        self.assertTrue(any("checksum mismatch" in e for e in errors2))

    def test_plain_manifest_still_requires_listed_files(self):
        # 默认口径不放宽：缺失条目报错，未列文件告警
        files = self._manifest(
            "0" * 64 + "  missing.zip\n", [("notes.md", b"hello\n" * 10)]
        )
        errors, warnings = [], []
        rq.check_checksums(files, errors, warnings)
        self.assertTrue(any("checksummed file missing" in e for e in errors))
        self.assertTrue(any("not listed" in w for w in warnings))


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

    def test_evid008_recompute_passes_in_ci(self):
        with tempfile.TemporaryDirectory() as tmp:
            out_json = Path(tmp) / "evid008_ci.json"
            proc = subprocess.run(
                [sys.executable, str(ROOT / "tools" / "recompute_evid008.py"), "--out", str(out_json)],
                cwd=ROOT, capture_output=True, text=True, check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            report = json.loads(out_json.read_text(encoding="utf-8"))
            self.assertTrue(report["all_pass"])
            self.assertEqual(report["verdict"], "PASS")
            self.assertEqual(len(report["checks"]), 28)

    def test_repo_root_matches_the_allow_list(self):
        errors = []
        files = rq.tracked_files()
        rq.check_root_layout(files, errors)
        self.assertEqual(errors, [])
        stale = rq.ROOT_ALLOWED - {rq.rel(p).split("/")[0] for p in files}
        self.assertEqual(stale, set(), "白名单里有已经不存在的条目")


if __name__ == "__main__":
    unittest.main()
