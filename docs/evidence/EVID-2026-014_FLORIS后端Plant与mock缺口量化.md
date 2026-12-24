# 证据卡：EVID-2026-014 FLORIS 4.6.6 后端 Plant 与 mock 缺口量化（2026-12-24）

> 状态：草稿（待人工复核签字）
> 主张类型：**代理**（FLORIS 4.6.6 GCH 准静态；无实测风场数据）
> 负责人：孙承泽（执行）· 会话代理连夜实跑
> 创建日期：2026-12-24
> 关联 Issue：无
> 关联 PR：待开（分支 `arena/6ffe544d-fengdian-2026`）

## 1. 要证明的主张

“控制只在 `coupled_integration_mock` 上验证”这条短板获得第一步补强：两套
控制栈（PPO/准静态、MADDPG/PINNAdapter）都能把 plant 换成 **FLORIS 4.6.6
后端**，接口零改动、数字与仓内权威基线一致，且 mock 与 FLORIS 的缺口被
量化。以下主张可由第 3 节命令复算：

1. **忠实性**：`FlorisQuasiStaticPlant` 在权威基线 5 风速 × 3 机
   （3D=378 m、TI 10%、wd 270°、yaw 0）上与 `floris_baseline_3d_v1.csv`
   最大绝对差 **0.004468 kW** ≤ 0.011 kW 容差（CSV 两位小数 + float32
   舍入）——PASS。
2. **跨栈一致**：同一工况走 PPO 栈 `PlantModel` 与 MADDPG 栈
   `PINNAdapter(make_floris_predictor)`，功率差 **0 W**、盘面风速差 **0 m/s**
   ——两套注入是同一个求解器，不存在第二套数字。
3. **版本守卫**：构造时断言 `floris.__version__ == "4.6.6"`，篡改为 4.7.0
   立即抛错（测试实证）——4.7 第二套数字进不来。
4. **偏航通道语义正确**：9 m/s 下 T01 −30°：ΔP = [−577.90, +512.03,
   +154.05] kW，场功率 **+88.19 kW（+2.47%）**——上游让电、下游回收的
   GCH 偏航增益方向。
5. **mock 缺口被量化（短板的直接度量）**：
   - 同工况场功率，mock（取其自身最优转速、桨距 0 的最有利口径）比 FLORIS
     **高 +90.52% ~ +92.02%**（5 风速均值 **+91.12%**）。主因是尾流：
     mock 每级固定损失 6%，FLORIS GCH 在 3D 间距下 P2/P1 = 0.2218
     （即上游到中游损失 77.8%）。
   - PPO 单机环境（`quasi_static_v0`、10 步零动作）：mock 场功率比 FLORIS
     **低 63.02%**（725.25 vs 1961.41 kW，该工况 mock 受转速/桨距因子拖累）。
   - MADDPG 三机环境（同一 `environment` 段、10 步零动作）：
     `coupled_integration_mock` 比 FLORIS **高 16.88%**
     （2859.66 vs 2446.47 kW）。
   - 结论口径：**mock 与 FLORIS 的偏离随工况在 −63% ~ +91% 之间摆动，
     方向都不固定**——“只在 mock 上验证过”不能替换成任何物理结论。
6. **双栈冒烟通过**：PPO 栈 10 步、MADDPG 栈 10 步，观测/奖励/功率全部
   有限；`floris_gch_466.yaml` 通过 `workflow.build_env` pinn 分支全部
   8 项防误配检查（model_version、spacing、默认 12 特征、identity 归一、
   factory 路径、source 不得冒充 `coupled_integration_mock`）。

## 2. 输入和来源

| 项目 | 内容 |
|---|---|
| 数据来源 | 仓内权威基线 CSV + 仓内 YAML 配置，零外部数据下载 |
| 数据版本/日期 | `floris_baseline_3d_v1.csv`（FLORIS 4.6.6，ADR-2026-006 §2 口径）、`quasi_static_v0.yaml`、`floris_gch_466.yaml`（本次新增）、`default.yaml`、`doe_cases.csv` 首行工况 |
| 文件路径 | `docs/research/oracle/floris_baseline_3d_v1.csv`、`optimization_control/ppo_single_turbine/configs/quasi_static_v0.yaml`、`optimization_control/maddpg_wind_farm/configs/{floris_gch_466,default}.yaml` |
| 授权和隐私边界 | 全部仓内文件；FLORIS 依赖来自根 `requirements.txt` 锁定的 `floris==4.6.6` |

## 3. 计算和复现

- 代码：
  - 后端：`optimization_control/environments/floris_quasi_static_plant.py`
    （`FlorisQuasiStaticPlant` 供 PPO 栈；`make_floris_predictor` 供 MADDPG 栈）
  - 配置草案：`optimization_control/maddpg_wind_farm/configs/floris_gch_466.yaml`
  - 实验脚本：`docs/research/scripts/floris_backend_check.py`
  - 测试：`tests/test_floris_plant.py`（8 例；CI 裸环境无 numpy/floris 时整类
    skip，科研环境全跑）
