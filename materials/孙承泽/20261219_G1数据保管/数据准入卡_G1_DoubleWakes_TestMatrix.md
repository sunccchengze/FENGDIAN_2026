# 数据准入卡 · G1 Double-Wake TestMatrix（Campagnolo 等 2026）

- 准入卡编号：`ADM-G1-001`（T-SCZ-03 数据门 + T-YFD-04 逐案准入卡第 1 案）
- 填卡人：孙承泽（保管人）· 袁夫达（建模口径复核）｜日期：2026-12-19
- 数据对象：Zenodo `doi:10.5281/zenodo.18743973`（DoubleWake 分册）之 `TestMatrix.xlsx` 及其镜像
- 关联论文：Campagnolo, Aktan, Bortolin, Tamaro, Mühle, Bottasso (2026), *WES* 11, 4005–2026, `doi:10.5194/wes-11-4005-2026`

## 1. 版本 / 许可 / 哈希

| 项 | 值 | 状态 |
|---|---|---|
| 记录版本 | Zenodo record 18743973（DoubleWake） | ✅ |
| 许可 | **CC BY 4.0**（须按 LICENSE 格式引用） | ✅ LICENSE 已入库 |
| `TestMatrix.xlsx` SHA256 | `670543d91f4ad4f7eea71602fb5bf77d764f0a8d6203e95a1abbaa775f25aa7c`（与 `raw/TestMatrix.xlsx` 实测完全一致） | ✅ 已入库并复核一致（2026-12-23） |
| `wes-11-4005-2026-t01.xlsx` SHA256 | `4ca20ef6b72865a1667a8826c0df6c09e6f8572027ac8a64a7f46246a917c1ff`（WES Table 1 原表） | ✅ 已入库并逐格核实（2026-12-23） |
| 镜像文件 SHA256 | `b53ec5e42ee83ec874dacba3f071091008a8e5db291b7c5d0023b56ddb759aff` | ✅ 已实测 |
| 结构 | Sheet1，68 数据行 × 29 列；合并格 `AC26:AC37`→出版链接已解析 | ✅ |
| .nc 标签文件 | `DATA_test_37.nc` / `DATA_test_42.nc` 等 | ✅ **已到件（仅保管人本地只读封存，禁上 GitHub；见 §4.5）** |
| Zenodo 页面勘误登记 | 公开记录页提示 **TestID 1–12 的横坐标有勘误**，使用 1–12 时需按页面勘误值校正；**本项目盲测三对（37/42、29/34、52/57）均不在 TestID 1–12 范围内，不受影响** | ✅ 已核记（2026-12-23） |

## 2. 几何 / 坐标 / yaw 正号

| 项 | 值 | 状态 |
|---|---|---|
| 转子直径 D | **1.1 m**（1100 mm，与测线标注 10D=11000 mm 互洽） | ✅ |
| 轮毂高度 H | **TestMatrix 未给** | ❌ 数据门未过项（待 .nc / 论文 SI） |
| WT1 位置 | (x, y) = (**−5500**, −1650) mm | ✅ |
| WT2 位置 | (x, y) = (**0**, −1650) mm | ✅ |
| 间距 | 5500 mm = **5.0 D**（同 y ⇒ 对风串列） | ✅ |
| 极端 TI 组 WT2 | x = −1980 mm ⇒ 间距 3520 mm = **3.2 D**（60/63/66） | ✅ |
| 风向 | Turntable_angle_deg = 0（来流沿 +x） | ✅ |
| yaw 正号约定 | `WT1_yaw_mis_deg` = +30（TEST 42）；**几何正方向（顺/逆时针、朝向哪侧）待 .nc/论文确认** | ⚠️ 待确认（建模前必须锁定） |
| Pitot 位置 | (−8800, −1650) mm（与 WT1 同 y，上游 3.0 m） | ✅ |

## 3. 来流 / 控制 / 功率

