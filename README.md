# 风电流场智能感知与智能调控 · 项目仓库

> 西安交通大学 · 国家重点领域大学生创新训练项目《融合数据-物理驱动的风电流场智能感知与智能调控研究》（2026.04–2027.06）
> 导师：李良星 副教授

**这个仓库是什么**：一个小组把"用 Fluent 算流场 → 训 PINN 代理模型 → 跑多智能体优化控制 → 在可视化界面里看结果"这条链真正搭起来的全部过程记录，包括代码、数据、交付件、决策和踩过的坑。

---

## 一句话现状（2026-12-25）

> **G1 风洞盲测三对全部开盲：模型幅值不准（2 个 HOLD、1 个 NO-GO），但开盲前锁定的回退规则 3 次都选对。主创新定为“什么时候信模型、什么时候退回安全动作”。物理精度仍未建立。**
>
> **2026-12-24 增量（均已签署）**：回退规则有了**共形预测理论核**——纯标准库实现与 MAPIE 1.6.0 同数据区间端点差 0 kW、样本量定律给出“G1 三对最高 75% 置信、90% 需 ≥9 对”（[EVID-2026-013](docs/evidence/EVID-2026-013_共形预测回退规则理论升级.md)）；控制栈有了 **FLORIS 4.6.6 后端**——权威 oracle 15 点回归最大差 0.004468 kW、mock 同工况缺口 +91.12%（方向不固定）（[EVID-2026-014](docs/evidence/EVID-2026-014_FLORIS后端Plant与mock缺口量化.md)）。开源资源对接清单见 [`docs/research/2026-12-24_开源资源对接_短板补齐进展.md`](docs/research/2026-12-24_开源资源对接_短板补齐进展.md)。
>
> **2026-12-25 增量（PR #48 已合并入 `main`，已签署）**：共形回退升级到 v2——局部自适应在分布内把 B 组均宽 7776→5310 kW，但陌生工况覆盖塌到 0.50，必须与在线漂移鞅闸门联动；鞅在 32 步短流上未告警，是证据不足而非无漂移（[`EVID-2026-015`](docs/evidence/EVID-2026-015_共形回退v2_局部自适应与在线漂移闸门.md)）；FLORIS 4.6.6 公平重跑管线与 rliable 统计冒烟跑通，正式 10×120 训练仍卡环境（[`EVID-2026-016`](docs/evidence/EVID-2026-016_FLORIS重跑管线与RL统计.md)）；偏航指数 p 贝叶斯标定骨架在合成数据恢复真值（[`EVID-2026-017`](docs/evidence/EVID-2026-017_偏航p贝叶斯标定骨架.md)，示意）；ASME 网格审计加固五项检查（[`EVID-2026-018`](docs/evidence/EVID-2026-018_ASME三档GCI审计加固.md)）。论文底座（图件规格、参考文献 30 行四级核验、数据质量标签模板、Round 3 预注册 ≥9 对/目标 12 对/去 H5）与统一台账见 [`docs/research/paper_v0/`](docs/research/paper_v0/) 与 [`docs/project/2026-12-25_统一待办台账.md`](docs/project/2026-12-25_统一待办台账.md)；快照两棵大网格树（367 文件、约 9.0M 行）已移出 git，Release 登记仍未完成。

五个模块都能跑、能对上接口、能演示；但作为训练标签的高保真流场还不够准（CFD 网格解析不了串列尾流，且 2026-11-15 过期包的盘面取样口径已被判否，见 [`EVID-2026-006`](docs/evidence/EVID-2026-006_盘面取样双法复核.md)），所以所有精度类结论**只能叫"合成标签下的工程近似"**，不能叫物理验证。

**状态速览（写材料/对外说话前先看这五条）**：

