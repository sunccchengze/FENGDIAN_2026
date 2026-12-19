---
name: sciml-surrogate-auditor
description: 'Audit PINNs, neural operators, PyTorch surrogates, and deep reinforcement learning (DRL/PPO/MADDPG) controllers for scientific and engineering papers targeting IF > 8 journals. AUTO-TRIGGER whenever the user mentions: PINN, 代理模型, surrogate, 神经算子, FNO, DeepONet, PyTorch, 深度学习, 机器学习, 强化学习, DRL, PPO, MADDPG, 毫秒级, 实时控制, 加速比, 偏航控制, 风场优化, 气动优化, or combines AI with 论文/科研/能源与动力工程/CFD. Checks spectral bias, loss-gradient stiffness, multi-seed variance, strong baselines, OOD generalization, conservation residuals, and Break-even compute speedups (offline CFD/training vs online inference). Use whenever reviewing ML/AI4Science results before writing a paper, validating "millisecond real-time" claims, or auditing surrogate fidelity. Do NOT use for pure Fluent/CFD mesh checks (use energy-cfd-vvuq-auditor).'
file_names:
    - SKILL.md
---
# SciML Surrogate & Control Auditor

A rigorous evaluation gate for Physics-Informed Neural Networks (PINNs), deep learning surrogate models, neural operators, and DRL controllers (PPO, MADDPG) coupled with fluid/energy systems. It stops weak-baseline comparisons, fake real-time claims, and synthetic-label illusions before submission.

## When to Use

- Auditing PyTorch/Keras surrogate models, PINNs, or DRL policies trained on CFD or engineering wake models (such as FLORIS).
- Verifying claims of "real-time", "millisecond-level", or "100x faster" inference against full offline costs.
- Checking whether a DRL controller statistically outperforms classical baselines (greedy, tuned PI, MPC, lookup tables).
- Generating a `[PROXY-LIMITATION]` ledger and `[MISSING-EVIDENCE]` list before drafting Methods and Results.

## Audit Checklist (6 Mandatory Gates)

Evaluate each gate as `PASS`, `REVISE`, or `BLOCK`.

### Gate 1: Label Provenance and Data Leakage

- Identify the ground-truth label source explicitly: experimental, LES, verified RANS, or analytical engineering model (such as FLORIS).
- If trained purely on synthetic/engineering labels, flag `physical_validation: false` and forbid wording that implies high-fidelity physical discovery.
- Check train/validation/test splits for leakage (random point shuffling on correlated spatiotemporal frames causes inflated accuracy; require split by unseen inflow condition, wind direction, yaw regime, or geometry).

### Gate 2: Physics Fidelity and Known PINN Failure Modes

- **Spectral Bias**: Check peak/local error at sharp gradients (shock fronts, detonation waves, shear layers, near-wake edges), never just global average $L_2$ or MAE.
- **Loss Stiffness and Balance**: Confirm how PDE, boundary, initial, and data loss weights are selected (fixed vs. adaptive weighting/curriculum) and verify gradient balance.
- **Conservation Residuals**: Require reported mass, momentum, or energy conservation error on held-out test cases.

### Gate 3: Strong Baselines and Statistical Significance (DL & DRL)

- Require comparison against strong classical baselines (tuned PI, model predictive control, engineering wake optimization, or RBF/Kriging/POD-ROM), not only unoptimized initial policies.
- For DRL (PPO/MADDPG) and stochastic neural training, require multiple random seeds (typically >= 5) with mean and standard deviation/confidence interval error bars.
- If a proposed controller performs worse on average or fails statistical significance (for example, p >= 0.05 or sign reversal on test cases), `BLOCK` any "outperforms" claim.

### Gate 4: Out-of-Distribution (OOD) Generalization

- Separate in-distribution interpolation error from OOD extrapolation (unseen wind speeds, turbulence intensities, yaw extremes, Reynolds numbers, or blade geometries).
- Document clearly where prediction error degrades beyond acceptable engineering tolerance.

### Gate 5: Fair Compute and Break-even Speedup Accounting

- Audit every speed claim strictly:

  - **Offline cost**: CFD data generation time + hyperparameter tuning + neural training GPU-hours.
  - **Online cost**: Single forward-pass inference latency (with exact hardware CPU/GPU model, batch size, and warm-up excluded vs. included).
  - **Break-even $N$**: Number of online queries required before total AI pipeline cost becomes cheaper than running the classical solver.
- Reject unqualified "millisecond real-time control" claims if latency was only measured inside an unbenchmarked UI loop or ignores actuator/sensor/MPC-loop overhead.

### Gate 6: Reproducibility Contract

- Require recorded Python/PyTorch versions, model architecture and parameter count, optimizer, learning rate schedule, hyperparameter search ranges, and random seeds.

## Output Contract

1. **Overall Verdict**: `READY FOR PAPER`, `REVISE FIRST`, or `BLOCKED (Hard Stop)`.
2. **Gate Status Table**: Gate | Status | Verified Metric | Exact Gap or `[MISSING-EVIDENCE]`.
3. **`[PROXY-LIMITATION]` Ledger**: Honest list of modeling shortcuts (for example: steady RANS labels, quasi-static environment, single-layout training) that must appear in the Limitations section.
4. **Actionable Upgrade Steps**: Concrete ablation, baseline, or benchmarking runs to pass blocked gates.

## Guardrails and Gotchas

- Never allow "beats baseline by +58.5%" without clarifying *which* baseline (initial random policy vs. tuned industrial controller).
- Never fabricate training hours, p-values, seed counts, or hardware specs.
- Distinguish clearly between "pipeline runs end-to-end" and "physically superior method".
