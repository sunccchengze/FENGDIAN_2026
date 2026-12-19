#!/usr/bin/env python3
"""T-YFD-02 + T-SCZ-06：偏航三估计量与逐组配对图（2026-12-19，R-3/R-4 合规口径）。

产出：
  docs/research/oracle/yaw_estimators.csv   三估计量分列（总量比/组均值/风玫瑰加权AEP）
  docs/research/figs/fig6_yaw_paired_33flows.{pdf,png}   33 流逐组配对图（标 flow 24）
  docs/research/figs/fig_fp_yaw_proxy.{pdf,png}          第一页“一图定生死”（醒目标注 Proxy）

口径（院士 R1 · R-3）：
  - 只报总量比（+4.902%/−1.164%）、组均值（GCH +7.046% / TP −2.464%）与
    风玫瑰加权 AEP（频率权重缺失 → 如实 \missing，待风玫瑰表）；
  - 全部数字为 Proxy（模型互比），非真值、非盲测、非实机损失；
  - 禁用“5.4 倍高估”；p 值不出图（R-4）。
用法：.venv/bin/python docs/research/scripts/yfd02_yaw_figs.py
"""
from __future__ import annotations

import csv
import statistics
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[3]
ORA = ROOT / "docs/research/oracle"
FIG = ROOT / "docs/research/figs"
FIG.mkdir(exist_ok=True)

C = dict(blue="#4477AA", cyan="#66CCEE", green="#228833", yellow="#CCBB44",
         red="#EE6677", purple="#AA3377", grey="#BBBBBB")
plt.rcParams.update({"font.size": 10, "axes.grid": True, "grid.alpha": 0.3,
                     "figure.dpi": 150})


def _style(ax):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)


def load():
    rows = list(csv.DictReader(open(ORA / "yaw_policies.csv")))
    g = {(r["flow"], r["policy"], r["truth"]): r for r in rows}
    return g


def gain(g, flow, truth, policy="table_GCH"):
    a = float(g[(str(flow), "greedy", truth)]["pfarm"])
    b = float(g[(str(flow), policy, truth)]["pfarm"])
    return (b / a - 1) * 100.0


def totals(g, truth, policy="table_GCH"):
    s0 = sum(float(g[(str(f), "greedy", truth)]["pfarm"]) for f in range(33))
    s1 = sum(float(g[(str(f), policy, truth)]["pfarm"]) for f in range(33))
    return (s1 / s0 - 1) * 100.0


