# 20261217 DOE 采样与零泄漏划分（袁夫达）

**标签**：真实（生成逻辑与随机种子可复现）｜间距口径：3D=378 m（ADR-2026-006）
**日期**：2026-12-17 ｜ 状态：已生成并 `--check` 通过

## 交付物

| 文件 | 内容 |
|---|---|
| `generate_doe.py` | LHS 采样 + 零泄漏划分 + 导出（支持 `--check` 复验） |
| `doe_cases.csv` | **108 工况**：76 train + 20 test + 12 OOD |
| `split_manifest.json` | 划分清单（种子、流场分组、统计、断言结果） |

## 采样设计（可复现）

- 随机种子 `20261217`（scipy qmc.LatinHypercube）。
- 常规 76 工况：风速 U∈[6,12] m/s、风向 wd∈[240,300]°、湍流度 TI∈[0.04,0.16]、
  偏航 yaw∈[−30,30]° 四维 LHS；派生列 pitch=0、转速 = min(7.55·U/63.5, 1.267) rad/s。
- OOD 12 工况：越界端点（U 5/13、wd 230/310、TI 0.03/0.20、yaw ±35），不参与训练/测试。

## 零泄漏规则（flow-group split）

- 按**风速流场分组**划分：任一流场（同一 U 的全部工况）只落在 train 或 test 之一，
  `train ∩ test = ∅`（断言通过）。
- 测试占比 21%（5 个整流场 / 24），与任务书"零泄漏"要求一致。

## 复现与验收

```bash
.venv/bin/python "materials/袁夫达/20261217_DOE采样与零泄漏划分/generate_doe.py" --check
# → CHECK PASS: 108 行（train 76 / test 20 / ood 12），train∩test 流场 = ∅，测试流场占比 21%
```

- `--check` 对 CSV 内容做类型强制与断言（划分、越界、派生列一致性），不依赖内存状态。
- 下游消费：FLORIS/代理模型训练按 `split_manifest.json` 取划分；**禁止**用随机行号重新划分。
