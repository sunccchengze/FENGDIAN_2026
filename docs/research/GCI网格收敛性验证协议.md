# GCI 网格收敛性验证协议 v1（田铭雨 T2 · 2026-12-17）

状态：协议已定，网格未跑（❌ 数据待 Fluent）。目标：把"网格够不够"从口头判断变成
**可计算判据**，并为 60–120 工况 DOE 规定统一导出。适用：三机串列 3D=378 m（ADR-2026-006 §2）。

## 1. 三档网格（固定命名，禁止中途改口径）

| 档位 | 目标规模 | 关键区要求 |
|---|---:|---|
| coarse | ≈1.5 M 单元 | 基线（现网 1,055,511 单元视为 coarse 档起点） |
| medium | ≈3.5 M 单元 | 尾流/盘面区加密到 ≤6 m |
| fine | ≈6 M 单元 | 尾流/盘面区加密到 ≤3 m；盘面采样面嵌入 |

- 几何、边界、求解器设置三档**完全一致**，只改网格；任何其他改动 = 该组作废。
- 零速度内部 zone（现 285,579 单元 / 27%）先清理再加密，避免虚耗。

## 2. 湍流模型对照

- 主模型：**SST k-ω**；对照模型：**Realizable k-ε**（与既有 6 工况口径衔接）。
- 两模型各自完成三档 GCI；报告中并列，不混算。

## 3. 收敛判据（逐工况、逐观测量）

观测量：T1/T2/T3 单机功率 P、推力 T、盘面平均风速 u_disk、全场功率 P_farm。

1. **表观收敛阶** p：由三档解按 Richardson 外推计算；要求 **1 ≤ p ≤ 2.1**
   （超出则该观测量记"未收敛"，不得外推）。
2. **细网 GCI**：`GCI_fine = 1.25·|φ_fine − φ_medium| / (|φ_fine|·(r^p − 1)) × 100%`
   （r 为三档网格比，按实际单元数立方根计）。
   **验收：GCI_fine < 3%（严格）/ < 5%（可辩护上限）**，两者都记录。
3. 残差：连续方程与动量残差 ≤1e-5 且继续下降 ≥3 个量级；能量/湍流量 ≤1e-4。

## 4. y+ 与 blockage

- 转子/塔柱第一层 y+ **≤1**（SST k-ω 低雷诺数处理），报告最大值与分布直方图。
- blockage（堵塞比）= 阻塞面积/计算域横截面积 **< 3%**；侧向/顶部边界 ≥5D（127 m 直径 → ≥635 m）。

## 5. Cp/Ct 表（逐工况必交）

| 列 | 说明 |
|---|---|
| case_id, model(kw/ke), grid(coarse/medium/fine) | 主键 |
| U∞, TI, wd, yaw, Ω | 工况 |
| P1..P3, T1..T3, u_disk1..3 | 单机 |
| Cp1..3, Ct1..3 | Cp = P/(0.5ρA U_disk³)，Ct = T/(0.5ρA U_disk²) |
| GCI_fine(P1..3), p(P1..3), yplus_max, blockage, resid_max | 判据列 |

## 6. 60–120 工况 DOE 与统一导出

- 工况源：袁夫达 `materials/袁夫达/20261217_DOE采样与零泄漏划分/doe_cases.csv`
  （108 工况，取 train+test 共 96 个常规工况，或按算力抽 60–120；OOD 12 个仅代理侧用）。
- 每工况先跑 **coarse**；GCI 抽检 ≥20% 工况升 medium+fine（覆盖 U 低/中/高三个速段与最大 yaw）。
- 导出：**每个工况一个 `case_meta.json` + `power_thrust.csv`**，字段与
  `validate_cfd_export.py` C1–C10 断言完全一致；批量验收直接跑该脚本，必须 **0 FAIL**
  （当前 20261115 包为 27 PASS / 22 FAIL——修复目标即清零）。
- 盘面采样：`rotor{1,2,3}_plane.csv` 用**方法 C（中位数+四分位带）**或双积分离散法，
  禁止最近单元单点法；`wake_profiles.csv` 按法向坐标重建剖面（方法 A/B 对照 <2%）。

## 7. 计算工具

```bash
.venv/bin/python docs/research/scripts/gci_calculator.py --selftest   # 制造解自检
.venv/bin/python docs/research/scripts/gci_calculator.py --csv 三档数据.csv --col P1
```

`gci_calculator.py` 输出 p、GCI_fine、Richardson 外推值与 PASS/FAIL 判定；
协议变更必须同步该脚本与本文件（docs↔code 联动）。
