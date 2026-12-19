# T-LJF-01/02/03 · 三轨重构 + 强基线消融 + 成本分账报告（2026-12-19）

执行：厉今飞任务代执行｜环境：`.venv`（scikit-learn 1.9.1、numpy）｜代码：
`train_multifidelity.py`（重构：删 breakeven_n、增 `--tracks/--baselines/--cost`）+
`r1_eval.py`（三轨/基线/成本实现）｜自检锚：`--selftest` **PASS**（回归未破）

## 1. T-LJF-01 三轨（R-2 合规拆分；“零泄漏独立外推”称谓已撤回）

108 工况 = **19/5/9 独立来流**（train/test/ood；`ood_08~11` 共用 (9, 270°, 0.10)——原 12 条 OOD 仅 9 个独立来流）。

| 轨 | 定义 | ID RMSE (kW) | OOD RMSE (kW) | ID bias | OOD bias |
|---|---|---:|---:|---:|---:|
| Track 1 | 查询时直调 LF（GCH，不训练；在线 LF 成本=单例 41 ms 实测/批 0.34 ms 摊销） | 443 287 | 676 412 | −68 117 | −275 669 |
| Track 2 | 预知候选池（LF 540 全可见）、仅封存目标标签（train 76 拟合） | 349 168 | 623 576 | +201 558 | +176 917 |
| Track 3 | 严格归纳：LF 训练排除留出域（540−32=508），**432 补点审计：0 命中留出域** | 525 872 | 800 046 | +386 462 | +43 014 |

- 432 补点采样域与 OOD 极端域按构造不交、test 精确元组连续采样命中≈0——**审计数=0 已落
  `tracks_report.json`**；Track3 仍按元组精确排除（排除 32 目标行）。
- 结论：轨道选择显著改变结论（Track2 比 Track1 好，Track3 比 Track1 差）——
  **任何“外推能力”声明必须注明轨道**，这就是 R-2 要求拆分的原因。

## 2. T-LJF-02 强基线对照（同目标组、均匀权重、先验固定超参=相同调参上限）

产物：`baseline_predictions.csv`（逐行，含偏航增量误差 `incr_*`）、`baseline_summary.csv`、
`perflow_loss.csv`（来流损失差）、`ood01_sensitivity.json`、`baseline_report.json`。

### 2.1 口径 A：full（未重采样全训练集 ×5 模型种子；种子波动 std=0——GBR 无分裂平局，如实报 0）

| 模型 | ID RMSE (kW) | OOD RMSE (kW) | ID 增量 RMSE | OOD 增量 RMSE |
|---|---:|---:|---:|---:|
| mean 基线 | 3 000 672 | 4 936 245 | 385 957 | 264 108 |
| **direct_lf（直调 GCH）** | **443 287** | **676 412** | 386 177 | 266 628 |
| affine_calib（a+b·LF） | 436 362 | 687 202 | 383 736 | 266 561 |
| u3_only | 1 751 462 | 2 416 745 | 385 957 | 264 108 |
| sf_gbr_samefeat（同特征 SF-GBR） | 1 446 354 | 1 293 918 | 363 967 | 120 185 |
| shallow_gbr（浅 GBR） | 1 062 456 | 992 697 | 181 428 | 49 930 |
| ridge | 735 835 | 3 213 316 | 281 001 | 285 991 |
| gp_matern（单保真 Matérn GP） | 562 501 | 2 722 710 | 312 989 | 215 869 |
| **resid_gp_lfmean（带 LF 均值残差 GP）** | **315 509** | 642 486 | 392 247 | 184 095 |
| fixed_lf_small_resid（固定 LF+小残差） | 357 079 | 585 897 | 383 736 | 266 561 |

### 2.2 口径 B：flow_boot（按 19 训练来流组 bootstrap 重采样 ×30，整条管线重拟合——来流级波动）

OOD RMSE mean±std（kW）：direct_lf 676 412±0（确定性）｜affine 689 697±16 202｜
resid_gp 657 312±79 319｜fixed_lf 604 348±69 131｜sf_gbr 1 657 281±440 366｜
ridge 3 535 302±1 070 124｜gp_matern 3 128 002±910 595（全表 `baseline_summary.csv` regime=flow_boot）。

