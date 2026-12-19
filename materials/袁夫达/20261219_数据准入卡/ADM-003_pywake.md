# 数据准入卡 ADM-003 · py_wake 2.6.20

- 填卡人：袁夫达｜日期：2026-12-19｜状态：**准入（已验，附观察）**
- 对象：`py_wake` v2.6.20（DTU Wind Energy，MIT/Apache 类开源许可，包内 LICENSE）
- 来源：pypi.org（`docs/research/scripts/mf_campaign.py` 交叉验证依赖）
- 用途：Bastankhah-2014 等交叉模型对比（fig1）
- **已观察限制（非阻塞）**：`UniformSite` 的 TI 参数对 `AEP` 不生效（T-YFD-01
  实测 ti=0.04/0.10/0.20 功率完全相同；per-case ti 数组被拒）。凡用 py_wake 的
  TI 相关结论必须注明该限制或改用支持 TI 的站点类。
- 标签泄漏风险：无
- 遗留项：与 floris TI 口径差异已记录于 T-YFD-01 报告
