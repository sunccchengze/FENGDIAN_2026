#!/usr/bin/env python3
"""申报书路线 × 当前进展 对照节点图（2026-12-17 路线审查产物）。

单源：申报书 = materials/集体/20260329-大创申请书-终版.md（四/九栏）；
当前状态 = docs/evidence/EVID-2026-001..007 + docs/audits/2026-12-17_*。
输出：docs/audits/assets/route_audit_20261217.png（自明性图，中文标签）。
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch
import matplotlib.font_manager as fm

ROOT = Path(__file__).resolve().parents[2]
FONT = (ROOT / ".venv/lib/python3.11/site-packages/mplfonts/fonts/"
        "NotoSansCJKsc-Regular.otf")
OUT = ROOT / "docs/audits/assets/route_audit_20261217.png"
OUT.parent.mkdir(parents=True, exist_ok=True)

fm.fontManager.addfont(str(FONT))
plt.rcParams["font.family"] = fm.FontProperties(fname=str(FONT)).get_name()
plt.rcParams["axes.unicode_minus"] = False

C = dict(book="#4477AA", bookfill="#EAF1F8",
         ok="#228833", okfill="#E8F3EC",
         warn="#B8860B", warnfill="#FBF3DF",
         bad="#CC3333", badfill="#FBE9E9",
         grey="#777777", greyfill="#F0F0F0",
         gate="#AA3377", gatefill="#F6EBF2",
         ink="#1A1A1A", flag="#CC3333")

fig, ax = plt.subplots(figsize=(17, 12.6))
ax.set_xlim(0, 1)
ax.set_ylim(0, 1)
ax.axis("off")


def box(x, y, w, h, title, body, edge, fill, tsize=10.5, bsize=9.2,
        title_color=None, ty=None, by=None, ls=1.42):
    ax.add_patch(FancyBboxPatch(
        (x, y), w, h, boxstyle="round,pad=0.004,rounding_size=0.012",
        linewidth=1.6, edgecolor=edge, facecolor=fill, zorder=2))
    ax.text(x + 0.010, y + h - (ty if ty else 0.020), title, fontsize=tsize,
            weight="bold", color=title_color or edge, va="top", ha="left",
            zorder=3)
    ax.text(x + 0.010, y + h - (by if by else 0.048), body, fontsize=bsize,
            color=C["ink"], va="top", ha="left", zorder=3, linespacing=ls)


def arrow(x1, y1, x2, y2, color="#555555", lw=1.6):
    ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle="-|>",
                                 mutation_scale=16, linewidth=lw,
                                 color=color, zorder=1))


# ---------- 标题 ----------
ax.text(0.5, 0.993, "申报书路线 × 当前进展 · 对照节点图",
        fontsize=20, weight="bold", ha="center", va="top", color=C["ink"])
ax.text(0.5, 0.963,
        "对照基准：《20260329-大创申请书-终版》研究内容①②③ + 六阶段进度 ｜ "
        "审查：skill-commander 点将 [主将 rational-strategy-architect | "
        "协同 energy-cfd-vvuq-auditor, sciml-surrogate-auditor, "
        "premortem-redteam] ｜ 2026-12-17",
        fontsize=9.8, ha="center", va="top", color="#444444")
ax.text(0.5, 0.938,
        "〔ADR-2026-007 · 2026-12-19〕原申报书路径（S4 MADDPG 双模式 / "
        "twin_viz 实时线）已冻结、不再作为主线：主线 = 三轨重构 + G1 盲测 + "
        "决策基线（MADDPG 仅留 Paper 2 归档，见归档清单）",
        fontsize=10.2, ha="center", va="top", color="#AA3377", weight="bold")

# ---------- 研究内容带 ----------
rcs = [
    ("研究内容①  CFD+神经网络尾流代理模型",
     "指标：尾流预测误差≤5%、较纯数据驱动+5%\n"
     "状态：部分·代理层 —— 架构[已完成]（PG-MFS 先验+残差）\n"
     "≤5% 指标[受阻]未证 —— 代理层数字禁当指标上报",
     C["warn"], C["warnfill"]),
    ("研究内容②  偏航角实时优化控制",
     "指标：输入风况→自动输出各机最优偏航角，全场发电提升\n"
     "状态：部分·代理层 —— 静态协同[已完成]（四策略33流场；跨流 p 值按 R-4 撤回）\n"
     "动态实时 / PPO 单机 → S4·Paper 2 口径",
     C["warn"], C["warnfill"]),
    ("研究内容③  基于功率需求的线上运维系统",
     "指标：输入需求功率→实时调整偏航角，实现智能运维\n"
     "状态：达成 v1 —— 数字孪生看板 + 目标功率跟踪台\n"
     "（FLORIS 真值口径）",
     C["ok"], C["okfill"]),
]
xs = [0.025, 0.350, 0.675]
for (t, b, e, f), x in zip(rcs, xs):
    box(x, 0.848, 0.305, 0.096, t, b, e, f, tsize=10.0, bsize=7.6,
        ty=0.018, by=0.043, ls=1.24)

# ---------- 六阶段泳道 ----------
stages = [
    dict(
        left=("S1  2026.4–6  物理建模与 CFD 算例矩阵",
              "建三维模型/计算域，多风速多偏航算例矩阵\n"
              "→ 预期：网格划分规范 + CFD 数值模拟验证报告"),
        right=("部分 · 卡算力 —— 协议与单机锚定已完成",
               "[已完成] 机组/计算域/算例协议入库；单机双湍流互差 2.7%、\n"
               "与 FLORIS −4.4%/−7.0% 锚定\n"
               "[受阻] 三档网格 GCI、盘面点级修复 = 卡 Fluent（第 1/6 条）",
               C["warn"], C["warnfill"]),
        flag=None),
    dict(
        left=("S2  2026.7–9  大规模 CFD（LES）+ POD 降阶",
              "动态尾流演化 + 流场降阶\n"
              "→ 预期：200+ 典型工况高保真数据库 + 特征提取报告"),
        right=("未达成（核心缺口）+ 替代线运行中",
               "[未启动] LES 未启动；高保真数据库 = 0（窗口 2026.9 已过）\n"
               "[部分] 替代线：稳态 RANS(MRF) 协议 + 108 工况 DOE ——\n"
               "目前仅被代理链（FLORIS×2 + py_wake）消费",
               C["bad"], C["badfill"]),
        flag="偏离①  LES→RANS · 200+→108 · 窗口已过（需团队裁定）"),
    dict(
        left=("S3  2026.10–12  代理模型训练 + PPO 单机控制",
              "降阶数据训练代理 PINN；PPO 单机功率跟踪\n"
              "→ 预期：单机调控报告 + 软著 1 项"),
        right=("部分 · 命名与标签已纠偏",
               "[部分] PPO 单机[已完成]（合成标签口径）；PINN 因无 PDE 残差\n"
               "判否 → 改名 PG-MFS（ADR-006）\n"
               "[已完成] 模型形式战役：5 种子真实训练 + OOD + 成本台账\n"
               "（原 Break-even 启发式已撤回·R-5；EVID-2026-007）",
               C["warn"], C["warnfill"]),
        flag="偏离②  申报书“代理PINN”→实际 PG-MFS（结题口径需确认）"),
    dict(
        left=("S4  2027.1–3  多智能体功率协同（MADDPG）双模式",
              "最大功率追踪 vs 指定功率分配\n"
              "→ 预期：多机协同报告 + 论文初稿 1 篇"),
        right=("部分 · 论文超前，DRL 拆分",
               "[论文] 初稿提前：Draft v1 + 结果回填（2026-12-17，目标 ECM/RE）；\n"
               "静态偏航四策略[已完成]（代理层）\n"
               "[部分] MADDPG vs PI p=0.28 不显著（禁“优于”表述）；\n"
               "DRL 锁定进 Paper 2",
               C["warn"], C["warnfill"]),
        flag="偏离③  DRL→Paper 2 = 出版拆分；S4 报告仍要做（不等于放弃）"),
    dict(
        left=("S5  2027.4–5  系统集成与虚实闭环物理验证",
              "微缩风洞阵列 + 数字孪生看板半实物联调\n"
              "→ 预期：演示平台 1 套 + 虚实闭环验证报告"),
        right=("部分 —— 软件侧先行，硬件侧未动",
               "[部分] 数字孪生看板/HUD[已完成]（FLORIS 真值 v1）\n"
               "[受阻] 风洞阵列半实物联调 未启动（需实验室排期）",
               C["warn"], C["warnfill"]),
        flag=None),
    dict(
        left=("S6  2027.6  项目总结与成果答辩",
              "论文投递 + 结题报告 + 全套代码/视频整理\n"
              "→ 预期：通过结题答辩"),
        right=("部分 —— 论文链路超前，投递未动",
               "[已完成] 论文骨架/结果/图件/证据链（早于 S4 计划）\n"
               "[受阻] 投递、结题材料、JCR 复核 未启动",
               C["warn"], C["warnfill"]),
        flag=None),
]

y_top, row_h, gap = 0.840, 0.096, 0.027
lx, lw_ = 0.025, 0.335
rx, rw = 0.545, 0.430
for i, s in enumerate(stages):
    top = y_top - i * (row_h + gap)
    yb = top - row_h
    box(lx, yb, lw_, row_h, s["left"][0], s["left"][1],
        C["book"], C["bookfill"], tsize=10.2, bsize=8.0,
        ty=0.017, by=0.043, ls=1.34)
    arrow(lx + lw_ + 0.006, yb + row_h / 2, rx - 0.006, yb + row_h / 2)
    rt, rb, re, rf = s["right"]
    box(rx, yb, rw, row_h, rt, rb, re, rf, tsize=10.2, bsize=7.9,
        ty=0.017, by=0.043, ls=1.30)
    if s["flag"]:
        ax.text(0.5, top + gap / 2, s["flag"], fontsize=8.6,
                color=C["flag"], ha="center", va="center", weight="bold",
                zorder=4)

# ---------- 掌控闸门带 ----------
gy, gh = 0.036, 0.056
ax.text(0.025, gy + gh + 0.010, "团队掌控闸门（本图任何节点不得绕过）：",
        fontsize=10, weight="bold", color=C["gate"], va="bottom")
gates = [
    ("四标签 + 判否门禁", "真实/代理/演示/示意，无标签默认 FAIL"),
    ("证据卡单源", "EVID-2026-001 → 007，数字只从证据卡出"),
    ("CI 门禁 0 错 0 警", "repo_quality + 镜像/链接/清单校验"),
    ("用户授权边界", "代理替代仿真 = 本次显式授权，RANS 句仍冻结"),
    ("ADR-2026-006", "3D=378 m、主线口径、DRL 不进 Paper 1"),
]
gw, ggap = 0.185, 0.014
for j, (t, b) in enumerate(gates):
    x = 0.025 + j * (gw + ggap)
    box(x, gy, gw, gh, t, b, C["gate"], C["gatefill"],
        tsize=8.8, bsize=7.7, ty=0.016, by=0.040, ls=1.30)

# ---------- 图例 + 声明 ----------
leg = [("达成", C["ok"], C["okfill"]),
       ("部分/代理层", C["warn"], C["warnfill"]),
       ("未达成/偏离", C["bad"], C["badfill"]),
       ("申报书节点", C["book"], C["bookfill"])]
for k, (t, e, f) in enumerate(leg):
    x = 0.025 + k * 0.135
    ax.add_patch(FancyBboxPatch((x, 0.010), 0.026, 0.019,
                                boxstyle="round,pad=0.002,rounding_size=0.006",
                                linewidth=1.3, edgecolor=e, facecolor=f,
                                zorder=3))
    ax.text(x + 0.031, 0.0195, t, fontsize=8.6, va="center", color=C["ink"])
ax.text(0.575, 0.0195,
        "声明：图中全部误差/增益数字为 model-form 代理层"
        "（FLORIS 系互比 + py_wake 交叉），非 RANS、非实测；"
        "申报指标（≤5%）须 RANS 层解锁后方可上报。",
        fontsize=8.6, va="center", color=C["flag"])

fig.savefig(OUT, dpi=150, bbox_inches="tight", facecolor="white")
print("wrote", OUT)
