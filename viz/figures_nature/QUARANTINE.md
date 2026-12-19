# QUARANTINE · 本目录 18 张图件整体封存（2026-12-17）

**封存对象**：`fig1`–`fig9` 及 `extended/` 内全部 PNG/PDF/SVG（合计 18 张，
含 `fig1_tandem_yaw` / `fig3_array` / `fig8_main` 等）。

**封存原因（三条，任一即禁用）**：

1. **3×3 旧口径**：全部基于 3×3 九机阵列（`cases_array.csv` 13 工况），
   而项目展示口径已于冻结期改为 **1×3 三机串列（378 m，3.0D）**。
2. **旧收益数字**：图内/配表含 `+24.04%`、`+67.26%` 等 3×3 偏航收益，
   该口径未经本项目 2026-12-17 复核，与 `docs/evidence/` 权威数字无绑定。
3. **禁止混用**：`HANDOFF.md` §"禁用项"规定 figures_nature 不得进入 1×3 展示
   或论文（fig5 POD 与 fig7 风玫瑰的通用方法论除外）。

**封存要求**：

- 本目录文件**不得**被 1×3 展示、答辩材料、论文、README 引用或复制。
- 需要论文图件者，走孙承泽任务交付的**论文图件规范**（SciencePlots nature +
  Paul Tol 色盲安全 + 矢量 PDF，数据源绑定 `docs/evidence/` 与 oracle），
  另出新图，不从本目录改尺寸复用。
- 解封需 ADR 级决策（`docs/decisions/`），并同步 `README.md`、`viz/README.md`
  与验收清单。

原始生成脚本与数据（`viz/.learnings/`、`cases_array.csv`）保留作历史审计，
不删除——封存是**禁用**，不是销毁。
