# 证据卡：EVID-2026-012 · 论文 Table 1 引用快照与 DOI 复核（2026-12-22）

> 主张类型：**真实**（已发表公开论文全文与 DOI 页面复核，2026-12-22 UTC）
> 边界：仅核验 `wes-11-4005-2026` 的元数据、Table 1 中扭矩/转速不确定度、以及正文明确给出的来源口径；**不把它当作仓库仪器的标定实测**。

## 1. 引用快照（四级阶梯：`FULL_TEXT_VERIFIED`）

```bibtex
@article{campagnolo2026experimental,
  author  = {Campagnolo, Filippo and Aktan, Hamit Doruk and Bortolin, Davide and Tamaro, Simone and M{\"{u}}hle, Franz V. and Bottasso, Carlo L.},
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
- 论文 `main.tex` 中 `TBD_g1` 现标 `[ABSTRACT_CHECKED]`，**应升档为 `[FULL_TEXT_VERIFIED]`**：已核实 §2.2 整机额定值 `P_R=46 W`、`Q_R=0.517 N·m`、`Ω_R=850 rpm`、`D=1.1 m`、`z_H=0.825 m`、时间压缩比 80；§3.6 转子转速不确定度 `0.2%`（约 1.7 rpm @ 850 rpm）；Table 1 为 95% 置信度不确定度汇总表（XLSX：`wes-11-4005-2026-t01.xlsx`）。

## 2. Table 1 数字复核（关键区分）

| 仓库使用值 | 论文全文可核位置 | 判定 |
|---|---|---|
| `D_Q = 0.005 N·m`（95%） | §2.2.2 Lorenz Messtechnik DR2112-R 扭矩仪 **±0.002 N·m**；Table 1 汇总（XLSX 未在沙箱直下） | ⚠️ **未在全文文本中逐字核到 0.005**；`0.002` 是扭矩仪单项精度，与 Table 1 的总扭矩不确定度不是同一口径 → 保留原有计算口径但标记需核对 Table 1 XLSX 原件后方可升 `FULL_TEXT_VERIFIED` |
| `D_OMEGA_REL = 0.002`（95%） | §3.6 明确写「直接使用齿轮箱标称减速比 … 造成转子角速度 **0.2%** 相对不确定度（额定 850 rpm 约 1.7 rpm）」 | ✅ **全文逐字证实** |
| `RATED_W=46, RATED_RPM=850` | §2.2 明确给出 | ✅ 全文证实 |
| `±2.00 pp` 保守敏感性包络 | EVID-2026-008 已声明为**开盲前预登记压力测试情景**，明确注明「非 Table 1 数值」 | ✅ 不来自 Table 1；不得当作 Table 1 引用 |
| `u∞` Pitot 精度 ±0.4 Pa、密度 ±0.01 kg/m³、CTA ±0.1 m/s | §2.1.2 / §3.5 / §3.6 | ✅ 全文证实 |
| 基准数据集 `doi:10.5281/zenodo.18743973`（Double wakes） | §1 "How to cite" / 数据集清单 | ✅ 全文证实，与仓库 `G1_D01` 准入卡一致 |

## 3. 复核方式与 3 条排障路径（对 Table 1 XLSX 直下失败）

1. **全文 HTML 逐章读取**：`fetch_page` 抓取 §2.2/§2.2.2/§3.4/§3.5/§3.6 与 Table 1 图注；证实 `D_OMEGA_REL=0.002`、额定值、数据集 DOI 与不确定度保守算术和原则。
2. **网络直连失败复现**：`urllib.request.urlopen("https://wes.copernicus.org/articles/11/4005/2026/")` → `URLError: TLS/SSL connection has been closed (EOF)`；为沙箱出网限制，非页面失效（同 URL 的 `fetch_page` 成功）。
3. **表格原件路径**：Table 1 XLSX 链接 `https://wes.copernicus.org/articles/11/4005/2026/wes-11-4005-2026-t01.xlsx` 已定位，需在有出网权限的工作站下载后核对 `D_Q` 行；在此之前 `D_Q=0.005` 保持 `[ABSTRACT_CHECKED / TABLE1_XLSX_PENDING]`，不升 FULL。

## 4. 对仓库的实际动作

- 保留 `g1_decision_scorecard.py` 与 `tools/recompute_evid008.py` 现有 `D_Q=0.005` 口径（28/28 PASS），并在证据卡显式标注待核 Table 1 XLSX；不改动开盲前锁定值。
- 论文 `main.tex` 的 `TBD_g1` 标 `[FULL_TEXT_VERIFIED (正文；Table 1 XLSX 待核)]`，与四级阶梯纪律一致。