| 事项 | 状态 | 落点 |
|---|---|---|
| **R1 六条口径撤回（R-1..R-6）** | ✅ 内部底稿固化、**不送签**；对外一律改用「发现了新的X/更好在Y」演进表述，绝不说原申报书错 | [`docs/project/2026-12-19_申报书变更申请草稿_六条口径撤回.md`](docs/project/2026-12-19_申报书变更申请草稿_六条口径撤回.md) + [`docs/defense/2026-12-19_答辩口径_较申报书演进框架.md`](docs/defense/2026-12-19_答辩口径_较申报书演进框架.md) |
| **ADR-2026-007 冻结令（已废止）** | 2026-12-23 **已废止全部冻结条款**（`FREEZES = ()`），改为硬质量门禁（禁绝对路径/断链 symlink、禁隐藏/双向控制字符）+ 固定人工复核签字窗口；既有统计口径更正与禁止过度宣称红线保留 | [`docs/decisions/ADR-2026-007_冻结令_MADDPG与twin_viz.md`](docs/decisions/ADR-2026-007_冻结令_MADDPG与twin_viz.md) |
| **py_wake `ti_consumed: false`** | ⚠ 限制：site TI 三档场功率**完全不变**（TI 不进模型）——跨 TI 对照必须走 wake 模型参数/显式 TI 通道，禁止拿 site TI 当结论 | [`materials/袁夫达/20261219_G1同开关对照/T-YFD-01_GCH同开关对照与pywake_TI核查报告.md`](materials/袁夫达/20261219_G1同开关对照/T-YFD-01_GCH同开关对照与pywake_TI核查报告.md) |
| **G1 风洞盲测** | ✅ 数据门 I1 已 **PASS**（单位与标定已对照论文正文及 Table 1 原表 `wes-11-4005-2026-t01.xlsx` 逐格核实：`D_OMEGA_REL=0.002`、`D_Q=0.005 N·m`）。三对已开盲：37/42 **HOLD**、29/34 **NO-GO**、52/57 **HOLD**；裁决针对幅值，不翻案。锁定的回退规则 3/3 选对，但只有 2 个独立工况。原始 `.nc` **永不入 Git，不用 LFS**；封存件注明 FLORIS 4.7 不含名为 GCH 的模型，不得称为 GCH 结果。 | [`EVID-2026-008`](docs/evidence/EVID-2026-008_G1盲测_回退规则决策记分卡.md) + [`三对合拢审计`](docs/audits/2026_12_20_g1_r2_3pair_summary.md) + [`g1_data_gate.json`](materials/袁夫达/20261219_G1模型/g1_data_gate.json) |
| **快照外置、统一台账与投稿倒排** | 两棵大网格树已移出 git（367 文件，原位留零字节标记）；Release 打包登记、历史瘦身评审、Round 3 预注册签字均未完成，全部登记在统一台账，未完成前不得宣称外置闭环；中文核心投稿门禁 2027-03-31（主攻《太阳能学报》）见台账 §5 | [`docs/project/2026-12-25_统一待办台账.md`](docs/project/2026-12-25_统一待办台账.md) |

**当前主线：五人清零验收清单**（[`docs/audits/2026-12-17_全量清零验收清单.md`](docs/audits/2026-12-17_全量清零验收清单.md)，Default-FAIL、逐项证据）与统一台账的投稿倒排并行（新增门禁与签字事项登记在统一台账，其余待办仍以 [`docs/project/WORKLIST.md`](docs/project/WORKLIST.md) 为准）；答辩材料按 [`ADR-2026-006`](docs/decisions/ADR-2026-006-统一基准间距3D与主线口径.md) 转为存档参考。统一基准间距：**3D = 378 m**（全项目所有 Fluent/FLORIS/PINN/图件一律同口径）。

---

## 🚪 新接手？按这个顺序读，40 分钟

| 分钟 | 读什么 | 得到什么 |
|---|---|---|
| 0–5 | 本页 | 项目是什么、现在在哪 |
| 5–15 | [`docs/defense/2026-10-24_项目记忆与现存问题.md`](docs/defense/2026-10-24_项目记忆与现存问题.md) | **真问题在哪、哪些数字说出去会出事**（每条都标了可靠度，含一节"我可能错在哪"） |
| 15–25 | [`docs/project/TIMELINE.md`](docs/project/TIMELINE.md) | 什么时候发生了什么（注意：**项目起点 2026-03 不在 git 里**） |
| 25–35 | [`docs/project/WORKLIST.md`](docs/project/WORKLIST.md) | 谁该干什么、卡在哪、过期几天 |
| 35–40 | [`HANDOFF_NEXT.md`](HANDOFF_NEXT.md) | 技术红线、九条交付门槛、怎么跟这位用户协作 |

