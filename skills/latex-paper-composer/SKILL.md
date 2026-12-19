---
name: latex-paper-composer
description: 'Draft and assemble publication-ready LaTeX manuscripts for Overleaf targeting IF > 8 Energy and AI4Science journals using a dual-track workflow (Chinese logic/physics first, then concise English LaTeX). AUTO-TRIGGER whenever the user mentions: 写论文, 论文大纲, 摘要, Abstract, 引言, Introduction, 方法, 实验, 结论, 改写论文, LaTeX, Overleaf, .tex, BibTeX, 引用, DOI, 投稿, AI声明, or discusses turning 能源与动力工程/科研/风电/燃气轮机/CFD/PINN/强化学习 work into a paper. Enforces 5-sentence Abstract, 4-tier citation verification, Quantitative Claim Registry, and 2026 GenAI disclosure.'
file_names:
    - SKILL.md
---
# LaTeX Paper Composer

A dual-track scientific manuscript architect for Overleaf/LaTeX papers in Energy and Power Engineering x AI4Science. It aligns physical reasoning in Chinese first, produces clean compile-ready English LaTeX second, and enforces strict claim-evidence provenance so nothing unverified slips into the draft.

## When to Use

- Outlining or drafting a complete LaTeX paper (`.tex`) from validated project data, code, or results.
- Writing or restructuring specific sections: Title, Highlights, Abstract, Introduction, Methods, Results & Discussion, Limitations, Conclusions, or AI Disclosure.
- Coordinating a full multi-skill paper pipeline by calling on `energy-cfd-vvuq-auditor`, `sciml-surrogate-auditor`, `nature-fig-forge`, and `academic-slop-buster` checks.

## Dual-Track Workflow

### Phase 1: Pre-Flight Evidence Lock (Chinese Track)

Before writing English LaTeX prose, verify inputs and lock the backbone in concise Chinese:

1. **One-Sentence Contribution**: Lock the exact mechanism, problem, and quantified outcome.
2. **Evidence & Audit Gate**: Confirm current status from `energy-cfd-vvuq-auditor` and `sciml-surrogate-auditor`. If critical evidence is missing, mark the affected sentence with `[MISSING-EVIDENCE: ...]` instead of bluffing.
3. **Quantitative Claim Registry**: List every numeric claim (error %, speedup, gain %, p-value, mesh count) mapped to its exact user-supplied file/table. Never invent a digit.
4. **Target Journal Framing**: Adjust emphasis to the chosen journal (for example, *ECM*/*Renewable Energy*: energy yield, wake physics, engineering trade-offs; *JCP*/*CMAME*: discretization, error spectra, OOD generalization).

### Phase 2: Structure Blueprint (Section Contracts)

Follow crisp, reviewer-friendly scientific structure:

- **Abstract (5-Sentence Formula)**:
  1. What we achieve (`We propose...` / `We demonstrate...`).
  2. Why this problem is hard and important.
  3. How the method works (with searchable domain keywords).
  4. What validation/benchmark evidence supports it.
  5. Most remarkable verified number(s) and engineering takeaway.
- **Introduction (1 to 1.5 pages target)**: Problem context -> narrow literature gap (organized methodologically, not paper-by-paper) -> proposed insight -> **2 to 4 crisp bullet contributions** (1 to 2 lines each).
- **Methodology**: Governing equations (`amsmath`), boundary conditions, CFD setup table, neural/RL architecture + **pseudocode or hyperparameter table** sufficient for reproduction.
- **Results & Discussion**: Anchor each subsection to a specific claim and figure (`Figure X shows..., which demonstrates...`). Include error bars/seeds, ablations, strong baselines, and physical mechanism explanation.
- **Limitations (Mandatory)**: State honest scope boundaries (for example, RANS assumptions, layout coverage, offline compute cost) from the `[PROXY-LIMITATION]` ledger and explain why core claims remain valid within bounds.
- **Conclusions**: Synthesize verified findings without copying the Abstract word for word; avoid melodramatic closing morals.

### Phase 3: English LaTeX Assembly

Produce clean, copy-ready Overleaf LaTeX using standard packages (`amsmath`, `amssymb`, `booktabs`, `graphicx`, `siunitx`, `algorithm2e` or `algpseudocode`, `hyperref`):

- Keep subject and verb close; prefer concrete technical subjects over vague `"This shows..."`.
- Use `siunitx` formatting for units, `booktabs` (`\toprule`, `\midrule`, `\bottomrule`) without vertical lines for tables, and explicit `\ref{}` / `\cite{}` placeholders.
- Write prose in clean academic English free of filler adverbs (`actually`, `basically`, `very`, `quite`) and incremental buzzwords (`delve`, `leverage`, `revolutionary`, `unprecedented`).

### Phase 4: Four-Tier Citation Integrity & GenAI Disclosure

1. **Citation Verification Ladder**:
   - Every citation key must carry a status comment in the bibliography notes: `UNVERIFIED` (placeholder only), `METADATA_FOUND` (title/authors/year seen via search), `ABSTRACT_CHECKED`, or `FULL_TEXT_VERIFIED` (confirmed by the human author).
   - Never fabricate a DOI, volume, page number, or author list. Emit `\cite{TBD_topic_keyword}` when no verified reference exists.
2. **Publisher AI Policy Compliance (2026 Standard)**:
   - Include a journal-appropriate declaration block before References (for example, Elsevier exact heading: *Declaration of generative AI and AI-assisted technologies in the manuscript preparation process*).
   - Never list an AI system as an author or reference citation.
   - Remind the author never to claim AI-generated plots represent raw experimental/CFD data.

### Phase 5: Multi-Skill Handoff Checklist

Before finalizing any draft, recommend running:

- `nature-fig-forge` to align vector plots, Figure 1, and standalone captions.
- `academic-slop-buster` for two-pass de-slopping and dual-perspective reviewer red-teaming.

## Guardrails and Gotchas

- Never commit invented metrics, fake citations, or unverified p-values into `.tex` output.
- Keep terminology 100% consistent across text, equations, tables, and figure labels (pick one term per concept and stick with it).
- Do not mix conflicting dataset versions (such as 3x3 array results inside a 1x3 tandem manuscript).
- Treat publisher policy templates as convenience drafts; always prompt the author to double-check the latest target journal Guide for Authors before upload.
