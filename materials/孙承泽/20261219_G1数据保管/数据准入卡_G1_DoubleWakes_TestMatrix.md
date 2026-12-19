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
| `TestMatrix.xlsx` SHA256 | `670543d91f4ad4f7eea71602fb5bf77d764f0a8d6203e95a1abbaa775f25aa7c`（镜像头注给定） | ⚠️ 待 xlsx 原件复核 |
| 镜像文件 SHA256 | `b53ec5e42ee83ec874dacba3f071091008a8e5db291b7c5d0023b56ddb759aff` | ✅ 已实测 |
| 结构 | Sheet1，68 数据行 × 29 列；合并格 `AC26:AC37`→出版链接已解析 | ✅ |
| .nc 标签文件 | `DATA_test_37.nc` / `DATA_test_42.nc` 等 | ❌ **未获取（数据门未过项）** |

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

## 5. 测面 / 稳态窗 / 系统误差

| 项 | 值 | 状态 |
|---|---|---|
| 尾流测面 | CTA 水平线 @ x=10D (11000 mm) from WT1（37/42/29/34）；7.5D（52/57） | ✅ |
| 探针 | `/FlowData/Probe1..26`，三分量 2 kHz，坐标 (x,y,z)+InitTime | ✅ 结构已知 |
| 采样率 | 快信号 2.5 kHz（方位/轮毂载荷）/ 慢信号 250 Hz（风洞+SCADA）/ 探针 2 kHz | ✅ README |
| 稳态窗 | 时长 1150 s（37）/ 3425 s（42）；**起止稳态窗须 .nc 到位后按 Pitot/功率平台段切** | ❌ 待 .nc |
| 仪器不确定度 / 漂移 / 相关系统误差 | 未随元数据提供（开盲区间包络输入，T-SCZ-05 必需） | ❌ 待 .nc/论文 |
| 备注字段 | 部分行有 “Error in the measurement of the Pitot wind speed…”（13/16/17/27/28 等，**37/42 无此备注**） | ✅ 已核 |

## 6. 白名单 / 标签隔离判定

- **白名单输入（可用于建模）**：本卡 §2–§5 中 ✅/⚠️ 项 —— 试验条件、几何、控制设定、时长、测面位置。
- **标签（开盲前禁止建模者接触）**：`/WTsData/WT1|WT2/Power`（Measured/abs/rel）、`/WTsData/*/Hub loads`、
  探针尾流时序中的**功率响应**。当前保管目录**无任何 .nc** ⇒ 隔离未被破坏。
- **数据门判定（Phase 1，2026-12-19）**：**未过** —— 缺 ① .nc 标签文件本体、② 轮毂高度 H、③ 数值 TI 与定义、
  ④ 独立单机功率/C_T 曲线、⑤ 稳态窗与不确定度元数据。
  按清单红线：**缺项 ⇒ 数据门未过，严禁临时换终点**；预测封存（T-LJF-04）在门过之前**不得执行**。

## 7. 遗留项与后续操作方案

| # | 缺项 | 后续操作（谁/做什么/何时） |
|---|---|---|
| 1 | `DATA_test_37.nc`、`DATA_test_42.nc`（标签，约百 MB 级） | **孙承泽**：向通讯作者邮件索取（清单预案）或在可访问 Zenodo 的网络下载 41 GB 整包中仅这两件；到位后**只入 sealed/ 只读区**，在开盲日前仅保管人可读 |
| 2 | `TestMatrix.xlsx` 原件（复核 sha256 `670543d9…`） | 同上网络条件到位后下载并 `sha256sum` 比对 |
| 3 | 轮毂高度 H、数值 TI/剪切/谱、Re/TSR 记录值 | 从论文 SI（WES 11-4005-2026）或 .nc 元数据提取，补录本卡 |
| 4 | 独立单机功率/C_T 曲线（G1，D=1.1 m） | **袁夫达**：从单尾流分册（`doi:10.5281/zenodo.18732794`）Greedy 单机工况或论文 SI 提取；**严禁** NREL-5MW 硬缩放、**严禁** U³ 修正（R1 清单 T-YFD-03 红线） |
| 5 | yaw 正号几何约定 | .nc `Yaw`/`YawDem` 时序 + 论文坐标图核对后锁定，写入本卡 §2 |
| 6 | 稳态窗起止与不确定度包络 | .nc 到位后由保管人按 T-SCZ-05 SOP 切窗并记录 |