**三条导航铁律**：时间 → `TIMELINE`；待办 → `WORKLIST`；技术现状与红线 → `HANDOFF_NEXT`。其余文档都是这三者的分区明细，**不要把它们当入口**。

> ⚠ **本仓文档多且互相重叠，且有不少是历史版本。** 读任何一份之前，先看 [`docs/ARCHIVE.md`](docs/ARCHIVE.md) 确认它是不是已被取代。

---

## 🧠 动手前先调技能库（给 AI Agent 的提醒，每次都要记得）

`skills/` 里有 **12 个项目专用技能**（2026-12-17 从 `my-17-skills-complete.zip` 安装，完整 17 件套 zip 已归档到 [`materials/孙承泽/学习计划与Agent准则/`](materials/孙承泽/README.md)，sha256 `50d7c7513a51d62674df72d710770ed525829ea82ed26f79b7cc720215900a83`；它是**唯一含 5 个未装技能的源归档**，不得删除）。**接到非平凡任务，先点将再干活，不要裸写**：

| 类别 | 技能 | 什么时候调 |
|---|---|---|
| 科研·CFD 审计 | `skills/energy-cfd-vvuq-auditor` | 碰 Fluent/CFD/网格/GCI/湍流模型/残差/取样口径 → 先过 VVUQ 闸门再下结论 |
| 科研·AI 审计 | `skills/sciml-surrogate-auditor` | 碰 PINN/代理模型/DRL/显著性/OOD/Break-even → 先过 SciML 闸门 |
| 科研·选题选刊 | `skills/energy-research-ideator` | 拆稿、选刊、实验矩阵、创新点、进度评估 |
| 科研·写作 | `skills/latex-paper-composer` | 写论文、大纲、摘要、LaTeX/Overleaf、引用溯源 |
| 科研·配图 | `skills/nature-fig-forge` | 科研配图、图注、矢量图、SciencePlots/Paul Tol |
| 科研·去 AI 味 | `skills/academic-slop-buster` | 润色、去 AI 味、模拟审稿、修稿 rebuttal |
| 出谋划策·**总路由** | `skills/skill-commander` | **任何非平凡任务的第一入口**：扫描全库点将、带协同技能开工 |
| 出谋划策·战略 | `skills/rational-strategy-architect` | 重大决策、复杂策划、认知纠偏、长期战略对齐 |
| 出谋划策·风控 | `skills/premortem-redteam` | 计划/方案上线前的事前验尸、红队、风险审计 |
| 出谋划策·多视角 | `skills/get-more-perspectives` | 决策两难时开 5 人专家团投票出裁决 |
| 出谋划策·野心 | `skills/delusional-prompting` | 把普通需求改写成高野心、硬边界、实证验收的提示词 |
| 出谋划策·元技能 | `skills/skill-architect` | 设计、重构、压力测试技能本身时 |

三条规矩：① **数字只认 `docs/evidence/` 与 `materials/README.md` §5**，技能是方法流程，**不是事实来源**；② 只装了科研与出谋划策两类共 12 个，歌词/金句/朋友圈/X 长文/内容选题 5 个创作类未装，需要时从上述 zip 取；③ 技能正文不进汇报与证据链，只按其流程干活。

---

## 目录地图

