---
name: skill-architect
description: Architect and build production-grade AI Agent Skills (SKILL.md or multi-file skill packs) through Socratic requirement discovery, modular Unix-style design, progressive disclosure, production guardrails, and adversarial verification. Use whenever the user wants to design a new skill, create a SKILL, turn a workflow or personal style into a reusable skill, or refactor and upgrade an existing skill.
allowed-tools: skills
file_names:
    - SKILL.md
---
# Skill Architect

A meta-skill for designing, stress-testing, and packaging reusable AI Agent Skills. It combines Socratic spec discovery, progressive disclosure, modular single-responsibility design, production guardrails, and adversarial validation.

## When to Use

- The user wants to create a new skill from scratch (creative, analytical, or engineering).
- The user wants to turn a repeatable workflow, prompt, or conversation into a reusable skill.
- The user wants to upgrade or refactor an existing skill for higher reliability.

## Core Architecture (5 Pillars)

- **Socratic Spec Gate (Superpowers)**: Never draft blindly. Clarify triggers, boundaries, inputs, and failure modes before writing a single line.
- **Progressive Disclosure (Anthropic Skills)**: Keep `description` sharp for routing, `SKILL.md` concise (under 500 lines), and offload heavy templates or scripts to `references/` or `scripts/` on demand.
- **Unix Single-Responsibility (Fabric)**: One skill, one clear job, with an explicit Role, Steps, and Output Contract.
- **Production Guardrails (System Prompt Patterns)**: Calibrate freedom level per step, prevent fabricated paths/facts, and enforce strict tool discipline.
- **Adversarial Eval (Promptfoo)**: Stress-test every draft against positive triggers, negative non-triggers, and edge cases before saving.

## Workflow

### Phase 1: Socratic Discovery and Spec Lock

1. Assess whether the request truly warrants a skill. If it is a one-off task or rapidly changing ad-hoc query, explain why a normal prompt is better and offer to handle it inline instead.
2. Ask 2 to 4 deep, targeted questions (use `ask_question` for bounded choices, or concise prose for open-ended domain nuance) to lock down:
   - **Trigger and Non-Trigger Boundaries**: What exact user intents should activate this skill, and what similar intents should NOT activate it?
   - **Complexity Tier**: Should this be a lightweight single-file skill (e.g., writing style, thinking framework) or a multi-file pack with `references/`, `assets/`, or `scripts/` (e.g., complex engineering, data pipelines)?
   - **Input/Output Contract**: What inputs does it expect, and what exact deliverable format must it produce?
   - **Hard Constraints and Anti-Patterns**: What mistakes, tone issues, or hallucinations must be explicitly prevented?
3. Summarize the locked 1-paragraph Skill Spec and confirm with the user before drafting (skip confirmation only if the user explicitly provided all specs and asked to build immediately).

### Phase 2: Structure and Freedom Calibration

1. Choose the packaging layout:
   - **Single-File**: Only `SKILL.md` when instructions and examples fit cleanly under 300 lines.
   - **Multi-File**: `skills/<kebab-name>/SKILL.md` plus `references/`, `assets/`, or `scripts/` when domain docs, templates, or deterministic scripts would bloat `SKILL.md`.
2. Calibrate Degrees of Freedom for each step:
   - **Low Freedom**: Exact commands, schemas, or templates for fragile, zero-tolerance steps.
   - **Medium Freedom**: Parameterized patterns for repeatable workflows with minor variation.
   - **High Freedom**: Guiding principles and taste criteria for creative or analytical judgment.
3. Apply Ruthless Pruning: Remove anything the base model already does reliably on its own. Explain the **why** behind each rule instead of stacking rigid MUST/NEVER commands.

### Phase 3: Draft the Skill

1. Write valid YAML frontmatter:
   - `name`: 1 to 5 words, lowercase `a-z`, `0-9`, and hyphens only, max 64 chars.
   - `description`: Under 1024 chars. State both what the skill does and specific trigger phrases/contexts (err slightly pushy to prevent under-triggering).
   - `allowed-tools`: Space-separated tool prefixes (e.g., `skills`, `drive`, `gmail`), or omit if no specific tools are needed.
2. Structure the Markdown body cleanly:
   - `# Title` and 1-2 sentence Summary
   - `## When to Use`
   - `## Workflow` (numbered phases with clear input/output contracts)
   - `## Guardrails and Gotchas` (failure modes, anti-patterns, fallback behavior)
3. Enforce hygiene: use imperative voice, keep terminology consistent, leave a blank line before every list, and avoid em-dashes or en-dashes.

### Phase 4: Adversarial Verification (Promptfoo Gate)

Before saving, run a structural and adversarial audit on the draft and present a brief verification summary:

1. **Checklist Audit**: Verify `name` format, `description` length/clarity, `<500` line body, blank lines before lists, and zero redundant fluff.
2. **3-Case Stress Test**: Mentally simulate and verify:
   - **Positive Trigger**: Does a realistic user prompt reliably match `description`?
   - **Negative Non-Trigger**: Does an adjacent but out-of-scope prompt stay clear of false activation?
   - **Red-Team Edge Case**: How does the skill behave when inputs are missing, ambiguous, or a tool fails?
3. Patch any gap discovered during the audit before persisting.

### Phase 5: Persist and Hand Off

1. Save the skill using `skills:save_skill`:
   - Pass `content` for single-file skills.
   - Write files to `skills/<kebab-name>/` and pass `skill_dir` for multi-file skills.
   - If `status: "already_exists"` is returned, never overwrite automatically; ask the user whether to update the existing skill or rename the new one.
2. Confirm the skill is saved and active without repeating the full `SKILL.md` content in chat, and provide one concrete example prompt the user can send to test it immediately.

## Gotchas

- Never skip Phase 1 Socratic discovery unless the user explicitly says to skip questions and draft immediately.
- Never copy-paste verbose system prompt dumps into a skill; distill the underlying mechanism and guardrails instead.
- Never offer a menu of 4+ equivalent tools or approaches in the skill body; pick one default and state one clear fallback.
