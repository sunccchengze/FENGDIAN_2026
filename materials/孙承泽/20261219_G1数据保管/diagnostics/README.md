# G1 开盲后只读诊断（保管人本地运行）

> 状态：脚本已编写；纯函数已在合成数据上单测（`test_diagnostics.py`，11 项通过）。
> **未在真实 `DATA_test_37/42.nc` 上运行**——AI 侧不读取 `.nc`。结果需由保管人本地产生后再入库。

## 通用约束

- 所有脚本只以 `netCDF4` `mode="r"` 打开 `.nc`，不写入、不修改 `.nc`。
- 不读取、不写入 `sealed/`。
- 不产生开盲裁决；裁决只由 `g1_unblind.py` 按锁定判据给出（δ = 1.0 pp，ε = 2.0 pp，不变）。
- 复用 `g1_unblind.py` 的窗口与配对口径（丢弃前 5.0 s = 250 Hz 下 1,250 样本；成对剔除 NaN）。
- 运行前，保管人应在 `logs/access_log.csv` 手工追加一行 `DIAG` 记录（读取哪些文件、用途）。

## 脚本

| 脚本 | 内容 | 需要 .nc |
|---|---|---|
| `d1_power_split_0deg.py` | 0°（test37）WT1/WT2 绝对功率差；+30° 对照；农场增益 g 按机组拆分为 c1 + c2（恒等式已断言） | 是 |
| `d2_checks.py` | (a) test42 三等分（各 1,140 s）平稳性；(b) test37 WT2 的 NaN 聚集性（500 次随机置换）；(c) RefAbs 125 Hz 与 Meas 250 Hz 对账；(d) 250 Hz 总功率 τ_int（Sokal 自动窗，c=5）与 max(2τ, 30 s) | 是 |
| `common.py` | 共用 I/O 与纯函数（只读） | — |
| `test_diagnostics.py` | 纯函数合成数据单测 | 否 |

## 本地运行（Windows，PowerShell 或 cmd 均可）

```
cd materials\孙承泽\20261219_G1数据保管\diagnostics
python -m unittest -v test_diagnostics.py
python d1_power_split_0deg.py --nc-dir "C:\Users\45120\g1_blind_custodian" --out out
python d2_checks.py --nc-dir "C:\Users\45120\g1_blind_custodian" --out out
```

输出为 `out\d1_power_split_0deg.json` 与 `out\d2_checks.json`。`out\` 不入库，除非保管人另行决定。

## 需要保管人核对的假设

- `d2` (c)：假设 125 Hz 第 i 个 RefAbs 样本对应 250 Hz 的 (2i, 2i+1)；若时间轴偏移，对账结果会系统性偏差。
- `d2` (d)：τ_int 在 NaN 线性填补后计算；填补样本数已写入输出。若 2τ > 30 s，锁定规则要求的块长随之增大，须保管人决定。
- `d2` (a)：三等分按样本数等分（每段 285,000 样本 = 1,140 s），段内配对剔除 NaN。

## 与其他文件的关系

- `g1_unblind.py` 的块长口径已在 D2 审计中修改为 `floor(n/L)`；本目录诊断不依赖该口径。
- py_wake 显式 TI 修复与 sameswitch 定位不在本目录，分别位于 `docs/research/scripts/pywake_explicit_ti.py` 与 `docs/research/oracle/sameswitch_worst_case_localization.md`。
