#!/usr/bin/env python3
"""GCI 计算器：三档网格 Richardson 外推 + 细网网格收敛指数（田铭雨 T2，协议见
docs/research/GCI网格收敛性验证协议.md）。

判据（协议 §3）：
  1 <= p <= 2.1 且 GCI_fine < 3%（严格）/< 5%（上限）→ PASS（严格/可辩护两档都打印）。

用法：
  python3 gci_calculator.py --selftest            # 制造解（精确 p=2）自检
  python3 gci_calculator.py --csv grid3.csv --col P1   # CSV 需含 grid 列(coarse/medium/fine)
"""
from __future__ import annotations

import argparse
import math
import sys

import numpy as np


def gci_three(coarse, medium, fine, r: float | None = None):
    """三档观测量 → (p, GCI_fine %, Richardson 外推值 phi_ext)。

    r: 网格比 h2/h1（默认按三档等比 sqrt(fine/coarse) 需调用方给定；缺省 1.3）。
    收敛方程: p = ln|((c-m)/(m-f))| / ln(r)   （三档等比假设）
    """
    c, m, f = float(coarse), float(medium), float(fine)
    denom = c - 2 * m + f
    if denom == 0:
        raise ValueError("退化网格序列（c - 2m + f = 0），无法估计 p")
    with np.errstate(divide="ignore", invalid="ignore"):
        p = math.log(abs((c - m) / (m - f))) / math.log(r) if (m - f) != 0 else float("nan")
    if not math.isfinite(p):
        raise ValueError("表观阶 p 不可计算（medium≈fine）")
    eps = (f - m) / (r ** p - 1.0) if r ** p != 1 else float("nan")
    phi_ext = f + eps
    gci_fine = abs(1.25 * (f - m) / (f if f != 0 else 1.0) / (r ** p - 1.0)) * 100.0
    return p, gci_fine, phi_ext


def judge(p: float, gci_fine: float) -> str:
    if not (1.0 <= p <= 2.1):
        return "FAIL(p 超出 [1, 2.1]，不外推)"
    if gci_fine < 3.0:
        return "PASS(严格 <3%)"
    if gci_fine < 5.0:
        return "REVIEW(3–5%，可辩护上限内)"
    return "FAIL(GCI_fine >= 5%)"


def _selftest() -> int:
    """制造解：φ(h) = φ_true + C·h²，精确 p=2。"""
    phi_true, C = 100.0, 4.0
    r = 1.3  # 等比加密（协议假设 h2/h1 = h3/h2 = r）
    h = np.array([1.0, 1.0 / r, 1.0 / r**2])  # coarse/medium/fine
    vals = [phi_true + C * hi**2 for hi in h]
    p, gci, ext = gci_three(vals[0], vals[1], vals[2], r=r)
    ok_p = abs(p - 2.0) < 1e-6
    ok_ext = abs(ext - phi_true) < 1e-6
    ok_gci = gci < 3.0
    print(f"selftest: p={p:.6f} (期望 2.0) {'OK' if ok_p else 'FAIL'}")
    print(f"selftest: 外推={ext:.6f} (期望 {phi_true}) {'OK' if ok_ext else 'FAIL'}")
    print(f"selftest: GCI_fine={gci:.4f}% (<3%) {'OK' if ok_gci else 'FAIL'}")
    print(f"判定: {judge(p, gci)}")
    return 0 if (ok_p and ok_ext and ok_gci) else 1


def _from_csv(path: str, col: str) -> int:
    import csv

    rows = {}
    try:
        with open(path, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                rows[row["grid"].strip()] = float(row[col])
    except FileNotFoundError:
        print(f"CSV 不存在: {path}", file=sys.stderr)
        return 2
    except (KeyError, ValueError) as e:
        print(f"CSV 解析失败（需要 grid∈{{coarse,medium,fine}} 与数值列 {col}）: {e}",
              file=sys.stderr)
        return 2
    need = ["coarse", "medium", "fine"]
    missing = [g for g in need if g not in rows]
    if missing:
        print(f"缺少网格档: {missing}（CSV 需含 grid∈{need} 与列 {col}）", file=sys.stderr)
        return 2
    r = float(input("网格比 r (h_coarse/h_medium，等比时 = h_medium/h_fine) [1.3]: ") or 1.3)
    p, gci, ext = gci_three(rows["coarse"], rows["medium"], rows["fine"], r=r)
    print(f"p={p:.4f}  GCI_fine={gci:.4f}%  Richardson 外推={ext:.6g}  → {judge(p, gci)}")
    return 0 if judge(p, gci).startswith(("PASS", "REVIEW")) else 1


def main(argv) -> int:
    ap = argparse.ArgumentParser(description="三档网格 GCI 计算")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--csv")
    ap.add_argument("--col", default="P1")
    a = ap.parse_args(argv)
    if a.selftest:
        return _selftest()
    if a.csv:
        return _from_csv(a.csv, a.col)
    ap.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
