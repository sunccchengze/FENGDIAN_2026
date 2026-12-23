# 20261219 · G1 风洞盲测独立数据保管目录（孙承泽 · 数据保管人）

> **隔离红线（院士 R1 清单 §二.1 原文）**：一旦接触 G1 测量标签，**严禁**参与后续建模与盲预测参数选择。
> 公开数据仅称“团队内部封存”。本目录在开盲前**只允许**存入白名单输入（试验条件元数据），**禁止**存入
> `DATA_test_*.nc` 中的功率/载荷标签。

## 目录结构

```
materials/孙承泽/20261219_G1数据保管/
├── README.md                      ← 本文件（保管规则 + 状态）
├── manifest_sha256.txt            ← 全目录文件 SHA256 清单
├── logs/
│   └── access_log.csv             ← 访问日志（谁/何时/读写/用途）
├── raw/                           ← 原样入库的外部材料（只读）
│   ├── Zenodo18743973_README.md       ← 数据集结构说明（用户 2026-12-19 提供）
│   ├── Zenodo18743973_LICENSE.txt     ← CC BY 4.0 许可（sha256 20e04eb7…）
│   └── TestMatrix_xlsx_镜像.md        ← TestMatrix.xlsx 的 agent 可读镜像（68 行×29 列）
├── 数据准入卡_G1_DoubleWakes_TestMatrix.md   ← T-SCZ-03 / T-YFD-04 准入卡
├── T-SCZ-04_封存件接收核验SOP.md              ← 盲预测接收核验流程
├── T-SCZ-05_一次性开盲与区间SOP.md            ← 开盲与块自助区间流程
└── （预留）sealed/                ← D11–D17 建模组封存件（到件后入，带哈希）
```

## 已入库材料（白名单输入，无标签）

| 材料 | 来源 | SHA256 |
|---|---|---|
| `raw/Zenodo18743973_README.md` | Zenodo `doi:10.5281/zenodo.18743973` 数据集 README（用户 2026-12-19 提供） | `90ca73b0e80c1b2c20bb7ed2412e2dddfe5cd0957e6175cbcaade762cc429385` |
| `raw/Zenodo18743973_LICENSE.txt` | 同上，CC BY 4.0 | `20e04eb730ba649492b07836f1debb7445b65727af0fa7dc0d9fea49344c55f2` |
| `raw/TestMatrix.xlsx` | `TestMatrix.xlsx` 原件（Zenodo 18743973，2026-12-23 补入仓） | `670543d91f4ad4f7eea71602fb5bf77d764f0a8d6203e95a1abbaa775f25aa7c` |
| `raw/wes-11-4005-2026-t01.xlsx` | 论文 WES 2026 Table 1 原表（2026-12-23 入仓） | `4ca20ef6b72865a1667a8826c0df6c09e6f8572027ac8a64a7f46246a917c1ff` |
| `raw/TestMatrix_xlsx_镜像.md` | `TestMatrix.xlsx`（Zenodo 18743973）Markdown 镜像 | `b53ec5e42ee83ec874dacba3f071091008a8e5db291b7c5d0023b56ddb759aff` |

- 原始 `TestMatrix.xlsx` 自身 SHA256：`670543d91f4ad4f7eea71602fb5bf77d764f0a8d6203e95a1abbaa775f25aa7c`
  —— **2026-12-23 已取到原件并实测哈希一致**（见 `raw/TestMatrix.xlsx` 与自动镜像 `raw/TestMatrix.md`）。
- 许可：**CC BY 4.0**，引用格式见 LICENSE（Campagnolo, F. et al., WES, 2026）。
- **标签状态（D01 更新 2026-12-19）**：`DATA_test_37.nc`（558 MB）/ `DATA_test_42.nc`（1.66 GB）
  已到**保管人本地** `C:/Users/45120/g1_blind_custodian/`，只读锁定、SHA256 在案
  （`docs/evidence/G1_D01_数据门通过与封存证据包.md`）；**未入仓、未读数值**（零功率泄露）。
  本目录仍无任何 .nc 文件。白名单输入 = TestMatrix 条件元数据 + D01 通道结构/采样率/哈希。
  **开盲前 Power/*、Torque、RotorSpeed、Tower/*、Probe u* 数值仅保管人可读。**

## 访问日志规则

- 每次对本目录（含 sealed/）的读/写，追加一行到 `logs/access_log.csv`：
  `timestamp_utc,actor,role,action,path,purpose,label_contacted(是/否),note`
- 开盲日（T-SCZ-05）前，`label_contacted` 恒为 `否`；一旦为 `是`，该 actor 触发隔离红线。

## 状态

- [x] T-SCZ-03（Day 1–3）：独立只读目录 + 访问日志 + TestMatrix 锁定与准入卡（**元数据部分完成**；
      .nc 标签文件与 xlsx 原件待作者/网络到位，见准入卡遗留表）
- [ ] T-SCZ-04（Day 11–17）：封存件到件后执行 `T-SCZ-04_封存件接收核验SOP.md`
- [ ] T-SCZ-05（Day 18–25）：数据门全过后一次性开盲，执行 `T-SCZ-05_一次性开盲与区间SOP.md`