| 目录 | 是什么 | 状态 |
|---|---|---|
| [`docs/`](docs/README.md) | 研究过程、决策、会议、证据、审计、论文底座（`research/paper_v0/`） | 持续维护 |
| [`materials/`](materials/README.md) | **按人归档**的五人交付件与材料（含答辩素材） | 持续维护 |
| [`optimization_control/`](optimization_control/WORK_INDEX.md) | 优化控制：代理模型、PPO、MADDPG、准静态风场环境、**以及 PINN 的集成实验与训练记录**；共形回退（`trust/`）、评估统计（`evaluation/`）、偏航标定（`calibration/`） | 可用 |
| [`viz/`](viz/README.md) | 科研可视化平台（15 页科研台） | 正常维护（历史封板见 `viz/FROZEN.md`） |
| [`twin/`](twin/README.md) | AEOLUS TWIN 数字孪生（3D 大屏，支持 1×3 / 3×3 切换） | 正常维护（原冻结令已于 2026-12-23 废止） |
| [`tools/`](tools/README.md) | 维护脚本：出图、镜像同步、打包 | 持续维护 |
| [`ci/`](ci/README.md) | 仓库门禁：根目录白名单、symlink 检查、文本控制字符卫生、坏文件、死链、镜像、校验清单、大文件 | 每个 PR 必过 |
| `skills/` | 外部技能参考资料 + **12 个项目专用技能**（见下方"动手前先调技能库"） | **不是事实来源** |
| [`tests/`](tests/) | 门禁、G1 数据门、GCI 工具、共形 v2/RL 统计/偏航标定与证据卡数字的回归测试；只用标准库 | 随门禁一起跑 |

**每个模块的可信度不一样**，别一概而论：

- `optimization_control/` 有完整的实验记录与测试指标 → 可信度最高
- `materials/` 是队友交付的原件，**未经本项目复核前不能当结论**
- `viz/` 静态站于 2026-08-19 按 v1.3-final 封板（视觉/功能不再改版，站内数字是那个时点的口径）；2026-12-23 废止的是仓库写入冻结令，目录本身仍可维护（见 `viz/FROZEN.md`）
- `skills/` 是参考资料，**任何数字都不能从它引用**

---

## 五个人，一条链

| 成员 | 模块 | 交付物落点 |
|---|---|---|
| **厉今飞** | 项目负责人 · PINN 与 AI | `materials/厉今飞/` |
| **田铭雨** | Fluent CFD 仿真 | `materials/田铭雨/` |
| **袁夫达** | 建模与数据（NREL-5MW、FLORIS 数据生成） | `materials/袁夫达/` |
| **洪祖名** | 优化控制（代理模型、PPO、MADDPG） | `materials/洪祖名/` + `optimization_control/` |
| **孙承泽** | 可视化与数字孪生、项目集成、材料与答辩 | `materials/孙承泽/` + `viz/` + `twin/` |

分工口径以申请书封面与各人自述为准，见 [`ADR-2026-002`](docs/decisions/ADR-2026-002-五人分工表以申请书与成员自述为准.md)。

---

## 现在能拿出来的东西 / 拿不出来的东西

这张表是本仓库最重要的东西。**写材料、做答辩、对外说话，一律以它为准。**