### 2.3 R-1 核心复现（教授系数逐位对上）

- 仿射拟合（train76）：**TP = 80.559 kW + 0.986373 × GCH** ← 与教授给定系数**完全一致**。
- MF-GBR（`report_real_gbr`：ID 402 440 / OOD 645 143）**对直调 GCH**：
  ID 改善 **9.2%**、OOD 改善 **4.6%** ← 与教授给定 **9.2%/4.6% 完全一致**。
- 原 “−73.4%” 是对弱基线 SF-GBR（1 513 742）的口径 → **撤回单飞**，正对照即上表。

### 2.4 ood_01（13 m/s）与逐组删一

- GCH（直调 LF）原始 OOD 平方误差中 **ood_01 占 78.09%**（教授参考 78.1%，复算吻合；
  两者并列保留）。逐流 SSE（×10¹⁰）：ood_01 **428.75**、ood_06（TI 0.03）91.80、
  ood_07（TI 0.20）17.08、其余 <5。
- `ood01_sensitivity.json`：保留原值 + 12 组逐组删一（drop ood_01 后 OOD RMSE 见
  `leave_one_out[drop_flow=ood_01].rmse_rest`）。
- **R-4 合规**：不报跨来流/跨物理显著性 p 值；分栏 = `perflow_loss.csv`（来流损失差）
  + `rmse_std`（种子/重复波动）；样本少直接画原点（图见 T-YFD-02/图件线）。

## 3. T-LJF-03 计时与成本分账（R-5：breakeven_n 已删）

产物：`cost_ledger.csv`、`timing_report.json`、`models/{sf_gbr,mf_gbr}.pkl`（持久化后单测）。

| 账目 | 值 | 口径 |
|---|---|---|
| F_代理（墙钟·机器） | **0.477 s** | mf_gbr 训练实测 |
| F_代理（核时） | 0.00053 core·h | 墙钟×4 核粗算 |
| F_代理（人工） | **24 h（假设值，待团队确认）** | 管线开发人工 |
| F_直接（FLORIS GCH 初始化） | 0.602 s | 实测 |
| c_代理 predict 单例 p50 / 批32 p50 | **0.823 / 1.052 ms** | 持久化模型冷启动 9.70 ms |
| c_直接 GCH 单例 p50 | **41.1 ms** | 批 108 摊销 0.34 ms/例（两口径并列） |
| **N\*（仅机器成本）** | **−3.1 查询** | F_直接>F_代理 且 c_代理<c_直接 ⇒ **N≥0 全区间代理更省**（负值=无需回本点） |
| **N\*（机器+人工 24 h）** | **≈2.14×10⁶ 查询** | 含人工后的真实回本查询量 |

- 公式：`F_代理 + N·c_代理 ≤ F_直接 + N·c_直接`（R-5 原式）；人工/核时/墙钟分列。
- 诚实边界：代理预测对象≈TP、直调 LF=GCH，**精度不同**（§2 表），成本结论只在同等精度
  要求下解读；`rho=t_TP/t_GCH` 与旧 N*=0.8 不再参与任何账目。

## 4. 验收对照（清单原文）

| 要求 | 状态 |
|---|---|
| 三轨严格区分 | ✅ `tracks_report.json` + `tracks_predictions.csv` |
| 完整基线表（10 模型，同目标组/同权重/同调参上限） | ✅ §2 |
| 先报未重采样全集，再按物理来流组重采样整条管线 | ✅ regime=full / flow_boot 两套 |
| 逐行预测 CSV | ✅ `baseline_predictions.csv`（regime×seed×model×row） |
| 单列偏航增量误差 | ✅ `incr_true/incr_pred`、`incr_rmse_*` |
| ood_01 保留原值 + 逐组删一 | ✅ 78.09%（ref 78.1%）+ `leave_one_out` |
| 无 p=1.4×10⁻⁵ 错误口径 | ✅ 全文无显著性主张，分栏两证据 |
| 持久化后单测 predict、删 breakeven_n、真实公式分账 | ✅ §3 |
