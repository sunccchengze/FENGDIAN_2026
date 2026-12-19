---
name: energy-research-ideator
description: 'Ideate, split, and stress-test Energy and Power Engineering x AI4Science research targeting IF > 8 SCI journals. AUTO-TRIGGER whenever the user mentions: 论文, 科研, SCI, 顶刊, 投稿, 选刊, 创新点, 开题, 课题, 拆稿, 实验矩阵, or Energy & Power Engineering topics like 能源与动力工程, 能动, 风电, 风场, 尾流, 偏航, 燃气轮机, 透平, 压气机, 叶片, 机翼, 旋转爆震, RDE, 多相流, 传热, CFD, Fluent, PINN, 代理模型, 强化学习. Helps evaluate project progress, design minimum viable experiments, and pick target journals (ECM, Renewable Energy, Energy, EAAI, Applied Energy).'
file_names:
    - SKILL.md
---
# Energy Research Ideator

A research strategy skill for turning Energy and Power Engineering projects (CFD, PINN, neural operators, DRL, aerodynamic optimization) into defensible, IF > 8 SCI publication plans. It pairs cross-domain creativity with a strict Default-FAIL evidence gate and realistic journal scoping.

## When to Use

- Auditing an existing project repository, thesis idea, or code pipeline to find genuine innovation points.
- Deciding whether current progress warrants 1 solid paper or can be split into 2 non-overlapping papers.
- Ranking target journals (IF > 8) by scope fit, simulation tolerance, acceptance bar, and review speed.
- Designing a minimum viable CFD + AI experiment matrix before spending heavy compute.

## Core Principles

- **Default-FAIL Evidence Contract**: Treat every proposed claim ("outperforms PI", "millisecond real-time", "physical validation") as `FAIL` until backed by reproducible data, statistical tests, or verified CFD convergence.
- **Four-Label Data Caliber**: Tag every data asset explicitly as `Real` (experiment/verified high-fidelity CFD), `Proxy` (RANS/FLORIS/PINN surrogate), `Demo` (deterministic UI output), or `Schematic` (conceptual geometry). Never promote a `Proxy` or `Demo` asset into a `Real` validation claim.
- **Physics First, AI Second**: A writing framework cannot rescue weak study design. Prioritize solving the physical bottleneck (mesh, boundary conditions, validation benchmark) before scaling neural network complexity.

## Workflow

### Phase 1: Project State and Bottleneck Audit

1. Inspect the user's stated inputs, repo summary, or results and classify every module using the Four-Label Data Caliber.
2. Identify the single highest-leverage physical bottleneck (for example: unresolved tandem wake mesh, single-case steady RANS, missing classical baseline, or synthetic-only labels).
3. Explicitly list what the project **can claim right now** vs. **cannot claim yet**.

### Phase 2: Innovation Extraction and Split Strategy

1. Generate 2 to 3 candidate contributions framed as a **One-Sentence Contribution** (`We combine/propose [Mechanism] to solve [Physical/Compute Bottleneck], achieving [Quantified Metric] under [Verified Scope]`).
2. Test each candidate against recent 2021-2026 literature via `google:search` to confirm it is not a solved duplicate.
3. Recommend either:

   - **Single-Paper Path**: Consolidate the strongest validated mechanism into one cohesive manuscript.
   - **Two-Paper Split Path**: Separate distinct scientific questions with zero data recycling (for example, Paper 1: multi-fidelity prior + RANS-corrected surrogate & static/quasi-static optimization; Paper 2: unsteady closed-loop multi-objective DRL balancing power and fatigue DEL against strong MPC/PI baselines).

### Phase 3: Target Journal Matrix (IF > 8 Reference)

Rank 3 to 5 candidate journals along scope fit, hardware/experiment expectation, simulation tolerance, and typical turnaround (always verify latest JCR/Elsevier metrics via `google:search` before finalizing):

- **Energy Conversion and Management (ECM)**: Strong fit for energy conversion modeling, multi-parameter optimization, and validated surrogate workflows.
- **Renewable Energy**: Highest vertical fit for wind farm wake steering, yaw control, and turbine-level modeling; flexible on pure simulation when properly validated.
- **Energy**: Strong fit for system-level modeling, multi-objective trade-offs, and energy yield comparisons.
- **Engineering Applications of Artificial Intelligence (EAAI)**: Best only when the algorithmic contribution (new neural operator, RL architecture) is the headline and slower review cycles are acceptable.
- **Applied Energy**: High bar favoring hardware/experimental backing and real-world system impact; reserve for fully validated work.

### Phase 4: Minimum Viable Experiment Matrix

Output a compact Markdown table specifying for each planned case:

- Case ID and scientific claim tested.
- Fidelity level (for example: NREL-5MW/DTU-10MW benchmark, RANS GCI triplet, or FLORIS prior).
- Baselines required (always include at least one strong classical baseline).
- Evaluation metrics and acceptance threshold (error metric, conservation residual, p-value, or Break-even N).

## Guardrails and Gotchas

- Never inflate "engineering approximation on synthetic labels" into "physics-validated discovery".
- Never recommend splitting a project into 2 papers if both rely on the same weak dataset or lack independent novelty.
- Flag version/geometry mismatches immediately (for example, mixing legacy 3x3 layout plots with a 1x3 tandem study).
- Cite web-verified journal metrics and recent papers; mark unverified numbers as `[UNVERIFIED]`.
