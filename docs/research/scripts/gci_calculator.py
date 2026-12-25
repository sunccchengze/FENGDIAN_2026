#!/usr/bin/env python3
"""GCI 计算器：三档网格的观测阶、Richardson 外推与细网 GCI（协议见 docs/research/GCI网格收敛性验证协议.md）。

方法：Celik et al. (2008), J. Fluids Eng. 130, 078001；ASME V&V 20 三档 GCI 审计逻辑
（吸收 NVlabs/Skill2Env `convergence-study` 纯标准库检查项：强制 r21/r32 ≥ 1.3、振荡/
发散不外推、观测阶 vs 理论阶、等比加密时 AR 退化陷阱）。加密比按真实单元数算，不假设三档
等比；只用标准库。

用法：
  python3 gci_calculator.py --selftest
  python3 gci_calculator.py --csv grid3.csv --col P1   # 列：grid(coarse/medium/fine), cells, <观测量>
  python3 gci_calculator.py --spacings 0.04,0.02,0.01 --values 1.0128,1.0032,1.0008 --expected-order 2.0 --json
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import sys

R_MIN, P_RANGE = 1.3, (1.0, 2.1)
GRIDS = ("coarse", "medium", "fine")
# 等比加密退化陷阱的判定容差：两档加密比相差小于此比例即视为“等比（常数）加密”。
AR_DEGENERACY_RTOL = 0.05
# 观测阶与理论阶相差超过 10% 视为不在渐近区（Skill2Env 口径）。
ORDER_MATCH_RTOL = 0.10


def ratio(n_fine: float, n_coarse: float) -> float:
    return (n_fine / n_coarse) ** (1 / 3)


def refinement_ratios_from_spacings(spacings) -> tuple[float, float]:
    """由网格间距 h 反推加密比 r = h_coarse / h_fine（h ∝ n^{-1/3}）。"""
    h_c, h_m, h_f = (float(x) for x in spacings)
    return h_m / h_f, h_c / h_m


def gci_two(coarse: float, fine: float, n_fine: float, n_coarse: float, p: float = 2.0) -> float:
    """只有两档网格时的 GCI_fine（%）：阶数是假设的，安全系数取 3。"""
    return 300 * abs((fine - coarse) / fine) / (ratio(n_fine, n_coarse) ** p - 1)


def _solve_observed_order(e21: float, e32: float, r21: float, r32: float) -> float:
    """观测阶 p 的迭代解：ln(e32/e21) + ln((r21^p−1)/(r32^p−1)) = 0。"""
    p = 1.0
    for _ in range(200):
        denom = (r21**p - 1) / (r32**p - 1)
        if denom <= 0:
            break
        new = abs(math.log(e32 / e21) + math.log(denom)) / math.log(r21)
        if abs(new - p) < 1e-12:
            break
        p = max(new, 1e-6)
    return p


def gci_three(values, cells, expected_order: float | None = None) -> dict:
    """values、cells 都按 coarse, medium, fine 排列。

    `expected_order` 可选：给出数值格式的理论阶（如二阶格式 = 2.0）后，
    输出 `convergence_assessment`（PASS = 观测阶落在理论阶 ±10% 内），这是
    Skill2Env 强调的“渐近区判定要看阶数匹配、而非只看 AR 接近 1.0”。
    """
    c, m, f = map(float, values)
    r21, r32 = ratio(cells[2], cells[1]), ratio(cells[1], cells[0])
    out = dict(r21=r21, r32=r32, p=None, phi_ext=None, gci_fine=None)
    e21, e32 = m - f, c - m
    out["R"] = e21 / e32 if e32 else math.inf
    out["kind"] = "振荡" if out["R"] < 0 else "单调" if 0 < out["R"] < 1 else "发散"

    # 检查项 1（Skill2Env）：加密比噪声地板 r21/r32 ≥ 1.3。
    if min(r21, r32) < R_MIN:
        out["verdict"] = f"FAIL(加密比 r21={r21:.3f}, r32={r32:.3f}，要求都 ≥ {R_MIN})"
        out["asymptotic_ratio"] = None
        out["in_asymptotic_range"] = False
        out["ar_degenerate"] = abs(r21 - r32) <= AR_DEGENERACY_RTOL * max(r21, r32)
        out["convergence_assessment"] = "unknown"
        out["notes"] = ["加密比不足 1.3，舍入噪声未充分压低，外推不可信"]
        return out

    # 检查项 2：振荡或发散序列不外推、不给 PASS。
    if out["kind"] != "单调":
        out["verdict"] = f"FAIL({out['kind']}：R={out['R']:.3f}，不外推；数值误差只能报三档极差的一半)"
        out["asymptotic_ratio"] = None
        out["in_asymptotic_range"] = False
        out["ar_degenerate"] = abs(r21 - r32) <= AR_DEGENERACY_RTOL * max(r21, r32)
        out["convergence_assessment"] = "unknown"
        out["notes"] = [f"{out['kind']}序列，观测阶无意义，不可外推"]
        return out

    p = _solve_observed_order(e21, e32, r21, r32)
    out["p"] = p
    out["phi_ext"] = f + (f - m) / (r21**p - 1)
    out["gci_fine"] = 125 * abs((f - m) / f) / (r21**p - 1)
    gci_coarse = 125 * abs((m - c) / c) / (r32**p - 1)

    # 检查项 3（ASME V&V 20 / Skill2Env）：渐近比 AR = GCI_coarse / (r21^p · GCI_fine)。
    out["asymptotic_ratio"] = gci_coarse / (r21**p * out["gci_fine"])
    out["in_asymptotic_range"] = bool(0.95 <= out["asymptotic_ratio"] <= 1.05)

    notes: list[str] = []
    # 检查项 4（等比加密 AR 退化陷阱）：r21≈r32 时 AR 代数上退化为 f1/f2，
    # 只测两最细 QoI 的相对差，不反映是否服从幂律——AR≈1.0 在此情形下是假安慰。
    out["ar_degenerate"] = bool(abs(r21 - r32) <= AR_DEGENERACY_RTOL * max(r21, r32))
    if out["ar_degenerate"]:
        notes.append(
            "等比(常数)加密：AR 退化为 f1/f2，AR≈1.0 不代表进入渐近区；"
            "须以观测阶 vs 理论阶匹配为判定依据（建议用 4+ 档系统加密复核跨三元组阶数一致性）"
        )

    # 检查项 3b：观测阶 vs 理论阶（若给定 expected_order）。
    if expected_order is not None:
        order_match = abs(p - expected_order) <= ORDER_MATCH_RTOL * expected_order
        out["expected_order"] = float(expected_order)
        out["order_match"] = bool(order_match)
        out["convergence_assessment"] = "PASS" if order_match else "FAIL"
        if not order_match:
            notes.append(
                f"观测阶 p={p:.2f} 与理论阶 {expected_order:.1f} 相差 >10%，"
                "可能处于前渐近区或存在编码/分辨率问题"
            )
    else:
        out["convergence_assessment"] = "unknown"
        notes.append("未给定理论阶，渐近区判定仅依据 AR（弱证据），建议补 expected_order")

    out["notes"] = notes

    if not P_RANGE[0] <= p <= P_RANGE[1]:
        out["verdict"] = f"FAIL(观测阶 p={p:.2f} 超出 {P_RANGE}，未进入渐近区)"
    elif out["gci_fine"] < 3:
        out["verdict"] = "PASS(严格 <3%)"
    elif out["gci_fine"] < 5:
        out["verdict"] = "REVIEW(3–5%，可辩护上限内)"
    else:
        out["verdict"] = "FAIL(GCI_fine ≥ 5%)"
    return out


def mean_observed_order(values, cells) -> dict:
    """4+ 档系统加密：对每相邻三元组各算一个观测阶，再取均值与变异系数。

    Skill2Env 强调：单对 Richardson 不能验证阶数；必须用 ≥3 档报告
    `mean_order`，且各三元组阶数应一致（前渐近区表现为 >50% 的阶数变异）。
    """
    vals = [float(v) for v in values]
    cl = [float(c) for c in cells]
    if len(vals) < 4:
        raise ValueError("mean_observed_order 需要 ≥4 档网格")
    orders: list[float] = []
    triplets: list[dict] = []
    for i in range(len(vals) - 2):
        sub = gci_three(vals[i:i + 3], cl[i:i + 3])
        if sub["p"] is None:
            triplets.append(dict(level=i, p=None, kind=sub["kind"], verdict=sub["verdict"]))
            continue
        orders.append(sub["p"])
        triplets.append(dict(level=i, p=sub["p"], kind=sub["kind"], verdict=sub["verdict"]))
    mean = sum(orders) / len(orders) if orders else float("nan")
    spread = (max(orders) - min(orders)) / mean if orders else float("nan")
    return dict(
        n_levels=len(vals),
        per_triplet=triplets,
        observed_orders=orders,
        mean_order=mean,
        order_spread_ratio=spread,
        pre_asymptotic=bool(orders and spread > 0.5),  # >50% 阶数变异
        convergence_assessment="PASS" if (orders and spread <= 0.5) else "FAIL",
    )


def show(r: dict) -> int:
    items = []
    for k, v in r.items():
        if isinstance(v, float):
            items.append(f"{k}={v:.4g}")
        elif isinstance(v, list):
            items.append(f"{k}={v}")
        else:
            items.append(f"{k}={v}")
    print("  ".join(items))
    return 0 if r["verdict"].startswith(("PASS", "REVIEW")) else 1


def _selftest() -> int:
    """制造解 φ = 100 + 8·h²，三档不等比：必须取回 p=2 与 100。"""
    cells = (1.5, 3.3, 9.0)
    r = gci_three([100 + 8 * n ** (-2 / 3) for n in cells], cells, expected_order=2.0)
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
    ap = argparse.ArgumentParser(description="三档网格 GCI 计算（ASME V&V 20 审计版）")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--csv")
    ap.add_argument("--col", default="P1")
    ap.add_argument("--spacings", help="网格间距 h，逗号分隔，coarse,medium,fine")
    ap.add_argument("--values", help="观测量，逗号分隔，coarse,medium,fine")
    ap.add_argument("--expected-order", type=float, default=None)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        return _selftest()
    if a.csv:
        return _from_csv(a.csv, a.col)
    if a.spacings and a.values:
        sp = [float(x) for x in a.spacings.split(",")]
        val = [float(x) for x in a.values.split(",")]
        r21, r32 = refinement_ratios_from_spacings(sp)
        cells = [1.0 / (s**3) for s in sp]  # 仅用于比例，ratio() 会还原成 1/h
        r = gci_three(val, cells, expected_order=a.expected_order)
        if a.json:
            print(json.dumps(r, ensure_ascii=False, indent=2))
        else:
            show(r)
        return 0 if r["verdict"].startswith(("PASS", "REVIEW")) else 1
    ap.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
