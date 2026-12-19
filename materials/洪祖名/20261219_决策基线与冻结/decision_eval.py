#!/usr/bin/env python3
"""T-HZM-02/03 · 统一决策评估、强基线对比与 Regret/覆盖率-风险曲线（2026-12-19）。

固定设定（开盲前锁定，不按结果调参）：
  观测     = 本轮已测 33 个来流（proxy 条件，(ws, wd, ti)）
  候选动作 = 该流**已测离散动作集合** {greedy 0°, table_GCH, table_TP, surrogate}
  目标函数 = 场功率 P（双模型分别视为“测量”：GCH / TP）
  截止时间 = 逐流一次决策（无时序优化；工程硬约束见 HZM-04 清单）

对比基线（院士清单原文）：
  1. Greedy No-Yaw（0° 安全退路）
  2. 单模型查表 table_GCH / table_TP
  3. 模型均值优化（argmax 各候选的两模型均值）
  4. 最坏情形鲁棒（argmax min(ΔP_GCH, ΔP_TP)，最差净增益 < 动作成本 δ ⇒ 回退 0°）

Regret（只在已测离散动作集合内）：R = max_a P_meas(a) − P_meas(所选)，报告 kW 与 %。
拒答/回退区：对**预测 ΔP**（相对 0° 的增益，非两条独立绝对功率区间）加边距 m，
  决策 = 预测最差增益 > m 才动作，否则回退 0° → 覆盖率-风险曲线（m 扫描）。

产物：decision_eval.csv / regret_coverage.csv / regret_coverage.png / summary.json
用法：.venv/bin/python decision_eval.py
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
YAW = ROOT / "docs/research/oracle/yaw_policies.csv"
DELTA_PP = 1.0        # 动作成本阈值 = δ（与盲测阈值同源预设，未按结果调参）
C = dict(blue="#4477AA", cyan="#66CCEE", green="#228833", yellow="#CCBB44",
         red="#EE6677", purple="#AA3377", grey="#BBBBBB")
plt.rcParams.update({"font.size": 10, "axes.grid": True, "grid.alpha": 0.3,
                     "figure.dpi": 150})

POLICIES = ["greedy", "table_GCH", "table_TP", "surrogate"]
BASELINES = ["greedy_no_yaw", "table_GCH", "table_TP",
             "model_mean_opt", "robust_worst_case"]


def load():
    rows = list(csv.DictReader(open(YAW)))
    P = {}   # (flow, policy, truth) -> pfarm
    cond = {}
    for r in rows:
        f, p, t = r["flow"], r["policy"], r["truth"]
        P[(f, p, t)] = float(r["pfarm"])
        cond[f] = (float(r["ws"]), float(r["wd"]), float(r["ti"]))
    flows = sorted({f for f, _, _ in P}, key=int)
    return P, cond, flows


def decide(P, flows, baseline, m=0.0, delta=DELTA_PP):
    """返回 {flow: (chosen_policy, abstained:bool, pred_min_gain_pp)}"""
    out = {}
    for f in flows:
        g0 = {t: P[(f, "greedy", t)] for t in ("GCH", "TP")}
        gains = {}
        for p in POLICIES[1:]:
            gains[p] = {t: 100.0 * (P[(f, p, t)] / g0[t] - 1.0)
                        for t in ("GCH", "TP")}
        if baseline == "greedy_no_yaw":
            out[f] = ("greedy", False, None); continue
        if baseline == "table_GCH":
            pick = "table_GCH"
            pred_min = gains[pick]["GCH"]
        elif baseline == "table_TP":
            pick = "table_TP"
            pred_min = gains[pick]["TP"]
        elif baseline == "model_mean_opt":
            pick = max(gains, key=lambda p: np.mean(list(gains[p].values())))
            pred_min = min(gains[pick].values())
        elif baseline == "robust_worst_case":
            pick = max(gains, key=lambda p: min(gains[p].values()))
            pred_min = min(gains[pick].values())
        else:
            raise KeyError(baseline)
        # 拒答区：预测 ΔP（min 口径）≤ m ⇒ 回退 0°；鲁棒另要求 > δ 才动作
        thr = max(m, delta) if baseline == "robust_worst_case" else m
        abstain = pred_min <= thr
        out[f] = ("greedy" if abstain else pick, bool(abstain), float(pred_min))
    return out


def regret(P, flows, chosen, truth):
    """R = max_a P_meas(a) − P_meas(所选)，逐流（已测集合内）。"""
    rs, rp = [], []
    for f in flows:
        best = max(P[(f, p, truth)] for p in POLICIES)
        sel = P[(f, chosen[f][0], truth)]
        r = best - sel
        rs.append(r)
        rp.append(100.0 * r / best if best else 0.0)
    return np.array(rs), np.array(rp)


def main() -> int:
    P, cond, flows = load()
    rows = []
    summary = {}
    for b in BASELINES:
        ch = decide(P, flows, b)
        for truth in ("GCH", "TP"):
            rk, rp = regret(P, flows, ch, truth)
            summary[f"{b}|{truth}"] = dict(
                mean_regret_kW=float(rk.mean()), max_regret_kW=float(rk.max()),
                mean_regret_pct=float(rp.mean()), max_regret_pct=float(rp.max()),
                n_actions=int(sum(1 for f in flows if not ch[f][1])))
        for f in flows:
            pol, abs_, pg = ch[f]
            for truth in ("GCH", "TP"):
                best = max(P[(f, p, truth)] for p in POLICIES)
                sel = P[(f, pol, truth)]
                rows.append(dict(
                    baseline=b, flow=f, truth=truth,
                    ws=cond[f][0], wd=cond[f][1], ti=cond[f][2],
                    chosen=pol, abstained=int(abs_),
                    pred_min_gain_pp="" if pg is None else round(pg, 3),
                    P_sel_kW=sel, P_best_kW=best,
                    regret_kW=best - sel,
                    regret_pct=100.0 * (best - sel) / best))
    with open(HERE / "decision_eval.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader(); w.writerows(rows)

    # ---- 覆盖率-风险曲线（m 扫描；ΔP 口径）----
    cov_rows = []
    margins = np.arange(0.0, 10.1, 0.5)
    for b in ("robust_worst_case", "table_GCH", "model_mean_opt"):
        for m in margins:
            ch = decide(P, flows, b, m=float(m))
            cov = 1.0 - sum(1 for f in flows if ch[f][1]) / len(flows)
            for truth in ("GCH", "TP"):
                rk, rp = regret(P, flows, ch, truth)
                cov_rows.append(dict(baseline=b, margin_pp=float(m),
                                     coverage=float(cov), truth=truth,
                                     mean_regret_pct=float(rp.mean()),
                                     max_regret_pct=float(rp.max()),
                                     mean_regret_kW=float(rk.mean())))
    with open(HERE / "regret_coverage.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(cov_rows[0].keys()))
        w.writeheader(); w.writerows(cov_rows)

    # ---- 图 ----
    fig, ax = plt.subplots(figsize=(5.6, 4.0))
    styles = {"robust_worst_case": ("-", "o", C["blue"]),
              "table_GCH": ("--", "s", C["red"]),
              "model_mean_opt": (":", "^", C["green"])}
    for b, (ls, mk, col) in styles.items():
        for truth, alpha in (("GCH", 1.0), ("TP", 0.55)):
            sub = [r for r in cov_rows if r["baseline"] == b and r["truth"] == truth]
            ax.plot([r["coverage"] for r in sub],
                    [r["mean_regret_pct"] for r in sub],
                    ls, marker=mk, color=col, alpha=alpha, ms=4, lw=1.4,
                    label=f"{b} / {truth}")
    ax.set_xlabel("Coverage (fraction of flows decided, not abstained)")
    ax.set_ylabel("Mean regret vs best measured action (%)")
    ax.legend(frameon=False, fontsize=7, ncol=2)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    fig.tight_layout()
    fig.savefig(HERE / "regret_coverage.png")
    plt.close(fig)

    (HERE / "summary.json").write_text(json.dumps(dict(
        delta_pp=DELTA_PP, n_flows=len(flows),
        action_set=POLICIES,
        regret_def="R = max_a P_meas(a) − P_meas(chosen)，只在已测离散动作集合内",
        abstain_calibrated_on="预测 ΔP（相对 0°），非两条独立绝对功率区间",
        baselines=summary,
        note="Proxy：P_meas 为 FLORIS 模型互比，非实测；R1 清单 T-HZM-02/03"),
        indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(summary, indent=1, ensure_ascii=False))
    print("wrote decision_eval.csv, regret_coverage.csv, regret_coverage.png, summary.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
