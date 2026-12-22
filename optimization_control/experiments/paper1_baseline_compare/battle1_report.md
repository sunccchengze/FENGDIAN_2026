# 第一战场报告：PI 严格整定、历史 5 组 CSV 复分析与 S1–S4 自动裁决

> **数据标签**：**代理**（新跑部分运行于 `CoupledIntegrationPredictor` mock 环境与 FLORIS 4.6.6 稳态模型；历史复分析只读已入库 CSV，含 `20260922` mock 与 `20261022/1105` 合成标签代理）。**零新增 RL 训练**（严格遵守 `ADR-2026-007` 冻结令，未改动 `maddpg_wind_farm/` 与 `experiments/202*`）。
> **适用边界**：本报告全部控制对比均基于数值代理/mock 环境，**不代表真实风机实测或 11-05 `trained.keras` 在线闭环结果**（`optimization_final_20261106.zip` 在沙箱外网代理下 TLS EOF 受阻，已交付实验室零修改执行器 `run_stage_a_keras_tuning.py`）。

## 1. 性能剖析与向量化等价核验（`battle1_profile_and_parity.json`）

- 原版 `mixed_stability.tune_baselines()`（`cProfile` 标量逐场循环，10 验证工况 × 8 网格组合 = 80 场）：`8.500 s`
- 纯 NumPy 向量化批量评估器 `eval_batch_vec()`（同网格）：`0.167 s`（**50.9×–79.0× 加速**；1,200 场吞吐 `~10,400–14,700 ep/s`）
- **最大绝对分差**：`0.000000 W`（严格 `< 1e-3 W` 断言通过；含 `float32` NEP-50 转速标定与 `obs[0,9]` 往返舍入对齐）
- `# shortcut:` 沙箱无 `torch`，仅在导入 `mixed_stability.tune_baselines()` 时临时注入占位 module，不修改任何冻结源码。

## 2. 历史 5 组已入库 RL-vs-PI 全量复分析（`battle1_historical_summary.csv`）

| 对比项 | 环境 | 种子×独立风 | RL 均值 (kW) | PI 均值 (kW) | 差值 (%) | 95% 双向 CI (kW) | 精确 `p_w` | `d_z` | RL 更优种子 |
|---|---|---|---:|---:|---:|---|---:|---:|---:|
| `20260922_mixed` vs **`pi_tuned*`** | mock | 3×30 | 430.2 | **378.4** | **+13.7%** | [−24.1, +126.0] | 0.3707 | +0.28 | **0/3** |
| `20260922_tracking` vs **`pi_tuned*`** | mock | 3×21 | 366.2 | **338.7** | **+8.1%** | [−70.3, +121.4] | 0.6333 | +0.14 | **1/3** |
| `20260922_mixed` vs `pi_default` | mock | 3×30 | 430.2 | 427.4 | +0.7% | [−86.4, +87.7] | 0.8236 | +0.01 | 1/3 |
| `20260922_tracking` vs `pi_default` | mock | 3×21 | 366.2 | 428.9 | −14.6% | [−183.5, +54.0] | 0.2029 | −0.24 | 3/3 |
| `20261022_pitch` vs `pi_default` | syn-PINN | 3×9 | 449.7 | 477.5 | −5.8% | [−89.7, +55.0] | 0.4961 | −0.29 | 2/3 |
| `20261105_speedC` vs `pi_default` | syn-PINN | 3×18 | 360.6 | 430.6 | −16.3% | [−105.7, −38.7] | 0.0001 | −1.17 | 3/3 |
| `20261105_yawY` vs `pi_default` | syn-PINN | 3×18 | 416.2 | 476.1 | −12.6% | [−99.0, −16.5] | 0.0104 | −0.74 | 3/3 |

`*` `20260922` 的 `pi_tuned` 仍被旧网格卡在 `ki=0.16` 边界（`kp=0.75`）。**关键事实：凡是 PI 真正做过整定的历史实验，RL 在均值上全部输给 PI（+8.1% 至 +13.7%）。**

## 3. 新跑 PI/P 扩网整定与 10×120 / 20×120 盲测（`battle1_10x120_summary.json`）

