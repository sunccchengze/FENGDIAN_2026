#!/usr/bin/env python3
"""Enumerate every 待算/待补/待核/未复核 marker into machine-closeable items or minimal handoffs.

Reads the live repository, classifies each marker occurrence by whether this workspace
can close it (with the command that closes it) or whether it requires human authorization,
compute time, or external data (with the minimal single-command/signature handoff).
Writes docs/audits/2026-12-22_遗留标记机读清单.{json,md}. shortcut: NONE.
"""
from __future__ import annotations

import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "evidence" / "2026-12-22_audit"
PAT = re.compile(r"(待算|待补|待核|未复核|待签|待批|未验)")
SKIP = (".git/", "viz/_archive/", "materials/孙承泽/自学白皮书/")

# Classification: (category, closure_command_or_handoff, owner, evidence)
RULES = [
    ("EVID-2026-008_G1盲测_回退规则决策记分卡.md", "CLOSED_BY_AUTOMATED_RECOMPUTE", "python3 tools/recompute_evid008.py", "孙承泽", "EVID-2026-008_独立复算.json: 28/28 PASS"),
    ("EVID-2026-010_10种子120风公平对照与放弃RL判据裁决.md", "HANDOFF_SIGNATURE", "由洪祖名/厉今飞换机人工复核并填写签字栏（合并代码不等于领域签字）", "洪祖名/厉今飞", "EVID-2026-010 §8"),
    ("EVID-2026-011_CFD功率推力偏差量化拆解与ASME批处理程序.md", "HANDOFF_SIGNATURE", "工作站 Fluent 实算补全 + 田铭雨人工复核签字栏", "田铭雨", "EVID-2026-011 §5"),
    ("G1_D01_数据门通过与封存证据包.md", "HANDOFF_SIGNATURE", "§七导师确认列已取消（2026-12-25）；封存预测与开盲报告已在库", "孙承泽/袁夫达/厉今飞", "g1_prediction_sealed.json + G1_R2_开盲报告_*.json"),
    ("T-TMY-04_十五次核时排账单.md", "HANDOFF_COMPUTE", "set FLUENT_EXE=... && tools\\asme_vv_batch.bat", "田铭雨", "tools/asme_vv_batch.py 7 例断点续跑+验收门（本机 selftest PASS）"),
    ("2026-12-19_申报书变更申请草稿_六条口径撤回.md", "CLOSED_BY_DECISION", "无需签字：用户 2026-12-19 裁定不走正式变更（R1 台账 L5）", "孙承泽", "内部底稿降级"),
    ("2026-12-17_论文写作现状.md", "HANDOFF_COMPUTE", "set FLUENT_EXE=... && tools\\asme_vv_batch.bat（RANS 账）", "田铭雨/孙承泽", "EVID-2026-011 已量化代理层；RANS 层待实算"),
    ("SPEED_MIDGRID_RESULTS.md", "FROZEN_ARCHIVE", "历史实验记录；数字不得外推引用", "洪祖名", "docs/decisions/ADR-2026-007（已废止冻结令，保留科学红线）"),
    ("2026-10-24_逐页制作规格_14页.md", "FROZEN_ARCHIVE", "历史答辩规格：按 EVID-2026-011 更新口径", "孙承泽", "2026-12-22 控制创新切换注记"),
    ("2026-10-24_制作大纲v3_主线版.md", "FROZEN_ARCHIVE", "历史答辩大纲：物理校验仍 false，不可回填", "孙承泽", "EVID-2026-011"),
    ("2026-10-24_初版大纲内容替换表.md", "FROZEN_ARCHIVE", "历史替换表：物理校验仍 false", "孙承泽", "EVID-2026-011"),
    ("2026-10-05_仓库整理与时间线主干.md", "FROZEN_ARCHIVE", "历史审计记录（含截图待补，2026-10 档）", "孙承泽", "不改历史档"),
    ("2026-10-22_全仓完整审计_问题清单.md", "FROZEN_ARCHIVE", "历史审计记录（AUD-14 提议待批准）", "孙承泽", "不改历史档"),
    ("2026-10-22_交付收取台账.md", "FROZEN_ARCHIVE", "历史台账（ADR-2026-003 待签字）", "孙承泽", "不改历史档"),
    ("docs/decisions/README.md", "HANDOFF_SIGNATURE", "签 ADR-2026-004 转公开与整包外发前置清单", "导师/孙承泽", "隐私与版权暴露面裁定"),
    ("2026-12-19_R1落实总台账.md", "HANDOFF_COMPUTE", "set FLUENT_EXE=... && tools\\asme_vv_batch.bat（L3/L4）", "田铭雨", "L3 核时/L4 补列；L1/L2/L7 见台账"),
    ("2026-12-17_全量清零验收清单.md", "HANDOFF_COMPUTE", "set FLUENT_EXE=... && tools\\asme_vv_batch.bat（袁 DOE Fluent 侧）", "田铭雨", "EVID-2026-011"),
    ("2026-10-11_风机控制与仿真技术研讨.md", "FROZEN_ARCHIVE", "历史会议记录", "—", "不改历史档"),
    ("TIMELINE.md", "HANDOFF_COMPUTE", "3 项：微信群截图 PNG 字节待补 / 交付阶段待数据训练 / 17 节时间戳", "孙承泽/厉今飞", "不可凭空补图"),
    ("EVID-2026-004_仿真建模数据交接核查.md", "HANDOFF_COMPUTE", "独立物理校验需 Fluent 或实测（physical_validation=false）", "田铭雨/孙承泽", "EVID-2026-011"),
    ("2026-12-17_工作汇报_全量清零批次.md", "FROZEN_ARCHIVE", "历史汇报：未验证项一律不写", "孙承泽", "历史汇报"),
    ("round45_软著材料清单与截图计划.md", "HANDOFF_SIGNATURE", "PINN 未验证不得作软著申报主体（需真实训练与许可）", "孙承泽/厉今飞", "TIMELINE §5 缺口 #1"),
    ("round44_演示界面_七步流程.md", "FROZEN_ARCHIVE", "设计红线：PINN 未验证不得进演示数字", "孙承泽", "已守红线"),
    ("数据准入卡_G1_DoubleWakes_TestMatrix.md", "HANDOFF_EXTERNAL", "风洞截面与阻塞比从 wes-11-4005-2026 §2.1/§3.6 补卡（35.6×13.84×3.84 m）", "孙承泽", "DOI 10.5194/wes-11-4005-2026 已复核"),
    ("20261007_optimization_handoff/", "FROZEN_ARCHIVE", "历史交接：真实精度未验收（历史档案）", "洪祖名", "docs/decisions/ADR-2026-007（已废止冻结令）"),
    ("20261217_三风机PINN项目快照/", "FROZEN_ARCHIVE", "历史快照：策略可靠性与真实精度尚未验收", "厉今飞", "历史快照不引用"),
    ("三台风机PINN模型交接与训练指南.md", "HANDOFF_COMPUTE", "待数据训练/准确性未验证：需真实工况数据+TF 环境", "厉今飞", "EVID-2026-010 同步结论：模型误差未建立"),
    ("20261025_仿真建模数据交接/", "FROZEN_ARCHIVE", "历史交接：随机划分≠外推、桨距维度未验证", "袁夫达", "不越边界引用"),
    ("review_at_engineering.md", "FROZEN_ARCHIVE", "历史设计审查：实现待核查，正式迁移对照未执行", "洪祖名", "历史审查档"),
    ("NREL_SPEED_TRANSFER_ENGINEERING_20261106.md", "FROZEN_ARCHIVE", "历史工程检查：正式迁移性能对照未执行", "洪祖名", "历史审查档"),
    ("NREL_SPEED_PERFORMANCE_REVIEW_20261106.md", "FROZEN_ARCHIVE", "历史审查：两假设不同，列为待核项", "洪祖名", "历史审查档"),
    ("FORECAST_SPEED_FORMAL_PROTOCOL.md", "FROZEN_ARCHIVE", "历史协议：36 份检查点预算上限说明", "洪祖名", "历史协议"),
    ("PITCH_ERROR_MEMORY_CANDIDATE.md", "HANDOFF_SIGNATURE", "拟议预算和验收待批准（ADR-2026-007 冻结令已于 2026-12-23 废止，改走正常 PR + 人工签字）", "洪祖名/导师", "ADR-2026-007 §5"),
    ("overleaf_elsarticle/README.md", "FROZEN_ARCHIVE", "写作纪律：结果章不写未验证数字（非遗留项）", "孙承泽", "纪律声明"),
    ("T-HZM-04", "HANDOFF_SIGNATURE", "实机约束 H2/H4/H6 待设备参数与运行规程", "洪祖名", "R1 台账 L7"),
    ("2026-10-22_中期答辩评估与突击方案.md", "FROZEN_ARCHIVE", "历史答辩计划：不含未验证断言", "孙承泽", "历史档"),
    ("2026-10-21_分支吸收与合并审计.md", "FROZEN_ARCHIVE", "历史审计：未验证/不能声称清单", "孙承泽", "历史档"),
    ("docs/08_合并评审_最终清单.md", "FROZEN_ARCHIVE", "历史合并评审：截图链路阻塞已由单元测试覆盖", "孙承泽", "历史档"),
    ("ADR-2026-007_冻结令_MADDPG与twin_viz.md", "CLOSED_BY_DECISION", "原冻结令已于 2026-12-23 废止，仅保留未验证前禁止过度宣称的科学红线", "孙承泽", "ADR-2026-007 §5"),
    ("twin/FROZEN.md", "CLOSED_BY_DECISION", "原 ADR-2026-007 冻结令已于 2026-12-23 废止，历史记录留档", "孙承泽", "ADR-2026-007 §5"),
    ("viz/README.md", "HANDOFF_EXTERNAL", "XGBoost 图源级佐证资产待补（viz 科研封板存档）", "孙承泽", "viz/README.md"),
    ("EVID-2026-012", "CLOSED_BY_TABLE1_AUDIT", "已归档 wes-11-4005-2026-t01.xlsx 并逐格证实 D_OMEGA_REL=0.002 与 D_Q=0.005 N·m", "孙承泽", "EVID-2026-012 + raw/wes-11-4005-2026-t01.xlsx"),
    ("HANDOFF_NEXT.md", "CLOSED_BY_TABLE1_AUDIT", "已归档 wes-11-4005-2026-t01.xlsx 并证实 D_Q=0.005 N·m", "孙承泽", "EVID-2026-012"),
    ("2026-12-22_DEFAULT_FAIL.md", "SELF_REFERENCE_AUDIT_LOG", "台账自身引用「待核/待签」字样的说明行，不是新待办", "—", "DEFAULT_FAIL"),
    ("2026-12-22_两阶段敌意审查.md", "SELF_REFERENCE_AUDIT_LOG", "自动自查记录引用「待核」字样的说明行，不是新待办", "—", "EVID-2026-012"),
    # --- 2026-12-25 归类补登（原 UNCLASSIFIED_HANDOFF 32 行，须人工归类后再生） ---
    ("EVID-2026-013_共形预测回退规则理论升级.md", "HANDOFF_SIGNATURE", "主责人与独立复核人填写签字栏（签流程与口径复核，非物理精度证明）", "孙承泽/独立复核人待定", "本卡签字栏 + 统一台账 §3"),
    ("EVID-2026-014_FLORIS后端Plant与mock缺口量化.md", "HANDOFF_SIGNATURE", "主责人与独立复核人填写签字栏（签流程与口径复核，非物理精度证明）", "孙承泽/独立复核人待定", "本卡签字栏 + 统一台账 §3"),
    ("EVID-2026-015_共形回退v2_局部自适应与在线漂移闸门.md", "HANDOFF_SIGNATURE", "与 013 一并填写签字栏；另需长流（SCADA级）回放标定鞅告警延迟", "孙承泽", "本卡后续动作 + 统一台账 §3"),
    ("EVID-2026-017_偏航p贝叶斯标定骨架.md", "HANDOFF_EXTERNAL", "核验 wes-2025-196 与 arXiv:2302.07334 的正式发表状态后升 B", "孙承泽", "本卡关联行 + references_checklist #18/#19"),
    ("references_checklist.md", "HANDOFF_EXTERNAL", "逐条核验卷期页码/版本后由 C 升 B（中文核心条目需知网核验真题录）", "孙承泽", "docs/research/paper_v0/references_checklist.md"),
    ("references_pdf/README.md", "HANDOFF_EXTERNAL", "原文 PDF 补入 references_pdf/ 并在本表登记（#24、高晓霞条目已补入存档）", "孙承泽", "docs/research/paper_v0/references_pdf/README.md + references_checklist.md 相关行"),
    ("flag_table_template.md", "SELF_REFERENCE_AUDIT_LOG", "模板定义的 flag 语义说明行（人工复核标记的定义），不是新待办", "孙承泽", "本模板 bit7 定义"),
    ("round3_preregistration.md", "HANDOFF_SIGNATURE", "采集/封存/开盲三角色责任人签字（签字栏现留空），签字后方可采集", "三角色责任人待确认", "Round 3 预注册清单 + 统一台账 §5"),
    ("2026-12-25_统一待办台账.md", "SELF_REFERENCE_AUDIT_LOG", "台账自身的状态说明行，不是新待办；各条目责任见 §3/§5 表", "孙承泽", "本台账 §3/§4"),
    ("2026-12-21_孙承泽_近期工作汇报", "FROZEN_ARCHIVE", "历史汇报记录：真机 GPU 截图与 LaTeX 回填以最新交付为准", "孙承泽", "历史汇报档，不改"),
    ("近期进展同步（真正可读版）", "FROZEN_ARCHIVE", "历史进展同步记录，后续状态以统一台账为准", "孙承泽", "2026-12-21 记录档"),
    ("近期进展同步（人话精修版）", "FROZEN_ARCHIVE", "历史进展同步记录，后续状态以统一台账为准", "孙承泽", "统一台账 §1/§5"),
    ("近期进展同步（工作记录二）", "FROZEN_ARCHIVE", "历史进展同步记录，后续状态以统一台账为准", "孙承泽", "统一台账 §1/§5"),
    ("近期进展同步（第二轮）", "FROZEN_ARCHIVE", "历史进展同步记录：验收阈值出处已由台账 §1 判定为误引剔除", "孙承泽", "统一台账 §1"),
    ("README.md", "CLOSED_BY_TABLE1_AUDIT", "已归档 wes-11-4005-2026-t01.xlsx 并证实 D_Q=0.005 N·m", "孙承泽", "EVID-2026-012"),
]

