#!/usr/bin/env python3
"""RL 对 PI 的归因与样本量计算：只读已入库的测试指标，不训练、不调用代理模型、不改任何历史数字。

回答三件事：① 每次测试的差值在正确的独立单位（风 × 训练种子）上显不显著；
② 优势来自偏差还是波动；③ 要多少种子和风况才看得出多大的差。
负值 = RL 误差更低。只用标准库：python3 rl_vs_pi_attribution.py
"""
import csv
import math
import random
import re
from pathlib import Path
from statistics import mean

EXP = Path(__file__).resolve().parents[1]
Z = 1.959964 + 0.841621  # 双侧 α=0.05、功效 80%

TESTS = {  # 名称: (文件, 挑出 RL 某个种子的正则)
    "10-22 只学桨距": ("20261022_random_wind_training/test/metrics.csv", None),
    "11-05 转速接管 C": ("20261105_forecast_speed_independent/metrics.csv", r"C(\d)_selected"),
    "11-05 偏航接管 Y": ("20261105_yaw_independent/metrics.csv", r"Y(\d)_selected"),
}


def rows(path):
    with (EXP / path).open(encoding="utf-8-sig", newline="") as f:
        return [r for r in csv.DictReader(f) if r.get("family") != "low_wind_stress"]


def load(name):
    """返回 (RL[种子][风], PI[风], 原始行)，单位 kW。同一条风的不同初始桨距先平均，不当两条风。"""
    path, pattern = TESTS[name]
    data = rows(path)
    rl, pi = {}, {}
    for r in data:
        wind, value = re.sub(r"_pitch[\d.]+$", "", r["case_id"]), float(r["rmse_w"]) / 1e3
        if r["controller"] == "pi":
            pi.setdefault(wind, []).append(value)
        elif pattern is None and r["controller"] == "selected":
            rl.setdefault(r["run_id"], {}).setdefault(wind, []).append(value)
        elif pattern and (m := re.fullmatch(pattern, r["controller"])):
            rl.setdefault(m[1], {}).setdefault(wind, []).append(value)
    return {s: {w: mean(v) for w, v in d.items()} for s, d in rl.items()}, {w: mean(v) for w, v in pi.items()}, data


def wilcoxon_exact(d):
    """双侧精确符号秩检验。"""
    d = [x for x in d if x]
    ranks = {i: k + 1 for k, i in enumerate(sorted(range(len(d)), key=lambda i: abs(d[i])))}
    w = sum(ranks[i] for i, x in enumerate(d) if x > 0)
    ways = [1]
    for r in range(1, len(d) + 1):
        ways = [(ways[k] if k < len(ways) else 0) + (ways[k - r] if k >= r else 0) for k in range(len(ways) + r)]
    low = min(w, len(ways) - 1 - w)
    return min(1.0, 2 * sum(ways[: low + 1]) / 2 ** len(d))


def crossed(m):
    """种子 × 风 双因素随机效应（每格一次）的方差分量，矩估计。返回 (均值, σ种子, σ风, σ残差)。"""
    a, b, g = len(m), len(m[0]), mean(map(mean, m))
    row, col = [mean(r) for r in m], [mean(c) for c in zip(*m)]
    msa = b * sum((x - g) ** 2 for x in row) / (a - 1)
    msb = a * sum((x - g) ** 2 for x in col) / (b - 1)
    mse = sum((m[i][j] - row[i] - col[j] + g) ** 2 for i in range(a) for j in range(b)) / ((a - 1) * (b - 1))
    return g, math.sqrt(max((msa - mse) / b, 0)), math.sqrt(max((msb - mse) / a, 0)), math.sqrt(mse)


def standard_error(var, seeds, winds):
    _, s, w, e = var
    return math.sqrt(s * s / seeds + w * w / winds + e * e / (seeds * winds))


def two_way_bootstrap(m, n=4000, seed=42):
    """同时对种子和风重抽样的 95% 区间。"""
    rng, a, b, out = random.Random(seed), len(m), len(m[0]), []
    for _ in range(n):
        rs, cs = [rng.randrange(a) for _ in range(a)], [rng.randrange(b) for _ in range(b)]
        out.append(sum(m[i][j] for i in rs for j in cs) / (a * b))
    out.sort()
    return out[int(0.025 * n)], out[int(0.975 * n) - 1]


