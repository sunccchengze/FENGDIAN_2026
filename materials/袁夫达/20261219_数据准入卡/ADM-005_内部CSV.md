# 数据准入卡 ADM-005 · 内部钉版 CSV（model_form_doe / yaw_policies）

- 填卡人：袁夫达｜日期：2026-12-19｜状态：**准入（哈希钉版）**
- 对象：
  - `docs/research/oracle/model_form_doe.csv`（108 行 DOE，SHA256 见 pin 脚本输出）
  - `docs/research/oracle/yaw_policies.csv`（33 流 × 4 策略 × 2 真值 = 264 行）
- 来源：仓库内生成（`mf_campaign.py doe`；基线 2286c49 可复现）
- 用途：R-3/R-4 口径评估、T-HZM 决策评估、图件
- 红线：**只读钉版**——新产物写新文件（如 `*_sameswitch.csv`），禁改原文件
- 标签泄漏风险：无 G1 标签（全为 FLORIS 模型互比 = Proxy）
- 遗留项：无
