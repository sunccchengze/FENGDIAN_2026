---
name: nature-fig-forge
description: 'Design and generate publication-grade Matplotlib/Python scientific plotting scripts and standalone captions aligned with Nature, Elsevier (ECM/Renewable Energy/Applied Energy), and IEEE standards using SciencePlots and Paul Tol colorblind-safe palettes. AUTO-TRIGGER whenever the user mentions: 配图, 科研配图, 画图, 作图, 出图, 绘图, 可视化, 云图, 曲线图, 对比图, Figure, Figure 1, 图注, Caption, 矢量图, PDF, EPS, SVG, Matplotlib, SciencePlots, Nature风格, or needs figures for 论文/科研/答辩/能源与动力工程/CFD/风电/尾流/PINN/强化学习.'
file_names:
    - SKILL.md
---
# Nature Fig Forge

A scientific visualization skill for producing crisp, vector-first, colorblind-safe figures and standalone captions tailored to IF > 8 Energy, Fluid Mechanics, and AI4Science journals. It draws directly on `SciencePlots` conventions and strict anti-fabrication integrity rules.

## When to Use

- Writing Matplotlib/Python scripts to render real CSV/NPZ/CFD/PyTorch results into journal-ready PDF/EPS/SVG figures.
- Designing **Figure 1** (graphical abstract / pipeline / key mechanism + headline result).
- Upgrading raw or cluttered notebook plots into cohesive multi-panel publication figures.
- Writing standalone captions and verifying figure-text consistency before Overleaf compilation.

## Core Design System (Nature / Elsevier / IEEE Standard)

- **Library Baseline**: Prefer `scienceplots` (`plt.style.use(['science', 'nature'])` for sans-serif Nature/Energy style, or `['science', 'ieee']` for compact single-column black-and-white-safe figures). Provide a pure `matplotlib.rcParams` fallback if `scienceplots` or system LaTeX is unavailable.
- **Exact Column Widths**:
  - Single-column: `3.5 in` (89 mm).
  - 1.5-column: `5.5 in` (140 mm).
  - Full-width double-column: `7.2 in` (183 mm).
- **Typography & Lines**: Sans-serif (`Arial`, `Helvetica`, or `DejaVu Sans`), panel labels `(a)`, `(b)`, `(c)` bold top-left outside plot area, minimum `7-8 pt` printed tick/label text, line width `1.0-1.5 pt`, frameless legends, inward ticks on clean axes.
- **Colorblind & Grayscale Safety**:
  - Use **Paul Tol** or **Okabe-Ito** discrete colorblind-safe palettes (never default `jet`/`rainbow` colormaps).
  - Pair distinct colors with distinct line styles (`-`, `--`, `:`, `-.`) or marker shapes so plots remain readable in grayscale print.
  - For continuous CFD flow fields (velocity deficit, vorticity, pressure), use perceptually uniform sequential maps (`viridis`, `cividis`, `inferno`) or centered diverging maps (`RdBu_r`, `coolwarm`) anchored at zero for residuals/differences.
- **Export Hygiene**: Always export vector `.pdf` (or `.eps`/`.svg`) for line/bar/scatter plots and >= 300-600 dpi `.png` for dense flow-field rasters/preview checks.

## Workflow

### Phase 1: Figure Role and Data Integrity Check

1. Confirm each figure's exact scientific message (one core claim per panel).
2. Verify the data source tag (`Real`, `Proxy`, `Demo`, `Schematic`) and layout scope (for example, do not accidentally plot legacy 3x3 data inside a 1x3 figure).
3. Never synthesize or fabricate numerical arrays to "fill in" missing curves. If raw data is unavailable, emit a clean plotting script template expecting the user's real CSV/NPZ columns.

### Phase 2: Layout Blueprint

- Specify grid geometry (`ncols x nrows`), shared axes, colorbar placement (never overlapping data), aspect ratio matching exact target journal column width, and callout annotations pointing to the physical takeaway.
- For **Figure 1** (the most read figure): combine problem/physics schematic + proposed framework + single strongest verified quantitative result cleanly.

### Phase 3: Reproducible Script Generation

Provide a complete, runnable Python script that:

- Sets seed, fonts, `rcParams`/`scienceplots`, and explicit `figsize` matching print dimensions.
- Loads real data cleanly from a clearly marked path.
- Applies tight layout with `bbox_inches='tight'` and `pad_inches=0.05`.
- Saves both editable vector `.pdf` and preview `.png` (plus an optional grayscale readability check).

### Phase 4: Standalone Caption Writing

Write a crisp caption readable without checking the main text:

1. Concise bold title summarizing the finding (not just "Velocity profile").
2. What each panel `(a)`, `(b)`, ... displays, including units, normalization definitions, and data caliber.
3. Statistical definitions (error bars: SD vs. 95% CI, sample size $n$, random seed count).
4. Exact physical/numerical conditions (wind speed, TI, mesh/model version).

## Guardrails and Gotchas

- Never use generative image AI to invent, clean up, or alter CFD contours, experimental photos, or quantitative plots; Elsevier and Springer Nature strictly prohibit it.
- Never omit units, normalization denominators, or colorbars on flow-field figures.
- Avoid 3D bar charts, dual y-axes unless physically necessary, and overcrowded legends (> 6 curves without direct labeling).
