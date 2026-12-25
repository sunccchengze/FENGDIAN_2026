"""生成《风电场尾流协同控制项目近期进展同步（第二轮）》Word 文档。

范围：2026-12-22 09:04（上一版文档入库提交 e110903）至 2026-12-25。
所有数字来自 docs/evidence/ 的 EVID-2026-008~014 与相关审计，本脚本不引入任何未入库数值。

用法：python3 docs/research/scripts/build_report_20261225.py
输出：docs/project/2026-12-25_风电场尾流协同控制_近期进展同步（第二轮）.docx
"""
from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Inches, Pt, RGBColor

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "docs" / "project" / "2026-12-25_风电场尾流协同控制_近期进展同步（第二轮）.docx"
FIG1 = (ROOT / "optimization_control/experiments/paper1_baseline_compare"
        / "campaign_10x120_data/fig1_fair_10x120.png")
FIG2 = ROOT / "docs" / "project" / "report_20261225" / "mock_gap_vs_floris.png"
FIG3 = ROOT / "docs" / "project" / "report_20261225" / "conformal_fallback_summary.png"

FONT_BODY = "思源宋体 CN Medium"
FONT_TITLE = "思源宋体 CN Heavy"


def _apply_font(run, name: str, size: float, bold: bool = False,
                color: RGBColor | None = None) -> None:
    run.font.name = name
    run.font.size = Pt(size)
    run.font.bold = bold
    if color is not None:
        run.font.color.rgb = color
    rPr = run._element.get_or_add_rPr()
    rFonts = rPr.get_or_add_rFonts()
    rFonts.set(qn("w:eastAsia"), name)
    rFonts.set(qn("w:ascii"), name)
    rFonts.set(qn("w:hAnsi"), name)


def add_rich(paragraph, text: str, size: float = 11.5,
             font: str = FONT_BODY, bold: bool = False) -> None:
    """按 **…** 拆分加粗片段。"""
    parts = text.split("**")
    for i, part in enumerate(parts):
        if not part:
            continue
        run = paragraph.add_run(part)
        _apply_font(run, font, size, bold or (i % 2 == 1))


def title(doc: Document, text: str) -> None:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(4)
    add_rich(p, text, size=22, font=FONT_TITLE, bold=True)


def meta(doc: Document, text: str) -> None:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(2)
    add_rich(p, text, size=10.5)


def h1(doc: Document, text: str) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(14)
    p.paragraph_format.space_after = Pt(6)
    pPr = p._p.get_or_add_pPr()
    outline = OxmlElement("w:outlineLvl")
    outline.set(qn("w:val"), "0")
    pPr.append(outline)
    add_rich(p, text, size=14, bold=True)


def h2(doc: Document, text: str) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(10)
    p.paragraph_format.space_after = Pt(4)
    pPr = p._p.get_or_add_pPr()
    outline = OxmlElement("w:outlineLvl")
    outline.set(qn("w:val"), "1")
    pPr.append(outline)
    add_rich(p, text, size=12, bold=True)


def para(doc: Document, text: str, size: float = 11.5,
         align=None) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(5)
    p.paragraph_format.line_spacing = 1.25
    if align is not None:
        p.alignment = align
    add_rich(p, text, size=size)


def bullet(doc: Document, text: str, size: float = 11.0) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(3)
    p.paragraph_format.left_indent = Cm(0.75)
    p.paragraph_format.line_spacing = 1.2
    add_rich(p, "• " + text, size=size)


def numbered(doc: Document, idx: str, text: str, size: float = 11.0) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.left_indent = Cm(0.75)
    p.paragraph_format.line_spacing = 1.2
    add_rich(p, f"**{idx}**　" + text, size=size)


def _shade(cell, fill: str) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:fill"), fill)
    tcPr.append(shd)


def table(doc: Document, rows: list[list[str]], widths_cm: list[float] | None = None,
          size: float = 9.5) -> None:
    t = doc.add_table(rows=len(rows), cols=len(rows[0]))
    t.style = "Table Grid"
    t.autofit = True
    for r, row in enumerate(rows):
        for c, val in enumerate(row):
            cell = t.cell(r, c)
            cell.text = ""
            p = cell.paragraphs[0]
            p.paragraph_format.space_after = Pt(1)
            p.paragraph_format.space_before = Pt(1)
            add_rich(p, val, size=size, bold=(r == 0))
            if r == 0:
                _shade(cell, "DCE6F1")
            if widths_cm:
                cell.width = Cm(widths_cm[c])
    doc.add_paragraph().paragraph_format.space_after = Pt(2)


def figure(doc: Document, path: Path, width_in: float, caption: str) -> None:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.add_run().add_picture(str(path), width=Inches(width_in))
    cap = doc.add_paragraph()
    cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cap.paragraph_format.space_after = Pt(8)
    add_rich(cap, caption, size=9.5)