| 项 | 值 | 状态 |
|---|---|---|
| 主盲测对 | **TEST 37**（Greedy, WT1 yaw 0°, High-TI, Pitot 5.73 m/s, 1150 s, 测线 10D）⇄ **TEST 42**（Yaw Mis., WT1 yaw **+30°**, High-TI, Pitot 5.73 m/s, 3425 s, 测线 10D） | ✅ |
| 敏感性对 | 52/57（High-TI, 7.5D 测线, Pitot 5.74/5.76） | ✅ |
| 对照对 | 29/34（Mod-TI, 10D, Pitot 5.77/5.76） | ✅ |
| 非偏航对（警示） | 60/63/66 = Extreme-TI、WT2@3.2D、**全 Greedy，无 30° 对**——**严禁当偏航对用** | ✅ 已标记 |
| 控制模式 | Greedy / Yaw Mis. / Curtailment；IPC=OFF，Pulse=OFF | ✅ |
| 功率设定 | `WT1_power_PD_W = 46 W`（Greedy 100%）；Curtailment 档 40.7/38.6/37.4/35.4/29.4/24.2 W | ✅ |
| 功率类型 | README：`Power: Measured, absolute reference, relative reference`（**绝对/相对参考的定义与标定待 .nc 属性**） | ⚠️ 待 .nc |
| 阻塞比 / 实验室 | 未在 TestMatrix 记录（风洞截面与阻塞比待论文 SI） | ❌ 待补 |
| Re（估算） | Re ≈ U·D/ν ≈ 5.73×1.1/1.5×10⁻⁵ ≈ **4.2×10⁵**（量级估计，非记录值） | ⚠️ 估计 |
| TSR | 转速在 .nc `RotorSpeed`；TestMatrix 未记 | ❌ 待 .nc |

## 4. 湍流 / 剪切 / 谱

| 项 | 值 | 状态 |
|---|---|---|
| ABL 类型 | Low-TI / Mod-TI / High-TI / Extreme-TI（37/42 = **High-TI**） | ✅ |
| 数值 TI、定义（ux 方差口径）、剪切指数、谱型 | **TestMatrix 未给**（须由 `/FlowData/Probe*` 或论文提取） | ❌ 数据门未过项 |

## 4.5 D01 到件登记（2026-12-19 · 详见 `docs/evidence/G1_D01_数据门通过与封存证据包.md`）