| 能力 | 现状 | 能说吗 |
|---|---|---|
| Fluent 三机串列仿真流程 | 跑通，1,055,511 单元，两套湍流模型交叉核对 | ✅ 能说 |
| CFD **单机**功率 | 机械功率比 FLORIS 的 NREL-5MW 参考低 9.80%（k-ω）/ 12.21%（k-ε）。旧口径 −4.4% / −7.0% 是拿机械功率比电功率，**停用** | ⚠ 只能说“同量级”，必须带口径 |
| CFD **单机**推力 | SST k-ω 推力 387.96 kN（−20.04%）、Realizable k-ε 378.66 kN（−21.96%），分母为 NREL 参考表 `485.21 kN`（另 FLORIS 4.6.6 单机为 `486.157 kN`）；交付 `power_W = T·u_disk` 定义式恒等核验残差 0.0 W（非独立物理验证），−9.80% 是 −20.04% 推力与 SST k-ω **+12.81%** 盘面速度抵消、−12.21% 是 −21.96% 推力与 Realizable k-ε **+12.49%** 盘面速度抵消；阻塞比 10.82% 与 FLORIS 反解 U_eff 8.03/7.94 m/s 仅作诊断线索（[`EVID-2026-011`](docs/evidence/EVID-2026-011_CFD功率推力偏差量化拆解与ASME批处理程序.md)） | ❌ **不能说**“可信”或已过 V&V |
| CFD **串列**干扰量 | 盘面平均/剖面的**取样口径不可靠**，两种汇总互相矛盾（[`EVID-2026-003`](docs/evidence/EVID-2026-003_三机串列CFD数据可用性核查.md) §4.1.1）；2026-11-15 过期包同病（[`EVID-2026-006`](docs/evidence/EVID-2026-006_盘面取样双法复核.md)：648 点双积分离散 <2%，但采样层 40–45% 出界、探针 77.6% 完全相同） | ❌ **不能说** |
| PINN 12 输入接口改造 | 完成，六项结构自检通过 | ✅ 能说 |
| PINN 训练 | **已训 120 epoch**，测试集 MAE 4%–5% | ⚠ 只能带"合成标签"说 |
| PINN 物理精度 | `physical_validation: false` | ❌ **不能说** |
| 优化控制链路 | 跑通，相对初始策略 +58.5% | ✅ 能说 |
| 控制与传统 PI 的公平对照 | **仅在仓库内置简化准静态模拟程序 `coupled_integration_mock` 上**跑通 10 独立种子 × 120 风（非 PINN、非 CFD、非风洞；对手为 `tune_baselines()` **预注册网格整定**的 PI `kp=1.0, ki=0.32` / P `kp=3.0`；指标为功率跟踪 **RMSE，越低越好**）：RL 515.14 vs 整定 PI 686.09 kW，在该简化模拟对象上跟踪误差低 170.96 kW（**−24.92%**），按 10 种子配对 `p_seed = 0.009766`、双因素重抽样 95% CI [−259.07, −75.20] kW、**9/10 种子 RL 更好**（仅 seed 1003 PI 更好 +102.44 kW；严禁把 120 条风当独立样本引用按风 p 值）。S1–S3 未触发、已移除 S4 硬编码开关并记入偏离记录；敏感性为 1 组基准 + 4 组有效扰动 + 1 组近空对照 `yaw_1.5`，其中 `pitch_decay=0.17` CI 跨 0（p=0.1055）；人工审稿人/签字栏仍为空（[`EVID-2026-010`](docs/evidence/EVID-2026-010_10种子120风公平对照与放弃RL判据裁决.md)） | ⚠ 只能表述为「在这个简化模拟对象（`coupled_integration_mock`）上，跟踪误差低了 24.92%」，**不得**宣称“RL 优于传统控制器”或推广到真实风场 |
| 控制对象 FLORIS 4.6.6 后端 | PPO/MADDPG 两套栈均可注入 FLORIS 后端（`yaw_only` 边界）：权威 oracle 15 点回归最大差 **0.004468 kW**、两栈同工况 0 W 同数、10 步冒烟全有限；**mock 缺口量化：同工况 +91.12%（5 风速最优口径）、PPO 单机 −63.02%、MADDPG 三机 +16.88%，方向不固定 −63%~+91%**（[`EVID-2026-014`](docs/evidence/EVID-2026-014_FLORIS后端Plant与mock缺口量化.md)，**已签署**） | ⚠ 能说“控制回路已具备与权威基线一致的 FLORIS 后端”；❌ **不能说“控制已在 FLORIS 上完成复核”**（EVID-2026-010 的 10×120 仍在 mock 上），yaw_only 后端下的变桨/转速收益一律不能说 |
| FLORIS 4.6.6 公平重跑与统计口径 | 管线就绪并冒烟通过：版本守卫、TI−15% 的 40 例 DOE 设计（未运行）、rliable 同口径统计（存档口径 PoI(table_TP>greedy)=0.509、PoI(surrogate>greedy)=0.451，如实打平）；10×120 训练本身卡环境未跑（[`EVID-2026-016`](docs/evidence/EVID-2026-016_FLORIS重跑管线与RL统计.md)，**已签署**） | ⚠ 能说“管线就绪、统计口径已对齐”；❌ **不能说**已在 FLORIS 上完成 RL vs PI 公平对照，EVID-2026-010 的 mock 数字禁止迁移入论文 |
| 回退规则选对偏航动作 | 风洞 3 对 3/3，平均实得 +1.55 pp，一律对风为 0；自动复算 28/28 PASS（[`EVID-2026-008_独立复算.json`](docs/evidence/EVID-2026-008_独立复算.json)）；Table 1 原表 `wes-11-4005-2026-t01.xlsx` 与 DOI 已逐项核实（[`EVID-2026-012`](docs/evidence/EVID-2026-012_论文Table1引用快照与DOI复核.md)） | ⚠ 必须同句带“3 对、2 个独立工况、1.1 m 风洞模型机组” |
| 回退规则理论核（共形预测） | 纯标准库 split conformal 实现与 **MAPIE 1.6.0 同数据区间端点差 0 kW**；样本量定律 α ≥ 1/(n+1) ⇒ 90% 区间 ≥9 对、**G1 三对最高 75% 置信**；33 来流决策表共形下界 11/11 覆盖、假信任 0；OOD 漂移两道闸回退 12/12、ID 不误报；阴性结果同报（A 组 ID 覆盖 0.80 二项 p=0.133；B 组学习代理区间宽 7776/10607 kW 覆盖系虚高）（[`EVID-2026-013`](docs/evidence/EVID-2026-013_共形预测回退规则理论升级.md)，**已签署**） | ⚠ 只能说“回退规则有了分布无关理论核与可复算实现”，必须同句带“代理层、已签署、三对盲测最高 75% 置信” |
| 回退规则 v2（局部自适应 + 在线漂移闸门） | 同数据对照：LACP 在 ID test 把 B 组均宽 7776→5310 kW（−32%）且覆盖达标，但 OOD 覆盖从 0.92 塌到 0.50；决策级与 v1 打平（信任 2/11、假信 0）；Ville 鞅闸门在 32 步 ID+OOD 流上未告警（合成持续漂移的报警延迟实测 32 步）（[`EVID-2026-015`](docs/evidence/EVID-2026-015_共形回退v2_局部自适应与在线漂移闸门.md)，**已签署**） | ⚠ 只能说“分布内可压宽、分布外必须联动闸门”并双报 ID/OOD；❌ **不能**单独启用局部自适应，也不能拿短流未告警当“无漂移”的证据 |
| 偏航指数 p 贝叶斯标定 | 骨架完成：合成数据恢复真值 p=2.7（主档 τ=0.05，90%CI 盖住、PPC 居中）；τ 过松时 δ 吸收 cos^p 形状致不可辨识，该失败情形已如实登记（[`EVID-2026-017`](docs/evidence/EVID-2026-017_偏航p贝叶斯标定骨架.md)，示意，**已签署**） | ⚠ 只能说“标定框架已验证可恢复”；❌ **不能**把合成后验数字当真实标定结论，报 p 必须三档 τ 同报 |
| ASME 三档 GCI 审计 | 计算器与批处理验收逻辑已加固五项检查（加密比地板、振荡/发散阻断、渐近比、等比退化陷阱、阶匹配与多档均阶），协议网格 1.5/3.3/7.3M；真实三档网格 Fluent 数据仍等工作站（[`EVID-2026-018`](docs/evidence/EVID-2026-018_ASME三档GCI审计加固.md)，**已签署**） | ⚠ 能说“审计规矩与程序就绪”；❌ **不能说**网格无关性已验证 |
| 数字孪生界面演示 | 七步流程可跑，可切换 1×3 / 3×3 | ✅ 能说 |
| 实时控制 / 毫秒级 | 只是界面内单次求解亚秒级 | ❌ **不能说** |

