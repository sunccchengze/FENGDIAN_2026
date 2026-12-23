# 2026-12-22 · CFD 单机偏差量化拆解与 ASME V&V 批处理验收（真实/代理标签）

> **标签**：本目录数字 = **真实**（已入库 CFD CSV、NREL 参考表、FLORIS 4.6.6 计算）经**代理**后处理拆解；不含任何新跑的 CFD 算例。`physical_validation: false` 未变。
> 关联：[证据卡 EVID-2026-011](../../../docs/evidence/EVID-2026-011_CFD功率推力偏差量化拆解与ASME批处理程序.md)、[GCI 协议 v2](../../../docs/research/GCI网格收敛性验证协议.md)

## 1. 本机求解器探测（`solver_probe.json`，真实终端）

| 项 | 结果 |
|---|---|
| 商业 Fluent / ANSYS | **无**（`fluent`, `fluent2d`, `ansys` 均不在 PATH） |
| 开源 CFD 求解器 | **无**（`blockMesh`, `simpleFoam`, `pimpleFoam`, `snappyHexMesh`, `gmsh`, `elmerSolver`, `code_saturne`, `/usr/lib/openfoam`, `/opt/openfoam` 全无） |
| 可用数值栈 | `numpy 2.4.6`, `scipy 1.17.1`, `pandas 3.1.2`, `matplotlib 3.11.2`, `torch 2.13.0`, `floris 4.6.6`, `py_wake 2.6.20` |
| 结论 | **7 次 ASME V&V 实算不可在本机进行**；本目录全部完成为后处理拆解 + 误差传播 + 零修改工作站批处理程序 |

## 2. 功率差 −9.8% / −12.2% 的完整拆解（`decomposition.json` / `.csv`）

两处参考推力口径分别标明来源（相差约 0.20%）：
- **FLORIS 4.6.6**（9 m/s，TI 10%，3D=378 m；`docs/research/oracle/floris_baseline_3d_v1.csv`）：电功率 `P1_elec = 2496.43 kW`，`η_gen = 0.944` → **同口径机械功率 `P1_mech = 2644.52 kW`**，`Ct1 = 0.78588` → `T1_FLORIS = 486.157 kN`（用于 §3 TI 扫描）。
- **NREL 参考表**（`NREL_Reference_5MW_126.csv` @ 9 m/s，`Ct = 0.7858`）：**`T_ref = 485.21 kN`**（用于下表推力偏差分母与乘性拆解）。

| 量 | SST k-ω | Realizable k-ε |
|---|---:|---:|
| 交付盘面推力 T1 [kN] | 387.962 | 378.660 |
| **推力差** | **−20.04%** | **−21.96%** |
| 交付 `u_disk_forward` [m/s] | 6.1486 | 6.1312 |
| 交付 `power_W = T·u_disk` [kW] | 2385.43 | 2321.62 |
| 旧错误口径（机械比电） | −4.45% | −7.00% |
| **同口径机械比机械** | **−9.80%** | **−12.21%** |
| 定义式恒等核验 `P − T·u_disk`（非独立验证） | **0.0 W** | **0.0 W** |
| 乘积分解：T 比 × u 比 | 0.7996 × 1.1281 = 0.9020 | 0.7804 × 1.1249 = 0.8782 |

**根因链条（逐分有据）**：
1. 交付 `power_W` 按定义**不是轴扭矩 Q·Ω**，而是 `T·u_disk` 的乘积代理。`P − T·u_disk = 0.0 W` 只是定义式的代数恒等核验（同义反复），**不能当作物理正确性或守恒验证的证据**。
2. 一维动量理论在 `Ct=0.7858` 下 `u_disk = U∞(1−a) = 6.582 m/s`，`T_ref·u_disk = 3193.75 kW`，比机械参考 **高 +20.77%**；因此 `T·u_disk` 代理本身就带 +21% 结构偏差，而 CFD 代理比这个动量代理又低 25.3%（k-ω）/ 27.3%（k-ε）。
3. **−9.80% 不是“算准了”，而是 SST k-ω 的 −20.04% 推力偏低与 +12.81% 盘面速度相对偏高互相抵消**；Realizable k-ε 同理（**−21.96% 推力偏低与 +12.49% 盘面速度相对偏高** → −12.21%）。
4. 盘面取样污染：`rotor1_plane.csv` 648 点中 **21.6%（k-ω）/ 21.5%（k-ε）的 `U_forward < 0`**，速度区间 [−28.25, +44.63] m/s，盘面中位数 8.085 m/s 与交付 `u_disk=6.149 m/s` 不一致——这与 EVID-2026-003/006 的取样判否一致。

