---
name: energy-cfd-vvuq-auditor
description: 'Audit CFD, ANSYS Fluent, OpenFOAM, RANS, and LES simulations against ASME V&V 2022 and top energy/fluid journal standards (mesh independence, GCI, turbulence model sensitivity, unsteady convergence, sampling consistency, conservation residuals). AUTO-TRIGGER whenever the user mentions: Fluent, CFD, OpenFOAM, 网格, 无关性, GCI, RANS, LES, k-epsilon, k-omega, SST, 湍流模型, 边界条件, y+, 残差, 仿真, 流场, 尾流, 叶片气动, 压气机, 透平, 旋转爆震, 传热, 多相流, or prepares simulation data for 论文/科研/投稿. Flags missing physical evidence before drafting conclusions.'
file_names:
    - SKILL.md
---
# Energy CFD VVUQ Auditor

A strict Verification, Validation, and Uncertainty Quantification (VVUQ) gatekeeper for ANSYS Fluent, OpenFOAM, and other CFD workflows in wind energy, gas turbines, compressors, and rotating detonation engines. It blocks unverified physical claims before they enter a manuscript.

## When to Use

- Auditing CFD meshes, boundary conditions, turbulence closures, or post-processing pipelines before paper drafting.
- Checking wind turbine tandem/array wake simulations (RANS vs. LES, actuator disk/line, sampling consistency).
- Checking gas turbine, compressor blade, or airfoil aerodynamic shape optimization runs in Fluent.
- Generating a `PASS / BLOCK / REVISE` readiness report with exact `[MISSING-EVIDENCE]` tags for manuscript sections.

## Audit Checklist (6 Mandatory Gates)

Run every gate and assign one status: `PASS`, `REVISE`, or `BLOCK`.

### Gate 1: Mathematical Model and Boundary Conditions

- Verify governing equations, compressibility assumptions, fluid properties, and steady vs. transient selection.
- Check domain sizing (upstream, downstream wake recovery length, blockage ratio, lateral/top clearance) to ensure boundaries do not artificially accelerate or confine the flow.
- Confirm inflow profiles (atmospheric boundary layer shear/turbulence intensity for wind farms, total pressure/temperature and flow angle for turbomachinery).

### Gate 2: Solution Verification (Mesh and Time-Step Independence)

- Require at least 3 systematically refined grids to compute Grid Convergence Index (GCI) on key quantities of interest (QoIs: thrust, power, pressure loss, wake velocity deficit).
- Check local refinement in critical physics regions: shear layers, rotor swept planes, tandem wake corridors, boundary layers ($y^+$ compatible with wall treatment), and shock/detonation fronts.
- For transient simulations, verify Courant number (CFL) and time-step independence.

### Gate 3: Turbulence Model Sensitivity

- Never treat a single turbulence model as unquestioned truth. Check whether at least two closures or justified benchmark-aligned settings were compared (for example: Realizable k-epsilon vs. SST k-omega vs. modified wake constants).
- Document known closure biases (such as RANS over-predicting wake persistence or mis-predicting separation/reattachment).

### Gate 4: Post-Processing and Sampling Consistency

- Audit how QoIs are extracted: rotor-averaged vs. hub-height vs. line-profile velocity deficit, control-volume fluxes vs. surface integrals.
- Cross-check for internal contradictions between summary tables, exported CSVs, and figure annotations.
- Enforce layout/version isolation: verify that legacy geometry datasets (for example, old 3x3 array outputs) are never mixed with current study configurations (for example, 1x3 tandem cases).

### Gate 5: Physical Validation and Conservation

- Compare against at least one trusted external benchmark (wind tunnel data, SCADA, published LES, NREL-5MW/Horns Rev 1/DTU-10MW, or standard cascade test data).
- Check global mass, momentum, and energy residuals and iterative convergence histories.
- Report signed relative errors and absolute discrepancies honestly, not cherry-picked plots.

### Gate 6: Statistical Convergence (Unsteady Flows)

- Verify that initial transient washout is discarded before averaging.
- Confirm sampling duration covers enough flow-through times or shedding/rotation cycles to stabilize mean and RMS statistics.

## Output Contract

Always return a structured audit report containing:

1. **Overall Verdict**: `READY FOR PAPER`, `REVISE FIRST`, or `BLOCKED (Hard Stop)`.
2. **Gate Status Table**: Gate | Status (`PASS`/`REVISE`/`BLOCK`) | Evidence Provided | Exact Gap or `[MISSING-EVIDENCE]` Tag.
3. **Allowed vs. Forbidden Claims**: Two short lists separating claims safe for the manuscript from claims that will trigger reviewer rejection.
4. **Prioritized Fix Plan**: Ordered, concrete simulation or post-processing actions (what to rerun, what to export, and the exact verification threshold).

## Guardrails and Gotchas

- Never invent GCI values, $y^+$ ranges, residuals, or benchmark errors when the user has not supplied them. Insert `[MISSING-EVIDENCE: <item>]` instead.
- If the user asks to write paper conclusions directly on top of a `BLOCKED` gate (for example, claiming validated tandem wake interference from an unresolved mesh), issue a clear hard block and offer the minimal safe scoping statement (for example, framing it strictly as single-case verification or pending-mesh work).
- Distinguish clearly between single-turbine validation passing and multi-turbine wake-interaction validation passing; one does not prove the other.
