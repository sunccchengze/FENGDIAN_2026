# 证据卡：EVID-2026-016 FLORIS 4.6.6 公平重跑管线与 rliable 统计冒烟（2026-12-25）

> 状态：草稿（待人工复核签字）
> 主张类型：**代理**（FLORIS 4.6.6 存档 oracle + 配置守卫；无本机新训练日志）
> 负责人：孙承泽（执行）
> 创建日期：2026-12-25
> 关联：EVID-2026-014（后端植入）、EVID-2026-010（mock 口径 10×120，禁止直接迁移）

## 1. 要证明的主张

1. **版本锁死守卫成立**：`floris_gch_466.yaml` 含 4.6.6 声明且无 4.7.x 版本串；
   脚本对独立 `4.7.\d+` 模式扫描（不误伤 `wind_direction_rad: 4.7123…`）。
   本机无 floris 包，导入状态记 BLOCKED，绝不用 mock 数字冒充 FLORIS 结果。
2. **TI −15% 实验设计就绪（只设计、未运行）**：5 风速 × TI（10% / 8.5%）
   × 4 策略 = 40 例完整 DOE 表，逐行标“设计（未运行）”。
3. **rliable 统计管线冒烟通过（存档口径）**：在归档 oracle（33 来流 ×
   4 策略，TP 真值）上跑通 IQM、分层自助 95%CI、改进概率、性能剖面。
   结果如实偏弱：PoI(table_TP>greedy)=0.509、PoI(surrogate>greedy)=0.451
   ——全流平均下各策略与 greedy 几乎打平（偏航收益只在对齐子集出现，
   全流平均自然稀释）。此为单运行×任务自助口径，**不是** 10 种子正式口径。
4. **正式 10×120 公平重跑状态 BLOCKED（环境）**：需 floris==4.6.6 + 冻结控制栈
   同环境（EVID-2026-014 §3 命令已留痕）。EVID-2026-010 的 mock 数字
   （RL 515.14 vs 调优 PI 686.09 kW）迁移到 FLORIS 前禁止入论文——本卡不复跑、不引用为 FLORIS 结论。

## 2. 输入和来源

| 项目 | 内容 |
|---|---|
| 配置 | `optimization_control/maddpg_wind_farm/configs/floris_gch_466.yaml` |
| 存档 oracle | `docs/research/oracle/floris_baseline_3d_v1.csv`（5 风速骨架）、`docs/research/oracle/yaw_policies.csv`（33 来流） |
| 统计实现 | `optimization_control/evaluation/rliable_stats.py`（IQM/分层自助/PoI/性能剖面，rliable 同口径标准库镜像） |

## 3. 计算和复现

- 代码：`docs/research/scripts/floris466_rerun_pipeline.py`、
  `tests/test_rl_stats.py`（12 例：IQM 手工值 1..100→50.5、分层自助区间、
  PoI 对称性、性能剖面单调性、种子复现）
- 命令：
  ```bash
  python3 docs/research/scripts/floris466_rerun_pipeline.py
  python3 -m unittest tests.test_rl_stats -v
  ```
- 科研环境训练命令（本机 BLOCKED，照 EVID-2026-014 执行）：
  `python3 docs/research/scripts/floris_backend_check.py`、`python3 -m unittest tests.test_floris_plant -v`

## 4. 结果

| 指标 | 结果 | 输出位置 |
|---|---|---|
| 配置版本锁（4.6.6 在场、无 4.7.x） | True / False → 锁成立 | JSON `version_lock` |
| floris 导入状态（本机） | **BLOCKED**（未安装） | 同上 |
| TI−15% DOE 设计例数 | 40（设计，未运行） | `EVID-2026-016_doe_ti_minus15.csv` |
| IQM 场功率（TP 口径，冒烟） | greedy 5595、table_GCH 5499、table_TP 5675、surrogate 5436 kW（CI 见 JSON） | JSON `rliable_smoke.per_policy` |
| PoI(table_TP>greedy) / PoI(surrogate>greedy) | 0.509 / 0.451 | 同上 |
| 三态汇总 | 训练重跑 BLOCKED；DOE 设计 READY_FOR_SIGNOFF；统计冒烟 PASS | JSON `three_state` |

## 5. 解释边界

- 冒烟用单运行×任务自助，只证明管线；正式口径须待逐种子训练日志（≥10 种子），
  届时 IQM 与分层自助按 rliable 标准形重算，并回应 seed 1003 反向翻转质疑。
- PoI≈0.5 是全流平均的真实形态，不得截取对齐子集改报“策略大胜”。
- TI−15% 表是实验设计，不是结果；任何引用须带“设计（未运行）”。

## 6. 引用关系

- 报告/论文：实验设置节“统计口径与公平重跑管线”（正式数字待训练日志回填）；
  EVID-2026-010 的 mock 对照数字仅可作“为什么必须重跑”的动机引用。

## 7. 审阅

- 主责人：（待人工复核签字）
- 独立复核人：（待人工复核签字）
- 复核日期：（待填）
- 是否允许进入对外材料：**否**（签字前；且训练部分 BLOCKED）