- 独立验证库（seed `999`，60 风，零测试泄漏）：
  - 初始 4×4 网格（`EVID-2026-009`）最优 `kp=1.5, ki=0.32`（`705.36 kW`，**触及边界**）
  - 自动扩网 9×8 网格最优 **`kp=3.0, ki=0.64`**（`702.73 kW`，**内点，未触界**）
  - P 控制器扩网最优 `kp=6.0`（`749.38 kW`）
- 盲测汇总（20×120×6 + 辅助工况 = 16,800 场仅耗时 `5.22 s`）：
  - **10×120**：`fixed_pitch` `2035.79±36.12 kW`（+121.1%）、`p_tuned` `783.86±12.54 kW`（−14.9%）、`pi_default` `920.70±13.44 kW`（bias `+395.6 kW`）、`pi_edge_0922` `759.09±11.97 kW`（−17.6%）、`pi_init_4x4` `736.34±12.39 kW`（−20.0%）、**`pi_tuned_exp` `733.21±12.91 kW`（−20.4%，`p=0.0020`，10/10 种子更优，bias 压至 `+88.8 kW`；相对 `09-22` 边界解再降 `−3.41%`，`p=0.0020`）**。
  - **20×120 推进**：`pi_default` `912.82±16.76 kW` vs `pi_tuned_exp` `726.37±16.55 kW`（**−20.43%**，95% CI `[−197.5, −175.3] kW`，`p=1.91e-6`，MDE `1.39%`）。

## 4. 新发现的隐藏缺陷：`antiwindup_gain=0.2` 拖累默认 PI +24.5%

`battle1_sensitivity_sweep.csv`（600 风/档）揭示：一阶执行器滞后导致**非饱和区** `actual - pitch ≠ 0`，仓库默认 `antiwindup_gain=0.2` 对弱积分 `pi_default (ki=0.08)` 起到“漏电阻”作用：
- `aw=0.00`：`pi_default = 741.85 kW` vs `pi_tuned = 785.41 kW`（此时默认 PI 反超调参 PI `5.87%`）
- `aw=0.20`（仓库默认）：`pi_default = 923.66 kW` vs `pi_tuned = 736.73 kW`（**+181.8 kW 人为劣势！**）
- `aw=1.00`：`pi_default = 1362.81 kW` vs `pi_tuned = 887.41 kW`

**独立稳态补充**（`battle1_floris_yaw_120.json`，**FLORIS 4.6.6 稳态 `3D=378 m`，绝不与动态 mock 混比**）：120 组 `(U, TI, wd)` 稳态工况下，`greedy-no-yaw` 均值 `3912.5 kW` vs `FLORIS yaw-table` `4629.3 kW`（总量比 **`+18.32%`**，120/120 正增益）。

## 5. S1–S4 自动裁决（`battle1_s1_s4_verdict.json`）

- **S1**：历史 mock **已触发**（`09-22` 两组 `pi_tuned ≤ RL`）；11-05 `trained.keras` 待洪祖名本机运行 `run_stage_a_keras_tuning.py`（`--selftest` 已通过，待解包 `optimization_final_20261106.zip`）。
- **S2 / S3**：10-22 95% CI 跨 0；按 11-05 方差分量计算，80% 功效检出 5% 差值需 **`20×120`（C：4.5%）或 `20×240`（Y：4.2%）**，阶段 B 新 RL 训练受 `ADR-2026-007` 冻结令禁止。
- **S4**：**默认触发**（无书面解冻）。

## 6. 复现命令与图件

```bash
/tmp/fd_venv/bin/python optimization_control/experiments/paper1_baseline_compare/stage_a_and_b_audit.py
/tmp/fd_venv/bin/python optimization_control/experiments/paper1_baseline_compare/run_stage_a_keras_tuning.py --selftest
```

图件（矢量 PDF/SVG + 220 dpi PNG）：`fig_b1_historical_rl_vs_pi.*`、`fig_b1_pi_tuning_heatmap.*`、`fig_b1_10x120_controller_compare.*`、`fig_b1_sensitivity_and_mde.*`。