def build() -> Document:
    doc = Document()
    # 页面边距收紧一点，给表格留空间
    for section in doc.sections:
        section.left_margin = Cm(2.2)
        section.right_margin = Cm(2.2)
        section.top_margin = Cm(2.2)
        section.bottom_margin = Cm(2.2)

    title(doc, "风电场尾流协同控制项目近期进展同步（第二轮）")
    meta(doc, "覆盖时间：2026 年 12 月 22 日（上一版文档入库）— 12 月 25 日")
    meta(doc, "汇报人：孙承泽（数据保管、材料与门禁）｜整理协助：Agent（全部数字可回溯到证据卡）")
    meta(doc, "汇报对象：项目组四位队友｜汇报日期：2026 年 12 月 25 日")

    para(doc,
         "**时间范围与本版衔接**：本汇报覆盖 2026-12-22 09:04（上一版《近期进展同步（真正可读版）》"
         "入库提交 e110903）至 2026-12-25 的推进。上一版汇报了 12 月 17 日至 21 日的四项核心工作"
         "与能说/不能说清单；本版只写这个窗口内新发生的事，窗口之前的数字一律注明“前轮口径”，"
         "不与本窗口混写。上一版的进度三口径（时间进度 58%、任务加权 43.3%、论文可投稿度 40%）"
         "本轮不重估、不更新。")
    para(doc,
         "**数据标签**：沿用四类标签——**真实**（风洞实测、已发表文献）、**代理**（CFD 后处理、"
         "FLORIS/py_wake、仓库简化模拟程序、合成标签）、**演示**、**示意**。除 G1 风洞盲测与文献核对"
         "标“真实”外，本窗口新增结论全部是代理口径，凡涉及物理世界的表述都同时给出边界。")
    para(doc,
         "**窗口总览**：合并 3 个 PR（#42 硬门禁与根目录清理、#45 审计收口与 G1·CFD·RL 收尾、"
         "#46 开源补短板），关闭 2 个未合并 PR（#43、#44，其审计成果分别并入 #45 与 #46）；"
         "新增证据卡 EVID-2026-008 至 014 共 7 张与 2026-12-22 审计包；GitHub Actions"
         "「Repository contracts」开始在每个 PR 上自动执行；测试套件从 30 项增至 58 项；"
         "ADR-2026-007 冻结令全部废止。窗口内**没有**新增真实风场数据，**没有**论文成稿与软著进展。")

    # ── 一 ─────────────────────────────────────────────
    h1(doc, "一、窗口内完成的六项核心工作")
    numbered(doc, "1.",
             "**G1 风洞盲测开盲与回退规则记分卡（EVID-2026-008，真实对代理）**：三对盲测全部开盲，"
             "协议裁决 HOLD / NO-GO / HOLD 与开盲前预测方向一致；锁定规则“都说赚过死区才偏”"
             "3/3 选对、平均实得 +1.55 个百分点，28 项自动复算已写进测试门禁。边界：三对里独立"
             "工况只有 2 个，随机猜中的概率是 1/8，规则**还不能说“已被证明”**。")
    numbered(doc, "2.",
             "**RL 对整定 PI 的 10 种子 × 120 风公平对照（EVID-2026-009 归因 + EVID-2026-010 执行，"
             "代理）**：旧结论“RL 低 5.8%”被证明不显著且样本翻倍计错（18 场实为 9 条独立风，"
             "p=0.284 → 0.496），最大病根是 PI 从未整定；按预注册网格整定后重跑，RL 功率跟踪 RMSE "
             "515.14 kW 对整定 PI 686.09 kW，低 24.92%（p=0.0098，10 个种子 9 个更好），并完成 "
             "1 基准 + 4 组有效扰动的敏感性与 S1–S3 判据裁决。")
    numbered(doc, "3.",
             "**CFD 功率/推力偏差拆解与 ASME V&V 批处理（EVID-2026-011，真实数据经代理后处理）**："
             "单机推力差 −20.04%（SST k-ω）/ −21.96%（Realizable k-ε）；机械功率差 −9.80% / −12.21% "
             "是“推力偏低”与“盘面速度偏高”相互抵消的结果，不是模型整体准；功率合成恒等式核验残差 "
             "0.0 W；7 例一键批处理脚本本机闭环，真实 Fluent 算例待工作站授权核时。")
    numbered(doc, "4.",
             "**论文 Table 1 与 DOI 全量核实（EVID-2026-012，真实）**：wes-11-4005-2026 全文与附表 "
             "XLSX 逐格确认 D_OMEGA_REL=0.002、D_Q=0.005 N·m、额定 46 W / 0.517 N·m / 850 rpm 与"
             "功率合成式，12 项不确定度与预登记一致，G1 数据门 I1 唯一缺项收尾 PASS，遗留标记"
             "机读清单清零。")
    numbered(doc, "5.",
             "**门禁与治理升级（PR #42、#45）**：ADR-2026-007 冻结令全部废止，管理方式从“目录冻结”"
             "改为 fail-closed 硬门禁——根目录白名单、禁绝对路径/越界路径/断链 symlink、禁隐藏与"
             "双向控制字符并覆盖 csv/txt/html、Office 签名与镜像核验、SHA256SUMS 单源；"
             "「Repository contracts」随每个 PR 自动执行，Default-FAIL 台账以真实 run id 关闭，"
             "Issue #18 与残留分支处置核验完毕。")
    numbered(doc, "6.",
             "**开源补短板批次（PR #46）**：共形回退理论核（EVID-2026-013）与 FLORIS 4.6.6 后端"
             "（EVID-2026-014）两张证据卡入库，配套 20 项共形测试与 8 项 FLORIS 后端测试，"
             "并产出开源资源对接清单（SCADA、OpenOA、PyWake、Gym 系、CFD/CSD、RL 库逐个摸底）。"
             "细节见本汇报第五、六节。")

    # ── 二 ─────────────────────────────────────────────
    h1(doc, "二、五位成员方向的推进归属")
    para(doc, "下表只写本窗口（12-22 至 12-25）内、落在各成员方向上的新增证据；窗口之前的"
              "基础保持上一版汇报的表述，不重复展开。")
    table(doc, [
        ["方向", "窗口前基础（截至 12-21 上一版汇报）", "本窗口新增（12-22 至 12-25）"],
        ["田铭雨（流体仿真）",
         "CFD 6 算例 648 点判定表；单机旧口径 −4.4%/−7.0%（已停用）",
         "偏差拆解：推力 −20.04%/−21.96%，机械功率 −9.80%/−12.21%（盘面速度 +12.81%/+12.49% 抵消）；"
         "恒等核验 0.0 W；阻塞比 10.82%、反解 8.03/7.94 m/s 仅作诊断；ASME 7 例批处理待工作站跑"],
        ["袁夫达（建模/数据）",
         "108 组工况零泄漏划分、3D=378 m、跨模型交叉表",
         "G1 同开关对照复核并入审计；5 风速单机功率 oracle（1176.83/1753.95/… kW）被 EVID-2026-014 "
         "回归引用，最大差 0.004468 kW"],
        ["厉今飞（PINN/多保真）",
         "12 输入快照、多保真基线、R1 撤回后的正对照 T-LJF-02",
         "窗口内无新增训练与数据；DeepXDE 多保真评估排队到 2027 年 1 月"],
        ["洪祖名（优化控制/决策）",
         "12-19 决策基线 T-HZM-04、双模型预测封存件",
         "EVID-009 病因归因与公平对比预注册、EVID-010 10×120 公平对照（方向主责待其确认）、"
         "EVID-008 回退规则记分卡的规则比较部分；FLORIS 4.6.6 后端是其复核的前置"],
        ["孙承泽（数据保管/门禁/材料）",
         "G1 数据保管、30 天盲测流程与前两轮审计",
         "EVID-008~014 台账与一键复算、硬门禁与 CI 上线、镜像/根目录治理、开源对接清单、"
         "TestMatrix.xlsx 入库带镜像、本汇报"],
    ], widths_cm=[3.2, 5.6, 7.6])
    para(doc, "一句话：**这个窗口里唯一新增的“真实”数据是 G1 三对风洞盲测的开盲结果**，"
              "其余全部是对已有数据的复算、拆解、治理与理论加固。")

    # ── 三 ─────────────────────────────────────────────
    h1(doc, "三、G1 风洞盲测：三对开盲与回退规则记分卡")
    para(doc, "G1 是 30 天盲测协议：封存预测先于试验、开盲后裁决不改。12-22 三对全部开盲，"
              "结果与裁决如下（数据标签：**真实**风洞实测对**代理**封存预测，机组直径 1.1 m）。")
    table(doc, [
        ["试验对", "湍流", "实测增益 pp", "主模型预测 pp", "其他封存模型 pp", "95% 区间 pp", "协议裁决"],
        ["37/42", "高", "**−2.30**", "−0.95", "+0.53，+6.38", "[−3.12, −1.19]", "HOLD"],
        ["29/34", "中", "**+4.64**", "+13.42", "+3.76，+2.83", "[+4.16, +5.08]", "NO-GO"],
        ["52/57", "高", "**−2.91**", "+0.13", "+4.63，−3.20", "[−4.29, −1.46]", "HOLD"],
    ])
    para(doc, "表中实测增益的协议定义、区间与裁决规则见 EVID-2026-008 §4.1；裁决在开盲前锁定，"
              "本卡不翻案。NO-GO 针对的是“幅值能不能推广”，不是“决定对不对”。", size=10.0)
    h2(doc, "3.1　回退规则的真实战绩")
    bullet(doc, "**锁定规则（都说赚过死区才偏）**：3/3 选对，平均实得 **+1.55 pp**；"
                "只信主模型 2/3、+0.58 pp；一律对风 2/3、0；H5 分歧退回 2/3、0；"
                "一律偏航与任一说赚都是 1/3、−0.19 pp。")
    bullet(doc, "**死区有用且不敏感**：52/57 主模型只说 +0.13 pp，没有 1 pp 死区就会偏航、"
                "实亏 2.91 pp；δ 在 0 至 2.8 pp 之间取值不改变任何一对的决定；"
                "封存模型任取两个，决定也一样——阈值和模型都不是挑出来的。")
    bullet(doc, "**两条锁定规则互相打架**：H5 会在 29/34 上退回，白丢 4.64 pp。"
                "下一轮封存前必须二选一，建议保留“都说赚”、去掉 H5。")
    bullet(doc, "**模型错在系统性高估**：三对里上游偏航后的功率都比预测多跌 8.7–9.0 pp"
                "（折成 cos 幂次，实测 2.10–2.24，单机查表只给 1.33–1.43）；"
                "37/42 的幅值误差只有 1.35 pp，是上游偏航项与下游基线项抵消的假象，不代表模型准。")
    bullet(doc, "**样本量定理（EVID-2026-013 §g1_sample_size_note）**：3 对最多支撑 75% 置信，"
                "90% 至少 9 对，97% 约需 30 对——1 月扩样本按 **≥9 对**设计。")
    bullet(doc, "**不能说**：“回退规则已被证明有效”（独立工况只有 2 个，随机猜 3 次全对概率 1/8）；"
                "29/34 关联已发表文献（WES 5, 647, 2020），对外披露前要评估暴露风险。")

    # ── 四 ─────────────────────────────────────────────
    h1(doc, "四、控制对照：从“5.8% 不显著”到 10×120 公平对照")
    para(doc, "**先修口径（EVID-2026-009，代理）**：10-22 轮“RL 低 5.8%”的旧检验把样本数"
              "多算了一倍——18 场其实是 9 条独立风各配 2 个初始桨距，同一条风不能算两次，"
              "p=0.284 应改为 **0.496**，这一轮 RL 是名义领先、不是落后；11-05 两轮接管 C/Y "
              "则确实显著（p=0.0001 / 0.010）。奖励函数错配经干预验证不是主因（两臂 × 3 流共训练 "
              "98,304 步，0/3 流改善）；恒定风下整定 PI 111 kW、RL 299 kW，说明 PI 只在恒定风"
              "天然强；**最大嫌疑是 PI 从未被调过**——这直接导出了公平对比的预注册。")
    para(doc, "**公平对比执行（EVID-2026-010，代理）**：预注册网格整定 PI（kp=1.0, ki=0.32），"
              "10 个独立主种子（1001–1010，不再从 42 派生）× 120 条互不相同的风（平稳/慢变/阵风"
              "各 40 条，128 步长），验证集选点后冻结再开测试。结果：RL 515.14 kW 对整定 PI "
              "686.09 kW，低 **24.92%**，95% 区间 [−37.76%, −10.96%]（[−259.1, −75.2] kW），"
              "p=0.0098，10 个种子里 9 个 RL 更好；按风族分解 stationary −159 kW（p=0.014）、"
              "ramp −185 kW（p=0.012）、gust −169 kW（p=0.012）。")
    figure(doc, FIG1, 6.3,
           "图 1：10 种子 × 120 风公平对照（代理口径）。左：四臂 RMSE；中：逐种子配对差；"
           "右：按风族 Holm 校正。图片来源：campaign_figures.py（EVID-2026-010）。")
    h2(doc, "4.1　敏感性与判据裁决")
    bullet(doc, "敏感性共 6 组：1 组基准 nominal + 4 组有效参数扰动 + 1 组近空对照 yaw_exp 1.5"
                "（偏航指令固定为 0，实质等价于 nominal）。有效扰动里 wake_loss 0.06/0.18、"
                "pitch_decay 0.26 都显著，但 **pitch_decay=0.17 时 95% 区间跨 0（p=0.1055，7/10 种子）**。")
    bullet(doc, "**S1–S3 全部未触发（any_trigger: false）**：S1 整定 PI 均值 686.09 > RL 515.14，"
                "不成立；即使在简化模拟对象上 RL 优势也**不是对象形式稳健的**，"
                "所以“受行政冻结强制放弃 RL”的旧裁决废止后，综合结论仍然不变——"
                "**项目主创新继续锁定 G1 回退规则，RL 保持为次要/候选贡献**。")
    bullet(doc, "**S4 行政条款移除是事后偏离**：原 S4_no_written_unfreeze_by_2027_01_31 在看到 "
                "10×120 结果之后才移除，原因是 12-23 负责人废止 ADR-2026-007 冻结令；"
                "删前删后的判定对比已写进卡片，不是悄悄改预注册。")
    bullet(doc, "**不能说**：“RL 优于传统控制器”（对手只是同一代理上整定过的 PI）；"
                "“RL 稳健优于 PI”（pitch_decay=0.17 跨 0）；“RL 不如 PI”（S1 没触发）。"
                "被控对象是 coupled_integration_mock 简化准静态程序，非 PINN、非 CFD、非风洞，"
                "`physical_validation: false`。")
    para(doc, "**口径提醒**：本卡统计全部由脚本从已入库指标只读复算，未新训练；"
              "人工审稿人与领域签字栏仍为空，合并代码不等于领域签字，签字前仅限组内查看。")

    # ── 五 ─────────────────────────────────────────────
    h1(doc, "五、mock 与 FLORIS：此前所有 RL 数字离参考后端有多远")
    para(doc, "过去所有 RL/代理数字都跑在仓库简化模拟程序 coupled_integration_mock 上，"
              "但没有人量化过它离开源参考后端 FLORIS 4.6.6 有多远。EVID-2026-014 把这个"
              "缺口摆上了台面（数据标签：**代理**，无实测风场数据）。")
    h2(doc, "5.1　农场功率缺口：平均 +91.12%")
    bullet(doc, "5 个风速（yaw 0、TI 10%，**mock 取自身最优转速、桨距 0——对 mock 最有利的口径**）："
                "7 m/s 1602.0 对 3063.2 kW（+91.3%）、8 m/s 2461.7 对 4761.5（+91.0%）、"
                "8.5 m/s 2987.4 对 5691.4（+90.5%）、9 m/s 3565.0 对 6805.0（+90.9%）、"
                "10 m/s 4911.9 对 9432.0（+92.0%），平均绝对缺口 **+91.12%**。")
    bullet(doc, "环境 rollout 口径（default.yaml、两组同参、零动作、seed 42、10 步）下缺口方向相反："
                "PPO 冒烟 mock 725.25 对 FLORIS 1961.41 kW（**−63.0%**），MADDPG 冒烟 mock "
                "2859.66 对 FLORIS 2446.47 kW（**+16.9%**）。缺口幅度随运行口径在 −63% 到 +91% "
                "之间摆动，但都指向同一件事：**mock 与 FLORIS 不是同一套物理**。")
    figure(doc, FIG2, 5.8,
           "图 2：mock 与 FLORIS 4.6.6 农场功率对比（yaw 0、TI 10%，mock 取自身最优转速）。"
           "图片来源：report_20261225_figs.py 读取 EVID-2026-014 复算 JSON 生成。")
    h2(doc, "5.2　后端本身的正面结果")
    bullet(doc, "**oracle 回归**：5 个风速点，后端读数与封存参考最大差 **0.004468 kW ≤ 0.011 kW "
                "容差，通过**（7 m/s 农场 1176.83、200.87、224.29 kW 逐机一致）。")
    bullet(doc, "**跨栈一致性**：3 个工况（9 m/s yaw 0、9 m/s T01 偏航 −30°、DOE row0）在 "
                "MOCK/FLORIS/Plant 三条栈上功率差 **0 W**、盘面有效风速差 **0 m/s**——"
                "yaw 与停机损失都经同一套有效风速口径折算，无双实现。")
    bullet(doc, "**偏航方向检查**：T01 偏航 −30° @ 9 m/s，农场 +88.19 kW（**+2.47%**）："
                "P1 让电 −577.9 kW、P2 回收 +512.03 kW、P3 +154.05 kW，符合 GCH 偏航增益口径"
                "（P1/P2 参考 485.21/1151.63 kW）。")
    bullet(doc, "**对论文的意义**：所有基于 mock 的结论（EVID-006、EVID-009、EVID-010）在换对象后"
                "结论未知；下一步用 FLORIS 后端跑 MADDPG/PPO 对照（yaw_only 环境与合并 "
                "floris_plant_quasi_static_yaw_only 进 envs/__init__.py 待评审），"
                "EVID-2026-010 的结论要在 FLORIS 上复跑后才能写进论文。")

    # ── 六 ─────────────────────────────────────────────
    h1(doc, "六、共形回退规则的理论核：什么时候信模型、什么时候退")
    para(doc, "G1 记分卡给了回退规则实战战绩，EVID-2026-013 给它补上数学保证："
              "共形预测输出带覆盖保证的下置信界 L，只有 L 超过死区 δ 才允许偏航，"
              "否则回退 0°。全部在代理口径上（FLORIS GCH/TurbOPark 模型与风洞代理决策表，"
              "无实测风场数据），标准库实现 + 20 项测试已进库。")
    figure(doc, FIG3, 6.3,
           "图 3：共形回退理论核摘要。左：五组覆盖率对 90% 名义线；右：11 条测试流的点估计与"
           "下置信界对死区 δ=1 pp（绿=放行，红=回退）。图片来源：report_20261225_figs.py "
           "读取 EVID-2026-013 复算 JSON 生成。")
    h2(doc, "6.1　三个实验的结论")
    bullet(doc, "**A 模型形态误差**（GCH 预测对 TurbOPark 真值，校准 76 条）：q=565.79 kW；"
                "ID 覆盖 16/20=0.80（对 0.90 的单侧 p=0.133，**不能断言不达标**）、"
                "OOD 10/12=0.833（p=0.341）；平均宽度 1131.58 kW。分布检验按风聚类后 "
                "cal 对 ID 的 p=0.319、对 OOD 的 p=0.319——**行级 p=0.017 是把同流多行当独立样本"
                "造成的假显著，只引聚类口径**。特征漂移：wd 对 ID p=0.053、ti 对 OOD p=0.023"
                "（OOD 被标记，12 条全部回退）。")
    bullet(doc, "**B 数据驱动代理**（官方 train 来流隔一取一做校准，fit 36 / cal 40，只依赖 flow "
                "编号、不看结果）：ridge q=3888.21 kW（ID 覆盖 0.95、OOD 0.917）、"
                "GBR q=5303.37 kW（ID 1.00、OOD 0.917）；平均宽度 7776 / 10607 kW，"
                "**远大于全场景峰值收益 882 kW——覆盖率虚高但区间没有决策价值**；"
                "OOD 漂移门 p=0.0275 / 0.00158，12 条全回退。")
    bullet(doc, "**C 第三方交叉核对**：MAPIE 1.6.0 官方接口在 GBR 口径下与我们的实现"
                "q 差 **0.000 kW**、上下界与点值差全部 0.0——实现没有自欺。")
    h2(doc, "6.2　决策规则与样本量")
    bullet(doc, "**规则**：L = min(ĝ_GCH, ĝ_TP) − q > δ 才偏航，δ=1.0 pp；校准 22 流、测试 11 流，"
                "q=**0.285 pp**。结果：下置信界 **11/11 全覆盖**；2 条预测收益明显为正的流"
                "（+2.70、+4.25 pp）放行，9 条预测为 0 的流按死区回退；**共形与点规则的假信都是 0**；"
                "校准对测试的漂移 p=0.573。")
    bullet(doc, "**诚实的阴性结论**：A 的 ID 覆盖 0.80 与名义差 p=0.133，证据不足以断言不达标；"
                "数据驱动代理的区间虚高；GCH 模型形态误差（q≈566，宽度≈1132）明显小于"
                "数据驱动代理（q≈3888/5303）——风洞物理经验排序上 GCH 更好，与前轮结论方向一致。")
    bullet(doc, "**接 G1 计划**：样本量定理 α ≥ 1/(n+1) 给出 3 对 75% / ≥9 对 90% / ≈30 对 97%，"
                "与第三节的扩样本设计是同一条曲线。两卡目前是草稿状态，待人工复核签字。")

    # ── 七 ─────────────────────────────────────────────
    h1(doc, "七、CFD 偏差拆解与论文 Table 1/DOI 核实")
    para(doc, "**EVID-2026-011（真实数据经代理后处理，physical_validation: false 不变）**：")
    bullet(doc, "分母换成 NREL 5 MW 参考的 485.21 kN（FLORIS 4.6.6 单机复算 486.157 kW 口径一致），"
                "单机推力 SST k-ω 387.96 kN（−20.04%）、Realizable k-ε 378.66 kN（−21.96%）。")
    bullet(doc, "机械功率差 −9.80% / −12.21% = 推力偏低（−20%）与盘面有效风速偏高"
                "（+12.81% / +12.49%）相乘抵消后的净额——**“偏差在变小”不等于“模型更准”**。")
    bullet(doc, "功率合成式恒等核验（power_W = T·u_disk）逐点残差 **0.0 W**；"
                "阻塞比 10.82%、FLORIS 反解 8.03 / 7.94 m/s 对 9 m/s 来流只作诊断，不作结论。")
    bullet(doc, "ASME V&V 10/20 批处理程序本机闭环：7 例真实算例输入、断点续跑、"
                "GCI 栅格收敛、acceptance.json 收尾（验收阈值的文献出处待核，"
                "原引 WES 6/616 §2.1.5 未查到），"
                "本机无 Fluent/OpenFOAM，**待工作站设 FLUENT_EXE 后核时**。")
    para(doc, "**EVID-2026-012（真实，已发表文献核对）**：DOI 10.5194/wes-11-4005-2026 页面与"
              "wes-11-4005-2026-t01.xlsx 逐格一致——D_OMEGA_REL=0.002、D_Q=0.005 N·m、"
              "额定 46 W / 0.517 N·m / 850 rpm、功率合成式与 12 项不确定度同预登记值全部相符；"
              "XLSX 已按 README 规则入库并镜像；G1 数据门 I1 唯一缺项 units_and_calibration "
              "转 PASS，遗留标记清单归零。")

    # ── 八 ─────────────────────────────────────────────
    h1(doc, "八、门禁与治理升级（PR #42、#45）")
    bullet(doc, "**冻结令废止**：ADR-2026-007 于 12-23 由项目总负责人决定废止，"
                "MADDPG、实验目录与 twin_viz 恢复活动，管理方式改为硬门禁（见 PR #45）。")
    bullet(doc, "**fail-closed 四件套**：根目录白名单；禁绝对路径/越界路径/断链 symlink；"
                "禁隐藏与双向控制字符并覆盖 csv/txt/html（57/46/15 份逐行核过）；"
                "Office 签名 + 镜像 + SHA256SUMS 单源核验——**门禁宁可误杀、绝不静默通过**。")
    bullet(doc, "**CI 上线**：.github/workflows/ci.yml 的「Repository contracts」在每个 PR 上"
                "自动跑 repo_quality 全套检查，本窗口 #45、#46 均通过；"
                "Default-FAIL 台账 11 项全部用真实 run id 关闭。")
    bullet(doc, "**测试扩容**：测试套件 30 → **58 项全部 OK**（8 项按环境缺依赖跳过），"
                "新增 G1 记分卡 28 项、共形回退 20 项、FLORIS 后端 8 项等，全部 stdlib 发现、"
                "外部库一律 skipUnless。")
    bullet(doc, "**杂项收口**：Issue #18 关闭路径与残留分支处置核验；TestMatrix.xlsx 等"
                "临时交付物入库到 materials/孙承泽/20261219_G1数据保管/raw/ 并带镜像；"
                "截断的旧报告恢复、HANDOFF.md 退役为 HANDOFF_NEXT.md。")

    # ── 九 ─────────────────────────────────────────────
    h1(doc, "九、对照申报书七项硬指标")
    table(doc, [
        ["申报书硬指标", "现状（2026-12-25）", "依据与边界"],
        ["尾流预测误差 ≤ 5%",
         "**仍不能写**",
         "工程模型互比 −9.32%～+16.62%（EVID-007）；3 对风洞盲测给出方向与区间但无高保真留出；"
         "模型误差本身被证明不可忽略（8.7–9.0 pp 系统性高估）"],
        ["较纯数据驱动模型提升 5% 以上",
         "**有条件、未达成**",
         "R1 12 条撤回后须与 LF/仿射校准/同特征 SF 并排比较（T-LJF-02 正对照排队中），"
         "窗口内无新增比较"],
        ["全场发电量提升 5%–10%",
         "**不能写**",
         "离线模拟 +22.11%（前轮口径）与风洞实测 +4.64 pp 且高估 8.78 pp；"
         "29/34 的 NO-GO 裁决就是对“幅值推广”的否决"],
        ["风机尾流场波动率降低 15%",
         "**未测**",
         "本窗口无波动率相关实验；1 月起用 FLORIS 后端设计"],
        ["建立 200 条以上高保真样本库",
         "**不能写**",
         "仍是 108 组工程模型工况；7 例 CFD 待批处理跑、盲测扩样本（≥9 对）计划在途"],
        ["软件著作权 1 项",
         "**无进展**",
         "本窗口无软著相关动作"],
        ["发表核心期刊论文 1 篇",
         "**方法章多两块料，成稿仍 0**",
         "G1 记分卡与共形理论核可进方法章；RL 对照可作附录素材；中文初稿框架计划 2027-01"],
    ], widths_cm=[4.2, 3.6, 8.6])

    # ── 十 ─────────────────────────────────────────────
    h1(doc, "十、口径更正与停用清单")
    para(doc, "以下旧说法自本窗口起停用或降级，组内对外表述以右列为准。")
    table(doc, [
        ["旧说法 / 旧数字", "处置", "新口径与依据"],
        ["CFD 单机功率差 −4.4% / −7.0%",
         "**停用**",
         "机械功率差 −9.80% / −12.21%（EVID-011）；旧数字是电力/机械混比，已作废"],
        ["“RL 低 5.8%”、p=0.284",
         "**停用**",
         "18 场实为 9 条独立风，p=0.496；且对手是从未整定的 PI（EVID-009）"],
        ["默认 PI（kp=1.5, ki=0.08）当基线",
         "**停用**",
         "公平基线 = 预注册网格整定 PI（kp=1.0, ki=0.32）（EVID-010）"],
        ["“回退规则已被证明有效”",
         "**不能说**",
         "3 对、独立工况 2 个、1/8 随机命中；下一轮 ≥9 对起步（EVID-008/013）"],
        ["“mock 结果 ≈ 物理结论”",
         "**不能说**",
         "mock 对 FLORIS 平均缺口 +91.12%、环境口径 −63%～+91%（EVID-014）；"
         "全部 RL 数字仅代理，physical_validation: false"],
        ["行级 KS p=0.017 当分布漂移证据",
         "**降级**",
         "按风聚类后 p=0.319，不显著；只引聚类口径（EVID-013 实验 A）"],
        ["“RL 稳健优于 PI”",
         "**不能说**",
         "pitch_decay=0.17 时区间跨 0（p=0.1055）；对象只是简化模拟程序（EVID-010）"],
        ["进度三口径 58% / 43.3% / 40%",
         "**本轮不更新**",
         "维持上一版（12-21）口径，待 1 月按里程碑统一重估"],
    ], widths_cm=[4.6, 2.4, 9.4])

    # ── 十一 ────────────────────────────────────────────
    h1(doc, "十一、下一步建议")
    h2(doc, "近期（12 月下旬—2027 年 1 月初）")
    bullet(doc, "EVID-009/010/013/014 四张卡完成人工复核与领域签字（合并代码 ≠ 签字）；"
                "EVID-010 签字前仅限组内查看。")
    bullet(doc, "用 FLORIS 4.6.6 后端复跑 RL 对照（EVID-010 结论的换对象检验）；"
                "yaw_only 环境与 floris_plant_quasi_static_yaw_only 合并进 envs 待评审后落地。")
    bullet(doc, "G1 扩样本按 **≥9 对**设计（90% 置信的最低要求），下轮封存前先解决"
                "“都说赚”与 H5 两条规则二选一。")
    bullet(doc, "12-19 撤回的重做实验与 T-LJF-02 正对照排队（厉今飞方向）。")
    h2(doc, "2027 年 1 月")
    bullet(doc, "ASME 7 例在工作站跑（FLUENT_EXE 环境变量），GCI 与 acceptance.json "
                "先把验收阈值的文献出处核清（原引 WES 6/616 §2.1.5 未查到）。")
    bullet(doc, "中文论文初稿框架；DeepXDE 多保真评估；对照七项硬指标逐条复评一次。")
    h2(doc, "2027 年 2 月")
    bullet(doc, "定稿图表与软著（目前仍无实质进展）；波动率指标的 FLORIS 实验设计。")

    # ── 核对提示 ────────────────────────────────────────
    h1(doc, "定稿前核对提示（给队友：写对外材料时照抄这里的数字与标签）")
    bullet(doc, "**10×120（代理）**：RL 515.14 kW vs 整定 PI 686.09 kW、−24.92%、"
                "p=0.0098、95% [−37.76%, −10.96%]、9/10 种子；S1–S3 未触发；"
                "pitch_decay=0.17 跨 0。")
    bullet(doc, "**G1 三对（真实风洞）**：实测 −2.30 / +4.64 / −2.91 pp，"
                "主模型预测 −0.95 / +13.42 / +0.13，裁决 HOLD / NO-GO / HOLD；"
                "锁定规则 3/3、+1.55 pp；δ 在 0–2.8 pp 不敏感；上游偏航高估 8.7–9.0 pp。")
    bullet(doc, "**CFD（真实数据经代理）**：387.96 / 378.66 kN 对 485.21 kN → −20.04% / −21.96%；"
                "机械功率 −9.80% / −12.21%；盘面 +12.81% / +12.49%；恒等 0.0 W；阻塞比 10.82%。")
    bullet(doc, "**mock/FLORIS（代理）**：平均缺口 +91.12%；oracle 0.004468 kW ≤ 0.011；"
                "偏航 +88.19 kW / +2.47%；跨栈 0 W / 0 m/s；环境 smoke −63.0% / +16.9%。")
    bullet(doc, "**共形（代理）**：q=0.285 pp、δ=1.0 pp、放行 2/11、回退 9/11、假信 0、"
                "下界覆盖 11/11；MAPIE 差 0.000 kW；ridge/GBR 宽度 7776/10607 kW 虚高；"
                "3 对 75%、≥9 对 90%、≈30 对 97%。")
    bullet(doc, "**Table 1（真实）**：D_OMEGA_REL=0.002、D_Q=0.005 N·m、"
                "DOI 10.5194/wes-11-4005-2026、额定 46 W / 0.517 N·m / 850 rpm。")
    bullet(doc, "**四条底线**：口径与边界同句给出；凡代理不写物理结论；停用旧口径不复发；"
                "数字只从证据卡与复算 JSON 抄，不从记忆里抄。")

    # ── 附录 ────────────────────────────────────────────
    h1(doc, "附录：本窗口证据卡台账")
    table(doc, [
        ["证据卡", "一句话主张", "数据标签", "状态"],
        ["EVID-2026-008 G1 盲测回退规则记分卡",
         "三对开盲 HOLD/NO-GO/HOLD；锁定规则 3/3、+1.55 pp；28 项自动复算进门禁",
         "真实（风洞）对代理", "待复核（独立签字未做）"],
        ["EVID-2026-009 RL 对 PI 病因拆解与预注册",
         "旧“5.8%/p=0.284”作废（9 条独立风 p=0.496）；PI 从未整定是最大嫌疑",
         "代理", "归因完成；对比由 010 执行"],
        ["EVID-2026-010 10 种子 × 120 风公平对照",
         "RL 对整定 PI −24.92%（p=0.0098，9/10）；S1–S3 未触发；敏感性跨 0 一例",
         "代理（合成标签）", "统计闭环；领域签字栏为空"],
        ["EVID-2026-011 CFD 偏差拆解与 ASME 批处理",
         "推力 −20.04%/−21.96%、机械功率 −9.80%/−12.21%（抵消口径）；7 例批处理程序",
         "真实数据经代理后处理", "本机闭环；Fluent 算例待工作站"],
        ["EVID-2026-012 Table 1 与 DOI 复核",
         "D_OMEGA_REL=0.002、D_Q=0.005 N·m、功率式与 12 项不确定度逐格一致",
         "真实（已发表文献）", "已复核；XLSX 入库带镜像"],
        ["EVID-2026-013 共形回退理论核",
         "q=0.285 pp、δ=1.0 pp、放行 2/11、假信 0；与 MAPIE 差 0.000 kW",
         "代理", "草稿，待人工复核签字"],
        ["EVID-2026-014 FLORIS 4.6.6 后端与 mock 缺口",
         "oracle 0.004468 kW 通过；mock 农场平均缺口 +91.12%；跨栈 0 W",
         "代理", "草稿，待人工复核签字"],
    ], widths_cm=[4.4, 6.6, 3.0, 3.0])

    # ── 参考 ────────────────────────────────────────────
    h1(doc, "参考链接与复算入口")
    bullet(doc, "证据台账：docs/evidence/README.md（EVID-2026-008 至 014 与 2026-12-22 审计包）")
    bullet(doc, "上一版汇报：docs/project/2026-12-21_风电场尾流协同控制_近期进展同步（真正可读版）.docx")
    bullet(doc, "开源对接清单：docs/research/2026-12-24_开源资源对接_短板补齐进展.md")
    bullet(doc, "复算脚本：g1_blind_r2_recompute.py、rl_vs_pi_attribution.py、"
                "run_10x120_campaign.py、conformal_fallback_demo.py、"
                "floris_backend_check.py、report_20261225_figs.py（均在 docs/research/scripts/）")
    bullet(doc, "门禁与 CI：ci/repo_quality.py；.github/workflows/ci.yml")
    bullet(doc, "仓库：https://github.com/sunccchengze/FENGDIAN_2026")

    doc.core_properties.title = "风电场尾流协同控制项目近期进展同步（第二轮）"
    doc.core_properties.author = "孙承泽"
    doc.core_properties.comments = "时间范围 2026-12-22 至 2026-12-25；数字全部来自 EVID-2026-008~014"
    return doc


def main() -> None:
    doc = build()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(OUT))
    print("wrote", OUT.relative_to(ROOT), OUT.stat().st_size, "B")


if __name__ == "__main__":
    main()
