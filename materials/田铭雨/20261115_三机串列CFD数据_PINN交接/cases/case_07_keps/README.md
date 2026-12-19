# 三机串列 7 m/s 算例数据

## 1. 来源

| 项 | 内容 |
|---|---|
| case | `FLTG-6.cas.h5` |
| 数据 | `FLTG-6-04800.dat.h5` |
| 网格 | 1,055,512 单元 |
| 湍流模型 | epsilon |
| 入口速度 | 7 m/s |
| 转速 | 0.832 rad/s（λ = 7.55） |
| 迭代步 | 4800 |

## 2. 结果

| 机组 | u_disk (m/s) | 推力 (kN) | 功率 (MW) | Cp | TI |
|---|---|---|---|---|---|
| 1 | 4.77 | 230.5 | **1.10** | 0.413 | 3.7% |
| 2 | 4.78 | 205.8 | **0.98** | 0.370 | 5.0% |
| 3 | 3.12 | 195.5 | **0.61** | 0.229 | 5.8% |
| 合计 | — | 631.8 | **2.69** | — | — |

单台可用功率 0.5ρAV³ = 2.66 MW。

## 3. 与 9 m/s（k-ε）的量级校验

| 机组 | 推力 实测 / 预期(V²) | 功率 实测 / 预期(V³) |
|---|---|---|
| 1 | 230.5 / 229.1 | 1.10 / 1.09 |
| 2 | 205.8 / 205.4 | 0.98 / 0.98 |
| 3 | 195.5 / 195.3 | 0.61 / 0.61 |

## 4. 文件

| 文件 | 行数 | 字段 |
|---|---|---|
| `wake_centerline.csv` | 528 | z_m, U_forward_mean, U_forward_smooth, U_mag_mean, TI_mean, k_mean, epsilon_mean, n_cells |
| `rotor1/2/3_plane.csv` | 各 648 | x, y, z, r, theta, U_forward, U_mag, TI |
| `wake_profiles.csv` | 2304 | turbine, dist_D, z_m, dy_m, U_forward, U_mag, TI |
| `power_thrust.csv` | 3 | turbine, z_rotor, u_disk_forward, thrust_N, power_W, power_MW, TI_mean |
| `case_meta.json` | — | 工况与坐标约定 |

速度约定 `U_forward = −U_axial`（沿主流方向为正）。