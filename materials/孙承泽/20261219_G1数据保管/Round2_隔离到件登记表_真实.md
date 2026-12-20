# Round 2 隔离到件登记表（G1 DoubleWake：29/34 与 52/57）

- 标签：**真实**（仅登记到件元数据；不含任何功率通道、测量值或派生统计量）
- 登记人：孙承泽（保管人）｜登记日期（沙箱 UTC）：2026-12-20
- 来源：Zenodo `doi:10.5281/zenodo.18743973`（DoubleWake 分册，`DoubleWake.zip`），经 HTTP Range 切片下载，CRC32 与长度校验（保管人工作站执行，用户报告）
- 数据存放：保管人本地隔离目录（不入 Git，不入本仓库）。仓库内不保存 `.nc` 文件，不保存本地用户路径。

## 1. 到件登记

| 文件名 | 大小（用户报告） | SHA-256（用户报告） | 状态 | `power_channels_read` |
|---|---|---|---|---|
| `DATA_test_29.nc` | 528.76 MB | `14cd75a2633c89951c8f9fdfba1b9a7338248d6fd2e8acd1580fc62516ecef1f` | `received_not_opened` | `false` |
| `DATA_test_34.nc` | 1789.87 MB | `58a72836cc234fe4c9ef22b5024e687d3a63119a7584f0d8b8a389399449bca7` | `received_not_opened` | `false` |
| `DATA_test_52.nc` | 524.91 MB | `6292d489972b8d144e18831e7f71eef488c2fd9082b7027f294ba098fe64596d` | `received_not_opened` | `false` |
| `DATA_test_57.nc` | 463.67 MB | `986d8a8b95f0aac159969a7c211d3a786f0c280add61f7d5d089a68ae3c850e1` | `received_not_opened` | `false` |

- 以上大小与哈希均为用户在工作站上报告的值，**AI 侧未访问这四个文件，未复算**。保管人应在工作站核对：

  ```
  Get-FileHash -Algorithm SHA256 .\DATA_test_29.nc
  (Get-Item .\DATA_test_29.nc).Length
  ```

- Round 1 的 `DATA_test_37.nc`、`DATA_test_42.nc` 及其封存文件、归档报告**未被修改或覆盖**。

## 2. 白名单元数据核对（对照 `raw/TestMatrix_xlsx_镜像.md`）

| TEST_ID | 工况 | ABL | Pitot 风速 (m/s) | 时长 (s) | WT1 (x, y) mm | WT2 (x, y) mm | 偏航 | 测线 | 文献链接列 |
|---|---|---|---|---|---|---|---|---|---|
| 29 | Greedy（基线） | Mod-TI | 5.77 | 1140 | (−5500, −1650) | (0, −1650) | 0° | 10D（11000 mm） | `wes/5/647/2020`（已列出） |
| 34 | Yaw Mis. | Mod-TI | 5.76 | 3950 | (−5500, −1650) | (0, −1650) | 30° | 10D（11000 mm） | `wes/5/647/2020`（已列出） |
| 52 | Greedy（基线） | High-TI | 5.74 | 1130 | (−5500, −1650) | (0, −1650) | 0° | 7.5D（8250 mm） | 空 |
| 57 | Yaw Mis. | High-TI | 5.76 | 1000 | (−5500, −1650) | (0, −1650) | 30° | 7.5D（8250 mm） | 空 |

核对结论：
- 29/34 与 52/57 的 WT1–WT2 间距均为 5500 mm（WT2 在 x = 0），即 **5.0D**（按 D = 1.1 m），**不是 7.5D**。7.5D 仅是 52/57 的尾流测线位置（8250 mm）。
- 29 → 34 的 Pitot 风速变化为 −0.01 m/s；52 → 57 为 +0.02 m/s。
- 四个文件在 TestMatrix 的 `Test_Start_Data_Time` 列均为占位符 `01-Jan-2016 00:00:00`，无法据此判断实验先后或日际漂移。
- 29/34 行的文献链接列指向 `https://wes.copernicus.org/articles/5/647/2020/`，52/57 行该列为空。

## 3. 限制条款（须写入封存 manifest，待封存时执行）

- **L1（29/34）`secondary_validation_literature_exposure_risk`**：`TestMatrix` 中 29/34 关联已发表文献 `https://wes.copernicus.org/articles/5/647/2020/`。该文献可能已公开这两个工况的结果；对 29/34 的任何"独立验证"表述须带此风险标记。
- **L2（52/57）同间距换测线**：52/57 与 29/34 的主要差别不是间距，而是尾流测线（10D → 7.5D）。52/57 **不是间距外推测试**，也不得表述为间距外推。
- **L3（52/57）入流风速差**：Pitot 风速差 +0.02 m/s（约 +0.35%）。按三次方律的一阶估计，对应功率灵敏度约 +1.05%。这是解析估计，不是模型结果；封存时须另行由模型计算，不得直接以该估计代替。
- **L4（全部四个文件）时间戳占位**：`Test_Start_Data_Time` 均为占位符，无法辨识实验先后与日际漂移。

## 4. 预测输入候选（尚未用于任何预测，待确认）

| 标签 | 名义 TI（轮毂） | 剪切指数 α | 来源 |
|---|---|---|---|
| Mod-TI（29/34） | 6.0 % | 0.14 | `g1_data_gate_patch_v2.json`，`wes-11-4005-2026` §2.1.1 |
| High-TI（52/57） | 13.5 % | 0.21 | 同上 |

## 5. 预测状态：**未生成，未封存**

本登记表不包含任何预测值 `g`、预测哈希或 `v1_baseline` / `v2_explicit_ti` 结果。未生成的原因与待决事项见 `docs/project/2026-12-19_Round2四件套准入与预备.md` 的 Round 2 节。

简述：
1. 协议 `materials/袁夫达/20261219_G1模型/G1_封存预测前协议与来源记录.md` 规定，封存前须通过独立曲线适配、双机 5D 模型实现、I/O 契约、TI 检查，并经盲测隔离复核。其中盲测隔离复核尚未有记录。
2. 现有 `predict_g1_floris.py` 把 Round 1 参数写死（U = 5.73 m/s，TI = 13.5 %，α = 0.21），并直接写入 `sealed/g1_prediction_sealed.json` 与 `SEAL_MANIFEST.sha256`。**直接运行会覆盖 Round 1 的封存文件，禁止运行。** Round 2 需要另写脚本，输出到 `sealed/` 之外。
3. "v1_baseline 沿用 Round 1 未修 TI 通道" 在现有代码中找不到对应的 FLORIS 版本：现有 FLORIS 预测已显式传入 TI 并断言 TI 被消费。未修 TI 的路径只存在于 py_wake 的 `pywake_wf()`（常数 k，TI 不被消费），它不是 G1 预测模型。v1 的定义需要确认。
4. 52/57 的测线位置（7.5D）不进入 FLORIS 输出的机组功率，因此不改变预测值；测线只影响测量侧。
