#!/usr/bin/env python3
"""战役图件与统计（代理级，英文标签，Paul Tol 配色，纯 matplotlib 无 LaTeX）。

输入：docs/research/oracle/{cross_model,model_form_doe,yaw_summary,hi_ablation}.*
      materials/厉今飞/.../report_real_{ridge,gbr}.json
输出：docs/research/figs/fig{1..5}_*.pdf + docs/research/oracle/stats.json
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy import stats as st

ROOT = Path(__file__).resolve().parents[3]
ORA = ROOT / "docs/research/oracle"
FIG = ROOT / "docs/research/figs"
MAT = ROOT / "materials/厉今飞/20261217_多保真训练基线"
FIG.mkdir(exist_ok=True)

# Paul Tol bright
C = dict(blue="#4477AA", cyan="#66CCEE", green="#228833", yellow="#CCBB44",
         red="#EE6677", purple="#AA3377", grey="#BBBBBB")
plt.rcParams.update({"font.size": 10, "axes.grid": True,
                     "grid.alpha": 0.3, "figure.dpi": 150})


def _style(ax):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)


def fig1():
    rows = list(csv.DictReader(open(ORA / "cross_model.csv")))
    models = ["FLORIS-GCH", "FLORIS-TurbOPark", "FLORIS-Jensen", "py_wake-BP2014"]
    colors = dict(zip(models, [C["blue"], C["red"], C["green"], C["purple"]]))
    fig, ax = plt.subplots(figsize=(5.2, 3.6))
    for m in models:
        sub = [r for r in rows if r["model"] == m]
        ws = [float(r["ws"]) for r in sub]
        pf = [float(r["Pfarm"]) / 1e3 for r in sub]
        ax.plot(ws, pf, "o-", color=colors[m], label=m, ms=4)
    ax.set_xlabel("Wind speed (m/s)")
    ax.set_ylabel("Farm power (kW)")
    ax.legend(frameon=False, fontsize=8)
    _style(ax)
    fig.tight_layout()
    fig.savefig(FIG / "fig1_cross_model.pdf")
    plt.close(fig)


def fig2():
    rows = list(csv.DictReader(open(ORA / "model_form_doe.csv")))
    g = np.array([float(r["pf_gch"]) for r in rows]) / 1e3
    t = np.array([float(r["pf_tp"]) for r in rows]) / 1e3
    ood = np.array([int(r["is_ood"]) for r in rows]) == 1
    has_pw = "pf_pywake" in rows[0] and rows[0].get("pf_pywake")
    fig, axes = plt.subplots(1, 2 if has_pw else 1,
                             figsize=(5.2 if not has_pw else 9.2, 3.8),
                             squeeze=False)
    ax = axes[0][0]
    lim = [g.min() * 0.95, max(g.max(), t.max()) * 1.03]
    ax.plot(lim, lim, "--", color=C["grey"], lw=1, label="parity")
    ax.scatter(g[~ood], t[~ood], s=14, color=C["blue"], label="in-dist (96)")
    ax.scatter(g[ood], t[ood], s=26, facecolors="none", edgecolors=C["red"],
               label="OOD (12)")
    ax.set_xlabel("FLORIS-GCH farm power (kW)")
    ax.set_ylabel("FLORIS-TurbOPark farm power (kW)")
    ax.legend(frameon=False, fontsize=8)
    _style(ax)
    if has_pw:
        ax = axes[0][1]
        p = np.array([float(r["pf_pywake"]) for r in rows]) / 1e3
        ax.plot(lim, lim, "--", color=C["grey"], lw=1, label="parity")
        ax.scatter(g[~ood], p[~ood], s=14, color=C["green"], label="in-dist (96)")
        ax.scatter(g[ood], p[ood], s=26, facecolors="none", edgecolors=C["red"],
                   label="OOD (12)")
        ax.set_xlabel("FLORIS-GCH farm power (kW)")
        ax.set_ylabel("py_wake-BP2014 farm power (kW)")
        ax.legend(frameon=False, fontsize=8)
        _style(ax)
    fig.tight_layout()
    fig.savefig(FIG / "fig2_model_form_doe.pdf")
    plt.close(fig)


def fig3():
    s = json.load(open(ORA / "yaw_summary.json"))
    policies = ["table_GCH", "table_TP", "surrogate"]
    truths = ["GCH", "TP"]
    x = np.arange(len(policies))
    w = 0.36
    fig, ax = plt.subplots(figsize=(5.4, 3.6))
    for i, (tn, col) in enumerate(zip(truths, [C["blue"], C["red"]])):
        vals = [s[f"{p}|{tn}"]["gain_vs_greedy"] for p in policies]
        b = ax.bar(x + (i - 0.5) * w, vals, w * 0.92, color=col,
                   label=f"truth = FLORIS-{tn}")
        ax.bar_label(b, fmt="%+.1f", fontsize=7.5, padding=1)
    ax.axhline(0, color="k", lw=0.8)
    ax.set_xticks(x, ["GCH-table\noracle", "TP-table\noracle",
                      "PG-MFS-lite\nsurrogate"])
    ax.set_ylabel("Mean farm-power gain vs greedy (%)")
    ax.legend(frameon=False, fontsize=8, loc="lower right")
    _style(ax)
    fig.tight_layout()
    fig.savefig(FIG / "fig3_yaw_policies.pdf")
    plt.close(fig)


def fig4():
    h = json.load(open(ORA / "hi_ablation.json"))
    Ns = [10, 20, 40, 76]
    fig, ax = plt.subplots(figsize=(5.2, 3.8))
    series = [("ridge", "SF", C["blue"], "-"), ("ridge", "MF", C["cyan"], "-"),
              ("gbr", "SF", C["red"], "--"), ("gbr", "MF", C["purple"], "--")]
    for model, kind, col, ls in series:
        m = [h[f"{model}_N{N}_rmse_{kind.lower()}"]["mean"] / 1e3 for N in Ns]
        s = [h[f"{model}_N{N}_rmse_{kind.lower()}"]["std"] / 1e3 for N in Ns]
        ax.errorbar(Ns, m, yerr=s, color=col, ls=ls, marker="o", ms=4,
                    capsize=2, label=f"{model.upper()}-{kind}")
    ax.set_xscale("log")
    ax.set_xticks(Ns, [str(n) for n in Ns])
    ax.set_xlabel("Number of high-fidelity training samples $N_{hi}$")
    ax.set_ylabel("ID held-out RMSE (kW)")
    ax.set_ylim(bottom=0)
    ax.legend(frameon=False, fontsize=8)
    _style(ax)
    fig.tight_layout()
    fig.savefig(FIG / "fig4_hi_ablation.pdf")
    plt.close(fig)


def fig5():
    rr = json.load(open(MAT / "report_real_ridge.json"))
    rg = json.load(open(MAT / "report_real_gbr.json"))
    groups = ["SF\n(ID)", "MF\n(ID)", "MF-OOD"]
    models = [("ridge", rr, C["blue"]), ("GBR", rg, C["red"])]
    x = np.arange(len(groups))
    w = 0.36
    fig, ax = plt.subplots(figsize=(5.4, 3.8))
    for i, (name, rep, col) in enumerate(models):
        m = [rep["metrics"][k]["mean"] / 1e3
             for k in ("rmse_sf", "rmse_mf", "rmse_ood")]
        s = [rep["metrics"][k]["std"] / 1e3
             for k in ("rmse_sf", "rmse_mf", "rmse_ood")]
        b = ax.bar(x + (i - 0.5) * w, m, w * 0.92, yerr=s, capsize=3,
                   color=col, label=f"model = {name}")
        ax.bar_label(b, fmt="%.0f", fontsize=7.5, padding=2)
    base = rr["metrics"]["rmse_mean_baseline"]["mean"] / 1e3
    ax.axhline(base, color=C["grey"], ls="--", lw=1,
               label=f"mean baseline ({base:.0f})")
    ax.set_xticks(x, groups)
    ax.set_ylabel("RMSE (kW), 5-seed mean$\\pm$std")
    ax.legend(frameon=False, fontsize=8)
    _style(ax)
    fig.tight_layout()
    fig.savefig(FIG / "fig5_errorbar.pdf")
    plt.close(fig)


def stats():
    rr = json.load(open(MAT / "report_real_ridge.json"))
    rg = json.load(open(MAT / "report_real_gbr.json"))

    def pair(rep, k1, k2):
        a = [r[k1] for r in rep["runs"]]
        b = [r[k2] for r in rep["runs"]]
        w = st.wilcoxon(a, b, alternative="two-sided")
        t = st.ttest_rel(a, b)
        return dict(n=len(a), wilcoxon_stat=float(w.statistic),
                    wilcoxon_p=float(w.pvalue), paired_t=float(t.statistic),
                    paired_t_p=float(t.pvalue),
                    mean_a=float(np.mean(a)), mean_b=float(np.mean(b)))
    out = dict(
        ridge_sf_vs_mf=pair(rr, "rmse_sf", "rmse_mf"),
        gbr_sf_vs_mf=pair(rg, "rmse_sf", "rmse_mf"),
        gbr_mf_vs_ridge_sf=dict(
            n=5,
            wilcoxon_p=float(st.wilcoxon(
                [r["rmse_mf"] for r in rg["runs"]],
                [r["rmse_sf"] for r in rr["runs"]]).pvalue),
            paired_t_p=float(st.ttest_rel(
                [r["rmse_mf"] for r in rg["runs"]],
                [r["rmse_sf"] for r in rr["runs"]]).pvalue)),
        note="proxy-tier model-form labels; alpha=0.05; 5 seeds")
    # 偏航策略 flow 级配对检验（33 流场 = 实验单元）
    yrows = list(csv.DictReader(open(ORA / "yaw_policies.csv")))
    flows = sorted({r["flow"] for r in yrows}, key=int)

    def pf(policy, truth):
        d = {r["flow"]: float(r["pfarm"]) for r in yrows
             if r["policy"] == policy and r["truth"] == truth}
        return np.array([d[f] for f in flows])
    for truth in ("GCH", "TP"):
        g = pf("greedy", truth)
        for pol in ("table_GCH", "table_TP", "surrogate"):
            p = pf(pol, truth)
            w = st.wilcoxon(p, g)
            t = st.ttest_rel(p, g)
            out[f"yaw_{pol}_vs_greedy_{truth}"] = dict(
                n=len(flows), wilcoxon_p=float(w.pvalue),
                paired_t_p=float(t.pvalue),
                gain_pct=float((p.mean() / g.mean() - 1) * 100))
    (ORA / "stats.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    fig1(); fig2(); fig3(); fig4(); fig5(); stats()
    print("figures →", FIG)