DEFAULT = ("UNCLASSIFIED_HANDOFF", "人工核签或外部数据；Default-FAIL 保持", "责任人见所在文件", "未用本机资源闭合")


def classify(rel: str):
    for needle, cat, action, owner, evidence in RULES:
        if needle in rel:
            return dict(category=cat, action=action, owner=owner, evidence=evidence)
    return dict(category=DEFAULT[0], action=DEFAULT[1], owner=DEFAULT[2], evidence=DEFAULT[3])


def main() -> int:
    items = []
    for p in sorted(ROOT.rglob("*.md")):
        rel = p.relative_to(ROOT).as_posix()
        if any(rel.startswith(s) for s in SKIP) or ".git" in rel or "2026-12-22_遗留标记机读清单" in rel:
            continue
        try:
            lines = p.read_text(encoding="utf-8").splitlines()
        except UnicodeDecodeError:
            continue
        for i, line in enumerate(lines, 1):
            tags = sorted(set(PAT.findall(line)))
            if not tags:
                continue
            c = classify(rel)
            items.append(dict(file=rel, line=i, markers=tags, text=line.strip()[:280], **c))
    summary = {}
    for it in items:
        summary[it["category"]] = summary.get(it["category"], 0) + 1
    report = dict(
        provenance="live scan of *.md in repository at 2026-12-23",
        total_marker_lines=len(items), by_category=summary,
        closeable_now=[i for i in items if i["category"].startswith(("CLOSED_", "SELF_REFERENCE_"))],
        handoffs=[i for i in items if not i["category"].startswith("CLOSED_")],
    )
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "2026-12-22_遗留标记机读清单.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    md = ["# 2026-12-23 · 全仓遗留标记机读清单（Default-FAIL 保持）", "",
          f"扫描 `*.md`（排除 `viz/_archive/` 与历史白皮书）：**{len(items)} 行含待算/待补/待核/未复核/待签/待批/未验**。", "",
          "| 类别 | 行数 | 闭合方式 |", "|---|---:|---|"]
    acts = {}
    for it in items:
        acts.setdefault(it["category"], it["action"])
    for cat, n in sorted(summary.items()):
        md.append(f"| `{cat}` | {n} | {acts[cat]} |")
    md += ["", "## 分文件逐行清单", "", "| 文件:行 | 标记 | 类别 | 闭合/交接动作 | 责任人 |", "|---|---|---|---|---|"]
    for it in items:
        md.append(f"| `{it['file']}:{it['line']}` | {','.join(it['markers'])} | `{it['category']}` | {it['action'].replace('|','/')} | {it['owner']} |")
    (OUT / "2026-12-22_遗留标记机读清单.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(json.dumps(dict(total=len(items), by_category=summary), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