def main() -> int:
    g = load()
    # ---- 三估计量 CSV ----
    est = []
    for truth in ("GCH", "TP"):
        gains = [gain(g, f, truth) for f in range(33)]
        est.append(dict(estimator="total_ratio", truth=truth,
                        value_pct=round(totals(g, truth), 3),
                        n_flows=33,
                        note="总量比=ΣP_table/ΣP_greedy−1（能量口径）"))
        est.append(dict(estimator="group_mean", truth=truth,
                        value_pct=round(statistics.mean(gains), 3),
                        n_flows=33,
                        note="组均值=33 个流场增益的算术平均（等权口径）"))
        est.append(dict(estimator="aep_windrose", truth=truth,
                        value_pct="", n_flows=33,
                        note="风玫瑰加权 AEP：**频率权重表缺失 → \\missing**"
                             "（待各风向/风速频率表；不得用等权冒充）"))
    with open(ORA / "yaw_estimators.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["estimator", "truth", "value_pct",
                                          "n_flows", "note"])
        w.writeheader(); w.writerows(est)
    print("wrote", ORA / "yaw_estimators.csv")

    # ---- 33 流逐组配对图 ----
    fig, ax = plt.subplots(figsize=(6.2, 4.2))
    gg = [gain(g, f, "GCH") for f in range(33)]
    gt = [gain(g, f, "TP") for f in range(33)]
    worst = int(np.argmin(gt))
    for f in range(33):
        if f == worst:
            continue
        ax.plot([0, 1], [gg[f], gt[f]], "-", color=C["grey"], lw=0.8,
                alpha=0.7, zorder=1)
        ax.plot([0, 1], [gg[f], gt[f]], "o", color=C["grey"], ms=3, zorder=2)
    ax.plot([0, 1], [gg[worst], gt[worst]], "-", color=C["red"], lw=2.2,
            zorder=4)
    ax.plot([0, 1], [gg[worst], gt[worst]], "o", color=C["red"], ms=6, zorder=5)
    ax.annotate(f"flow 24 (5 m/s, 270°, TI 10%, yaw 30/25/0°)\n"
                f"{gg[worst]:+.1f}% → {gt[worst]:+.2f}%",
                xy=(1, gt[worst]), xytext=(1.12, gt[worst] - 4),
                fontsize=8, color=C["red"],
                arrowprops=dict(arrowstyle="->", color=C["red"], lw=1.2))
    tg, tt = totals(g, "GCH"), totals(g, "TP")
    ax.plot([0, 1], [tg, tt], "-", color=C["blue"], lw=3.0, zorder=6)
    ax.plot([0, 1], [tg, tt], "s", color=C["blue"], ms=8, zorder=7)
    ax.annotate(f"TOTAL (proxy)\n{tg:+.3f}% → {tt:+.3f}%",
                xy=(1, tt), xytext=(1.12, tt + 4.5), fontsize=9,
                fontweight="bold", color=C["blue"],
                arrowprops=dict(arrowstyle="->", color=C["blue"], lw=1.4))
    ax.set_xticks([0, 1])
    ax.set_xticklabels(["yaw policy from\nFLORIS-GCH table",
                        "evaluated under\nFLORIS-TurbOPark"])
    ax.set_ylabel("Farm power gain vs greedy no-yaw (%)")
    ax.axhline(0, color="k", lw=0.8)
    ax.set_xlim(-0.35, 2.35)
    ax.text(0.02, 0.97, "PROXY — model-vs-model, not truth / not blind test",
            transform=ax.transAxes, fontsize=8, color=C["purple"],
            fontweight="bold", va="top")
    _style(ax)
    fig.tight_layout()
    for ext in ("pdf", "png"):
        fig.savefig(FIG / f"fig6_yaw_paired_33flows.{ext}")
    plt.close(fig)
    print("wrote fig6_yaw_paired_33flows.pdf/png")

    # ---- 第一页“一图定生死”（同数据，更强标注）----
    fig, ax = plt.subplots(figsize=(5.6, 3.8))
    for f in range(33):
        if f == worst:
            continue
        ax.plot([0, 1], [gg[f], gt[f]], "-", color=C["grey"], lw=0.9,
                alpha=0.75)
    ax.plot([0, 1], [gg[worst], gt[worst]], "-", color=C["red"], lw=2.4)
    ax.annotate(f"worst flow 24: {gt[worst]:+.2f}%",
                xy=(1, gt[worst]), xytext=(1.18, gt[worst] + 6.5),
                fontsize=8.5, color=C["red"],
                arrowprops=dict(arrowstyle="->", color=C["red"], lw=1.2))
    ax.plot([0, 1], [tg, tt], "-o", color=C["blue"], lw=3.4, ms=9)
    ax.text(0.42, (tg + tt) / 2 + 4.2,
            f"proxy total ratio\n{tg:+.3f}%  →  {tt:+.3f}%",
            ha="center", fontsize=11, fontweight="bold", color=C["blue"])
    ax.set_xticks([0, 1])
    ax.set_xticklabels(["GCH model", "TurbOPark model\n(uncertain deflection)"],
                       fontsize=9)
    ax.set_ylabel("Yaw-policy gain vs no-yaw (%)")
    ax.axhline(0, color="k", lw=0.9)
    ax.set_xlim(-0.3, 2.05)
    ax.text(0.03, 0.045,
            "PROXY (model-form comparison) —\nNOT truth, NOT blind test, "
            "NOT field loss",
            transform=ax.transAxes, fontsize=8.5, color=C["purple"],
            fontweight="bold", va="bottom")
    ax.set_title("When the recommended yaw flips sign across models, "
                 "return to no-yaw", fontsize=9.5)
    _style(ax)
    fig.tight_layout()
    for ext in ("pdf", "png"):
        fig.savefig(FIG / f"fig_fp_yaw_proxy.{ext}")
    plt.close(fig)
    print("wrote fig_fp_yaw_proxy.pdf/png")

    print(f"TOTAL GCH {tg:+.3f}% | TP {tt:+.3f}% | group_mean GCH "
          f"{statistics.mean(gg):+.3f}% | TP {statistics.mean(gt):+.3f}% | "
          f"worst flow {worst} = {gt[worst]:+.2f}%")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
