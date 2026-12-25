# 中文核心论文 v0 · 参考文献四级核验底座

> 状态：底座（待逐条核验签字）
> 目标期刊：《太阳能学报》（主攻）/《可再生能源》（保底）/《动力工程学报》（备选）
> 投稿门禁：30–50 条；中文核心 ≥10 条；全部条目升至 B 级以上方可投稿（见文末规则）

## 核验等级定义

| 等级 | 含义 | 可否入投稿稿 |
|---|---|---|
| A | 全文/附表原件在库并逐格核对（本仓 EVID 卡留痕） | 可以 |
| B | 仓内证据卡/代码已引用且口径核对过；或本轮已实际调阅原文页 | 可以 |
| C | 仅有题录（执行令/二次引用提供），细节未逐条核对 | 不可以，须升级 |
| D | 占位行（方向已定、条目未填） | 不可以，须填满并升级 |

未核验的题录细节（卷期页码、DOI）禁止凭记忆补写。本清单中 C 级条目的著录
以执行令原文为准；升级 B 级须附核验方式（全文页/官网目录页/库内卡号）与日期。

## 已入队条目

### 方法与统计（本文核心引用群）

| # | 条目 | 等级 | 核验依据/待办 |
|---|---|---|---|
| 1 | Celik et al., ASME J. Fluids Eng. 130, 078001 (2008) —— GCI 程序 | B | 仓内 GCI 协议与计算器已按此实现（docs/research/GCI网格收敛性验证协议.md） |
| 2 | ASME V&V 20, Standard for V&V in CFD and Heat Transfer | B | 三档 GCI 审计口径源于此标准；标准号与年代待终稿引注时复核版本 |
| 3 | Vovk, Gammerman & Shafer, Algorithmic Learning in a Random World, 2nd ed. (2022) | B | online-cp 上游文档引 ALRW2 §8/§11；本轮已调阅其鞅实现 |
| 4 | Lei et al., Distribution-Free Predictive Inference for Regression (JASA, 2018) —— LACP 谱系 | C | 待核：确认卷期页码后升 B |
| 5 | Romano, Patterson & Candès, Conformalized Quantile Regression (NeurIPS, 2019) —— CQR | C | 待核卷期页码 |
| 6 | Lei & Wasserman, Distribution-Free Prediction Bands for Non-Parametric Regression (JRSS-B, 2014) —— LWCP 谱系 | C | 待核 |
| 7 | Xu & Xie, Conformal Prediction Interval for Dynamic Time-Series (ICML, 2021) —— EnbPI | C | 待核会议全称与页码 |
| 8 | Agarwal et al., Deep Reinforcement Learning at the Edge of the Statistical Precipice (NeurIPS, 2021) —— IQM/PoI 分层自助 | C | 待核页码 |
| 9 | deel-ai/puncc（开源库，含 LACP/LWCP/CQR/SplitCAD/aEnbPI） | B | 本轮已调阅官方 README 与方法教程清单 |
| 10 | egonmedhatten/online-cp（开源库，PluginMartingale/VilleWrapper） | B | 本轮已调阅 martingale/betting 源码并复刻口径 |
| 11 | google-research/rliable（开源库，IQM/Stratified Bootstrap/PoI/Performance Profile） | C | 待核：确认只读稳定版版本号后升 B |
| 12 | pymc-devs/pymc（开源库，贝叶斯标定交叉核对用） | C | 待核版本号；投稿稿仅在实际用其复核后引用 |
| 13 | NVlabs/Skill2Env `convergence-study` SKILL.md（GCI 审计检查项来源） | B | 本轮已调阅原文（含 AR 退化陷阱与 r≥1.3 地板） |

### 风电物理与数值标准

