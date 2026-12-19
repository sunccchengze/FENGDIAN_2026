# 20261217 多保真训练与三基线对比（厉今飞 T2）

**标签**：真实（流水线代码与自检）／**合成标签**（自检数据，非物理结论）
**命名**：按 [ADR-2026-006 §3](../../../docs/decisions/ADR-2026-006-统一基准间距3D与主线口径.md)，
本目录产出统称 **PG-MFS（Physics-Guided Multi-Fidelity Surrogate）**；
未加 PDE 残差项前**禁止**称 Physics-Informed。

## 交付物

| 文件 | 内容 | 状态 |
|---|---|---|
| `train_multifidelity.py` | ≥5 种子 × 三基线训练、误差表、OOD、离线时长+在线时延（含硬件）；**〔R1 2026-12-19 重构〕** 增 `--tracks/--baselines/--cost` 三模式（委托 `../20261219_三轨重构与基线/r1_eval.py`），**`breakeven_n` 启发式已删**（R-5），成本改真实分账 | ✅ 可运行（`--selftest` PASS） |
| `report_selftest.json` | 合成数据自检报告（由 `--selftest` 生成） | ✅ 实跑产出 |
| 真实数据 `report_real.json` | 需多保真数据目录（`x_hi/y_hi/x_lo/y_lo/x_ood/y_ood.npy`） | ❌ 数据未到位 |

## 声明（必须随任何引用一起出现）

1. **合成标签**：自检数据为数学构造，不代表风场物理；真实模式数据到位前，
   本目录任何数字不得写进论文/答辩。
2. **无 PDE 残差项**：当前损失只含数据项；称谓与能力边界见上。
3. 误差表需分层报告（剪切段、大偏航段）与 OOD 曲线——真实数据字段就位后
   在 `run_one()` 输出中补齐（骨架已留 `rmse_ood`）。
4. **〔R1 口径〕** “−73.4% / p=1.4×10⁻⁵ / Break-even N*=0.8” 已撤回；正对照与三轨、成本分账见 [`../20261219_三轨重构与基线/`](../20261219_三轨重构与基线/)（T-LJF 报告）。

## 复现

```bash
.venv/bin/python "materials/厉今飞/20261217_多保真训练基线/train_multifidelity.py" --selftest
# → SELFTEST PASS；报告 report_selftest.json（seeds=[11,22,33,44,55]）
.venv/bin/python ".../train_multifidelity.py" --data <多保真数据目录>   # 真实模式
```