---

## 仓库规矩（不遵守会被门禁拦下）

1. **提交前跑门禁**：`python3 ci/repo_quality.py --base origin/main`，必须 0 error。`main` 只接受 PR；根目录不收新文件，禁止绝对路径/越界/断链 symlink 与隐藏/双向控制字符，默认的 “Add files via upload” 提交信息会被拒；原 `ADR-2026-007` 冻结令已于 2026-12-23 废止，改为人工复核签字窗口把关。
2. **Office / PDF 一律带 `.md` 镜像**：放好文件后跑 `python3 tools/markitdown_sync.py`。
3. **交付包只留解压件**：zip 逐文件核对 sha256 后删除，zip 本体的 sha 记进对应 README。
4. **超过 50 MiB 的文件不进 git**：走 GitHub Release，按 [`ADR-2026-003`](docs/decisions/) 的大文件口径，并在清单里登记。
5. **个人材料按内容主责归档**到 `materials/<姓名>/`，不按谁上传的归档。
6. **数字只有一个权威来源**：写进材料前先查 [`docs/evidence/`](docs/evidence/README.md) 和 [`materials/README.md`](materials/README.md) §5。

完整规则见 [`CONTRIBUTING.md`](CONTRIBUTING.md) 与 [`materials/README.md`](materials/README.md) §2。

