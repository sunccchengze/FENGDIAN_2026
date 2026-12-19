#!/usr/bin/env python3
"""Paper 1 基线对比与显著性计算（洪祖名 T2 骨架 · 2026-12-17）。

已实现（本仓有真实数据）：PI、P、MADDPG(selected) —— 读
experiments/20261022_random_wind_training/test/metrics.csv，18 场常规配对，
Wilcoxon + 配对 t + mean±std + 运行时登记。
未实现（如实标记，不编数）：greedy-no-yaw、FLORIS 表查询封装 —— NOT_IMPLEMENTED。

通道旗标（pitch/speed/yaw 是否为"学习实现"）按 RANDOM_WIND_TRAINING.md：
MADDPG pitch=学习；speed/yaw=后台规则（未开放学习）→ 论文表如实标注 rule。

用法：python3 compare_baselines.py [--out report.json]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

REPO = Path(__file__).resolve().parents[3]
METRICS = REPO / "optimization_control/experiments/20261022_random_wind_training/test/metrics.csv"
OUT = Path(__file__).resolve().parent / "report.json"


def load_regular() -> tuple[pd.DataFrame, list[str]]:
    m = pd.read_csv(METRICS)
    fam = m.drop_duplicates("case_id").set_index("case_id").family
    cases = [c for c in sorted(m.case_id.unique()) if fam[c] != "low_wind_stress"]
    return m, cases


def main(argv) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(OUT))
    a = ap.parse_args(argv)

    if not METRICS.exists():
        print(f"缺测试数据: {METRICS}", file=sys.stderr)
        return 2
    import time
    t0 = time.perf_counter()
    m, cases = load_regular()
    sel = m[m.controller == "selected"].groupby("case_id").rmse_w.mean().loc[cases] / 1e3
    pi = m[m.controller == "pi"].set_index("case_id").rmse_w.loc[cases] / 1e3
    p = m[m.controller == "p"].set_index("case_id").rmse_w.loc[cases] / 1e3
    streams = {int(r): (m[(m.controller == "selected") & (m.run_id == r)]
                        .set_index("case_id").rmse_w.loc[cases] / 1e3)
               for r in sorted(m[m.controller == "selected"].run_id.unique())}

    def paired(a_, b_):
        w = stats.wilcoxon(a_, b_)
        t = stats.ttest_rel(a_, b_)
        return dict(wilcoxon_p=float(w.pvalue), paired_t_p=float(t.pvalue),
                   n=len(a_),
                   mean_diff_kw=float(np.mean(a_ - b_)))

    report = dict(
        data=str(METRICS.relative_to(REPO)), n_regular_cases=len(cases),
        baselines={
            "MADDPG(selected,3流逐场均值)": dict(
                mean=float(sel.mean()), std=float(sel.std(ddof=1))),
            "P": dict(mean=float(p.mean()), std=float(p.std(ddof=1))),
            "PI": dict(mean=float(pi.mean()), std=float(pi.std(ddof=1))),
            "greedy-no-yaw": "NOT_IMPLEMENTED（本仓无实现，待补）",
            "FLORIS-table": "NOT_IMPLEMENTED（oracle 查询已有，缺在线封装）",
        },
        per_stream={str(k): dict(mean=float(v.mean()),
                                 worse_than_pi=int((v > pi).sum()))
                    for k, v in streams.items()},
        significance=dict(
            madddpg_vs_PI=paired(sel.values, pi.values),
            madddpg_vs_P=paired(sel.values, p.values)),
        implemented_channels={
            "MADDPG": dict(pitch="learned", speed="rule", yaw="rule"),
            "P": dict(pitch="fixed", speed="rule", yaw="rule"),
            "PI": dict(pitch="pi", speed="rule", yaw="rule"),
            "note": "speed/yaw 在随机风协议中为后台规则，非学习通道（RANDOM_WIND_TRAINING.md:16）",
        },
        runtime_table={
            "verify_tandem_cfd.py": "1.85 s（EVID-2026-001 实测）",
            "stage3_analysis.py": "8.95 s（EVID-2026-001 实测）",
            "compare_baselines.py": "本脚本实测见 wall_s",
            "greedy-no-yaw / FLORIS-table": "[MISSING-EVIDENCE] 实现后补测",
        },
        drl_static_yaw="顺延 Paper 2（任务书决策）",
        forbidden_claims=["不得表述'优于PI'：vs PI p>0.05（本报告 significance）"],
    )
    report["runtime_table"]["compare_baselines.py"] = (
        f"{time.perf_counter() - t0:.3f} s（本机分析段，含读取与检验）")
    out = Path(a.out)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"常规工况 n={len(cases)}")
    for k, v in report["baselines"].items():
        print(f"  {k:32s} {v}")
    s = report["significance"]
    print(f"  vs PI: Wilcoxon p={s['madddpg_vs_PI']['wilcoxon_p']:.4f} "
          f"t p={s['madddpg_vs_PI']['paired_t_p']:.4f}")
    print(f"  vs P : Wilcoxon p={s['madddpg_vs_P']['wilcoxon_p']:.4f} "
          f"t p={s['madddpg_vs_P']['paired_t_p']:.4f}")
    print(f"报告 → {out}")
    # 验收断言：能算的都算了，未实现的显式标记
    ok = (isinstance(report["baselines"]["greedy-no-yaw"], str)
          and s["madddpg_vs_PI"]["wilcoxon_p"] > 0.05)   # 与复核报告一致：不显著
    print("CHECK", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
