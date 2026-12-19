---
name: premortem-redteam
description: Industrial-grade Pre-Mortem (事前验尸) and adversarial failure-discovery skill for any plan, prompt, product, architecture, or business model. Use whenever the user asks for a pre-mortem, 事前验尸, red-team review, failure mode analysis, risk audit, "what could go wrong", or stress-testing a proposal before launch. Forces prospective hindsight from total collapse, MECE fault-tree enumeration, multi-round web search for real-world failure precedents, adversarial reasoning, and evidence-backed architectural fixes.
allowed-tools: google
file_names:
    - references/report-template.md
    - references/failure-taxonomy.md
    - SKILL.md
---
# Premortem Red-Team (事前验尸)

## Overview

A standard risk review asks "what might go wrong?" and produces three polite caveats. This skill forces **prospective hindsight**: assume the target has already suffered a total, irreversible catastrophe 12 months after launch, then work backward using aviation Fault Tree Analysis (FTA), Bowtie barrier mapping, HAZOP guidewords, and Taleb's tail-risk lens to uncover every fatal failure chain and engineer concrete fixes.

## When to Use

- The user asks to run a "事前验尸", "pre-mortem", "red-team", or "stress test" on a plan, prompt, product, system architecture, or business strategy.
- The user wants to know all possible ways an initiative could fail catastrophically and how to prevent or hedge each one.
- Before committing irreversible budget, engineering effort, or public launch to a high-stakes artifact.

## Workflow

Execute the following five phases in strict sequence. Do not skip phases or compress outputs into generic bullet summaries.

### Phase 1: Target Freeze and Catastrophe Framing

1. **Verify raw material**: If the user has not provided the concrete plan, prompt, product spec, or context, ask for it before proceeding. Never invent unstated assumptions about the target.
2. **Identify target type**: Classify as Prompt/Agent, Software/AI Product, Business/Go-To-Market Plan, or Operations/Policy.
3. **Define the Top Event (Catastrophe)**: State a vivid, specific, irreversible failure scenario 6 to 18 months post-launch (for example: regulatory shutdown, bankrupting unit economics, catastrophic data breach, total user churn, or silent prompt hijacking).

### Phase 2: Exhaustive MECE Fault-Tree Enumeration

Load `references/failure-taxonomy.md` and construct a complete fault tree backward from the Top Event across all six mandatory dimensions:

1. **Technical and Architectural**: Single points of failure, cascading timeouts, data/RAG poisoning, state corruption, and silent degradation.
2. **Prompt, Model, and Cognitive** (if AI-involved): Prompt injection, goal misgeneralization, sycophancy, hallucinated authority, and context-window truncation.
3. **Commercial and Unit Economics**: Negative margin scaling, adversarial arbitrage, CAC/LTV inversion, and hidden vendor lock-in.
4. **Human, Organizational, and Incentive**: Principal-agent misalignment, alert fatigue, human-in-the-loop rubber-stamping, and diffusion of responsibility.
5. **Legal, Compliance, and External Shock**: Binding misrepresentation liability, privacy/IP violations, platform API deprecation, and sudden regulatory shifts.
6. **Second-Order Effects and Black Swans**: Goodhart's Law gaming, viral PR backlash, correlated common-cause failures (CCF), and fat-tail abuse.

For every node, apply **HAZOP guidewords** (NONE, MORE, LESS, REVERSE, OTHER THAN, TOO EARLY/LATE) and explicitly flag **Minimal Cut Sets** (the smallest combination of basic events sufficient to trigger total collapse) and **Common-Cause Failures** (where supposedly redundant safeguards share one hidden dependency).

### Phase 3: Multi-Round Empirical Web Search

Never rely on abstract speculation alone. Run targeted web searches across multiple angles and languages until new queries stop surfacing distinct failure modes:

- **Round 1 (Direct Precedents)**: Search for real-world postmortems, outages, lawsuits, or product shutdowns of similar systems.
- **Round 2 (Cross-Domain Analogues)**: Search adjacent high-reliability domains (aviation, fintech, healthcare, marketplace trust and safety) for structural failure patterns that map to the target.
- **Round 3 (Adversarial and Edge Cases)**: Search recent security disclosures, jailbreak patterns, or regulatory rulings that invalidate the target's implicit assumptions.

Every high-severity failure mode in the report must cite at least one verified external precedent, empirical benchmark, or explicit structural proof.

### Phase 4: Adversarial Red-Team Reasoning

Switch to an uncompromising attacker and skeptical auditor mindset:

1. **Attack implicit assumptions**: List the top 5 unspoken beliefs the plan depends on to survive, then construct the exact counterexample that breaks each one.
2. **Trace escalation chains**: Map how a minor active error bypasses latent organizational flaws (Swiss Cheese alignment) to become a full Top Event.
3. **Stress-test barriers**: Verify whether each proposed safeguard is a real engineered interlock or merely "paperwork" (such as a disclaimer users ignore or a manual review queue that overflows).

### Phase 5: Optimal Solutions and Verification Matrix

Format the final deliverable using `references/report-template.md`. For every critical failure chain, deliver:

1. **Preventive Barrier (Left of Knot)**: Architecture change, hard constraint, or automated gate that stops the trigger before it fires.
2. **Mitigative Barrier (Right of Knot)**: Circuit breaker, rate limit, blast-radius cap, or rollback switch that bounds damage if the trigger fires.
3. **Antifragile / Structural Upgrade**: Redesign that turns volatility or attack attempts into signal or competitive moat.
4. **Concrete Verification Test**: A reproducible test, red-team prompt, chaos experiment, or financial stress threshold that proves the fix works.
5. **Before vs. After Risk Comparison**: Clear comparison showing how Minimal Cut Sets and single points of failure are eliminated.

## Gotchas

- **Politeness bias**: Never soften fatal flaws with "it might be good to consider". State the exact failure mechanism and threshold where the system breaks.
- **Surface-level checklists**: Listing "security risk" or "bad UX" is useless. Always trace: Trigger -> Mechanism -> Threshold -> Symptom -> Catastrophe.
- **Paperwork mitigations**: Reject fixes like "add a warning label", "train staff better", or "tell the LLM not to hallucinate" unless paired with a deterministic enforcement mechanism.
- **Unverified claims**: Never fabricate postmortem statistics or legal case names. Ground external precedents in actual search results.
