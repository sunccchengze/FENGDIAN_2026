#!/usr/bin/env python3
"""Small, dependency-free repository hygiene checks.

This is intentionally conservative: it checks repository contracts and provenance
hygiene, not scientific correctness. Domain reviewers remain responsible for the
validity of physical, data, and algorithmic conclusions.

Checks (all stdlib, no network):
1. required governance paths exist;
2. issue forms / PR template keep their required sections;
3. local Markdown links resolve — for every tracked ``*.md`` except third-party
   packs, sealed archives and generated mirrors (see ``LINK_SCOPE_EXCLUDE``);
4. tracked files: zero-byte images, >50/95 MiB, version-like names, ``(``/``)`` in
   ``docs/`` and ``materials/`` paths (parentheses break Markdown link parsing);
5. markitdown mirrors (``materials/README.md`` rule 9): every docx/pptx/xlsx/pdf under
   ``materials/`` has a sibling ``.md`` mirror whose recorded sha256 matches the source,
   and no mirror has lost its source;
6. ``SHA256SUMS.txt`` manifests (ADR-2026-001 "manifest + SHA-256"): every listed file
   exists and hashes as recorded; files in the same tree that are not listed are warned.
   Manifests declaring ``# external-release-assets`` (ADR-2026-003) register Release
   assets held outside the repo instead: missing entries are not errors and unlisted
   siblings are not warned, but entries that do exist must still hash correctly;
7. the self-study whitepaper assembles byte-identically from its ``whitepaper_src/``
   fragments (``build.py --check``);
8. case-insensitive path collisions (paths differing only in case clobber each
   other on Windows/macOS checkouts — found once in the 2026-10-22 audit);
9. U+FFFD replacement characters and hidden/bidirectional Unicode control
   characters in first-party tracked text files;
10. twin/viz FLORIS 3D payloads stay equal (``twin/src/data/floris3dData.mjs``
    vs ``viz/site/assets/data_3d_real.js``, modulo header comment and the
    ``export default`` / ``window.WIND_3D_REAL`` wrappers);
11. every tracked ``.py`` compiles and every tracked ``.json`` parses
    (tsconfig files are JSONC and excluded by name);
12. the repository root only holds the entries in ``ROOT_ALLOWED``;
13. Office/PDF files start with their real file signature (a truncated upload fails);
14. no tracked symlinks pointing to absolute paths, escaping the repo, or broken.

With ``--base REF`` (pull requests) it also checks the range ``REF..HEAD``:
15. no default web-upload commit messages (``FREEZES`` abolished; replaced by hard quality gates).
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import os
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
MAX_ERROR_BYTES = 95 * 1024 * 1024
MAX_WARN_BYTES = 50 * 1024 * 1024

# ADR-2026-003（2026-10-22 生效）：>50 MiB 的二进制不进 git，走 Release 资产。
# 「存量不动」——这两个文件在 ADR 生效前已入库，登记为基线，不再重复告警；
# 新增的大文件不在基线内，必须同时满足「有 SHA256SUMS 条目」才不告警。
LARGE_ASSET_BASELINE = {
    "materials/孙承泽/PS科研制图/Figure1_Wake_Steering_Mechanism.psd",
    "materials/洪祖名/20261007_optimization_handoff/archives/task_bundle.zip.001",
}

# 根目录白名单。交付物进 materials/<姓名>/，不许再堆在根目录；要加新条目就改这里并过评审。
ROOT_ALLOWED = {
    ".github", "ci", "docs", "materials", "optimization_control", "skills", "tests", "tools", "twin", "viz",
    ".editorconfig", ".gitattributes", ".gitignore",
    "CONTRIBUTING.md", "HANDOFF_NEXT.md", "LICENSE", "README.md", "requirements.txt",
}

# 2026-12-23 团队决议：废止目录冻结令（原 ADR-2026-007 冻结表已清空），
# 改为以硬质量门禁（禁止绝对路径/断链 symlink、禁止隐藏/双向控制字符、单源自动核验等）把关。
FREEZES = ()
WEB_UPLOAD_MESSAGE = "Add files via upload"  # GitHub 网页上传的默认提交信息
OFFICE_SIGNATURES = {".docx": b"PK\x03\x04", ".pptx": b"PK\x03\x04", ".xlsx": b"PK\x03\x04", ".pdf": b"%PDF"}
WINDOWS_DRIVE_RE = re.compile(r"^[A-Za-z]:")
HIDDEN_TEXT_SUFFIXES = {
    ".md", ".py", ".json", ".tex", ".yml", ".yaml", ".sh", ".bat",
    ".ts", ".js", ".mjs", ".mts", ".tsx", ".csv", ".txt", ".html", ".css", ".toml", ".cfg", ".ini",
}
HIDDEN_TEXT_EXCLUDE_PREFIXES = ("skills/", "viz/site/assets/vendor/")
HIDDEN_CONTROL_CODEPOINTS = (
    set(range(0x200B, 0x2010))
    | set(range(0x202A, 0x202F))
    | set(range(0x2066, 0x206A))
    | {0x00AD, 0x061C, 0x2028, 0x2029}
)
HIDDEN_FAST_RE = re.compile(r"[\u00ad\u061c\u200b-\u200f\u2028\u2029\u202a-\u202e\u2066-\u206a\ufeff]")

REQUIRED_PATHS = [
    "README.md",
    "CONTRIBUTING.md",
    "docs/14_协作治理与可复现研究工作台方案.md",
    "docs/README.md",
    "docs/evidence/README.md",
    "docs/evidence/EVID-2026-001_twin-verify-2026-09-20.md",
    "docs/decisions/README.md",
    "docs/meetings/README.md",
    "docs/project/README.md",
    "docs/audits/README.md",
    "docs/audits/2026-09-20_治理实现自审.md",
    "docs/research/README.md",
    "docs/templates/README.md",
    "materials/README.md",
    "tools/markitdown_sync.py",
    ".github/PULL_REQUEST_TEMPLATE.md",
    ".github/ISSUE_TEMPLATE/config.yml",
]

# Markdown files whose links are NOT checked (everything else tracked is).
LINK_SCOPE_EXCLUDE = (
    "skills/",  # third-party skill packs copied whole; cross-pack relative links live upstream
    "viz/_archive/",  # sealed history; only MANIFEST.md (kept below) is a live document
    ".learnings/",  # agent learning logs at any depth (viz/.learnings/ too) are historical, matched by segment below
    # notes excerpted from the -SKILL- repo; their upstream references/ were deliberately not migrated
    "materials/孙承泽/学习计划与Agent准则/skills-notes/",
    # imported teammate deliverable, kept verbatim: its in-package figure links were already broken
    # in the original zip (13 referenced names do not exist, and docs/ uses figures/ instead of ../figures/).
    # See materials/袁夫达/20261025_仿真建模数据交接/README.md §6 — fix upstream, not here.
    "materials/袁夫达/20261025_仿真建模数据交接/docs/数据合理性验证报告.md",
    "materials/袁夫达/20261025_仿真建模数据交接/docs/训练结果分析.md",
)
LINK_SCOPE_KEEP = {"viz/_archive/MANIFEST.md"}

MIRROR_ROOT = "materials/"
MIRROR_SOURCE_SUFFIXES = {".docx", ".pptx", ".xlsx", ".pdf"}
MIRROR_SKIP_PREFIXES = ("materials/孙承泽/自学白皮书/pdf/",)  # PDFs rendered from Markdown sources
MIRROR_RE = re.compile(r'^<!-- markitdown-mirror: source="(?P<src>[^"]+)" sha256="(?P<sha>[0-9a-f]{12})"')

WHITEPAPER_BUILD = "materials/孙承泽/自学白皮书/whitepaper_src/build.py"
CHECKSUM_FILENAME = "SHA256SUMS.txt"
CHECKSUM_LINE_RE = re.compile(r"^(?P<sha>[0-9a-f]{64})\s+\*?(?P<name>.+)$")
# ADR-2026-003 external-asset manifests: a `#` comment carrying this marker declares
# that entries point at Release assets held outside git. Missing entries are not
# errors and unlisted siblings are not warned; entries that do exist must still verify.
EXTERNAL_MANIFEST_MARKER = "external-release-assets"

LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")
TEMP_NAME_RE = re.compile(r"(?:final[_-]?v\d+|really[_-]?final|latest[_-]?new)", re.I)
PAREN_SCOPE = ("docs/", "materials/")
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".webp"}


def rel(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_head(path: Path, size: int = 400) -> str:
    try:
        with path.open("r", encoding="utf-8", errors="replace") as handle:
            return handle.read(size)
    except OSError:
        return ""


def is_mirror(path: Path) -> bool:
    return path.suffix.lower() == ".md" and MIRROR_RE.match(read_head(path)) is not None


def tracked_files() -> list[Path]:
    try:
        result = subprocess.run(
            ["git", "ls-files", "-z"],
            cwd=ROOT,
            check=True,
            capture_output=True,
        )
    except (OSError, subprocess.CalledProcessError) as exc:
        print(f"ERROR: cannot read tracked files: {exc}", file=sys.stderr)
        return []
    return [ROOT / item for item in result.stdout.decode().split("\0") if item]


def check_visible(files: list[Path], errors: list[str]) -> None:
    """看不到任何文件 = 门禁失明。必须报错，否则 git 一坏就 0 error 放行。"""
    if not files:
        errors.append("git ls-files returned nothing: the gate cannot see the repository")


def check_root_layout(files: list[Path], errors: list[str]) -> None:
    for name in sorted({rel(path).split("/", 1)[0] for path in files} - ROOT_ALLOWED):
        errors.append(f"root entry not in ROOT_ALLOWED (deliverables go to materials/<name>/): {name}")


def check_office_integrity(files: list[Path], errors: list[str]) -> None:
    for path in files:
        signature = OFFICE_SIGNATURES.get(path.suffix.lower())
        if signature is None or not path.is_file():
            continue
        with path.open("rb") as handle:
            if handle.read(len(signature)) != signature:
                errors.append(f"office/pdf file is damaged or not what it claims ({path.stat().st_size} bytes): {rel(path)}")


def check_symlinks(errors: list[str]) -> None:
    """禁止提交绝对路径快捷方式（在其它机器为空，在 Windows 上退化成纯文本路径文件），同时拦截断链或越界 symlink。"""
    try:
        result = subprocess.run(
            ["git", "ls-files", "-s", "-z"],
            cwd=ROOT,
            check=True,
            capture_output=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return
    root_resolved = ROOT.resolve()
    for entry in result.stdout.decode("utf-8", "replace").split("\0"):
        if not entry or "\t" not in entry:
            continue
        meta, relative = entry.split("\t", 1)
        mode = meta.split(" ", 1)[0]
        if mode != "120000":
            continue
        path = ROOT / relative
        try:
            target = os.readlink(path) if path.is_symlink() else path.read_text(encoding="utf-8", errors="replace").strip()
        except OSError as exc:
            errors.append(f"unreadable tracked symlink: {relative} ({exc})")
            continue
        if target.startswith(("/", "\\")) or WINDOWS_DRIVE_RE.match(target):
            errors.append(f"absolute-path symlink is forbidden (breaks cross-machine/Windows checkouts): {relative} -> {target}")
            continue
        resolved = (path.parent / target).resolve()
        try:
            resolved.relative_to(root_resolved)
        except ValueError:
            errors.append(f"symlink escapes repository: {relative} -> {target}")
            continue
        if not resolved.exists():
            errors.append(f"broken symlink: {relative} -> {target}")


def check_pr_range(base: str, errors: list[str], today: dt.date | None = None) -> None:
    """PR 级检查：提交信息与冻结清单。取不到 base 就报错，绝不静默放行。"""
    today = today or dt.datetime.now(dt.timezone.utc).date()

    def git(*args: str) -> list[str]:
        out = subprocess.run(["git", *args], cwd=ROOT, check=True, capture_output=True).stdout
        return [item for item in out.decode("utf-8", "replace").split("\0") if item]

    try:
        messages = git("log", "-z", "--format=%h %s", f"{base}..HEAD")
        changes = iter(git("diff", "--name-status", "-M", "-z", f"{base}...HEAD"))
    except (OSError, subprocess.CalledProcessError) as exc:
        errors.append(f"cannot compare with {base}: {exc}")
        return

    for message in messages:
        if message.split(" ", 1)[1:] == [WEB_UPLOAD_MESSAGE]:
            errors.append(f'commit {message}: say what was added (squash-merge or reword); "{WEB_UPLOAD_MESSAGE}" may not reach main')
    for status in changes:
        path, kind = next(changes), status[0]
        if kind == "R":  # 仓库内原样搬家不算新增；边搬边改算修改，不能借改名绕过冻结
            path, kind = next(changes), "" if status == "R100" else "M"
        for until, prefixes, exempt, kinds, reason in FREEZES:
            if today < until and kind and kind in kinds and path.startswith(prefixes) and not path.startswith(exempt):
                errors.append(f"frozen until {until} ({reason}): {kind} {path}")


def check_required(errors: list[str]) -> None:
    for relative in REQUIRED_PATHS:
        if not (ROOT / relative).exists():
            errors.append(f"missing required path: {relative}")


def check_forms(errors: list[str]) -> None:
    forms = sorted((ROOT / ".github/ISSUE_TEMPLATE").glob("*.yml"))
    for form in forms:
        if form.name == "config.yml":
            continue
        text = form.read_text(encoding="utf-8")
        for key in ("name:", "description:", "body:"):
            if key not in text:
                errors.append(f"issue form missing {key}: {form.relative_to(ROOT)}")

    pr = ROOT / ".github/PULL_REQUEST_TEMPLATE.md"
    if pr.exists():
        text = pr.read_text(encoding="utf-8")
        for marker in ("关联 Issue", "验证", "合并前清单"):
            if marker not in text:
                errors.append(f"PR template missing section {marker}: {pr.relative_to(ROOT)}")


def link_scope(files: list[Path]) -> list[Path]:
    scoped: list[Path] = []
    for path in files:
        if path.suffix.lower() != ".md" or not path.is_file():
            continue
        relative = rel(path)
        if relative in LINK_SCOPE_KEEP:
            scoped.append(path)
            continue
        if relative.startswith(LINK_SCOPE_EXCLUDE) or "/.learnings/" in f"/{relative}":
            continue
        if is_mirror(path):  # generated; fix the generator, not the mirror
            continue
        scoped.append(path)
    return scoped


def check_local_links(files: list[Path], errors: list[str], warnings: list[str]) -> int:
    scoped = link_scope(files)
    for path in scoped:
        relative = rel(path)
        text = path.read_text(encoding="utf-8", errors="replace")
        for raw_target in LINK_RE.findall(text):
            target = raw_target.strip().split(" ", 1)[0].strip("<>")
            parsed = urlsplit(target)
            if parsed.scheme or parsed.netloc or target.startswith("#"):
                continue
            local = unquote(parsed.path)
            if not local:
                continue
            candidate = (path.parent / local).resolve()
            try:
                candidate.relative_to(ROOT.resolve())
            except ValueError:
                errors.append(f"link escapes repository: {relative} -> {target}")
                continue
            if not candidate.exists():
                errors.append(f"broken local link: {relative} -> {target}")
    return len(scoped)


def check_files(files: list[Path], errors: list[str], warnings: list[str]) -> None:
    for path in files:
        if not path.exists() or not path.is_file():
            continue
        relative = rel(path)
        size = path.stat().st_size
        if path.suffix.lower() in IMAGE_SUFFIXES and size == 0:
            errors.append(f"zero-byte image: {relative}")
        if size > MAX_ERROR_BYTES:
            errors.append(f"file exceeds 95 MiB: {relative} ({size} bytes)")
        elif size > MAX_WARN_BYTES and relative not in LARGE_ASSET_BASELINE:
            warnings.append(f"large tracked file (>50 MiB): {relative} ({size} bytes)")
        if TEMP_NAME_RE.search(path.name):
            warnings.append(f"version-like filename needs human review: {relative}")
        if relative.startswith(PAREN_SCOPE) and ("(" in relative or ")" in relative):
            warnings.append(f"path contains parentheses (breaks Markdown links; rename): {relative}")


def check_mirrors(files: list[Path], errors: list[str], warnings: list[str]) -> int:
    """materials/README.md rule 9: Office/PDF files carry an up-to-date markitdown mirror."""
    tracked = {path for path in files}
    mirrors = 0
    for path in files:
        if not path.is_file() or path.suffix.lower() != ".md":
            continue
        match = MIRROR_RE.match(read_head(path))
        if not match:
            continue
        mirrors += 1
        source = path.parent / match.group("src")
        if not source.exists():
            errors.append(f"mirror lost its source ({match.group('src')}): {rel(path)}")
        elif sha256_of(source)[:12] != match.group("sha"):
            errors.append(f"mirror stale, rerun tools/markitdown_sync.py: {rel(path)}")

    for path in files:
        relative = rel(path)
        if not relative.startswith(MIRROR_ROOT) or relative.startswith(MIRROR_SKIP_PREFIXES):
            continue
        if path.suffix.lower() not in MIRROR_SOURCE_SUFFIXES or path.name.startswith("~$") or not path.is_file():
            continue
        mirror = path.with_suffix(".md")
        if mirror not in tracked or not mirror.exists():
            errors.append(f"office/pdf file without markdown mirror, run tools/markitdown_sync.py: {relative}")
        elif not is_mirror(mirror):
            warnings.append(f"same-named markdown is hand-written, source not mirrored: {relative}")
    return mirrors


def check_checksums(files: list[Path], errors: list[str], warnings: list[str]) -> int:
    """SHA256SUMS.txt (sha256sum -c format) next to imported deliverables must still verify.

    A manifest with a `#` comment carrying EXTERNAL_MANIFEST_MARKER registers
    ADR-2026-003 Release assets held outside git: absent entries are expected
    (they live in the Release, not the tree), so they neither error nor make
    unlisted siblings warn — but an entry whose file IS present must verify.
    """
    manifests = [path for path in files if path.name == CHECKSUM_FILENAME and path.is_file()]
    for manifest in manifests:
        lines = manifest.read_text(encoding="utf-8").splitlines()
        external = any(
            EXTERNAL_MANIFEST_MARKER in line for line in lines if line.strip().startswith("#")
        )
        listed: set[Path] = set()
        for lineno, line in enumerate(lines, 1):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            match = CHECKSUM_LINE_RE.match(line)
            if not match:
                errors.append(f"malformed checksum line {lineno}: {rel(manifest)}")
                continue
            target = manifest.parent / match.group("name")
            listed.add(target.resolve())
            if not target.is_file():
                if not external:
                    errors.append(f"checksummed file missing: {rel(manifest)} -> {match.group('name')}")
            elif sha256_of(target) != match.group("sha"):
                errors.append(f"checksum mismatch: {rel(manifest)} -> {match.group('name')}")
        if external:
            continue
        for path in files:
            if path.is_file() and manifest.parent in path.parents and path != manifest:
                if path.resolve() not in listed and not is_mirror(path):
                    warnings.append(f"file not listed in {rel(manifest)}: {rel(path)}")
    return len(manifests)


def check_large_assets(files: list[Path], errors: list[str], warnings: list[str]) -> int:
    """ADR-2026-003：新增的 >50 MiB 文件要么有清单留证，要么就不该进 git。

    判据只有一条：**能不能在某个 SHA256SUMS.txt 里找到它**。找不到就告警并给出
    正确做法（传到带 tag 的 Release，仓库留清单 + 下载命令），而不是静默放行。
    存量文件见 LARGE_ASSET_BASELINE，不在此重复告警。
    """
    covered: set[Path] = set()
    for manifest in (path for path in files if path.name == CHECKSUM_FILENAME and path.is_file()):
        for line in manifest.read_text(encoding="utf-8").splitlines():
            match = CHECKSUM_LINE_RE.match(line.strip())
            if match:
                covered.add((manifest.parent / match.group("name")).resolve())
    large = 0
    for path in files:
        if not path.is_file() or path.stat().st_size <= MAX_WARN_BYTES:
            continue
        relative = rel(path)
        if relative in LARGE_ASSET_BASELINE:
            continue
        large += 1
        if path.resolve() not in covered:
            warnings.append(
                f"大文件无清单留证（ADR-2026-003：>50 MiB 应作 Release 资产并在 SHA256SUMS.txt 登记）: {relative}"
            )
    return large


def check_whitepaper_build(errors: list[str]) -> None:
    build = ROOT / WHITEPAPER_BUILD
    if not build.exists():
        return
    result = subprocess.run([sys.executable, str(build), "--check"], cwd=ROOT, capture_output=True, text=True)
    if result.returncode != 0:
        detail = (result.stderr or result.stdout).strip().splitlines()
        errors.append(f"whitepaper fragments and assembled file differ: {WHITEPAPER_BUILD} --check -> {detail[-1] if detail else result.returncode}")


def check_case_collisions(files: list[Path], errors: list[str]) -> None:
    seen: dict[str, str] = {}
    for path in files:
        name = rel(path)
        key = name.lower()
        if key in seen and seen[key] != name:
            errors.append(
                f"case-insensitive path collision: {seen[key]} vs {name} "
                "(Windows/macOS checkouts would clobber one of them)"
            )
        seen.setdefault(key, name)


def check_text_hygiene(files: list[Path], errors: list[str], warnings: list[str]) -> None:
    for path in files:
        suffix = path.suffix.lower()
        relative = rel(path)
        if suffix not in HIDDEN_TEXT_SUFFIXES:
            continue
        if path.name in {"markitdown_sync.py", "repo_quality.py"}:
            continue  # these two legitimately contain U+FFFD / codepoint literals
        if relative.startswith(HIDDEN_TEXT_EXCLUDE_PREFIXES) or is_mirror(path):
            continue  # third-party packs/vendors and generated mirrors: extraction artefacts, not authoring damage
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        if suffix in {".md", ".py"} and "\ufffd" in text:
            warnings.append(f"{relative}: contains U+FFFD replacement character(s)")
        if not HIDDEN_FAST_RE.search(text):
            continue
        for lineno, line in enumerate(text.splitlines(), 1):
            if not HIDDEN_FAST_RE.search(line):
                continue
            for col, ch in enumerate(line, 1):
                cp = ord(ch)
                is_mid_bom = cp == 0xFEFF and not (lineno == 1 and col == 1)
                if cp == 0x200D and suffix == ".html":
                    prev_cp = ord(line[col - 2]) if col >= 2 else 0
                    next_cp = ord(line[col]) if col < len(line) else 0
                    if prev_cp >= 0x1F000 or next_cp >= 0x1F000:
                        continue
                if cp in HIDDEN_CONTROL_CODEPOINTS or is_mid_bom:
                    errors.append(f"{relative}:{lineno}:{col}: forbidden hidden/bidirectional Unicode U+{cp:04X}")
                    break


def check_floris3d_sync(errors: list[str]) -> None:
    twin = ROOT / "twin" / "src" / "data" / "floris3dData.mjs"
    site = ROOT / "viz" / "site" / "assets" / "data_3d_real.js"
    if not twin.exists() or not site.exists():
        errors.append("floris3d sync: twin/src/data/floris3dData.mjs or viz/site/assets/data_3d_real.js missing")
        return
    import ast
    import json

    twin_body = twin.read_text(encoding="utf-8").split("export default", 1)[1].strip().rstrip(";").strip()
    site_text = site.read_text(encoding="utf-8")
    site_body = site_text.split("window.WIND_3D_REAL =", 1)[1].strip()
    site_body = site_body[: site_body.rfind(";")].strip() if ";" in site_body else site_body
    try:
        twin_data = json.loads(twin_body)
        try:
            site_data = json.loads(site_body)
        except json.JSONDecodeError:
            site_data = ast.literal_eval(
                site_body.replace("null", "None").replace("true", "True").replace("false", "False")
            )
    except Exception as exc:  # parse failure is itself the signal
        errors.append(f"floris3d sync: cannot parse payloads for comparison ({exc.__class__.__name__})")
        return
    if twin_data != site_data:
        errors.append(
            "floris3d sync: twin/src/data/floris3dData.mjs and viz/site/assets/data_3d_real.js payloads differ; "
            "regenerate both from the same FLORIS run (see docs/audits/2026-10-22_全仓完整审计_问题清单.md AUD-22)"
        )


def check_parseable(files: list[Path], errors: list[str]) -> None:
    import json

    for path in files:
        suffix = path.suffix.lower()
        try:
            text = path.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeDecodeError):
            continue
        if suffix == ".py":
            try:
                compile(text, str(path), "exec")
            except SyntaxError as exc:
                errors.append(f"{rel(path)}: python syntax error ({exc.msg} line {exc.lineno})")
        elif suffix == ".json" and "tsconfig" not in path.name:
            try:
                json.loads(text)
            except json.JSONDecodeError as exc:
                errors.append(f"{rel(path)}: invalid JSON ({exc.msg} line {exc.lineno})")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Repository hygiene gate; exit 1 on any error.")
    parser.add_argument("--base", help="pull request base, e.g. origin/main: also check REF..HEAD")
    args = parser.parse_args(argv)

    errors: list[str] = []
    warnings: list[str] = []
    files = tracked_files()

    check_visible(files, errors)
    check_root_layout(files, errors)
    check_office_integrity(files, errors)
    check_symlinks(errors)
    if args.base:
        check_pr_range(args.base, errors)
    check_required(errors)
    check_forms(errors)
    linked = check_local_links(files, errors, warnings)
    check_files(files, errors, warnings)
    mirrors = check_mirrors(files, errors, warnings)
    manifests = check_checksums(files, errors, warnings)
    check_large_assets(files, errors, warnings)
    check_whitepaper_build(errors)
    check_case_collisions(files, errors)
    check_text_hygiene(files, errors, warnings)
    check_floris3d_sync(errors)
    check_parseable(files, errors)

    for warning in sorted(set(warnings)):
        print(f"WARN: {warning}")
    for error in sorted(set(errors)):
        print(f"ERROR: {error}", file=sys.stderr)

    print(
        f"repo-quality: {len(errors)} error(s), {len(set(warnings))} warning(s), "
        f"{len(files)} tracked file(s), {linked} markdown link-checked, "
        f"{mirrors} mirror(s) verified, {manifests} checksum manifest(s)"
    )
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
