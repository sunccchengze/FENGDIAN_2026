# 证据卡：EVID-2026-012 · 论文 Table 1 原表核验与 DOI 复核（2026-12-23 更新）

> 主张类型：**真实**（已发表公开论文全文、DOI 页面及附表原件 `wes-11-4005-2026-t01.xlsx` 逐项复核）
> 边界：仅核验 `wes-11-4005-2026` 的元数据、Table 1 原表中扭矩/转速/功率不确定度、以及正文明确给出的来源口径；**不把它当作仓库自建仪器的实测标定**。

## 1. 引用快照（四级阶梯：`FULL_TEXT_VERIFIED`）

```bibtex
@article{campagnolo2026experimental,
  author  = {Campagnolo, Filippo and Aktan, Hamit Doruk and Bortolin, Davide and Tamaro, Simone and M{\"{u}}hle, Franz V. and Bottasso, C. L.},
  title   = {Experimental wind tunnel dataset of wake and turbine measurements for wind farm control},
  journal = {Wind Energy Science},
  volume  = {11},
  number  = {10},
  pages   = {4005--4040},
  year    = {2026},
  doi     = {10.5194/wes-11-4005-2026},
  url     = {https://wes.copernicus.org/articles/11/4005/2026/},
  note    = {Published 26 Oct 2026; CC BY 4.0; Data description article}
}
```

- 期刊页面 "How to cite" 逐字一致；DOI `10.5194/wes-11-4005-2026` 在页面两处与搜索索引一致。
- 论文 `main.tex` 中 `TBD_g1` 已升级为 **`[FULL_TEXT_VERIFIED]`**：已核实 §2.2 整机额定值 `P_R=46 W`、`Q_R=0.517 N·m`、`Ω_R=850 rpm`、`D=1.1 m`、`z_H=0.825 m`、时间压缩比 80；且 2026-12-23 已获取并入库 Table 1 附表原件 `materials/孙承泽/20261219_G1数据保管/raw/wes-11-4005-2026-t01.xlsx`（SHA-256 `4ca20ef6b72865a1667a8826c0df6c09e6f8572027ac8a64a7f46246a917c1ff`），Table 1 各项数字逐格核实完毕。

## 2. Table 1 原表逐格复核（`wes-11-4005-2026-t01.xlsx`）

| 仓库使用值 | 论文与 Table 1 原表位置 | 判定 |
|---|---|---|
| `D_Q = 0.005 N·m`（95%） | Table 1 原表第 11 行 `Mechanical torque`：`C11` 线性度/分辨率 `0.005 N m`、`D11` 漂移/归零 `0.001 N m`、`F11` 总不确定度 **`ΔQMeas = 0.005 N m`**（注：§2.2.2 的 `±0.002 N·m` 是扭矩仪单项标称，Table 1 总不确定度确为 `0.005 N m`） | ✅ **Table 1 原表逐格证实** |
| `D_OMEGA_REL = 0.002`（95%） | §3.6 明确给出 `0.2%`；Table 1 原表第 8 行 `Rotor speed`：`E8 = 0.2 % Ω`、`F8 = ΔΩ = 0.002 Ω` | ✅ **正文与 Table 1 原表双重证实** |
| `ΔP = √((Ω ΔQMeas)² + (QMeas ΔΩ)²)` | Table 1 原表第 12 行 `Mechanical power`：`F12 = ΔP=(ΩΔQMeas)2+(QMeasΔΩ)2` | ✅ **Table 1 原表逐格证实** |
| `RATED_W=46, RATED_RPM=850` | §2.2 明确给出 | ✅ 全文证实 |
| `±2.00 pp` 保守敏感性包络 | EVID-2026-008 已声明为**开盲前预登记压力测试情景**，明确注明「非 Table 1 数值」 | ✅ 不来自 Table 1；不得当作 Table 1 引用 |
| `u∞` Pitot、密度 `Δρ = 0.01 kg m⁻³`、CTA `Δ|u| = 0.1 m s⁻¹`、`Δγu = Δφu = 0.2°` | §2.1.2 / §3.5 / §3.6 与 Table 1 第 3–4、15–16 行 | ✅ 正文与 Table 1 原表双重证实 |
| 基准数据集 `doi:10.5281/zenodo.18743973`（Double wakes） | §1 "How to cite" / 数据集清单 | ✅ 全文证实，与仓库 `G1_D01` 准入卡一致 |

## 3. 复核过程与入库档案

1. **全文 HTML 逐章读取**：`fetch_page` 抓取 §2.2/§2.2.2/§3.4/§3.5/§3.6 与 Table 1 图注，初步证实 `D_OMEGA_REL=0.002`、额定值与数据集 DOI。
2. **Table 1 原表取回入库**：由项目负责人孙承泽从期刊官网 `https://wes.copernicus.org/articles/11/4005/2026/wes-11-4005-2026-t01.xlsx` 下载原表并上传，现已归档至 `materials/孙承泽/20261219_G1数据保管/raw/wes-11-4005-2026-t01.xlsx`（附可读镜像 `wes-11-4005-2026-t01.md`），逐格核实 `F11: ΔQMeas = 0.005 N m` 与 `F12: ΔP` 合成公式。

## 4. 对仓库的实际动作

- `g1_decision_scorecard.py` 与 `tools/recompute_evid008.py` 现有 `D_Q=0.005 N·m`、`D_OMEGA_REL=0.002` 及正交传播公式已获得原表全量证实（28/28 PASS），无需改数。
- 论文 `main.tex` 的 `TBD_g1` 同步升档为 `[FULL_TEXT_VERIFIED]`。