- 环境：Python 3.11.2、floris 4.6.6、numpy 2.4.6、gymnasium 1.3.0、pyyaml 6.0.5
  （根 `requirements.txt` + `pip install gymnasium==1.3.0 pyyaml`）
- 命令：
  ```bash
  python3 docs/research/scripts/floris_backend_check.py
  python3 -m unittest tests.test_floris_plant -v
  ```
- 参数、随机种子：环境冒烟 seed = 0（PPO 栈）/ 42（MADDPG 栈，项目约定）、
  10 步零动作；oracle 回归无随机性。
- 预期输出：`docs/evidence/EVID-2026-014_FLORIS后端_复算.json` +
  stdout 六段表格；`unittest` 8/8 OK。

## 4. 结果

| 指标 | 结果 | 单位 | 容差/基线 | 输出位置 |
|---|---:|---|---|---|
| oracle 回归最大绝对差（15 个功率点） | **0.004468** | kW | ≤ 0.011 | JSON `oracle_regression` |
| 跨栈功率 / 盘面风速最大差 | **0 / 0** | W / m/s | 0 | JSON `cross_stack` |
| 偏航 T01 −30° @9 m/s 场功率变化 | **+88.19（+2.47%）** | kW / % | 方向须为上游降、下游升 | JSON `yaw_response` |
| mock − FLORIS 同工况场功率缺口（5 风速） | +90.52 ~ +92.02（均值 **+91.12**） | % | mock 最优口径 | JSON `mock_gap` |
| FLORIS P2/P1 @9 m/s（oracle 原值） | 0.2218 | — | 对照 mock 每级 6% | 同 CSV `P2_over_P1` |
| PPO 单机冒烟 mock 相对 FLORIS | **−63.02** | % | 10 步零动作 seed 0 | JSON `ppo_env_smoke` |
| MADDPG 三机冒烟 mock 相对 FLORIS | **+16.88** | % | 10 步零动作 seed 42 | JSON `maddpg_env_smoke` |
| workflow pinn 分支检查 | **8/8 True** | — | 全过 | 同上 |
| 双栈冒烟有限性（观测/奖励/功率） | 全部 finite | — | 必须全有限 | 同上 |
| 版本守卫（篡改 4.7.0 → 构造） | 抛 RuntimeError | — | 必须拒绝 | `tests/test_floris_plant.py` |

## 5. 解释边界

- **这个证据能说明什么**：控制回路现在有一个**可注入、可复算、与仓内
  权威基线逐点一致**的 FLORIS 后端；mock 的缺口第一次有了带口径的数字；
  EVID-2026-010 的“只在 mock 上验证”短板从“无从下手”变成“有后端、有
  配置、有对照命令，待跑”。
- **这个证据不能说明什么**：
  - **不改变、不复核 EVID-2026-010 本身**：10 种子 × 120 风对照仍只在
    `coupled_integration_mock` 上成立；用 FLORIS 后端重跑对照是**下一步**，
    不是本卡已完成的内容。
  - FLORIS 是工程尾流模型（代理），不是 CFD/风洞/实测；本卡全部数字是
    代理层，`physical_validation` 仍为 false。
  - yaw 通道有效，**pitch / 转速通道不进 FLORIS 功率计算**（`model_kind`
    已标注 `yaw_only`）——该后端下任何变桨/转速收益结论无效。
  - 准静态：无动态尾流、无传播滞后、无时序（wfcrl-env 的 FAST.Farm 后端
    才有动态部分，本卡未引入）。
- **代理、示意或演示成分**：100% 代理。
- **失败、异常和不确定性**：
  - mock 缺口数字依赖口径（各自最优/环境工况），引用必须带同句条件；
    −63% 与 +16.88% 不矛盾——工况与因子不同，方向可以翻转，这正是
    “缺口方向不固定”的证据。
  - 完整 MADDPG 训练需要 floris 与冻结控制栈（torch）在同一环境，三环境
    互斥的既有口径**未改**，合并与否是待评审决策（见
    `floris_gch_466.yaml` 头注）。
  - 冒烟只证明接口与数值通路，不证明控制性能。

## 6. 引用关系

- README 或平台页面：README「能说/不能说」表新增行（本卡为准）
- 报告/论文：实验设置节“控制对象”小节
- 答辩材料：mock 缺口数字用于回答“为什么不能拿 mock 结果当物理结论”
- 后续实验：① 用 `floris_gch_466.yaml` 跑 MADDPG vs mock 的同协议对照；
  ② EVID-2026-010 的 10×120 协议在 FLORIS 后端上复核；③ 与 ifpen/
  wfcrl-env、DTU WindGym 的接口对齐评估（见
  `docs/research/2026-12-24_开源资源对接_短板补齐进展.md`）

## 7. 审阅

- 主责人：（待签）
- 独立复核人：（待签）
- 复核日期：（待填）
- 复核意见：（待填）
- 是否允许进入对外材料：**否**（签字前）