def bias_split(data, pattern):
    """MSE = 偏差² + 方差（MW²），以及把 PI 的偏差归零后 RL 还剩多少合并 RMSE 优势（%）。"""
    def parts(keep):
        sel = [(float(r["rmse_w"]) / 1e6, float(r["bias_w"]) / 1e6) for r in data if keep(r["controller"])]
        return mean(b * b for _, b in sel), mean(e * e - b * b for e, b in sel), mean(b for _, b in sel) * 1e3

    rl, pi = parts(lambda c: re.fullmatch(pattern, c)), parts(lambda c: c == "pi")
    share = (rl[0] - pi[0]) / (sum(rl[:2]) - sum(pi[:2]))
    return dict(rl_bias_kw=rl[2], pi_bias_kw=pi[2], share_from_bias=share,
                now_pct=100 * (math.sqrt(sum(rl[:2]) / sum(pi[:2])) - 1),
                if_pi_unbiased_pct=100 * (math.sqrt(sum(rl[:2]) / pi[1]) - 1))


def analyse(name):
    rl, pi, data = load(name)
    winds = sorted(pi)
    m = [[rl[s][w] - pi[w] for w in winds] for s in sorted(rl)]
    var, lo_hi = crossed(m), two_way_bootstrap(m)
    out = dict(seeds=len(m), winds=len(winds), rl=mean(rl[s][w] for s in rl for w in winds), pi=mean(pi.values()),
               diff=var[0], pct=100 * var[0] / mean(pi.values()), per_seed=[mean(r) for r in m],
               p_wind=wilcoxon_exact([mean(c) for c in zip(*m)]), ci=lo_hi, var=var,
               mde_pct={(a, b): 100 * Z * standard_error(var, a, b) / mean(pi.values())
                        for a, b in ((3, 18), (10, 60), (10, 120), (20, 120))})
    if TESTS[name][1]:
        out["bias"] = bias_split(data, TESTS[name][1])
    return out


def pi_tuning():
    """早期两轮里 PI 用验证集整定过：整定前后测试误差（五类常规风况等权），以及最优 ki 是否顶在网格边上。"""
    out = {}
    for run in ("20260922_maddpg_mixed_stability", "20260922_maddpg_tracking_study"):
        fam = {}
        for r in rows(f"{run}/test/metrics.csv"):
            if r["family"] in ("fixed", "stationary", "ramp", "gust", "direction"):
                fam.setdefault((r["controller"], r["family"]), []).append(float(r["rmse_w"]) / 1e3)
        avg = {c: mean(mean(v) for (k, _), v in fam.items() if k == c) for c in ("pi_default", "pi_tuned")}
        grid = [r for r in rows(f"{run}/baseline_validation.csv") if r["controller"] == "pi"]
        best = min(grid, key=lambda r: float(r["validation_rmse_w"]))
        out[run] = dict(**avg, gain_pct=100 * (avg["pi_tuned"] / avg["pi_default"] - 1), kp=float(best["kp"]),
                        ki=float(best["ki"]), ki_at_edge=float(best["ki"]) == max(float(r["ki"]) for r in grid))
    return out


if __name__ == "__main__":
    for name in TESTS:
        r = analyse(name)
        print(f"\n{name}：{r['seeds']} 种子 × {r['winds']} 条独立风")
        print(f"  RL {r['rl']:.2f} vs PI {r['pi']:.2f} kW，差 {r['diff']:+.2f} kW（{r['pct']:+.1f}%），"
              f"双因素 95% 区间 [{r['ci'][0]:+.1f}, {r['ci'][1]:+.1f}]，按风精确检验 p={r['p_wind']:.4f}")
        print("  各种子差值 " + " / ".join(f"{x:+.1f}" for x in r["per_seed"])
              + "；标准差（种子/风/残差） " + " / ".join(f"{x:.1f}" for x in r["var"][1:]))
        print("  80% 功效可检出的最小差 " + "，".join(f"{a}×{b}: {v:.1f}%" for (a, b), v in r["mde_pct"].items()))
        if b := r.get("bias"):
            print(f"  平均偏差 RL {b['rl_bias_kw']:+.0f} / PI {b['pi_bias_kw']:+.0f} kW；优势中 {100 * b['share_from_bias']:.0f}% 来自偏差；"
                  f"合并 RMSE 优势 {b['now_pct']:+.1f}% → PI 偏差归零后 {b['if_pi_unbiased_pct']:+.1f}%")
    print("\nPI 整定过的两轮：")
    for run, r in pi_tuning().items():
        print(f"  {run}: {r['pi_default']:.1f} → {r['pi_tuned']:.1f} kW（{r['gain_pct']:+.1f}%），选中 kp={r['kp']}, ki={r['ki']}"
              + ("（顶在网格上限）" if r["ki_at_edge"] else ""))
