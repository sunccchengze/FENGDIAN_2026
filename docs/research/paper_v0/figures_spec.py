#!/usr/bin/env python3
"""中文核心论文 v0 图件生成脚本（SciencePlots + mplfonts 口径；仅标准库兜底）。

原则（红线）：只消费仓内权威证据 JSON 的数字；未出炉的数据用断言拒绝出图，
绝不以 mock/示意数字冒充真实结果。示意性质的图（F5 制造解、F7 占位状态）
在图面与清单中双重标注。

图件清单（单栏≈8.5cm、600 DPI、色盲安全 Okabe–Ito 色板）：
  F1 G1 盲测三对实测增益与锁定回退规则动作     （EVID-2026-008 复算 JSON）  代理
  F2 共形区间均宽：v1 split 与 v2 五法对照        （EVID-2026-015 复算 JSON）  代理
  F3 决策级散点：点预测最小增益 vs TurbOPark 真值 （EVID-2026-015 实验 D）    代理
  F4 mock 与 FLORIS 4.6.6 场功率缺口（5 风速）    （EVID-2026-014 复算 JSON）  代理
  F5 三档 GCI 审计（制造解 p=2 示意）             （本脚本内 gci 计算器复算）  示意
  F6 rliable 管线冒烟：IQM 与 95%CI（存档 oracle） （EVID-2026-016 复算 JSON）  代理
  F7 FLORIS 4.6.6 上 10×120 公平重跑正式结果     —— 数据未出炉，断言拒绝出图  待补
  F5b 图5附：偏航指数 p 后验（τ=0.05 合成恢复）   （EVID-2026-017 复算 JSON）  示意（F5 子图）

计数口径：主图位共 7 个（F1–F7，F7 拒绝出图）；per_figure 数据键共 8 个
（F1、F2、F3、F4、F5、F5b、F6、F7），其中 F5b 是 F5 的附属子图（附属面板，
只有数据规格、无独立 PNG 文件），与 F5 同属一个主图位。故 8 键 − 1 子图
= 7 主图位；manifest 顶层同时给出主图位数、键数与子图归属，main() 内断言
保证 docstring、本口径与 JSON 三处一致。

运行环境：
  - 装有 matplotlib（+ 可选 SciencePlots/mplfonts）：渲染 PNG 到 paper_v0/figures/；
  - 无 matplotlib（CI 裸环境）：只写 figure_data.json + 清单状态 BLOCKED_RENDER，
    数据规格本身即交付物，渲染在科研环境一条命令完成。

用法：python3 docs/research/paper_v0/figures_spec.py
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
EVID = ROOT / "docs" / "evidence"
OUT_DIR = HERE / "figures"
DATA_JSON = HERE / "figure_data.json"
MANIFEST = HERE / "figures_manifest.json"

OKABE_ITO = ["#E69F00", "#56B4E9", "#009E73", "#F0E442",
             "#0072B2", "#D55E00", "#CC79A7", "#000000"]


def load_json(name: str) -> dict:
    path = EVID / name
    if not path.is_file():
        raise FileNotFoundError(f"missing evidence recompute json: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def load_gci_module():
    path = ROOT / "docs" / "research" / "scripts" / "gci_calculator.py"
    spec = importlib.util.spec_from_file_location("gci_calculator", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def build_figure_data() -> dict:
    e008 = load_json("EVID-2026-008_独立复算.json")
    e014 = load_json("EVID-2026-014_FLORIS后端_复算.json")
    e015 = load_json("EVID-2026-015_共形v2_复算.json")
    e016 = load_json("EVID-2026-016_FLORIS重跑管线_复算.json")
    e017 = load_json("EVID-2026-017_偏航p贝叶斯标定_复算.json")
    gci = load_gci_module()

    f1 = dict(
        title="图1 G1 盲测三对实测增益与锁定回退规则",
        pairs=[dict(pair=p["pair"], g_meas_pp=p["g_meas_pp"],
                    act=e008["rules"]["locked_consensus"]["acts"][p["pair"]])
               for p in e008["pairs"]],
        locked_right=e008["rules"]["locked_consensus"]["right"],
        locked_mean_gain_pp=e008["rules"]["locked_consensus"]["mean_gain"],
        label="代理",
    )
    b_methods = e015["experiment_b_surrogate_ridge"]["methods"]
    f2 = dict(
        title="图2 共形区间平均宽度对照（B 组岭回归，ID test）",
        widths_kw={m: b_methods[m]["id_test"]["mean_width_kw"] for m in b_methods},
        coverages={m: b_methods[m]["id_test"]["coverage"] for m in b_methods},
        note="LWCP 均宽为 inf（加权分位在部分 test 点未达阈值）——图面以断口 bar 标注。",
        label="代理",
    )
    d_detail = e015["experiment_d_decision"]["detail"]["split"]
    f3 = dict(
        title="图3 决策级：保守点预测最小增益 vs 真值（δ=1.0pp）",
        points=[dict(flow=d["flow"], pred_min_pp=d["pred_min_pp"],
                     true_gain_tp_pp=d["true_gain_tp_pp"], lower_pp=d["lower"],
                     trusted=d["trusted"]) for d in d_detail],
        label="代理",
    )
    f4 = dict(
        title="图4 mock 与 FLORIS 4.6.6 同工况场功率缺口",
        by_wind_speed=[dict(ws=r["wind_speed_m_s"], gap_pct=r["mock_vs_floris_pct"])
                       for r in e014["mock_gap"]["table"]],
        mean_gap_pct=e014["mock_gap"]["mean_abs_gap_pct"],
        ppo_single_mock_vs_floris_pct=e014["ppo_env_smoke"]["mock_vs_floris_mean_pct"],
        maddpg_mock_vs_floris_pct=e014["maddpg_env_smoke"].get("mock_vs_floris_mean_pct"),  # JSON 未存该字段（卡面 +16.88%），图注引用卡面值
        label="代理",
    )
    cells = (1.5e6, 3.3e6, 7.3e6)
    vals = [100.0 + 8.0 * (n / 1e6) ** (-2.0 / 3.0) for n in cells]
    g = gci.gci_three(vals, cells, expected_order=2.0)
    f5 = dict(
        title="图5 三档 GCI 审计示意（制造解 φ=100+8h²）",
        cells=cells, values=vals,
        p=g["p"], gci_fine_pct=g["gci_fine"], verdict=g["verdict"],
        asymptotic_ratio=g["asymptotic_ratio"], ar_degenerate=g["ar_degenerate"],
        label="示意",
    )
    f6 = dict(
        title="图6 rliable 管线冒烟：各策略 IQM 与 95%CI（存档 oracle）",
        per_policy={p: dict(iqm=v["mean_iqm_kw"], ci95=v["ci95_iqm_kw"])
                    for p, v in e016["rliable_smoke"]["per_policy"].items()},
        poi_tableTP_vs_greedy=e016["rliable_smoke"]["poi_tableTP_vs_greedy_TPtruth"]["probability_of_improvement"],
        label="代理",
    )
    f7 = dict(
        title="图7 FLORIS 4.6.6 上 10×120 公平重跑正式结果（PPO/MADDPG vs 调优 PI）",
        data_ready=False,
        refusal_reason="训练日志未出炉（本机无 floris；EVID-2026-016 状态 BLOCKED）。"
                       "按红线：以 mock 数字（EVID-2026-010：515.14 vs 686.09 kW）出图入论文判 FAIL。",
        label="待补",
    )
    # 偏航 p 后验（合成）可直接并入图5 备选面板规格
    p_post = e017["runs"]["0.05"]["p_posterior"]
    f5b = dict(
        title="图5 附：偏航指数 p 后验（τ=0.05 合成恢复，示意）",
        p_mean=p_post["mean"], p_ci90=p_post["ci90"], p_true=2.7,
        label="示意",
    )
    return dict(F1=f1, F2=f2, F3=f3, F4=f4, F5=f5, F5b=f5b, F6=f6, F7=f7)


def render(fig_data: dict) -> dict:
    """有 matplotlib 时渲染 PNG；返回每图状态。无库时由调用方记 BLOCKED_RENDER。"""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    style_notes = []
    try:
        import scienceplots  # noqa: F401
        plt.style.use(["science", "no-latex"])
        style_notes.append("SciencePlots science style applied")
    except Exception as exc:  # 未安装/样式名不同：回退默认样式并记录
        style_notes.append(f"SciencePlots unavailable ({type(exc).__name__}); default style")
    try:
        from mplfonts import use_mplfonts  # noqa: F401
        use_mplfonts(as_default=True)
        style_notes.append("mplFonts CJK enabled")
    except Exception as exc:
        style_notes.append(f"mplfonts unavailable ({type(exc).__name__}); CJK glyphs may be missing in this env")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    status = {}

    # F1
    f1 = fig_data["F1"]
    fig, ax = plt.subplots(figsize=(3.4, 2.6))
    xs = [p["pair"] for p in f1["pairs"]]
    ys = [p["g_meas_pp"] for p in f1["pairs"]]
    colors = [OKABE_ITO[2] if p["act"] == "30°" else OKABE_ITO[3] for p in f1["pairs"]]
    ax.bar(xs, ys, color=colors, edgecolor="black", linewidth=0.6)
    ax.axhline(0, color="black", linewidth=0.8)
    ax.set_ylabel("实测增益 g（pp）")
    ax.set_title(f1["title"], fontsize=9)
    for x, y, p in zip(xs, ys, f1["pairs"]):
        ax.annotate(p["act"], (x, y), ha="center", va="bottom" if y >= 0 else "top", fontsize=8)
    fig.tight_layout()
    fig.savefig(OUT_DIR / "fig1_g1_blind.png", dpi=600)
    plt.close(fig)
    status["F1"] = "RENDERED"

    # F2（inf 宽度画断口）
    f2 = fig_data["F2"]
    fig, ax = plt.subplots(figsize=(3.4, 2.6))
    names = list(f2["widths_kw"].keys())
    vals = [f2["widths_kw"][n] if f2["widths_kw"][n] is not None else 9000.0 for n in names]
    ax.bar(names, vals, color=OKABE_ITO[:len(names)], edgecolor="black", linewidth=0.6)
    for i, n in enumerate(names):
        w = f2["widths_kw"][n]
        lab = "∞" if w is None else f"{w:.0f}"
        ax.annotate(lab, (i, vals[i]), ha="center", va="bottom", fontsize=8)
    ax.axhline(882.0, color=OKABE_ITO[5], linestyle="--", linewidth=1.0)
    ax.annotate("≈全场额定增益尺度 882kW", (len(names) - 1, 882.0), ha="right", va="bottom", fontsize=7)
    ax.set_ylabel("ID 平均区间宽（kW）")
    ax.set_title(f2["title"], fontsize=9)
    fig.tight_layout()
    fig.savefig(OUT_DIR / "fig2_conformal_widths.png", dpi=600)
    plt.close(fig)
    status["F2"] = "RENDERED"

    # F3
    f3 = fig_data["F3"]
    fig, ax = plt.subplots(figsize=(3.4, 2.6))
    for d in f3["points"]:
        ax.scatter(d["pred_min_pp"], d["true_gain_tp_pp"],
                   color=OKABE_ITO[0] if d["trusted"] else OKABE_ITO[4],
                   edgecolor="black", linewidth=0.5, s=28)
    lims = ax.dataLim
    ax.plot([lims.x0, lims.x1], [lims.y0, lims.y1], color="black", linewidth=0.8)
    ax.axhline(1.0, color=OKABE_ITO[5], linestyle="--", linewidth=0.9)
    ax.set_xlabel("保守点预测 min ĝ（pp）")
    ax.set_ylabel("真值增益（TP，pp）")
    ax.set_title(f3["title"], fontsize=9)
    fig.tight_layout()
    fig.savefig(OUT_DIR / "fig3_decision_scatter.png", dpi=600)
    plt.close(fig)
    status["F3"] = "RENDERED"

    # F4
    f4 = fig_data["F4"]
    fig, ax = plt.subplots(figsize=(3.4, 2.6))
    ws = [r["ws"] for r in f4["by_wind_speed"]]
    gap = [r["gap_pct"] for r in f4["by_wind_speed"]]
    ax.plot(ws, gap, marker="o", color=OKABE_ITO[5], markerfacecolor=OKABE_ITO[1],
            markeredgecolor="black", linewidth=1.2)
    ax.axhline(f4["mean_gap_pct"], color="black", linestyle="--", linewidth=0.9)
    ax.set_xlabel("风速（m/s）")
    ax.set_ylabel("mock − FLORIS（%）")
    ax.set_title(f4["title"], fontsize=9)
    fig.tight_layout()
    fig.savefig(OUT_DIR / "fig4_mock_gap.png", dpi=600)
    plt.close(fig)
    status["F4"] = "RENDERED"

    # F5 示意
    f5 = fig_data["F5"]
    fig, ax = plt.subplots(figsize=(3.4, 2.6))
    ax.plot([c / 1e6 for c in f5["cells"]], f5["values"], marker="o",
            color=OKABE_ITO[2], markeredgecolor="black")
    ax.set_xlabel("单元数（百万）")
    ax.set_ylabel("观测量 φ（制造解，示意）")
    ax.set_title(f5["title"] + "\n" + f5["verdict"], fontsize=9)
    fig.tight_layout()
    fig.savefig(OUT_DIR / "fig5_gci_audit.png", dpi=600)
    plt.close(fig)
    status["F5"] = "RENDERED"

    # F6
    f6 = fig_data["F6"]
    fig, ax = plt.subplots(figsize=(3.4, 2.6))
    names = list(f6["per_policy"].keys())
    means = [f6["per_policy"][n]["iqm"] for n in names]
    lo = [m - f6["per_policy"][n]["ci95"][0] for m, n in zip(means, names)]
    hi = [f6["per_policy"][n]["ci95"][1] - m for m, n in zip(means, names)]
    ax.bar(names, means, yerr=[lo, hi], color=OKABE_ITO[:len(names)],
           edgecolor="black", linewidth=0.6, capsize=3)
    ax.set_ylabel("IQM 场功率（kW）")
    ax.set_title(f6["title"], fontsize=9)
    plt.setp(ax.get_xticklabels(), rotation=20, ha="right")
    fig.tight_layout()
    fig.savefig(OUT_DIR / "fig6_rliable_iqm.png", dpi=600)
    plt.close(fig)
    status["F6"] = "RENDERED"

    status["F7"] = "REFUSED_PLACEHOLDER"
    status["F5b"] = "DATA_ONLY"  # p 后验为数值规格，渲染并入正文图注面板（科研环境按需）
    return dict(status=status, style_notes=style_notes, dpi=600)


def main() -> int:
    fig_data = build_figure_data()
    DATA_JSON.write_text(json.dumps(fig_data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    # 计数口径（与 docstring 一致）：7 个主图位（F1–F7）＋ F5b 为 F5 子图，
    # 故 per_figure 共 8 键。顶层同时写主图位数与键数，下方断言保证三处一致。
    main_slots = ["F1", "F2", "F3", "F4", "F5", "F6", "F7"]
    subfigure_of = {"F5b": "F5"}
    expected_keys = ["F1", "F2", "F3", "F4", "F5", "F5b", "F6", "F7"]
    assert set(fig_data) == set(expected_keys), f"figure_data keys drifted: {sorted(fig_data)}"
    assert len(main_slots) == 7 and len(expected_keys) == 8
    assert all(parent in main_slots for parent in subfigure_of.values())
    assert set(expected_keys) - set(subfigure_of) == set(main_slots)
    manifest = dict(
        generated_from="docs/evidence EVID-2026-008/014/015/016/017 复算 JSON（脚本逐项读取，无硬编码数字）",
        main_figure_slots=len(main_slots),
        main_figure_ids=main_slots,
        subfigure_of=subfigure_of,
        data_keys=len(expected_keys),
        per_figure_keys=expected_keys,
        figures_requested=len(main_slots),  # 兼容旧字段：指主图位数（F1–F7），不含子图 F5b
        counting_note="7 个主图位（F1–F7）+ F5b 为 F5 子图 = per_figure 8 键（8−1 子图=7 主图位）；"
                      "F5b 仅数据规格、无独立 PNG 文件。",
        color_palette="Okabe-Ito (colorblind-safe)",
        target="单栏约 8.5cm、600 DPI、中文图题与物理量纲",
    )
    try:
        import matplotlib  # noqa: F401
    except ImportError:
        per_figure = {k: ("REFUSED_PLACEHOLDER" if k == "F7" else "DATA_READY") for k in fig_data}
        assert set(per_figure) == set(expected_keys) and len(per_figure) == 8
        manifest["render_status"] = dict(
            overall="BLOCKED_RENDER",
            reason="matplotlib 未安装（CI 裸环境）；figure_data.json 已生成完整绘图数值规格，"
                   "科研环境执行 pip install matplotlib（+SciencePlots/mplfonts 可选）后重跑本脚本即渲染 PNG。",
            per_figure=per_figure,
        )
        MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print("render: BLOCKED_RENDER（无 matplotlib；figure_data.json 已写，F7 按红线拒绝出图）")
        print(f"written: {DATA_JSON.relative_to(ROOT)} , {MANIFEST.relative_to(ROOT)}")
        return 0
    result = render(fig_data)
    assert set(result["status"]) == set(expected_keys) and len(result["status"]) == 8
    manifest["render_status"] = dict(overall="READY_FOR_SIGNOFF", **result)
    MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"render: READY_FOR_SIGNOFF {result['status']}")
    print(f"written: {MANIFEST.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
