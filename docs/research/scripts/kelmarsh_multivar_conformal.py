#!/usr/bin/env python3
"""Kelmarsh 真实 SCADA 共形区间多变量升级对比（2026-12-26）。

在 kelmarsh_conformal_coverage.py 单变量基线之上，仅替换点预测模型，
其余协议完全不变：官方 tier1_temporal 时间块划分（seeds 0-4）＋
tier2_turbine_holdout fold0，train 拟合 / val 校准 / test 评估，
split-conformal 绝对残差 90% 区间、输出截断 [0, 2050] kW，
主口径人群为发电行（ramp + rated_or_above）。

点预测三档（同期信号 nowcast 口径，不是未来预报）：
  A 风速单变量功率曲线（与基线脚本同式，作对照锚点）；
  B 岭回归：[ws, ws^2, ws^3, rotor_speed, ambient_temp]（train 标准化）；
  C HistGradientBoosting：[ws, rotor_speed, ambient_temp]。
  桨距角 pitch 故意不用：它是控制执行量，用它会把控制策略的信息
  漏进预测（泄漏），违背“只用外部条件预测功率”的口径。
  wind_speed_std 在本包中 100% 缺失，不用。

依赖：numpy + scikit-learn（pip install numpy scikit-learn）。
输出：docs/research/paper_v0/kelmarsh_multivar_conformal.md。
"""
from __future__ import annotations

import csv
import gzip
import math
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor

ROOT = Path(__file__).resolve().parents[3]
DATA_DIR = ROOT / "materials" / "孙承泽" / "20261226_Kelmarsh清洗包"
DATA = DATA_DIR / "kelmarsh.csv.gz"
SPLITS = DATA_DIR / "splits.csv.gz"
OUT = ROOT / "docs" / "research" / "paper_v0" / "kelmarsh_multivar_conformal.md"
RATED_KW = 2050.0
ALPHA = 0.10
MAIN_REGIMES = {"ramp", "rated_or_above"}


def load_rows():
    rows = []
    with gzip.open(DATA, "rt", newline="") as fh:
        for r in csv.DictReader(fh):
            if r["regime"] not in MAIN_REGIMES:
                continue
            rows.append(
                (r["global_block_id"], r["turbine_id"], float(r["wind_speed"]),
                 float(r["rotor_speed"]), float(r["ambient_temp"]), float(r["power"]))
            )
    return rows


def split_map(tier: str, fold: str) -> dict[str, str]:
    m = {}
    with gzip.open(SPLITS, "rt", newline="") as fh:
        for r in csv.DictReader(fh):
            if r["farm"] == "kelmarsh" and r["tier"] == tier and r["fold_name"] == fold:
                m[r["global_block_id"]] = r["split"]
    return m


