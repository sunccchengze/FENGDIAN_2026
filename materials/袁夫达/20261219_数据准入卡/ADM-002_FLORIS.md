# 数据准入卡 ADM-002 · FLORIS 4.6.6

- 填卡人：袁夫达｜日期：2026-12-19｜状态：**准入（已验）**
- 对象：`floris` Python 包 v4.6.6（.venv 内，`pip show floris` 可复核）
- 来源：github.com/NREL/floris（Apache-2.0）；安装源 pypi.org
- 用途：GCH 模型代理、yaw 开关实验、G1 门后建模（禁 nrel_5MW 硬缩放）
- 版本锁定：4.6.6（`docs/research/scripts/mf_campaign.py` 环境段）
- 标签泄漏风险：无（纯模型库）；输入仅白名单试验条件
- 遗留项：无
