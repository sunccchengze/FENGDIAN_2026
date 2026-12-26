#!/usr/bin/env python3
"""Kelmarsh 真实 SCADA 上的共形区间覆盖冒烟（外部数据路线第一跑）。

数据：Zenodo 23646100 清洗归一化包 kelmarsh.csv.gz（源数据 Kelmarsh v4，
DOI 10.5281/zenodo.16807551，CC BY；清洗包 CC BY-SA 4.0）。2026-12-26 由
项目负责人下载存入 materials/孙承泽/20261226_Kelmarsh清洗包/，本脚本只读不改原始文件。

方法（刻意简单、透明）：
  - 点预测：仅用风速的功率曲线——训练集按 1 m/s 风速bin取平均功率，
    相邻bin中心线性插值，预测截断到 [0, 2050] kW（MM92 额定 2.05 MW）。
  - 区间：split-conformal（绝对残差），校准集取有限样本修正分位数
    ceil((n+1)(1-alpha))/n，alpha=0.10（90% 区间），区间再截断到 [0, 2050]。
  - 划分：用清洗包自带的 tier1_temporal 按时间块划分（train/val/test），
    5 个种子重复；val 只做校准，test 只做评估，块层面互不重叠。
  - 主口径人群：regime 为 ramp / rated_or_above 的发电行；idle 行单列报告
    （功率近零、平凡覆盖，不进主口径以免虚增覆盖率）。

输出：stdout 打印 + docs/research/paper_v0/kelmarsh_coverage_smoke.md。
依赖：仅标准库。运行：python3 docs/research/scripts/kelmarsh_conformal_coverage.py
"""
from __future__ import annotations

import csv
import gzip
import math
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DATA_DIR = ROOT / "materials" / "孙承泽" / "20261226_Kelmarsh清洗包"
DATA = DATA_DIR / "kelmarsh.csv.gz"
SPLITS = DATA_DIR / "splits.csv.gz"
OUT = ROOT / "docs" / "research" / "paper_v0" / "kelmarsh_coverage_smoke.md"
RATED_KW = 2050.0
ALPHA = 0.10
MAIN_REGIMES = {"ramp", "rated_or_above"}


def load_rows() -> list[dict]:
    rows = []
    with gzip.open(DATA, "rt", newline="") as fh:
        for r in csv.DictReader(fh):
            if r["wind_speed"] == "" or r["power"] == "":
                continue
            rows.append(
                dict(
                    turbine=r["turbine_id"],
                    block=r["global_block_id"],
                    regime=r["regime"],
                    ws=float(r["wind_speed"]),
                    power=float(r["power"]),
                )
            )
    return rows


def kelmarsh_split_map(tier: str, fold: str) -> dict[str, str]:
    m: dict[str, str] = {}
    with gzip.open(SPLITS, "rt", newline="") as fh:
        for r in csv.DictReader(fh):
            if r["farm"] == "kelmarsh" and r["tier"] == tier and r["fold_name"] == fold:
                m[r["global_block_id"]] = r["split"]  # train / val / test
    return m