## 3. 推力差 −20% / −22% 的驱动因子量化（不冒充因果证明）

| 候选驱动 | 本机实算结果 | 判定 |
|---|---|---|
| 入口 TI 从 10% 衰减到转子面 4.64%（k-ω）/ 3.55%（k-ε） | FLORIS 4.6.6 单机在 TI=3.55%/4.64%/10% 下 `T1 = 486.157 kN`、`P1 = 2496.43 kW`、`Ct1 = 0.78588` **完全不变**（`ti_consumed: false` 类行为） | 不能解释 FLORIS 侧差值；CFD 内部 TI 效应仍需实算 |
| 阻塞比 | `A_rotor/(384×300) = 10.82%`（case_meta `R=63.5 m` 口径约 11.0%），超协议 `<3%` 上限 3.6 倍 | 若来流有效风速低 ~10.8%，即可复现推力差 |
| 等效风速反解 | 用 FLORIS `T(U)` 曲线反解 `T = 387.96 kN` → `U_eff = 8.03 m/s`（−10.8%）；`378.66 kN` → `7.94 m/s`（−11.8%） | 量级与阻塞比吻合，**仅为诊断线索，非因果证明** |
| 湍流模型形式差 | 同一交付 `power_thrust.csv` 上 k-ω vs k-ε 推力差 9.30 kN（2.4%），功率差 63.81 kW（2.7%） | 模型形式差远小于对 NREL 参考的 −20% 缺口 |
| 真实确认 | NREL-5MW 是虚拟机组，无实测 D；GCI 需三档网格实算 | `E = S − D` 不可计算，只能做模型间比较 |

## 4. ASME V&V 20 不确定度台账与 7 次算例批处理

- `u_num`: **空缺（不得填数）**——本机无三档网格实算；`gci_calculator.py --selftest` 制造解验证通过（`p=2.000000, φ_ext=100.000000, GCI_fine=2.27% PASS`），只证明计算器正确。
- `u_input`: FLORIS 单机 T ∝ U²·Ct(U)，U ±1% → T 约 ±2%（本机 U 敏感度曲线见 `decomposition.json`）；TI 灵敏度为 0%。
- `u_D`: 无实测，需公开风洞实测（NTNU Blind Test 2，3D 双机，Pierella et al. 2014）。
- **一键批处理**：`tools/asme_vv_batch.bat`（Windows 工作站双击）/ `tools/asme_vv_batch.sh`（Linux），调用 `tools/asme_vv_batch.py` 严格按协议 7 次算例顺序执行，每步原子写 `state.json` + `case_done.json`（SHA-256），自动调用 `validate_cfd_export.py` 与 `gci_calculator.py`，收尾写 `acceptance.json`。
- **本机零缺陷实跑证据**（`shortcut: MANUFACTURED_SOLVER_SELFTEST`，非 CFD）：
  - 首轮跑 3 例后模拟中断 → 退出码 **130**，`completed` 正确锁存 3 例；
  - `--resume` 续跑后 7/7 例 `validate_cfd_export` 退出码 **0**；
  - `--accept` 退出码 **0**，GCI：P1 `PASS(<3%)`、T1 `REVIEW(3–5%)`、P2/P1 `PASS`、P3/P1 `PASS`。

## 5. 最小人工交接项（本机确实做不到）

1. **田铭雨（唯一硬授权项）**：在装有 Fluent 实验室工作站设置 `FLUENT_EXE`，双击 `tools/asme_vv_batch.bat`，跑完 7 次算例并把 `run/` 目录回传；或按 `[GCI网格收敛性验证协议.md]` 第 0 步先用 Fluent 力矩报告重读现有 6 个 `.dat` 的 `T` 与 `Q`。
2. **签字**：`physical_validation: false` 保持；仅当三档网格 GCI <5% 且 7 次验收 PASS 后才可改写数值误差章节。
