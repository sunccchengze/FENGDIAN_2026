#!/usr/bin/env python3
"""sameswitch 最差工况物理定位（只读 CSV/JSON，不涉及任何 .nc 或 sealed/）。

输入：model_form_doe_sameswitch.csv（108 工况，代理层输出）、sameswitch_summary.json。
输出：sameswitch_worst_case_localization.md（同目录）。

校验：脚本从 CSV 重算的 max|pf_tp/pf_gch_sameswitch − 1| 必须与 summary JSON 的 37.98% 一致。
注意：这是代理层（FLORIS 同开关口径）的模型间比较，不是风洞/RANS 实测；
本报告只定位"差异在哪里"，不判断哪个模型更接近物理。
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
CSV = HERE / "model_form_doe_sameswitch.csv"
SUMMARY = HERE / "sameswitch_summary.json"
OUT = HERE / "sameswitch_worst_case_localization.md"


def pct(a: float, b: float) -> float:
    return 100.0 * (a / b - 1.0)


def main() -> int:
    rows = list(csv.DictReader(CSV.open(encoding="utf-8")))
    summ = json.loads(SUMMARY.read_text(encoding="utf-8"))
    for r in rows:
        r["_tp_ss"] = pct(float(r["pf_tp"]), float(r["pf_gch_sameswitch"]))
        r["_tp_def"] = pct(float(r["pf_tp"]), float(r["pf_gch_default"]))
        r["_ss_def"] = pct(float(r["pf_gch_sameswitch"]), float(r["pf_gch_default"]))

    max_ss = max(abs(r["_tp_ss"]) for r in rows)
    ref_ss = summ["model_effect_tp_vs_gch_sameswitch_pct"]["max_abs"]
    assert abs(max_ss - ref_ss) < 1e-6, f"CSV 重算 {max_ss} ≠ summary {ref_ss}"

    worst = sorted(rows, key=lambda r: -abs(r["_tp_ss"]))[:5]
    w = worst[0]
    p = {k: float(w[k]) for k in ("p1_gch_sameswitch", "p2_gch_sameswitch", "p3_gch_sameswitch",
                                  "p1_tp", "p2_tp", "p3_tp", "p1_gch_default", "p2_gch_default",
                                  "p3_gch_default", "pf_gch_sameswitch", "pf_tp", "pf_gch_default")}
    dP = {i: p[f"p{i}_tp"] - p[f"p{i}_gch_sameswitch"] for i in (1, 2, 3)}
    dF = p["pf_tp"] - p["pf_gch_sameswitch"]

    by_split = {}
    for key in sorted({(r["split"], r["is_ood"]) for r in rows}):
        sub = [r for r in rows if (r["split"], r["is_ood"]) == key]
        by_split[f"{key[0]} (is_ood={key[1]})"] = dict(
            n=len(sub),
            mean_abs_pct=sum(abs(r["_tp_ss"]) for r in sub) / len(sub),
            max_abs_pct=max(abs(r["_tp_ss"]) for r in sub),
        )

    lines = []
    L = lines.append
    L("# sameswitch 最差工况物理定位（代理层，只定位不裁决）\n")
    L("> 数据：`model_form_doe_sameswitch.csv`（108 工况）；脚本 `sameswitch_worst_case_localization.py`。")
    L("> 口径：代理层同开关对照（TurbOPark 与 GCH 同开关），**非 RANS，非实测**。\n")
    L(f"- 校验：CSV 重算 max|TP/GCH-sameswitch − 1| = **{max_ss:.4f}%**，与 summary 的 {ref_ss:.4f}% 一致。\n")

    L("## 1. 最差 5 个工况（按 |TP − GCH同开关| 排序）\n")
    L("| 工况 | 流场组 | 划分 | OOD | ws (m/s) | wd (°) | TI | 偏航 (°) | TP vs GCH同开关 | TP vs GCH默认 |")
    L("|---|---|---|---|---|---|---|---|---|---|")
    for r in worst:
        L(f"| {r['case_id']} | {r['flow_group']} | {r['split']} | {r['is_ood']} | {float(r['ws']):.3f} | "
          f"{float(r['wd']):.1f} | {float(r['ti']):.4f} | {float(r['yaw1']):.1f}/{float(r['yaw2']):.1f}/{float(r['yaw3']):.1f} | "
          f"{r['_tp_ss']:+.2f}% | {r['_tp_def']:+.2f}% |")
    L("")

    L(f"## 2. 最差工况 `{w['case_id']}` 的机组级拆解\n")
    L("| 机组 | GCH 同开关 (W) | GCH 默认 (W) | TP (W) | TP − GCH同开关 (W) | 占场差比例 |")
    L("|---|---|---|---|---|---|")
    for i in (1, 2, 3):
        L(f"| WT{i} | {p[f'p{i}_gch_sameswitch']:,.0f} | {p[f'p{i}_gch_default']:,.0f} | "
          f"{p[f'p{i}_tp']:,.0f} | {dP[i]:+,.0f} | {100.0 * dP[i] / dF:.1f}% |")
    L(f"| 场 | {p['pf_gch_sameswitch']:,.0f} | {p['pf_gch_default']:,.0f} | {p['pf_tp']:,.0f} | {dF:+,.0f} | 100% |\n")
    L(f"- WT1 三个模型**完全一致**（{p['p1_tp']:,.0f} W）：差异全部来自下游 WT2、WT3。")
    L(f"- GCH 默认与 GCH 同开关仅差 {p['pf_gch_default'] - p['pf_gch_sameswitch']:+,.0f} W（{_pct_str(p)}），"
      "即本工况的模型间差异主要不是开关引起的。\n")

    L("## 3. 工况特征（事实，仅来自 CSV）\n")
    L(f"- 来流：ws = {float(w['ws']):.3f} m/s，wd = {float(w['wd']):.1f}°，TI = {float(w['ti']):.4f}，"
      f"偏航 = {float(w['yaw1']):.1f}/{float(w['yaw2']):.1f}/{float(w['yaw3']):.1f}°。")
    L(f"- 划分：{w['split']}，is_ood = {w['is_ood']}（流场组 {w['flow_group']}）。")
    L(f"- 下游占上游比例（WT2/WT1）：GCH 同开关 {p['p2_gch_sameswitch']/p['p1_gch_sameswitch']:.1%}，"
      f"TP {p['p2_tp']/p['p1_tp']:.1%}；WT3/WT1：GCH 同开关 {p['p3_gch_sameswitch']/p['p1_gch_sameswitch']:.1%}，"
      f"TP {p['p3_tp']/p['p1_tp']:.1%}。\n")

    L("## 4. 按划分汇总（|TP − GCH同开关|）\n")
    L("| 划分 | 工况数 | 平均绝对差 | 最大绝对差 |")
    L("|---|---|---|---|")
    for k, v in by_split.items():
        L(f"| {k} | {v['n']} | {v['mean_abs_pct']:.2f}% | {v['max_abs_pct']:.2f}% |")
    L("")

    L("## 5. 物理定位与边界（只陈述可由数据支持的内容）\n")
    L("- **位置**：差异集中在下游深尾流中的 WT2、WT3；上游 WT1 无差异。")
    L("- **工况条件**：最差工况为 OOD（`ood_06`）、低 TI（0.03）、0° 偏航（无偏转项参与）、ws = 8.5 m/s。"
      "这些条件使下游处于较深尾流，且尾流恢复速率对模型的膨胀/恢复项高度敏感，是合理的排查方向。")
    L("- **机制假设（待验证，非结论）**：TurbOPark 与 GCH 在低 TI、深尾流下的尾流恢复速率不同，"
      "导致 WT2/WT3 功率差异。需要在同一工况下对 TI 与尾流膨胀系数做单独敏感性检验才能确认。")
    L("- **未能判定**：哪个模型更接近物理。该问题需要风洞/LES/RANS 数据或实测，代理层输出不足以判定。")
    L("- **与前序结论的关系**：本定位不改变 `model_form_doe_sameswitch.csv` 或 `sameswitch_summary.json`，"
      "也不构成对任一模型的推荐。\n")
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {OUT}")
    return 0


def _pct_str(p: dict) -> str:
    return f"{100.0 * (p['pf_gch_default'] / p['pf_gch_sameswitch'] - 1.0):+.3f}%"


if __name__ == "__main__":
    raise SystemExit(main())