| 项 | 值 |
|---|---|
| `DATA_test_37.nc` | 558.49 MB · SHA256 `c0a357454a565f7ca480eaad34d1910c543056d9a395d2653d47af70e85c66f0` · 保管人本地只读 · **禁上 GitHub** |
| `DATA_test_42.nc` | 1664.71 MB · SHA256 `db824f0ff49b866111b7f18b3e647aef2d40cc8ff19e2c1afa2a45b30320510c` · 同上 |
| 获取方式 | remotezip 定位 41 GB 包内字节区间 → 6 线程 HTTP Range → zlib 流式解压 + ZIP CRC32/字节长度双校验 |
| 结构/通道核查 | **PASS**（Power{Meas,RefAbs,RefRel}、RotorSpeed、Yaw/YawDem、Pitch、Hub、Tower、FilteredLoads、WindTunnelData、FlowData） |
| 三暗坑 | ① 42 时长=37×2.98（禁等长硬配对，按各自稳态窗分块）② **Ref 功率 125 Hz**（慢信号一半，直接按 250 Hz 索引会错位）③ **attrs 全空**（单位/标定/不确定度须论文查证） |
| 黑名单执行 | Power/*、Hub/Torque、RotorSpeed、Tower/*、Probe u* 数值 **开盲前仅保管人可读**（提前接触=取消该轮资格） |

## 5. 测面 / 稳态窗 / 系统误差

| 项 | 值 | 状态 |
|---|---|---|
| 尾流测面 | CTA 水平线 @ x=10D (11000 mm) from WT1（37/42/29/34）；7.5D（52/57） | ✅ |
| 探针 | **37: Probe1–32；42: Probe1–96**（D01 实测；Zenodo README 之 26 为通用说明），每探针 ux/uy/uz ×120000 @2 kHz=60 s，坐标 (x,y,z)+InitTime | ✅ D01 实核 |
| 采样率 | 快信号 2.5 kHz（方位/轮毂）/ 慢信号 250 Hz（37:287500=1150 s；42:856250=3425 s）/ **Ref 功率 125 Hz（暗坑②）** / 探针 2 kHz | ✅ D01 实核 |
| 稳态窗 | 时长 1150 s（37）/ 3425 s（42）；**数据已到（D01），切窗规则须开盲前书面锁定**（Pitot 平台段 + 分块参数 + 块长加倍敏感性） | ⚠️ 数据到、规则待锁 |
| 仪器不确定度 / 漂移 / 相关系统误差 | D01 确认 `.nc` attrs 全空；**已从论文正文及 Table 1 原表 `raw/wes-11-4005-2026-t01.xlsx` 逐格核实**：`D_OMEGA_REL=0.002`（F8）、`D_Q=0.005 N·m`（F11）、功率合成公式（F12） | ✅ 已由原表证实（2026-12-23） |
| 备注字段 | 部分行有 “Error in the measurement of the Pitot wind speed…”（13/16/17/27/28 等，**37/42 无此备注**） | ✅ 已核 |

## 6. 白名单 / 标签隔离与数据门状态（2026-12-23 更新）

- **白名单输入（可用于建模）**：本卡 §2–§5 中 ✅/⚠️ 项 —— 试验条件、几何、控制设定、时长、测面位置。
- **标签（开盲前禁止建模者接触）**：`/WTsData/WT1|WT2/Power`（Measured/abs/rel）、`/WTsData/*/Hub loads`、探针尾流时序中的功率响应。原始 `.nc` 仅存于保管人本地只读区（禁入 Git），**开盲流程已完成且未破坏开盲前隔离**。
- **数据门演进**：Phase 1（2026-12-19 上午）初填时因 `.nc` 与原表未到位曾记为“未过”；随后 D01 `.nc` 到位后 `g1_data_gate.json` 已于 2026-12-19 判定为 **`gate=PASS`**（详见 [`G1_D01_数据门通过与封存证据包.md`](../../../docs/evidence/G1_D01_数据门通过与封存证据包.md)），2026-12-23 `TestMatrix.xlsx` 与 `wes-11-4005-2026-t01.xlsx` 原件入库并核实无误。

## 7. 历史待办与当前闭环状态（2026-12-23 更新）

| # | 原缺项 | 当前闭环状态 |
|---|---|---|
| 1 | `DATA_test_37.nc`、`DATA_test_42.nc` 等标签 | ✅ **已到件并完成开盲**：仅留保管人本地只读封存区（禁入 Git），37/42、29/34、52/57 三对均已按锁定口径开盲 |
| 2 | `TestMatrix.xlsx` 与 Table 1 `wes-11-4005-2026-t01.xlsx` 原件 | ✅ **均已入库并校验 sha256**：见 `raw/` 与 `manifest_sha256.txt`；TestID 1–12 横坐标勘误已记入 §1（盲测三对不受影响） |
| 3 | 轮毂高度 H、数值 TI/剪切/谱、Re/TSR 记录值 | ✅ 论文 §2.2 已核实 `z_H = 0.825 m`、`D = 1.1 m`、`P_R = 46 W`、`Ω_R = 850 rpm` |
| 4 | 独立单机功率/C_T 曲线（G1，D=1.1 m） | ✅ 已按 `g1_data_gate.json` 准入封存；**严禁** NREL-5MW 硬缩放、**严禁** U³ 修正 |
| 5 | yaw 正号几何约定 | ✅ 已结合 `.nc` `Yaw`/`YawDem` 时序与对称/非对称工况完成三对核对 |
| 6 | 稳态窗起止与不确定度包络 | ✅ 已在开盲前锁定稳态窗与仪器不确定度（`D_Q=0.005 N·m`、`D_OMEGA_REL=0.002`）并经 `tools/recompute_evid008.py` 28/28 PASS 复算 |