| # | 条目 | 等级 | 核验依据/待办 |
|---|---|---|---|
| 14 | FLORIS（NREL 开源尾流求解器；本仓唯一版本 4.6.6） | B | 根 requirements.txt 锁定 4.6.6；EVID-2026-014 已验证后端一致性 |
| 15 | DTU TOPFARM / PyWake（GitLab 上游；GitHub 镜像已弃用） | C | 待核：阻塞模型与 ti_consumed 根因条目后升 B |
| 16 | Schreiber et al. (2020), Wind Energy Science 5, 647（DOI 10.5194/wes-5-647-2020） | B | 与 29/34 盲测对重叠口径已在 EVID-2026-012/008 披露 |
| 17 | WES 11, 4005 (2026) 正文与 Table 1 附表（wes-11-4005-2026-t01.xlsx） | A | 附表原件在库逐格核实：D_Q=0.005 N·m 等（EVID-2026-012） |
| 18 | Copernicus Wind Energy Science 预印本 wes-2025-196（参数/结构误差拆分） | C | 待核：卷期/正式发表状态；方法章骨架来源（执行令提供） |
| 19 | arXiv:2302.07334（model-form inadequacy 贝叶斯线） | C | 待核版本与发表状态 |
| 20 | arXiv:2506.20554v1（三机串列闭环动态 RL；域与 LES 参照） | C | 待核；仅作计算域/边界论述参照，不引其数值结论 |
| 21 | Zenodo 13972361（TWEET-IE 1.1 m 风洞尾流盲测 Phase I v2.1.1） | C | 待核：文件清单与盲测模板字段，Round 3 设计对照 |
| 22 | Zenodo 23171808（Kelmarsh SCADA v4, 2016–2024；onset_manifest + 逐 10min flag table 范式） | C | 待核：字段字典；本仓 flag table 模板抄其范式（见 flag_table_template.md） |

### 中文核心同类论文（写作对标；投稿前须逐条升 B）

| # | 条目 | 等级 | 待办 |
|---|---|---|---|
| 23 | 《太阳能学报》2025, 46(12): 637–643《考虑偏航效应的新型三维风力机尾流模型》 | C | 核卷期页码与作者全名 |
| 24 | 《动力工程学报》2024, 44(7): 1051–1059《计及尾流的风电场智能等效建模及偏航优化控制》 | C | 核卷期页码与作者全名 |
| 25 | 《热能动力工程》2026《基于风向湍流强度的风电机组偏航优化与性能提升》 | C | 卷期页码原文未提供，须补全核验 |
| 26 | 中文核心占位 1：尾流解析模型方向（Jensen/GCH 系改进） | D | 待填 ≥2 条 |
| 27 | 中文核心占位 2：偏航优化/协同控制方向 | D | 待填 ≥2 条 |
| 28 | 中文核心占位 3：SCADA 数据质量与不确定性方向 | D | 待填 ≥2 条 |
| 29 | 中文核心占位 4：共形预测/可信机器学习方向（中文期刊落地） | D | 待填 ≥1 条 |
| 30 | 中文核心占位 5：风电场控制工程应用方向 | D | 待填 ≥1 条 |

中文核心计数：已落实题录 3 条（#23–25，C 级）+ 占位 8 条（#26–30 组）。
投稿门禁要求 ≥10 条中文核心且全部 B 级以上 —— 当前缺口明确（见下方待办台账）。

## 审稿必查四项与本仓证据的对应（写作时逐项落文）

1. **稳态预测与 0.3°/s 偏航执行时间尺度拆开写**：FLORIS 准静态结论只谈稳态
   功率面；执行机构速率、闭环动态不在本文主张内（边界见 EVID-2026-014）。
2. **强基线**：调优 PI（EVID-2026-010 预注册整定）+ ROSCO 类基线须同场复跑；
   旧 mock 口径（515.14 vs 686.09 kW）迁 FLORIS 4.6.6 前禁止入论文。
3. **诚实误差拆解、阴性结果同报**：conformal v2 的 OOD 覆盖塌陷、Ville 闸门
   短流未告警、τ 过松时 p 不可辨识，均如实成文（EVID-2026-015/017）。
4. **格式**：三线表、中文图题与量纲、四级核验参考文献（本清单即底稿）。

## 待办（升至投稿门禁前）

- [ ] C 级 11 条逐条核验升 B（#4–8、#11、#12、#15、#18–20、#22–25 按各自待办）。
- [ ] D 级占位 8 条填满（中文核心补足至 ≥10 条已落实且 B 级）。
- [ ] ~~“WES 6/616 §2.1.5”~~：已确认无出处，永久剔除（见统一待办台账），禁止再引。
- [ ] 终稿前由第二人复核本清单并签字（签字栏见统一待办台账，当前留空）。

---
审稿人签字（待人工复核签字）：________________　日期：__________
作者确认签字（待人工复核签字）：________________　日期：__________
