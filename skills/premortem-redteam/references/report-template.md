# Pre-Mortem Report Template

Follow this exact structure when delivering a Pre-Mortem output. Keep prose dense, direct, and free of filler or decorative card clutter.

## 1. Target and Catastrophe Definition
- **Target**: Exact name, scope, and version of the plan, prompt, or product audited.
- **Top Event (12-Month Catastrophe)**: Concrete description of the irreversible collapse scenario.
- **Core Implicit Assumptions**: The 3 to 5 unspoken beliefs the target relies on, plus how each breaks.

## 2. Empirical Precedents and Search Ledger
Present a compact table of real-world failure precedents retrieved via web search:
- Precedent / Case
- Domain
- Root Failure Mechanism
- Direct Mapping to Current Target
- Source Link

## 3. MECE Fault Tree and Minimal Cut Sets
Organize all discovered failure modes across the six dimensions (Technical, Cognitive/Prompt, Commercial, Organizational, Legal/External, Second-Order/Black Swan). For each critical failure chain, specify:
- **ID and Title**
- **Trigger -> Mechanism -> Threshold -> Symptom**
- **Minimal Cut Set (MCS)**: Exact combination of events required to cause collapse (flag single points of failure).
- **Common-Cause Failure (CCF) Risk**: Whether multiple safeguards share a single hidden dependency.

## 4. Bowtie Barrier Audit and Optimal Fixes
For every critical failure chain, specify:
- **Preventive Barrier (Pre-Event)**
- **Mitigative Barrier (Blast-Radius Cap)**
- **Architectural / Antifragile Fix**
- **Verification Test**: Exact test, red-team input, or metric threshold to prove the fix holds.

## 5. Before vs. After Risk Comparison and Action Roadmap
- **Before vs. After Table**: Compare original design against hardened design across Single Points of Failure, Blast Radius, and Auditability.
- **Priority Execution Order**: P0 (Launch Blockers), P1 (First 30 Days), P2 (Structural Resilience).
