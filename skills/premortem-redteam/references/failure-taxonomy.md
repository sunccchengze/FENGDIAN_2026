# MECE Failure Taxonomy and Analytical Lenses

Use this reference during Phase 2 and Phase 4 to guarantee exhaustive coverage without blind spots.

## 1. Six-Dimension MECE Failure Tree

### Dimension A: Technical and Architectural
- Single Point of Failure (SPOF) in compute, database, auth, or third-party API
- Cascading failure from retry storms, unbounded queues, or missing circuit breakers
- Silent data corruption, schema drift, or stale cache serving wrong state
- Race conditions, idempotency failures (double-charging or double-executing)
- Observability blindness: failure happens silently with 200 OK status

### Dimension B: Prompt, Model, and Cognitive
- Direct and indirect prompt injection (via user input, retrieved docs, or tool outputs)
- Hallucinated policy, pricing, or authority presented with high confidence
- Goal misgeneralization and reward hacking (optimizing proxy metrics while breaking intent)
- Context-window overflow dropping critical system constraints or safety rules
- Sycophancy under user pressure: model abandons rules to satisfy an insistent user

### Dimension C: Commercial and Unit Economics
- Inverted unit economics: heavy users or adversarial inputs cost more than revenue
- Arbitrage and abuse loops (promo farming, refund exploitation, API scraping)
- Hidden platform tax or sudden upstream API pricing/rate-limit changes
- Cold-start death spiral or liquidity fragmentation in multi-sided products

### Dimension D: Human, Organizational, and Incentive
- Principal-agent mismatch: team optimizes local KPI while creating global tail risk
- Human-in-the-loop (HITL) alert fatigue: reviewers approve 99% of items blindly
- Diffusion of responsibility: "the AI/vendor/other team owns that edge case"
- Latent organizational pressure: speed/growth targets silently override safety checks

### Dimension E: Legal, Compliance, and External Shock
- Legal liability for AI/system outputs (negligent misrepresentation, binding commitments)
- Privacy, PII leakage, cross-tenant data bleed, or unauthorized training data use
- Regulatory enforcement, payment processor freeze (Stripe/PayPal), or app store ban
- Copyright, trademark, or licensing contamination

### Dimension F: Second-Order Effects and Black Swans
- Goodhart's Law: once a metric becomes a target, users or agents game it
- Viral reputation collapse: one screenshot of an absurd failure destroys trust
- Common-Cause Failure (CCF): two "independent" backups fail from the same root trigger
- Correlated tail events: traffic spike + vendor outage + support flood happening together

## 2. HAZOP Guidewords for Parameter Stress-Testing

Apply these guidewords to every core step, input, or resource in the target:

- **NONE / ZERO**: What happens if this input, context, or dependency is completely missing?
- **MORE**: What happens at 10x or 100x volume, latency, token length, or refund amount?
- **LESS**: What happens with partial data, truncated context, or degraded budget?
- **REVERSE**: What happens if the user or external system behaves adversarially or backward?
- **OTHER THAN**: What happens if the input format, language, or intent is unexpected?
- **TOO EARLY / TOO LATE**: What happens if an action executes out of order or after state expires?

## 3. Bowtie and Swiss Cheese Audit Checklist

For every top-ranked Minimal Cut Set:

1. **Threat**: What initiates the chain?
2. **Preventive Barriers**: What stops the threat from reaching the Top Event?
3. **Barrier Degradation Factor**: What single condition disables the barrier (e.g., high load, prompt injection, human fatigue)?
4. **Top Event**: The irreversible failure state.
5. **Mitigative Barriers**: What caps the blast radius after the Top Event occurs?
6. **Hard Interlock Test**: Is the barrier enforced by deterministic code/contract, or by hope/instructions?