def fit_curve(train: list[dict]) -> list[tuple[float, float]]:
    bins: dict[int, list[float]] = defaultdict(list)
    for r in train:
        bins[int(r["ws"] // 1.0)].append(r["power"])
    pts = sorted((b + 0.5, sum(v) / len(v)) for b, v in bins.items() if v)
    return pts


def predict(pts: list[tuple[float, float]], ws: float) -> float:
    if ws <= pts[0][0]:
        p = pts[0][1]
    elif ws >= pts[-1][0]:
        p = pts[-1][1]
    else:
        p = pts[-1][1]
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            if x0 <= ws <= x1:
                p = y0 if x1 == x0 else y0 + (y1 - y0) * (ws - x0) / (x1 - x0)
                break
    return min(max(p, 0.0), RATED_KW)


def conformal_q(residuals: list[float], alpha: float) -> float:
    s = sorted(residuals)
    n = len(s)
    k = math.ceil((n + 1) * (1 - alpha))
    k = min(max(k, 1), n)
    return s[k - 1]


def evaluate(fit_pts, q, rows):
    hit = 0
    widths = []
    for r in rows:
        p = predict(fit_pts, r["ws"])
        lo, hi = max(p - q, 0.0), min(p + q, RATED_KW)
        hit += int(lo <= r["power"] <= hi)
        widths.append(hi - lo)
    return hit / len(rows), sum(widths) / len(widths)


def run_split(rows, smap, label):
    by = {"train": [], "val": [], "test": []}
    for r in rows:
        s = smap.get(r["block"])
        if s in by:
            by[s].append(r)
    main = {k: [r for r in v if r["regime"] in MAIN_REGIMES] for k, v in by.items()}
    pts = fit_curve(main["train"])
    q = conformal_q([abs(predict(pts, r["ws"]) - r["power"]) for r in main["val"]], ALPHA)
    cov, mw = evaluate(pts, q, main["test"])
    # 按机组（测试集主口径）与按风速段（种子0主口径另算）
    per_turb = {}
    tgroups: dict[str, list[dict]] = defaultdict(list)
    for r in main["test"]:
        tgroups[r["turbine"]].append(r)
    for t, g in sorted(tgroups.items()):
        c, w = evaluate(pts, q, g)
        per_turb[t] = (len(g), c, w)
    bands = {}
    for name, lo, hi in [("ws<6", 0, 6), ("6<=ws<12", 6, 12), ("ws>=12", 12, 1e9)]:
        g = [r for r in main["test"] if lo <= r["ws"] < hi]
        if g:
            bands[name] = (len(g), *evaluate(pts, q, g))
    idle = [r for r in by["test"] if r["regime"] == "idle"]
    idle_cov = evaluate(pts, q, idle)[0] if idle else float("nan")
    return dict(label=label, n_test=len(main["test"]), q=q, cov=cov, width=mw,
                per_turb=per_turb, bands=bands, n_idle=len(idle), idle_cov=idle_cov,
                pmax=max(r["power"] for r in main["test"]))


def main() -> int:
    rows = load_rows()
    results = []
    for seed in range(5):
        smap = kelmarsh_split_map("tier1_temporal", f"replicate_seed{seed}")
        results.append(run_split(rows, smap, f"tier1_temporal seed{seed}"))
    smap2 = kelmarsh_split_map("tier2_turbine_holdout", "tier2_fold0")
    r2 = run_split(rows, smap2, "tier2_turbine_holdout fold0（一台机整台留出）")
    results.append(r2)

    for r in results:
        print(f"{r['label']}: n_test={r['n_test']} q={r['q']:.1f} kW "
              f"覆盖率={r['cov']:.3f} 平均宽度={r['width']:.1f} kW "
              f"（占额定 {r['width']/RATED_KW:.1%}) idle覆盖={r['idle_cov']:.3f}(n={r['n_idle']}) "
              f"测试集功率最大={r['pmax']:.0f}")

    s0 = results[0]
    lines = [
        "# Kelmarsh 真实 SCADA 共形区间覆盖冒烟（2026-12-26）",
        "",
        "> 数据：Zenodo 23646100 清洗包 `kelmarsh.csv.gz`（源数据 Kelmarsh v4，",
        "> DOI 10.5281/zenodo.16807551，CC BY；清洗包 CC BY-SA 4.0；6 台 Senvion MM92、",
        "> 单机 2050 kW，2016-05 至 2016-12，182,266 行、74 个时间块）。",
        "> 方法：风速单变量功率曲线（1 m/s 分箱均值＋线性插值）＋ split-conformal",
        "> 绝对残差区间（90% 名义，校准集有限样本修正）；官方 tier1 时间块划分",
        "> train/val/test 五种子重复。主口径为发电行（ramp＋rated_or_above）。",
        "> 脚本：`docs/research/scripts/kelmarsh_conformal_coverage.py`（纯标准库）。",
        "",
        "| 划分 | 测试行数 | 校准分位 q95 | 覆盖率 | 平均宽度 kW（占额定） |",
        "|---|---|---|---|---|",
    ]
    for r in results:
        lines.append(f"| {r['label']} | {r['n_test']} | {r['q']:.1f} | {r['cov']:.3f} | "
                     f"{r['width']:.1f}（{r['width']/RATED_KW:.1%}） |")
    lines += [
        "",
        "## 按机组（tier1 seed0 测试集主口径）",
        "",
        "| 机组 | 行数 | 覆盖率 | 平均宽度 kW |",
        "|---|---|---|---|",
    ]
    for t, (n, c, w) in s0["per_turb"].items():
        lines.append(f"| {t} | {n} | {c:.3f} | {w:.1f} |")
    lines += [
        "",
        "## 按风速段（tier1 seed0）",
        "",
        "| 风速段 | 行数 | 覆盖率 | 平均宽度 kW |",
        "|---|---|---|---|",
    ]
    for name, (n, c, w) in s0["bands"].items():
        lines.append(f"| {name} m/s | {n} | {c:.3f} | {w:.1f} |")
    lines += [
        "",
        "## 读数（人工结论，脚本外）",
        "",
        "- 覆盖率与名义 90% 的差距即“真实数据上区间校准的诚实程度”：时间块划分下",
        "  若系统性低于 90%，说明分布随时间漂移、单变量曲线在真实电场上偏乐观，",
        "  回退规则设计必须吸收这一折价，不得按合成数据上的覆盖率对外宣称。",
        "- idle 行（停机/待机，功率近零）覆盖率单列、不进主口径，避免平凡样本虚增。",
        "- 本冒烟只验证“预测区间”这一件工具在真实数据上是否大致可用；功率曲线",
        "  本身未做多变量增强，不代表模型上限。",
        "",
    ]
    OUT.write_text("\n".join(lines), encoding="utf-8")
    print(f"written: {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