---

## 数据口径（四个标签，用错会出事）

| 标签 | 含义 | 能不能当结论 |
|---|---|---|
| **真实** | 有明确离线计算、来源或实验记录 | 可以，但要带条件 |
| **代理** | 简化模型或浏览器端推算（FLORIS、PINN 输出都属此类） | 只能当近似 |
| **演示** | 界面展示用的确定性数据 | 不能当场站值 |
| **示意** | 几何、构图、概念表达 | 不能当测量 |

**本项目当前没有一条"实测"级别的风场数据。** 所有功率与尾流结论的最上游都是 FLORIS（工程尾流模型），再往上一层的 Fluent 结果尚未达到可用精度。

**`twin/` 历史审查基线（2026-12-20）**：`96ade25`（分支 `arena/c0d54a97-fengdian-2026`，基线 `3538813`）。
Node v22.22.3；`twin` 自检 **277/0**（3×3）、**274/0**（`TWIN_LAYOUT=1x3`）；`oxlint` **0 警告 0 错误**；`vite build` 通过。
16 条审查的逐条处置与证据见 `twin/ACCEPTANCE_TWIN_V2.md`，八张验收截图见 `twin/docs/evidence_v2/`。
**没有实测数据这一条没有变**：截图里的功率仍是浏览器端 GCH 代理模型输出，`physical_validation: false`。

**强制标注规则（2026-12-17 起）**：`materials/` 下所有交付/移交文件必须在文件名或文内显式带
`真实` / `代理` / `演示` / `示意` 标签（按上表口径），无标签文件在验收清单中默认 FAIL。

---

## 已知的坑（后来者最容易踩的六个）

1. **本仓库是浅克隆**。`.git/shallow` 存在时，`git log --follow` 和 `git blame` 会给出**错误答案**。查历史用 `gh api repos/sunccchengze/FENGDIAN_2026/commits?path=<文件>`。
2. **`main` 在 2026-10-24 被整仓覆盖上传过**（`f2a6f4f` 是单根提交）。旧历史已用 tag `archive-main-before-2026-10-24-rewrite`（→ `cb6ec84`，401 个提交）固定，取旧文件走这个 tag，不要指望 `git log` 能找到。
3. **同一个模型，交付包和使用记录可能分开在两个目录**。判断"某件事做没做"，不能只看交付目录，要去下游找有没有人跑过。
4. **文档会自我加固**。写在文档里的数字，读三遍就像真的了。**每个关键数字都要能追到原始文件**。
5. **`viz/figures_nature/` 是 3×3 旧口径，已于 2026-12-17 整体封存**（+24.04%/+67.26% 旧数字，见 `viz/figures_nature/QUARANTINE.md`），不得进入 1×3 展示或论文。
6. **多个 README 里抄着同一组数字**，改的时候容易漏。数字只认权威来源。

---

## 现在做什么

**主线：五人清零验收清单**（[`docs/audits/2026-12-17_全量清零验收清单.md`](docs/audits/2026-12-17_全量清零验收清单.md)）——田铭雨（采样/网格/60 工况）、袁夫达（DOE + 零泄漏划分）、厉今飞（多保真训练与基线）、洪祖名（数字复核与显著性）、孙承泽（素材清洗与答辩图件），全部 Default-FAIL、逐项凭证据转✅。门禁 `python3 ci/repo_quality.py` 必须 0 error / 0 warning。

