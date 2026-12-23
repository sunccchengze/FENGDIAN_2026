#!/usr/bin/env python3
"""Publication-grade vector figures for the 10x120 fair comparison.

Reads only statistics.json / extended_statistics.json / sensitivity_statistics.json
and seed_diffs.csv; no number is computed here beyond error-bar transforms.
"""
from __future__ import annotations

import csv
import json
from pathlib import Path
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools"))
from figstyle import PALETTE  # noqa: E402

BLUE = PALETTE["blue_main"]
RED = PALETTE["red_strong"]
GRAY = PALETTE["gray_mid"]
INK = PALETTE["ink"]
GREEN = PALETTE["green_deep"]


def style(ax):
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_linewidth(1.4)
    ax.spines["bottom"].set_linewidth(1.4)
    ax.tick_params(labelsize=9, colors=INK)
    ax.grid(axis="y", alpha=0.22, linewidth=0.7)
    ax.set_axisbelow(True)


def save(fig, root: Path, name: str):
    fig.savefig(root / f"{name}.pdf", bbox_inches="tight", pad_inches=0.12)
    fig.savefig(root / f"{name}.png", dpi=300, bbox_inches="tight", pad_inches=0.12)
    plt.close(fig)


def main(root: Path):
    st = json.loads((root / "statistics.json").read_text(encoding="utf-8"))
    ext = json.loads((root / "extended_statistics.json").read_text(encoding="utf-8"))
    sen = json.loads((root / "sensitivity_statistics.json").read_text(encoding="utf-8"))
    m = st["main_test"]
    seed_diffs = {int(r["seed"]): float(r["diff_kw"]) for r in csv.DictReader((root / "seed_diffs.csv").open(encoding="utf-8"))}

    fig, axes = plt.subplots(1, 3, figsize=(13.6, 4.3))
    # (a) controller means with between-seed/wind SD (for RL: SD across seed x wind cells)
    names = ["rl", "tuned_pi", "tuned_p", "default_pi"]
    labels = ["MADDPG\n(10 seeds)", "Tuned PI\n(1.0 / 0.32)", "Tuned P\n(kp=3.0)", "Default PI\n(1.5 / 0.08)"]
    means = [st["controllers"][n]["mean_kw"] for n in names]
    sds = [st["controllers"][n]["std_kw"] / np.sqrt(st["controllers"][n]["n"]) for n in names]
    colors = [BLUE, GREEN, GRAY, PALETTE["neutral"]]
    axes[0].bar(range(4), means, width=0.58, color=colors, edgecolor=INK, linewidth=0.9)
    axes[0].errorbar(range(4), means, yerr=sds, fmt="none", ecolor=INK, elinewidth=1.2, capsize=4, capthick=1.2)
    for i, v in enumerate(means):
        axes[0].text(i, v + 32, f"{v:.0f}", ha="center", va="bottom", fontsize=9, color=INK, fontweight="bold")
    axes[0].set_xticks(range(4), labels, fontsize=8.0)
    axes[0].set_ylabel("Power-tracking RMSE [kW]")
    axes[0].set_title("(a) 10 seeds x 120 winds | error bars: SEM", fontsize=10, loc="left")
    axes[0].set_ylim(0, max(means) * 1.24)
    style(axes[0])

    # (b) per-seed paired differences RL - tuned PI
    seeds = sorted(seed_diffs)
    vals = [seed_diffs[s] for s in seeds]
    y = np.arange(len(seeds))
    axes[1].scatter(vals, y, color=BLUE, s=34, zorder=3)
    axes[1].axvline(0, color=INK, linewidth=1.1, linestyle="--")
    axes[1].axvspan(m["ci95_two_way_bootstrap_kw"][0], m["ci95_two_way_bootstrap_kw"][1],
                    color=PALETTE["blue_light"], alpha=0.35)
    axes[1].axvline(m["diff_kw"], color=RED, linewidth=1.5, label=f"mean {m['diff_kw']:.1f} kW")
    axes[1].set_yticks(y, [str(s) for s in seeds], fontsize=8)
    axes[1].invert_yaxis()
    axes[1].set_xlabel("RL - tuned PI RMSE [kW] (negative = RL better)")
    axes[1].set_title(f"(b) Paired by seed | p={m['p_seed_exact']:.4f}; 9/10 seeds RL better", fontsize=10, loc="left")
    axes[1].legend(frameon=False, fontsize=8, loc="upper right")
    axes[1].grid(axis="x", alpha=0.22, linewidth=0.7)
    axes[1].spines["top"].set_visible(False)
    axes[1].spines["right"].set_visible(False)

    # (c) per-family paired differences with Holm p
    fams = ["stationary", "ramp", "gust"]
    fvals = [st["per_family"][f]["mean_diff_kw"] for f in fams]
    fp = [st["per_family"][f]["p_main_holm"] for f in fams]
    axes[2].barh(range(3), fvals, height=0.5, color=[BLUE, GREEN, BLUE], edgecolor=INK, linewidth=0.9)
    axes[2].axvline(0, color=INK, linewidth=1.1, linestyle="--")
    for i, (v, p) in enumerate(zip(fvals, fp)):
        axes[2].text(v - 14, i, f"{v:.0f} (p={p:.3f})", ha="right", va="center", fontsize=8, color=INK)
    axes[2].set_yticks(range(3), [f"{f} (n=40)" for f in fams], fontsize=8.5)
    axes[2].invert_yaxis()
    axes[2].set_xlim(min(fvals) * 1.55, 60)
    axes[2].set_xlabel("Mean paired difference [kW]")
    axes[2].set_title("(c) By wind family | Holm-adjusted p", fontsize=10, loc="left")
    axes[2].spines["top"].set_visible(False)
    axes[2].spines["right"].set_visible(False)
    axes[2].grid(axis="x", alpha=0.22, linewidth=0.7)
    fig.suptitle("Fair RL vs tuned PI on simplified simulator (coupled_integration_mock) | synthetic labels, no physical validation",
                 fontsize=10.5, color=GRAY, y=1.02)
    fig.tight_layout()
    save(fig, root, "fig1_fair_10x120")

    # Figure 2: 480-wind extension + plant-form sensitivity forest plot
    fig, axes = plt.subplots(1, 2, figsize=(11.6, 4.2))
    c480 = ext["combined_480"]
    labels2 = ["Primary 120 winds", "Supplementary 360", "Combined 480"]
    stats2 = [ext["primary_120"], ext["supplementary_360"], c480]
    xs = np.arange(3)
    means2 = [s["pct_vs_tuned_pi"] for s in stats2]
    err_lo = [s["pct_vs_tuned_pi"] - 100 * s["ci95_kw"][0] / s["tuned_pi_mean_kw"] for s in stats2]
    err_hi = [100 * s["ci95_kw"][1] / s["tuned_pi_mean_kw"] - s["pct_vs_tuned_pi"] for s in stats2]
    axes[0].errorbar(xs, means2, yerr=[err_lo, err_hi],
                     fmt="o", color=BLUE, ecolor=BLUE, elinewidth=1.6, capsize=5, markersize=7)
    axes[0].axhline(0, color=INK, linestyle="--", linewidth=1.1)
    axes[0].axhline(-5, color=RED, linestyle=":", linewidth=1.0)
    for i, (v, s) in enumerate(zip(means2, stats2)):
        axes[0].text(i, 1.4, f"p={s['p_main']:.4f}", ha="center", va="bottom", fontsize=8, color=INK)
    axes[0].set_xticks(xs, labels2, fontsize=8.5)
    axes[0].set_ylim(min(v - lo for v, lo in zip(means2, err_lo)) - 3.0, 6.5)
    axes[0].set_ylabel("RL advantage over tuned PI [%] (95% CI)")
    axes[0].set_title("(a) Sample-size extension | 10 seeds retained", fontsize=10, loc="left", pad=10)
    style(axes[0])

    variants = list(sen["variants"])
    vlabels = ["yaw_1.5 (near-null:\nyaw cmd=0)" if v == "yaw_1.5" else v for v in variants]
    vpct = [sen["variants"][v]["pct_vs_tuned_pi"] for v in variants]
    vlo = [100 * sen["variants"][v]["ci95_kw"][0] / sen["variants"][v]["tuned_pi_mean_kw"] for v in variants]
    vhi = [100 * sen["variants"][v]["ci95_kw"][1] / sen["variants"][v]["tuned_pi_mean_kw"] for v in variants]
    yv = np.arange(len(variants))
    for i, (vname, v, lo_, hi_, p) in enumerate(zip(variants, vpct, vlo, vhi, [sen["variants"][v]["p_main"] for v in variants])):
        col = GRAY if vname == "yaw_1.5" else (GREEN if p < 0.05 else RED)
        axes[1].plot([lo_, hi_], [i, i], color=col, linewidth=2.0)
        axes[1].plot(v, i, "o", color=col, markersize=6)
        axes[1].text(max(hi_, v) + 1.5, i, f"p={p:.3f}", va="center", fontsize=8, color=INK)
    axes[1].axvline(0, color=INK, linestyle="--", linewidth=1.1)
    axes[1].set_yticks(yv, vlabels, fontsize=8.0)
    axes[1].invert_yaxis()
    axes[1].set_xlim(min(vlo) - 12, max(max(vhi), 0) + 22)
    axes[1].set_xlabel("RL advantage over tuned PI [%] (95% CI)")
    axes[1].set_title("(b) Sensitivity (nominal + 4 perturbations + 1 near-null) | green p<0.05", fontsize=10, loc="left", pad=10)
    axes[1].spines["top"].set_visible(False)
    axes[1].spines["right"].set_visible(False)
    axes[1].grid(axis="x", alpha=0.22, linewidth=0.7)
    fig.suptitle("Sensitivity & extension on simplified simulator (coupled_integration_mock) | synthetic labels only",
                 fontsize=10.5, color=GRAY, y=1.02)
    fig.tight_layout()
    save(fig, root, "fig2_sensitivity_and_extension")
    print("figures written:", sorted(p.name for p in root.glob("fig*.pdf")))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