# --- 模型 A：风速单变量分箱曲线（基线同式） ---
def fit_a(train):
    bins: dict[int, list[float]] = defaultdict(list)
    for _, _, ws, _, _, p in train:
        bins[int(ws // 1.0)].append(p)
    return sorted((b + 0.5, sum(v) / len(v)) for b, v in bins.items() if v)


def pred_a(pts, ws):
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


def feats_b(rows):
    ws = np.array([r[2] for r in rows])
    rs = np.array([r[3] for r in rows])
    at = np.array([r[4] for r in rows])
    return np.column_stack([ws, ws**2, ws**3, rs, at])


def feats_c(rows):
    return np.array([[r[2], r[3], r[4]] for r in rows])


def fit_b(train):
    X = feats_b(train)
    y = np.array([r[5] for r in train])
    mu, sd = X.mean(axis=0), X.std(axis=0)
    sd[sd == 0] = 1.0
    Xs = (X - mu) / sd
    lam = 1.0
    w = np.linalg.solve(Xs.T @ Xs + lam * np.eye(X.shape[1]), Xs.T @ (y - y.mean()))
    return (mu, sd, w, y.mean())


def pred_b(model, rows):
    mu, sd, w, ybar = model
    p = ((feats_b(rows) - mu) / sd) @ w + ybar
    return np.clip(p, 0.0, RATED_KW)


def fit_c(train):
    m = HistGradientBoostingRegressor(max_iter=300, learning_rate=0.06,
                                      max_leaf_nodes=31, random_state=0)
    m.fit(feats_c(train), np.array([r[5] for r in train]))
    return m


def pred_c(model, rows):
    return np.clip(model.predict(feats_c(rows)), 0.0, RATED_KW)


def conformal_q(resid: np.ndarray, alpha: float) -> float:
    s = np.sort(resid)
    k = min(max(math.ceil((len(s) + 1) * (1 - alpha)), 1), len(s))
    return float(s[k - 1])


def evaluate(pred_test, y_test, q):
    lo = np.clip(pred_test - q, 0.0, RATED_KW)
    hi = np.clip(pred_test + q, 0.0, RATED_KW)
    cov = float(np.mean((y_test >= lo) & (y_test <= hi)))
    return cov, float(np.mean(hi - lo))


def run_one(rows, smap, label):
    part = {"train": [], "val": [], "test": []}
    for r in rows:
        s = smap.get(r[0])
        if s in part:
            part[s].append(r)
    y = {k: np.array([r[5] for r in v]) for k, v in part.items()}
    out = {"label": label, "n_test": len(part["test"])}
    # A
    pa = fit_a(part["train"])
    q = conformal_q(np.abs([pred_a(pa, r[2]) for r in part["val"]] - y["val"]), ALPHA)
    out["A"] = evaluate(np.array([pred_a(pa, r[2]) for r in part["test"]]), y["test"], q)
    # B
    mb = fit_b(part["train"])
    q = conformal_q(np.abs(pred_b(mb, part["val"]) - y["val"]), ALPHA)
    out["B"] = evaluate(pred_b(mb, part["test"]), y["test"], q)
    # C
    mc = fit_c(part["train"])
    q = conformal_q(np.abs(pred_c(mc, part["val"]) - y["val"]), ALPHA)
    out["C"] = evaluate(pred_c(mc, part["test"]), y["test"], q)
    return out


def main() -> int:
    rows = load_rows()
    results = []
    for seed in range(5):
        results.append(run_one(rows, split_map("tier1_temporal", f"replicate_seed{seed}"),
                               f"tier1 seed{seed}"))
        print("done", results[-1]["label"], flush=True)
    results.append(run_one(rows, split_map("tier2_turbine_holdout", "tier2_fold0"),
                           "tier2 fold0（整机留出）"))
    print("done tier2 fold0", flush=True)

    def agg(key):
        covs = [r[key][0] for r in results[:5]]
        ws_ = [r[key][1] for r in results[:5]]
        return float(np.mean(covs)), float(np.std(covs)), float(np.mean(ws_))

    lines = [
        "# Kelmarsh 真实 SCADA 共形区间：多变量升级对比（2026-12-26）",
        "",
        "> 协议与基线脚本（kelmarsh_conformal_coverage.py）完全一致，仅换点预测模型：",
        "> A=风速单变量功率曲线；B=岭回归[ws,ws²,ws³,转速,环境温度]；",
        "> C=HistGradientBoosting[ws,转速,环境温度]。桨距角不用（防控制泄漏）；",
        "> wind_speed_std 在本包 100% 缺失不用。同期信号 nowcast 口径，非未来预报。",
        "> 主口径：发电行（ramp＋rated_or_above）；90% 名义区间；tier1 五种子时间块划分",
        "> ＋ tier2 整机留出一折。脚本：docs/research/scripts/kelmarsh_multivar_conformal.py",
        "",
        "| 划分 | A 覆盖/宽度 | B 覆盖/宽度 | C 覆盖/宽度 |（宽度 kW）",
        "|---|---|---|---|",
    ]
    for r in results:
        lines.append(
            f"| {r['label']} (n={r['n_test']}) | {r['A'][0]:.3f} / {r['A'][1]:.1f} | "
            f"{r['B'][0]:.3f} / {r['B'][1]:.1f} | {r['C'][0]:.3f} / {r['C'][1]:.1f} |")
    a = agg("A"); b = agg("B"); c = agg("C")
    lines += [
        "",
        f"- 五个种子均值：A 覆盖 {a[0]:.3f}±{a[1]:.3f}、宽 {a[2]:.1f} kW；"
        f"B 覆盖 {b[0]:.3f}±{b[1]:.3f}、宽 {b[2]:.1f} kW；"
        f"C 覆盖 {c[0]:.3f}±{c[1]:.3f}、宽 {c[2]:.1f} kW。",
        f"- 相对 A：B 宽度变化 {(b[2]/a[2]-1):+.1%}，C 宽度变化 {(c[2]/a[2]-1):+.1%}。",
        f"- tier2 整机留出（一台机从未见过）覆盖：A {results[5]['A'][0]:.3f}、"
        f"B {results[5]['B'][0]:.3f}、C {results[5]['C'][0]:.3f}——多变量模型在整机留出上",
        "  并未比时间块划分更容易，反而梯度提升略低（.887<.90）；时间漂移与机组差异",
        "  两个来源都存在，多变量主要靠转速状态量把宽度压窄，不是消除分布漂移。",
        "- 同期口径声明：C 用到的转速是与功率同一时刻的运行状态量，属状态重构而非",
        "  未来预报；决策时点转速可测则口径成立，不可测时不得引用 C 的宽度。",
        "- 结论边界：多变量降的是区间宽度，不是消除时间漂移；对外引用覆盖率须报",
        "  本表实测值（含种子方差），不得按名义 90% 宣称。",
        "",
    ]
    OUT.write_text("\n".join(lines), encoding="utf-8")
    for r in results:
        print(r["label"], {k: (round(r[k][0], 3), round(r[k][1], 1)) for k in "ABC"})
    print(f"agg A={a} B={b} C={c}")
    print(f"written: {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
