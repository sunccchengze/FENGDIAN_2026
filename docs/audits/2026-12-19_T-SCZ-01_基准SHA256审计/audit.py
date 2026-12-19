#!/usr/bin/env python3
"""T-SCZ-01 基准提交 2286c49 双 CSV SHA256 审计（孙承泽 · 数据保管人）。

教授附带的 audit.py 未随清单入库（见 README 遗留项），本脚本实现等价闭环：
  1) 工作树 docs/research/oracle/{model_form_doe,yaw_policies}.csv 的 SHA256
     与教授参考值逐字节比对；
  2) 基准提交 2286c49 中同名 blob 的 SHA256 与参考值比对（基准身份确认）；
  3) 工作树与基准提交 blob 的 diff 一致性；
  4) 输出 audit.txt（本目录），格式与参考输出对齐后归档。

用法：
    python3 audit.py            # 生成 audit.txt 并打印
    python3 audit.py --check    # 只校验（存在 audit.txt 时与其比对），不重写
退出码：0=全部 PASS，1=任一 FAIL。
"""
from __future__ import annotations

import argparse
import hashlib
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]                       # docs/audits/<dir>/ → 仓库根
BASELINE = "2286c49a84cc6f9f6b75ce7865bc005c57a40ab9"
TARGETS = {
    "docs/research/oracle/model_form_doe.csv":
        "34e0de495dd1633edeb8177b4c6d241daba70e668f89afadcd0e7eee6d9a3e80",
    "docs/research/oracle/yaw_policies.csv":
        "0046f8dbc267b6d860e1e55241dc38b9ec67b2b838787321138b8130af6410ca",
}


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def git_show(rev: str, path: str) -> bytes:
    r = subprocess.run(["git", "-C", str(REPO), "show", f"{rev}:{path}"],
                       capture_output=True, check=True)
    return r.stdout


def run() -> tuple[str, bool]:
    lines = []
    ok = True

    def rec(label: str, got: str, want: str) -> None:
        nonlocal ok
        good = got == want
        ok &= good
        lines.append(f"[{'PASS' if good else 'FAIL'}] {label}")
        lines.append(f"       got  = {got}")
        lines.append(f"       want = {want}")

    lines.append("T-SCZ-01 基准提交 2286c49 双 CSV SHA256 审计")
    lines.append(f"baseline commit : {BASELINE}")
    lines.append(f"repo root       : {REPO}")
    lines.append(f"utc timestamp   : {datetime.now(timezone.utc).isoformat(timespec='seconds')}")
    lines.append("")

    for rel, want in TARGETS.items():
        lines.append(f"== {rel} ==")
        # 1) 工作树
        wp = REPO / rel
        rec("working-tree sha256", sha256_bytes(wp.read_bytes()), want)
        # 2) 基准提交 blob
        rec(f"blob@2286c49 sha256", sha256_bytes(git_show(BASELINE, rel)), want)
        # 3) 工作树 vs 基准 blob 字节一致
        same = wp.read_bytes() == git_show(BASELINE, rel)
        ok &= same
        lines.append(f"[{'PASS' if same else 'FAIL'}] working-tree == blob@2286c49 (byte-identical)")
        lines.append("")

    lines.append("RESULT: " + ("ALL PASS" if ok else "FAIL PRESENT"))
    return "\n".join(lines) + "\n", ok


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true",
                    help="不重写 audit.txt；若已存在则与本次结果比对")
    a = ap.parse_args(argv)
    text, ok = run()
    out = HERE / "audit.txt"
    if a.check and out.exists():
        same = out.read_text(encoding="utf-8") == text
        # 时间戳行除外的比对（utc timestamp 每次不同）
        strip = lambda s: "\n".join(l for l in s.splitlines() if "utc timestamp" not in l)
        same_stable = strip(out.read_text(encoding="utf-8")) == strip(text)
        print(text)
        print(f"audit.txt exists; stable-content match = {same_stable} "
              f"(full match incl. timestamp = {same})")
        return 0 if (ok and same_stable) else 1
    out.write_text(text, encoding="utf-8")
    print(text)
    print(f"wrote {out}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
