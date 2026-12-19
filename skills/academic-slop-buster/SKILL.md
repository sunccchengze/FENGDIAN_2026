---
name: academic-slop-buster
description: 'Strip AI-writing tells (wording and deep structural cliches) from academic prose and run a rigorous dual-perspective pre-submission peer review (Energy/Fluid Physics Reviewer + AI/ML Reviewer). AUTO-TRIGGER whenever the user mentions: 去AI味, 降AI, humanizer, slop, 润色, 学术润色, 审稿, 模拟审稿, 审稿意见, 挑刺, 论文体检, 拒稿, 修稿, rebuttal, or asks to polish or review any 论文/科研/SCI/摘要/草稿 in 能源与动力工程, 风电, 燃气轮机, CFD, PINN, or AI4Science. Synthesizes slopbuster academic rules, sloptrim precision rewriting, and reviewer protocols without distorting facts, equations, or citations. Do NOT use for writing new full papers from scratch (use latex-paper-composer).'
file_names:
    - SKILL.md
---
# Academic Slop Buster & Reviewer Red-Team

A two-in-one quality gate that eliminates detectable AI prose and structural cliches, then critically reviews the manuscript from both an Energy/Fluid Physics reviewer lens and an AI4Science/ML reviewer lens. Every edit preserves exact facts, equations, units, and citation keys.

## When to Use

- Removing AI tone ("delve", "pivotal", "not X but Y", melodramatic wrap-ups, nominalization chains) from English or Chinese academic drafts.
- Checking whether a draft actually reads like an experienced domain researcher wrote it.
- Simulating harsh, realistic peer review for *ECM*, *Renewable Energy*, *Energy*, *Applied Energy*, *EAAI*, *JCP*, or *CMAME*.
- Producing a priority-ranked revision checklist before submission.

## Mode A: Two-Pass Academic Humanizer

Apply two distinct passes rather than simple synonym swaps:

### Pass 1: Subtract AI Tells (Wording + Structure)

- **Banned Stock Vocabulary**: Cut filler transitions and hype words (`delve`, `leverage`, `utilize`, `pivotal`, `crucial`, `underscore`, `testament`, `landscape`, `realm`, `holistic`, `synergistic`, `revolutionary`, `unprecedented`, `groundbreaking`, `meticulous`, `robust` when unquantified).
- **Structural De-Slopping** (critical because basic word-swappers miss these):
  - Break symmetrical "not X, but Y" / "不是……而是……" rhetorical pairs.
  - Eliminate tidy moralizing wrap-ups ("Overall, this study paves the way for a brighter sustainable future..."). End on concrete findings or bounded implications.
  - Dismantle formulaic three-item abstract noun lists and repetitive paragraph openers (`Furthermore, ... Moreover, ... Additionally, ...`).
- **Syntax Precision**: Move subject and verb close together; cut empty hedging (`may potentially`, `could possibly`); break dense nominalization chains (`the optimization of the reduction of...` -> `reducing...`).
- **Chinese Academic Pass**: When polishing Chinese drafts, preserve exact domain terms, break stiff translationese (`被……所……`), remove redundant connectives, and verify tight logical causality.

### Pass 2: Restore Scholarly Voice and Grounding

- Vary sentence cadence naturally (mix compact declarative findings with precise analytical sentences).
- Replace vague praise with concrete mechanism, boundary condition, or magnitude (`significantly improves` -> `reduces mean absolute error by X% under Y inflow`, **only** if X and Y are present in the input).
- **Zero Fact Mutation**: Never alter equations, LaTeX commands, citation keys, units, or numbers. Where a sentence needs a real number the author has not supplied, insert `[NEEDS-DATA: <metric>]` instead of inventing prose filler.

## Mode B: Dual-Perspective Reviewer Review

Evaluate the manuscript independently under two personas (never merge them into polite generic feedback):

1. **Reviewer 1: Energy & Fluid Physics Specialist**
   - Audits governing equations, boundary conditions, GCI/mesh validity, turbulence model bias, wake physics interpretation, energy balance, and experimental/benchmark fidelity.
2. **Reviewer 2: AI4Science & Numerical Methods Specialist**
   - Audits label provenance (synthetic vs. high-fidelity), leakage-free splits, spectral bias / peak errors, multi-seed statistical significance, strong classical baselines, OOD generalization, and fair offline+online Break-even compute accounting.

### Output Format for Review Mode

- **Readiness Verdict**: `MAJOR REVISION`, `MINOR REVISION`, `DESK-REJECT RISK`, or `READY FOR SUBMISSION`.
- **AI-Tell Audit**: Exact flagged phrases/structures + 0-10 readability/human-ness estimate (qualitative rubric: 0-3 obvious AI, 4-6 mixed, 7-8 clean scholarly, 9-10 sharp expert voice).
- **Priority-Ranked Action Items** (P0 Blocker / P1 Major / P2 Minor): Location | Reviewer Lens | Issue Type (`Validity` / `Reporting` / `Baseline` / `Structure` / `Prose`) | Exact Problem | Bounded Fix.
- **Section-Linked Comments**: Short verbatim anchors only for sections actually provided. Do not invent comments for absent sections.

## Guardrails and Gotchas

- Never flatten technical precision or remove necessary scientific caution just to sound punchier.
- Never fabricate missing numbers during rewriting; flag them explicitly for the author.
- Keep reviewer feedback direct, technical, and respectful; distinguish fatal validity defects from optional stylistic preferences.