**R1（院士 Round 01）已全量执行并通过自检（2026-12-19，报告 [`docs/audits/2026-12-19_R1完整自检报告.md`](docs/audits/2026-12-19_R1完整自检报告.md)）**：总台账 [`docs/audits/2026-12-19_R1落实总台账.md`](docs/audits/2026-12-19_R1落实总台账.md)；**Round 2 四件套在全部闸门前不发**（准入条件见 [`docs/project/2026-12-19_Round2四件套准入与预备.md`](docs/project/2026-12-19_Round2四件套准入与预备.md)）。30 天 G1 盲测流程与 GO/HOLD/NO-GO 硬闸门见 [`docs/audits/2026-12-19_G1三十天盲测总流程与GO-HOLD-NOGO硬闸门.md`](docs/audits/2026-12-19_G1三十天盲测总流程与GO-HOLD-NOGO硬闸门.md)——**开盲前严禁改门槛**。

答辩（2026-10-24，14 页 / 7 分钟）已完成，大纲与素材转为存档参考；物理瓶颈不变——**CFD 网格与取样口径**，它仍是整条链上唯一的物理卡点。

**2026-12-22 / 12-23 四战线升级与治理更新**：① `coupled_integration_mock` 简化模拟对象 10×120 公平对照与敏感性（1 基准 + 4 有效扰动 + `yaw_1.5` 近空对照）已完成并移除 S4 硬编码开关（EVID-2026-010，待人工复核签字）；② CFD 偏差同口径拆解（k-ω +12.81% / k-ε +12.49% 区分，`485.21` vs `486.157 kN` 分列）+ 7 次 ASME V&V 批处理脚本（EVID-2026-011，`tools/asme_vv_batch.{py,bat,sh}`）；③ EVID-2026-008 自动复算 + Table 1/DOI 复核（EVID-2026-012）+ 全仓遗留标记机读清单；④ 废止 `ADR-2026-007` 冻结令并上线 symlink 与控制字符硬门禁、两阶段自动自查与 Default-FAIL 台账。一键核验：`python3 tools/recompute_evid008.py && python3 tools/audit_pending_markers.py && python3 ci/repo_quality.py --base origin/main && python3 -m unittest discover -s tests`。

**2026-12-24 开源对接批次（两张证据卡均已签署）**：① MAPIE 共形回退理论核——`optimization_control/trust/conformal_fallback.py` + `docs/research/scripts/conformal_fallback_demo.py`（EVID-2026-013）；② wfcrl-env 模式 FLORIS 4.6.6 后端——`optimization_control/environments/floris_quasi_static_plant.py` + `configs/floris_gch_466.yaml` + `docs/research/scripts/floris_backend_check.py`（EVID-2026-014）。其余资源（OpenWindSCADA/OpenOA/ROSCO/OFF/WindGym/DeepXDE/AMR-Wind）排队与分工见 [`docs/research/2026-12-24_开源资源对接_短板补齐进展.md`](docs/research/2026-12-24_开源资源对接_短板补齐进展.md)。追加核验：`python3 docs/research/scripts/conformal_fallback_demo.py && python3 docs/research/scripts/floris_backend_check.py`。

**2026-12-25 L3 总攻与合并（PR #48，merge commit `96a1cb9`）**：共形 v2 / FLORIS 重跑管线 / 偏航 p 骨架 / GCI 加固四张新卡（EVID-2026-015～018，均已签署）、论文 v0 底座（图件规格 7 主图位/8 数据键、参考文献 30 行四级核验、数据质量标签模板、Round 3 预注册封存清单）、统一台账（误引永久剔除、快照两棵大网格树已移出 git、全部签字清单）；main 的 Repository quality 绿灯已覆盖合并提交。当前硬门禁倒排：2027-01-15 快照 Release 登记收尾、01-20 图件在科研环境渲染、01-31 三档真实网格数据回填、03-31 中文核心投稿（主攻《太阳能学报》）；逐项状态、阻塞与签字栏在 [`docs/project/2026-12-25_统一待办台账.md`](docs/project/2026-12-25_统一待办台账.md)，未完成前不得宣称闭环。追加核验：`python3 docs/research/scripts/conformal_v2_benchmark.py && python3 docs/research/scripts/floris466_rerun_pipeline.py && python3 docs/research/scripts/yaw_p_bayes_run.py && python3 docs/research/scripts/gci_calculator.py --selftest`。
search/scripts/gci_calculator.py --selftest`。
