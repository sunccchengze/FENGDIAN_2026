# 风电流场智能感知与智能调控 · 项目仓库

> 西安交通大学 · 国家重点领域大学生创新训练项目《融合数据-物理驱动的风电流场智能感知与智能调控研究》（2026.04–2027.06）
> 导师：李良星 副教授

**这个仓库是什么**：一个小组把"用 Fluent 算流场 → 训 PINN 代理模型 → 跑多智能体优化控制 → 在可视化界面里看结果"这条链真正搭起来的全部过程记录，包括代码、数据、交付件、决策和踩过的坑。

---

## 一句话现状（2026-12-19）

> **院士 R1 五人清单已全量执行并过自检；六条对外口径撤回、两条开发线冻结；G1 数据门 7 项待补、开盲四道闸已就绪。物理精度仍未建立。**

五个模块都能跑、能对上接口、能演示；但作为训练标签的高保真流场还不够准（CFD 网格解析不了串列尾流，且 2026-11-15 过期包的盘面取样口径已被判否，见 [`EVID-2026-006`](docs/evidence/EVID-2026-006_盘面取样双法复核.md)），所以所有精度类结论**只能叫"合成标签下的工程近似"**，不能叫物理验证。

**2026-12-19 · R1 状态速览（写材料/对外说话前先看这四条）**：

| 事项 | 状态 | 落点 |
|---|---|---|
| **R1 六条口径撤回（R-1..R-6）** | ✅ 内部底稿固化、**不送签**；对外一律改用「发现了新的X/更好在Y」演进表述，绝不说原申报书错 | [`docs/project/2026-12-19_申报书变更申请草稿_六条口径撤回.md`](docs/project/2026-12-19_申报书变更申请草稿_六条口径撤回.md) + [`docs/defense/2026-12-19_答辩口径_较申报书演进框架.md`](docs/defense/2026-12-19_答辩口径_较申报书演进框架.md) |
| **ADR-2026-007 冻结令** | ✅ MADDPG/闭环 RL 调参与 `twin/`、`viz/` 新功能**即日冻结**（89 个实验目录已清点归档，解冻条件在案） | [`docs/decisions/ADR-2026-007_冻结令_MADDPG与twin_viz.md`](docs/decisions/ADR-2026-007_冻结令_MADDPG与twin_viz.md) |
| **py_wake `ti_consumed: false`** | ⚠️ 限制：site TI 三档场功率**完全不变**（TI 不进模型）——跨 TI 对照必须走 wake 模型参数/显式 TI 通道，禁止拿 site TI 当结论 | [`materials/袁夫达/20261219_G1同开关对照/T-YFD-01_GCH同开关对照与pywake_TI核查报告.md`](materials/袁夫达/20261219_G1同开关对照/T-YFD-01_GCH同开关对照与pywake_TI核查报告.md) |
| **G1 数据门（30 天盲测）** | ⚠️ 当前证据合并后曲线/几何/TI/偏航/稳态窗/不确定度证据已登记；I1 仍 **FAIL**（单位与标定证据缺失），因此禁止开盲。Phase 2 仅为独立单机 LUT 驱动的 FLORIS 预测；封存 JSON 明示 FLORIS 4.7 不含名为 GCH 的模型，不应误称为 GCH 结果。稳态规则 `t >= 5.0 s`、最小分块 `>=30 s` 已锁定；原始 37/42 标签仍隔离（**永不入 Git，不用 LFS**）。TI 显式输入并作敏感性检查。 | [`materials/袁夫达/20261219_G1模型/g1_data_gate.json`](materials/袁夫达/20261219_G1模型/g1_data_gate.json) + [`materials/袁夫达/20261219_G1模型/G1_封存预测前协议与来源记录.md`](materials/袁夫达/20261219_G1模型/G1_封存预测前协议与来源记录.md) + [`materials/孙承泽/20261219_G1数据保管/g1_unblind.py`](materials/孙承泽/20261219_G1数据保管/g1_unblind.py) |

**当前主线：五人清零验收清单**（[`docs/audits/2026-12-17_全量清零验收清单.md`](docs/audits/2026-12-17_全量清零验收清单.md)，Default-FAIL、逐项证据）；答辩材料按 [`ADR-2026-006`](docs/decisions/ADR-2026-006-统一基准间距3D与主线口径.md) 转为存档参考。统一基准间距：**3D = 378 m**（全项目所有 Fluent/FLORIS/PINN/图件一律同口径）。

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

