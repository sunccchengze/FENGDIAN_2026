# 注意：`G1_开盲报告.raw_first_run_superseded_nan_bug.json` 已作废（不得据此裁决）

- **文件性质**：2026-12-19 14:52 UTC 首次开盲运行的原始输出，内容未做任何改动（仅重命名）。
- **作废原因**：脚本实现缺陷，导致 `g_meas_pp = NaN`，判据因 NaN 落入 `NO-GO` 分支，报告中的 `NO-GO` 为假结论。
  - 缺陷①：用 2.5 kHz 的 `Time` 推导稳态窗与 `dt`（`dt = 0.0004 s`），却索引 250 Hz 的 `Power/Meas`，窗口索引错 10 倍（`12500` 代替 `1250`）。
  - 缺陷②：未过滤 `DATA_test_37.nc` 中 `WT2` 的 `1,373` 个 `NaN` 样本，整段均值为 NaN。
- **修复位置**：`g1_unblind.py`（250 Hz 索引、成对剔除 NaN、移除未入锁的 Pitot 选窗、非有限数值判为 INVALID）；合成单元测试 `test_g1_unblind.py` 15 项通过。
- **访问日志对应行**：`logs/access_log.csv` 中 `UNBLIND-END ... report=G1_开盲报告.json`（当时的文件名，即本文件）。
- **有效结果的来源**：见 `docs/audits/2026_12_19_g1_37_42.md`（以修复后口径复算，裁决 HOLD）。修复后脚本的正式复跑报告尚未生成，需保管人决定是否复跑并记录。
