"""生成 2026-12-25 进展同步 Word 文档的两张图（全部读已入库复算 JSON，不联网）。

图A：mock 与 FLORIS 4.6.6 农场功率缺口（EVID-2026-014）
图B：共形回退理论核摘要（EVID-2026-013）
输出：docs/project/report_20261225/{mock_gap_vs_floris,conformal_fallback_summary}.png

轴标签与标题用英文（避免 CJK 字体缺失），中文说明写在文档题注里。
"""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[3]
EV = ROOT / "docs" / "evidence"
OUT = ROOT / "docs" / "project" / "report_20261225"
OUT.mkdir(parents=True, exist_ok=True)


def load(name: str) -> dict:
    with open(EV / name, encoding="utf-8") as f:
        return json.load(f)


def fig_mock_gap() -> None:
    d = load("EVID-2026-014_FLORIS后端_复算.json")["mock_gap"]
    rows = d["table"]
    ws = np.array([float(r["wind_speed_m_s"]) for r in rows])
    fl = np.array([float(r["floris_kW"]) for r in rows])
    mk = np.array([float(r["mock_kW"]) for r in rows])
    pct = np.array([float(r["mock_vs_floris_pct"]) for r in rows])

    fig, ax = plt.subplots(figsize=(7.2, 4.2))
    x = np.arange(len(ws))
    w = 0.38
    b1 = ax.bar(x - w / 2, fl, w, label="FLORIS 4.6.6 (reference)", color="#2c6e9b")
    b2 = ax.bar(x + w / 2, mk, w, label="coupled_integration_mock", color="#d4a017")
    # 数值标签放进柱内，柱顶上方只留红色百分比，避免任何重叠
    ax.bar_label(b1, fmt="%.1f", fontsize=8, padding=-6, color="white")
    ax.bar_label(b2, fmt="%.1f", fontsize=8, padding=-6, color="#1c1c1c")
    for i, p in enumerate(pct):
        ax.annotate(
            f"+{p:.1f}%",
            xy=(i, max(fl[i], mk[i]) * 1.07),
            ha="center",
            fontsize=9,
            color="#b03a2e",
            fontweight="bold",
        )
    ax.set_xticks(x, [f"{v:g}" for v in ws])
    ax.set_xlabel("Free-stream wind speed (m/s)")
    ax.set_ylabel("Farm power (kW)")
    ax.set_title(
        "Mock vs FLORIS 4.6.6 farm power (yaw 0, TI 10%, mock at own-optimal speed)\n"
        f"mean absolute gap {d['mean_abs_gap_pct']:+.2f}%",
        fontsize=10,
    )
    ax.legend(loc="upper left", fontsize=9)
    ax.set_ylim(0, max(fl.max(), mk.max()) * 1.20)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(OUT / "mock_gap_vs_floris.png", dpi=160)
    plt.close(fig)


def fig_conformal() -> None:
    d = load("EVID-2026-013_共形回退_复算.json")
    a = d["experiment_a_model_form"]
    b = d["experiment_b_surrogate"]
    dec = d["experiment_d_decision_rule"]
    nominal = (1.0 - d["meta"]["alpha"]) * 100
    delta = float(dec["delta_pp"])
    q_pp = float(dec["q_pp"])

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.6, 4.2))

    # (a) 覆盖率：A 的 ID/OOD + 两个代理 + 决策下界
    labels = [
        "GCH form\nID",
        "GCH form\nOOD",
        "ridge\nID",
        "GBR\nID",
        "decision\nlower bound",
    ]
    values = [
        a["id_test"]["coverage"] * 100,
        a["ood"]["coverage"] * 100,
        b["variants"]["ridge_alpha1"]["id_test"]["coverage"] * 100,
        b["variants"]["gbr_n200_lr0.05_d3"]["id_test"]["coverage"] * 100,
        dec["lower_bound_coverage"] * 100,
    ]
    colors = ["#2c6e9b", "#7fb3d5", "#2c6e9b", "#2c6e9b", "#1e8449"]
    bars = ax1.bar(labels, values, color=colors, width=0.62)
    ax1.axhline(nominal, ls="--", color="#b03a2e", lw=1.2,
                label=f"nominal {nominal:.0f}%")
    ax1.bar_label(bars, fmt="%.1f", fontsize=8, padding=2)
    ax1.set_ylabel("Empirical coverage (%)")
    ax1.set_title("(a) Coverage at 90% nominal", fontsize=10)
    ax1.set_ylim(0, 122)
    ax1.legend(fontsize=8, loc="upper left")
    ax1.spines[["top", "right"]].set_visible(False)

    # (b) 决策：11 条测试流的点估计与下置信界 vs δ
    det = dec["detail"]
    idx = np.arange(len(det))
    pred = np.array([float(r["pred_min_gain_pp"]) for r in det])
    lower = np.array([float(r["lower_bound"]) for r in det])
    trusted = [bool(r["gate_trusted"]) for r in det]

    ax2.axhline(delta, ls="--", color="#b03a2e", lw=1.2,
                label=f"trust floor delta = {delta:g} pp")
    ax2.axhline(0, ls=":", color="#888888", lw=1)
    for i in range(len(det)):
        c = "#1e8449" if trusted[i] else "#b03a2e"
        ax2.plot([i, i], [pred[i], lower[i]], color=c, lw=1.6, alpha=0.75)
        ax2.scatter(i, pred[i], s=30, color="#2c6e9b", zorder=3)
        ax2.scatter(i, lower[i], s=36, marker="s", color=c, zorder=3)
    ax2.scatter([], [], color="#2c6e9b", s=30, label="pre-registered min gain")
    ax2.scatter([], [], marker="s", color="#1e8449", s=36,
                label="lower bound L = gain - q (trusted)")
    ax2.scatter([], [], marker="s", color="#b03a2e", s=36,
                label="lower bound (fallback to 0 deg)")
    n_tr = sum(trusted)
    ax2.set_xticks(idx, [f"{i + 1}" for i in idx])
    ax2.set_xlabel("Test flow (11)")
    ax2.set_ylabel("Gain (pp)")
    ax2.set_title(
        f"(b) Decision rule, q = {q_pp:.3f} pp | trusted {n_tr}/{len(det)}, "
        "false trust 0",
        fontsize=10,
    )
    ax2.legend(fontsize=7.5, loc="upper right")
    ax2.spines[["top", "right"]].set_visible(False)

    fig.tight_layout()
    fig.savefig(OUT / "conformal_fallback_summary.png", dpi=160)
    plt.close(fig)


if __name__ == "__main__":
    fig_mock_gap()
    fig_conformal()
    for p in sorted(OUT.glob("*.png")):
        print("wrote", p.relative_to(ROOT), p.stat().st_size, "B")