> ⚠️ **本仓文档多且互相重叠，且有不少是历史版本。** 读任何一份之前，先看 [`docs/ARCHIVE.md`](docs/ARCHIVE.md) 确认它是不是已被取代。

---

## 🧠 动手前先调技能库（给 AI Agent 的提醒，每次都要记得）

`skills/` 里有 **12 个项目专用技能**（2026-12-17 从 `my-17-skills-complete.zip` 安装，完整 17 件套 zip 留在仓库根目录，sha256 `50d7c7513a51d62674df72d710770ed525829ea82ed26f79b7cc720215900a83`——按仓库规矩 3 交付 zip 核对后应删除，此处作为**唯一含 5 个未装技能的源归档**特批保留，删前须先把那 5 个创作类技能另行落档）。**接到非平凡任务，先点将再干活，不要裸写**：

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

三条规矩：① **数字只认 `docs/evidence/` 与 `materials/README.md` §5**，技能是方法流程，**不是事实来源**；② 只装了科研与出谋划策两类共 12 个，歌词/金句/朋友圈/X 长文/内容选题 5 个创作类未装，需要时从根目录 zip 取；③ 技能正文不进汇报与证据链，只按其流程干活。

---

## 目录地图

| 目录 | 是什么 | 状态 |
|---|---|---|
| [`docs/`](docs/README.md) | 研究过程、决策、会议、证据、审计 | 持续维护 |
| [`materials/`](materials/README.md) | **按人归档**的五人交付件与材料（含答辩素材） | 持续维护 |
| [`optimization_control/`](optimization_control/WORK_INDEX.md) | 优化控制：代理模型、PPO、MADDPG、准静态风场环境、**以及 PINN 的集成实验与训练记录** | 可用 |
| [`viz/`](viz/README.md) | 科研可视化平台（15 页科研台） | **封板**，只修 bug |
| [`twin/`](twin/README.md) | AEOLUS TWIN 数字孪生（3D 大屏，支持 1×3 / 3×3 切换） | 暂停 |
| [`tools/`](tools/README.md) | 维护脚本：出图、镜像同步、打包 | 持续维护 |
| [`ci/`](ci/repo_quality.py) | 仓库门禁：死链、镜像、校验清单、大文件 | 每次提交跑 |
| `skills/` | 外部技能参考资料 + **12 个项目专用技能**（见下方"动手前先调技能库"） | **不是事实来源** |
| `image-search/` | 早期视觉参考图 | 一次性素材 |

**每个模块的可信度不一样**，别一概而论：

- `optimization_control/` 有完整的实验记录与测试指标 → 可信度最高
- `materials/` 是队友交付的原件，**未经本项目复核前不能当结论**
- `viz/` 封板于 2026-08-19，里面的数字是那个时点的口径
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
| CFD **单机**功率与推力 | 对 FLORIS 同配置差 −4.4% / −7.0% | ✅ 能说 |
| CFD **串列**干扰量 | 盘面平均/剖面的**取样口径不可靠**，两种汇总互相矛盾（[`EVID-2026-003`](docs/evidence/EVID-2026-003_三机串列CFD数据可用性核查.md) §4.1.1）；2026-11-15 过期包同病（[`EVID-2026-006`](docs/evidence/EVID-2026-006_盘面取样双法复核.md)：648 点双积分离散 <2%，但采样层 40–45% 出界、探针 77.6% 完全相同） | ❌ **不能说** |
| PINN 12 输入接口改造 | 完成，六项结构自检通过 | ✅ 能说 |
| PINN 训练 | **已训 120 epoch**，测试集 MAE 4%–5% | ⚠️ 只能带"合成标签"说 |
| PINN 物理精度 | `physical_validation: false` | ❌ **不能说** |
| 优化控制链路 | 跑通，相对初始策略 +58.5% | ✅ 能说 |
| 控制优于传统 PI | 均值低 5.8%，**未达统计显著**，三条流中一条反向 | ❌ 不能说"优于" |
| 数字孪生界面演示 | 七步流程可跑，可切换 1×3 / 3×3 | ✅ 能说 |
| 实时控制 / 毫秒级 | 只是界面内单次求解亚秒级 | ❌ **不能说** |

---

## 仓库规矩（不遵守会被门禁拦下）

1. **提交前跑门禁**：`python3 ci/repo_quality.py`，必须 0 error。它会查死链、检查 Office 文件有没有 Markdown 镜像、校验 `SHA256SUMS.txt`、拦超大文件。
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

**审查提交（2026-12-20）**：`96ade25`（分支 `arena/c0d54a97-fengdian-2026`，基线 `3538813`）。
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
