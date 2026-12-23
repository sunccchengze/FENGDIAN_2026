# 证据卡：EVID-2026-011 · CFD 单机功率/推力偏差量化拆解与 ASME V&V 一键批处理

> 状态：✅ 后处理拆解与批处理程序本机实跑闭环；7 次真实 Fluent 算例**待授权核时**
> 主张类型：**真实**（已入库 CFD CSV / NREL 参考 / FLORIS 4.6.6）经 **代理** 后处理；`physical_validation: false` 不变
> 关联：[GCI 协议 v2](../research/GCI网格收敛性验证协议.md)、[EVID-2026-003](EVID-2026-003_三机串列CFD数据可用性核查.md)、[T-TMY-04 排账单](../../materials/田铭雨/20261219_方法核查与制造解/T-TMY-04_十五次核时排账单.md)

## 1. 主张与边界

把单机同口径功率差 **−9.8% / −12.2%** 与推力差 **−20.0% / −22.0%** 的每一分拆成可回溯的乘性因子与取样/驱动诊断；**不宣称任何数值精度已通过 V&V**，不外推串列结果。

`shortcut: NO_CFD_SOLVER_ON_HOST` — 本机无 Fluent 授权、无 OpenFOAM/gmsh/SU2（真实探测见 `solver_probe.json`），故 7 次 ASME 算例改由工作站零修改批处理程序交付；`shortcut: MANUFACTURED_SOLVER_SELFTEST` — 批处理程序自带制造解自检，只验证状态机/断点续跑/验收门，不产生 CFD 证据。

## 2. 一键复现

```bash
python3 tools/cfd_vv_decomposition.py
python3 tools/asme_vv_batch.py --root /tmp/asme_vv_selftest --selftest          # 期望退出码 130（模拟中断）
python3 tools/asme_vv_batch.py --root /tmp/asme_vv_selftest --selftest --resume # 期望退出码 0，acceptance=PASS
```

产物落点：`materials/田铭雨/20261222_VV拆解/{solver_probe.json,decomposition.json,decomposition.csv,gap_decomposition.png,REPORT.md}`；批处理脚本 `tools/asme_vv_batch.{py,bat,sh}`。

## 3. 硬数字（单源：`decomposition.json`）

两处参考推力口径分别标注来源（相差约 0.20%）：
- **NREL 参考推力表**（`NREL_Reference_5MW_126.csv` @ 9 m/s，`Ct = 0.7858`）：**`T_ref = 485.21 kN`**（用于本卡 CFD 推力偏差分母与一维动量代理）。
- **FLORIS 4.6.6 单机计算**（9 m/s、TI 10%）：`P_elec = 2496.43 kW`、`η_gen = 0.944` → `P_mech = 2644.52 kW`，`Ct1 = 0.78588` → **`T1_FLORIS = 486.157 kN`**（用于 TI 扫描对照）。
- 一维动量 `u_disk = 6.582 m/s`，`T_ref·u_disk = 3193.75 kW`（比机械参考高 **+20.77%**）。

| 观测量 | SST k-ω | Realizable k-ε |
|---|---:|---:|
| 推力 T1 [kN] / 相对 `T_ref` 差 | 387.962 / **−20.04%** | 378.660 / **−21.96%** |
| 交付盘面速度 `u_disk` [m/s] | 6.1486 | 6.1312 |
| 盘面速度相对等效机械基准偏高 | **+12.81%**（`1.1281×`） | **+12.49%**（`1.1249×`） |
| 交付功率 `T·u_disk` [kW] | 2385.43 | 2321.62 |
| 旧口径（机械比电） | −4.45% | −7.00% |
| **同口径机械比机械** | **−9.80%** | **−12.21%** |
| 乘性分解 `T/T_ref × u_disk/u_eq` | 0.7996 × 1.1281 = 0.9020 | 0.7804 × 1.1249 = 0.8782 |
| `P − T·u_disk` 定义式恒等核验（非独立验证） | 0.0 W | 0.0 W |
| 转子面 TI | 4.636% | 3.550% |
| 648 盘面点 `U_forward < 0` 占比 | 21.60% | 21.45% |

**结论**：两个湍流模型的速度偏差分开标明——SST k-ω 的 −9.80% 是 **−20.04% 推力偏低与 +12.81% 盘面速度相对偏高**抵消的结果；Realizable k-ε 的 −12.21% 则是 **−21.96% 推力偏低与 +12.49% 盘面速度相对偏高**抵消的结果（并非同为 +12.8%）。交付功率按定义就是 `T·u_disk` 代理而非 `Q·Ω`；`P − T·u_disk = 0.0 W` 只是该定义式的代数恒等核验（同义反复），**不作为物理正确性或守恒验证的证据**。推力差量级与阻塞比 10.82%（超 `<3%` 要求 3.6 倍）及 FLORIS 反解所需有效风速缺口 10.8%（`U_eff = 8.03 / 7.94 m/s`）吻合，但**仅为诊断线索，非因果证明**。FLORIS 4.6.6 单机 TI 3.55%→10% 扫描推力恒为 486.157 kN（来自 FLORIS 模型本身，与上文 NREL 参考表 485.21 kN 为两套基准来源），故入口 TI 衰减不能解释参考侧推力差。

## 4. 批处理程序与验收

- 严格按协议 7 次算例顺序（Q1 空域 → Q2 单机 → Q3 SST coarse/medium/fine → Q4 k-ε medium → Q5 k-ε fine），每步原子锁存 `state.json` + `case_done.json`（8 文件 SHA-256），自动调用 `validate_cfd_export.py`（0 FAIL 才入下一例）与 `gci_calculator.py`，收尾写 `acceptance.json`。
- 本机 `--selftest` 实跑：中断退出码 **130**（已完成 3/7）→ `--resume` 续跑至 7/7 → `--accept` 退出码 **0**，验收 PASS；GCI 制造解校验 `p=2.000000`、`GCI_fine=2.27%` PASS。制造解数据**不得当 CFD 结果**。

## 5. 唯一硬阻塞、最小交接与人工签字

- 阻塞：本机无 Fluent 授权与开源 CFD 求解器；`u_num`、`E = S − D` 均不可填数（NREL-5MW 无实测 D）。
- 最小交接：**田铭雨**在实验室工作站设置 `FLUENT_EXE` 后双击 `tools/asme_vv_batch.bat`（或先按协议第 0 步用 Fluent 力矩报告重读现有 6 个 `.dat` 的 T 与 Q），回传 `run/` 目录即可自动出 GCI 与验收结论。
- 人工审稿与签字栏：审稿人为空，签字栏 `____________`（未签字；合并代码不等于领域签字，复核前仅限组内技术对齐）。
