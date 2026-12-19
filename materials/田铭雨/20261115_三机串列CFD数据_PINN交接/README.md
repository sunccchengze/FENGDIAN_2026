# 20261115_三机串列CFD数据_PINN交接 · 入库台账

| 项目 | 内容 |
|---|---|
| 交付日期 | 2026-11-15（事件日期）；2026-12-17 入库（随厉今飞 `20261217_三风机PINN项目快照` 的 zip 到达，按 [`materials/README.md`](../../README.md) 规则 1「按内容主责分类」归位本目录） |
| 主责人 | 田铭雨（Fluent CFD）；接收方为 PINN/优化侧（zip 内原始顶层目录名即「三机串列_CFD数据_交接」） |
| 源 zip | `三机串列_CFD数据_PINN交接_20261115(1).zip` ≡ `(2).zip`（两份逐字节相同，sha256 `22736548920c2d43e3f4b2ed74a70d56a42ae5541537110d46abaa3d2c481dc3`）；按规则 5「交付包只留解压件」核对后删除，原件可从入库提交取回 |
| 解压件校验 | 本目录 `SHA256SUMS.txt`（52 个文件，`ci/repo_quality.py` 逐文件校验） |
| 数据标签 | **真实**（离线 CFD 计算记录；**非实测**）；串列干扰量与尾流剖面 **❌ 不能说**，见下 |

## 1. 内容

6 个稳态 MRF 工况（同一套几何/网格，Poly-Hexcore 1,055,511 单元，三机串列 378 m = 3D，9 m/s 基准、TI 10%）：

| 目录 | 风速 (m/s) | 湍流模型 | 三台总功率（交付自述） |
|---|---:|---|---:|
| `cases/case_07_keps` | 7.0 | k-ε | 2.69 MW |
| `cases/case_08_keps` | 8.0 | k-ε | 4.04 MW |
| `cases/case_085_keps` | 8.5 | k-ε | 4.83 MW |
| `cases/case_09_keps` | 9.0 | k-ε | 5.71 MW |
| `cases/case_10_keps` | 10.0 | k-ε | 7.86 MW |
| `cases/case_09_komega` | 9.0 | k-ω SST | 5.80 MW（对照，**不得与 k-ε 混入同一训练集**） |

配套：`README_交接说明.md`（交付方自述，含仿真设置、一致性校验与 7 条限制）、`cases_wind_keps.csv`（5 行 18 列直接可训练）、`cases_wind_komega.csv`、`数据索引.csv`。

**与旧交付的关系**：`case_09_keps` ≡ `materials/田铭雨/20261024_三机串列双模型对比/k-epsilon_data/`、`case_09_komega` ≡ `k-omega_data/`（rotor 平面 CSV sha256 逐字节相同），即新包 = 旧两套 + 新增 4 个 k-ε 风速工况。

## 2. 可用性判定（2026-12-17 复核，权威见证据卡）

- **单机推力/功率（T1）**：沿用 [`EVID-2026-003`](../../../docs/evidence/EVID-2026-003_三机串列CFD数据可用性核查.md) 的收窄表述——与 FLORIS 同量级、两模型交叉核对可上屏；
- **串列干扰量、盘面平均、尾流剖面**：**❌ 不能说**。[`EVID-2026-006`](../../../docs/evidence/EVID-2026-006_盘面取样双法复核.md) 对本包 6 工况复核：盘面越界点 40–45%、wake_profiles 相邻探针同值率 77.6%、交付口径 T2/T1 ≈ 1.00 与自述亏损失配——**问题与旧包同源（同一提取脚本），判否结论扩展到新包**；
- **两法积分一致性**：✅ 1.295% < 2%（积分没算错，坏在采样点）；
- **入库门禁**：任何后续批量导出必须先过 `python3 docs/research/scripts/validate_cfd_export.py cases/` 全 PASS（本包当前 27 PASS / 22 FAIL，**不得直接进训练集**）。

## 3. 复现

```bash
.venv/bin/python docs/research/scripts/verify_disk_sampling_2methods.py      # 双法复核
.venv/bin/python docs/research/scripts/validate_cfd_export.py "materials/田铭雨/20261115_三机串列CFD数据_PINN交接/cases"
```
