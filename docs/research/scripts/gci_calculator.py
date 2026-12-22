#!/usr/bin/env python3
"""GCI 计算器：三档网格的观测阶、Richardson 外推与细网 GCI（协议见 docs/research/GCI网格收敛性验证协议.md）。

方法：Celik et al. (2008), J. Fluids Eng. 130, 078001。加密比按真实单元数算，不假设三档等比；
振荡或发散的序列不外推、不给 PASS。只用标准库。

用法：
  python3 gci_calculator.py --selftest
  python3 gci_calculator.py --csv grid3.csv --col P1   # 列：grid(coarse/medium/fine), cells, <观测量>
"""
from __future__ import annotations

import argparse
import csv
import math
import sys

R_MIN, P_RANGE = 1.3, (1.0, 2.1)
GRIDS = ("coarse", "medium", "fine")


def ratio(n_fine: float, n_coarse: float) -> float:
    return (n_fine / n_coarse) ** (1 / 3)


def gci_two(coarse: float, fine: float, n_fine: float, n_coarse: float, p: float = 2.0) -> float:
    """只有两档网格时的 GCI_fine（%）：阶数是假设的，安全系数取 3。"""
    return 300 * abs((fine - coarse) / fine) / (ratio(n_fine, n_coarse) ** p - 1)


def gci_three(values, cells) -> dict:
    """values、cells 都按 coarse, medium, fine 排列。"""
    c, m, f = map(float, values)
    r21, r32 = ratio(cells[2], cells[1]), ratio(cells[1], cells[0])
    out = dict(r21=r21, r32=r32, p=None, phi_ext=None, gci_fine=None)
    e21, e32 = m - f, c - m
    out["R"] = e21 / e32 if e32 else math.inf
    out["kind"] = "振荡" if out["R"] < 0 else "单调" if 0 < out["R"] < 1 else "发散"
    if min(r21, r32) < R_MIN:
        out["verdict"] = f"FAIL(加密比 r21={r21:.3f}, r32={r32:.3f}，要求都 ≥ {R_MIN})"
        return out
    if out["kind"] != "单调":
        out["verdict"] = f"FAIL({out['kind']}：R={out['R']:.3f}，不外推；数值误差只能报三档极差的一半)"
        return out
    p = 1.0
    for _ in range(200):  # p = [ln(e32/e21) + ln((r21^p−1)/(r32^p−1))] / ln r21
        new = abs(math.log(e32 / e21) + math.log((r21**p - 1) / (r32**p - 1))) / math.log(r21)
        if abs(new - p) < 1e-12:
            break
        p = max(new, 1e-6)
    out["p"] = p
    out["phi_ext"] = f + (f - m) / (r21**p - 1)
    out["gci_fine"] = 125 * abs((f - m) / f) / (r21**p - 1)
    if not P_RANGE[0] <= p <= P_RANGE[1]:
        out["verdict"] = f"FAIL(观测阶 p={p:.2f} 超出 {P_RANGE}，未进入渐近区)"
    elif out["gci_fine"] < 3:
        out["verdict"] = "PASS(严格 <3%)"
    elif out["gci_fine"] < 5:
        out["verdict"] = "REVIEW(3–5%，可辩护上限内)"
    else:
        out["verdict"] = "FAIL(GCI_fine ≥ 5%)"
    return out


def show(r: dict) -> int:
    print("  ".join(f"{k}={v:.4g}" if isinstance(v, float) else f"{k}={v}" for k, v in r.items()))
    return 0 if r["verdict"].startswith(("PASS", "REVIEW")) else 1


def _selftest() -> int:
    """制造解 φ = 100 + 8·h²，三档不等比：必须取回 p=2 与 100。"""
    cells = (1.5, 3.3, 9.0)
    r = gci_three([100 + 8 * n ** (-2 / 3) for n in cells], cells)
    ok = abs(r["p"] - 2) < 1e-6 and abs(r["phi_ext"] - 100) < 1e-6
    show(r)
    print("selftest:", "OK" if ok else "FAIL")
    return 0 if ok else 1


def _from_csv(path: str, col: str) -> int:
    try:
        with open(path, newline="", encoding="utf-8-sig") as f:
            rows = {r["grid"].strip(): (float(r[col]), float(r["cells"])) for r in csv.DictReader(f)}
        values, cells = zip(*(rows[g] for g in GRIDS))
    except (OSError, KeyError, ValueError) as e:
        print(f"读不了 {path}（需要列 grid, cells, {col}，且 grid 含 {GRIDS}）: {e!r}", file=sys.stderr)
        return 2
    return show(gci_three(values, cells))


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
