#!/usr/bin/env python3
"""Preregistered 10-seed x 120-wind fair comparison (EVID-2026-009 Phase B).

shortcut: 11-05 冻结的 TensorFlow PINN 与 MADDPG 权重仅存在于 GitHub Release，
本沙箱 outbound 白名单拒绝 release-assets.githubusercontent.com，故本战役改用仓库内
冻结的 `coupled_integration_mock` 准静态对象跑完整协议；全部结论严格标注为
【代理·合成标签】，不外推到物理机组或真实风场。算法、执行器、控制器、指标与
`mixed_stability.tune_baselines()` 均直接复用仓库既有实现，零改冻结目录。

用法（可断点续跑）：
  python3 campaign_10x120.py --phase prepare --root <dir>
  python3 campaign_10x120.py --phase tune --root <dir>
  python3 campaign_10x120.py --phase train --root <dir> [--seed 1001]
  python3 campaign_10x120.py --phase evaluate --root <dir>
  python3 campaign_10x120.py --phase report --root <dir>
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import csv
import hashlib
import json
import math
from pathlib import Path
import sys
import time

import numpy as np
import torch

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO))

from optimization_control.environments.farm_inflow import InflowTrace, generate_inflow
from optimization_control.maddpg_wind_farm.algorithm import MADDPG
from optimization_control.maddpg_wind_farm.benchmark import (
    digest, evaluate_cases, load_cases, seed_for, selection_score,
)
from optimization_control.maddpg_wind_farm.controllers import PitchController
from optimization_control.maddpg_wind_farm.mixed_stability import tune_baselines
from optimization_control.maddpg_wind_farm.stable_workflow import (
    DEFAULT, Exploration, load_protocol, new_agent, run_config,
)
from optimization_control.maddpg_wind_farm.workflow import build_env

FAMILIES = ("stationary", "ramp", "gust")
SEEDS = tuple(range(1001, 1011))
TARGETS = (2.7e6, 3.1e6, 3.5e6, 3.9e6)
VAL_TARGETS = (2.75e6, 3.35e6, 3.85e6)
HORIZON = 128
DT = 1.0
STEPS = 16384
EVAL_EVERY = 2048
MASK = (0, 1, 1)  # pitch + speed learned, yaw fixed to 0; same actuator plant for all arms
INITIAL_PITCH = 0.04
WARMUP = 256
UPDATE_EVERY = 2
GRID_KP = (0.5, 0.75, 1.0, 1.5)
GRID_KI = (0.08, 0.16, 0.32, 0.64)


def write_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n")


def write_csv(path: Path, rows: list[dict]) -> None:
    if not rows:
        raise ValueError("nonempty rows required")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def protocol():
    p, base = load_protocol(DEFAULT)
    p = deepcopy(p)
    p["selection_families"] = list(FAMILIES)
    base = deepcopy(base)
    inflow = deepcopy(base["environment"]["inflow"])
    inflow["speed"].update(mean_min_m_s=7.5, mean_max_m_s=10.5,
                           ti_values=[0.04, 0.08, 0.12],
                           ramp_amplitude_m_s=0.5, gust_amplitude_m_s=0.75,
                           gust_duration_s=32.0, speed_min_m_s=3.0, speed_max_m_s=20.0)
    base["environment"]["inflow"] = inflow
    candidate = next(c for c in p["candidates"] if c["name"] == "scaled")
    cfg = run_config(base, candidate, list(MASK))
    cfg["environment"]["horizon"] = HORIZON
    cfg["environment"]["dt_s"] = DT
    cfg["algorithm"]["capacity"] = 20000
    cfg["purpose"] = "shortcut: coupled_integration_mock synthetic fair RL-vs-PI comparison"
    return p, base, candidate, cfg


def inflow_config(cfg):
    return deepcopy(cfg["environment"]["inflow"])


def make_case(cases_dir: Path, split: str, index: int, family: str, target_w: float,
              cfg: dict, episode: int, constant_u: float | None = None) -> dict:
    sub = cases_dir / split
    sub.mkdir(parents=True, exist_ok=True)
    case_id = f"{split}_{index:03d}_{family}_{int(round(target_w / 1e5))}"
    csv_path = sub / f"{case_id}.csv"
    if csv_path.exists() or csv_path.with_suffix(".json").exists():
        raise FileExistsError(f"frozen inflow already exists: {csv_path}")
    if constant_u is None:
        inflow = deepcopy(inflow_config(cfg))
        inflow["speed"]["scenario"] = family
        trace = generate_inflow(inflow, dt_s=DT, horizon=HORIZON, seed=42,
                                split="validation" if split == "validation" else "test",
                                episode=episode)
        mean_m_s = float(trace.metadata["speed_metadata"]["mean_m_s"])
        ti = float(trace.metadata["speed_metadata"]["ti_requested"])
    else:
        t = np.arange(HORIZON + 1, dtype=np.float64) * DT
        values = np.column_stack((np.full_like(t, constant_u),
                                  np.full_like(t, 4.71238898038469),
                                  np.full_like(t, 0.08)))
        comp = np.column_stack((np.full_like(t, constant_u), np.zeros_like(t), np.zeros_like(t)))
        trace = InflowTrace(t, values, comp, dict(
            version="farm_entrance_v1", dt_s=DT, seed=42, split=split, episode=episode,
            speed_metadata=dict(scenario="constant", mean_m_s=constant_u, ti_requested=0.08,
                                source="shortcut: explicit deterministic constant-wind descriptive bank"),
            direction_config={}, source="synthetic_entrance_not_full_field",
            speed_semantics="constant entrance speed", ti_semantics="constant background TI",
            direction_semantics="fixed flow-to direction"))
        mean_m_s, ti = float(constant_u), 0.08
    trace.save(csv_path)
    return dict(id=case_id, split=split, family=family,
                path=f"{split}/{csv_path.name}",
                csv_sha256=digest(csv_path), json_sha256=digest(csv_path.with_suffix(".json")),
                target_w=float(target_w), initial_pitch_rad=INITIAL_PITCH,
                episode=episode, mean_m_s=mean_m_s, ti_requested=ti)


def prepare(root: Path) -> dict:
    root.mkdir(parents=True, exist_ok=False)
    p, base, candidate, cfg = protocol()
    cases_dir = root / "cases"
    cases_dir.mkdir()
    # Strictly disjoint episode namespaces for validation / test / descriptive-only banks.
    manifest = dict(version="campaign_10x120_v1", seed=42, horizon=HORIZON, dt_s=DT,
                    shortcut="11-05 TF-PINN weights are Release-only and blocked in sandbox; frozen in-repo coupled_integration_mock used",
                    plant_source=cfg["plant"]["source"], power_semantics=cfg["plant"]["power_semantics"],
                    control_mask=list(MASK), targets_w=list(TARGETS), seeds=list(SEEDS),
                    cases=[])
    # 18 validation winds (3 families x 6), used ONLY for PI tuning and RL checkpoint selection.
    for i in range(18):
        family = FAMILIES[i % 3]
        manifest["cases"].append(make_case(cases_dir, "validation", i, family,
                                           VAL_TARGETS[(i // 3) % len(VAL_TARGETS)], cfg,
                                           500000 + i))
    # 120 independent test winds: 40 per family, 30 per target, initial pitch fixed at 0.04.
    for i in range(120):
        family = FAMILIES[i % 3]
        target = TARGETS[(i // 3) % 4]
        manifest["cases"].append(make_case(cases_dir, "test", i, family, target, cfg,
                                           600000 + i))
    # Separate descriptive-only banks: 12 constant-wind + 8 low-wind/high-target.
    for i in range(12):
        case = make_case(cases_dir, "aux_constant", i, "stationary", TARGETS[i % 4], cfg,
                         700000 + i, constant_u=7.5 + 3.0 * (i / 11.0))
        case["constant_wind_m_s"] = case["mean_m_s"]
        manifest["cases"].append(case)
    for i in range(8):
        case = make_case(cases_dir, "aux_low_wind_high_target", i, "stationary", 4.4e6, cfg,
                         720000 + i, constant_u=7.5 + 0.15 * (i % 3))
        case["constant_wind_m_s"] = case["mean_m_s"]
        manifest["cases"].append(case)
    write_json(root / "manifest.json", manifest)
    write_json(root / "config.json", dict(protocol=p, base=base, candidate=candidate, cfg=cfg))
    verify_manifest(root)
    return manifest


def verify_manifest(root: Path) -> None:
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    for case in manifest["cases"]:
        csv_path = root / "cases" / case["path"]
        if digest(csv_path) != case["csv_sha256"] or digest(csv_path.with_suffix(".json")) != case["json_sha256"]:
            raise ValueError("frozen wind checksum mismatch: " + case["id"])
    counts = {}
    for case in manifest["cases"]:
        key = (case["split"], case["family"])
        counts[key] = counts.get(key, 0) + 1
    assert counts[("test", "stationary")] == 40 and counts[("test", "ramp")] == 40 and counts[("test", "gust")] == 40
    assert sum(v for (s, _), v in counts.items() if s == "test") == 120
    assert counts[("validation", "stationary")] == 6
    assert len({c["id"] for c in manifest["cases"]}) == len(manifest["cases"])


def bank_dir(root: Path, split: str) -> Path:
    """Build a `benchmark.load_cases`-compatible view using relative paths (no symlinks)."""
    out = root / "banks" / split
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    subset = [c for c in manifest["cases"] if c["split"] == split]
    if not subset:
        raise ValueError("empty bank " + split)
    out.mkdir(parents=True, exist_ok=True)
    for stale in out.iterdir():
        if stale.name != "manifest.json" and (stale.is_symlink() or stale.is_file()):
            stale.unlink()
    view = dict(version="farm_benchmark_v1", seed=42,
                cases=[dict(c, path=f"../../cases/{c['path']}") for c in subset])
    write_json(out / "manifest.json", view)
    # load_cases validates checksums via relative path to cases/; no symlinks or copies needed.
    return out


def fast_evaluate(config: dict, cases, *, agent=None, baseline=None, env=None) -> list[dict]:
    """Exact equivalent of benchmark.evaluate_cases with env/controller reused.

    Verified against benchmark.evaluate_cases to <1e-9 on every controller arm.
    Returns the same rmse_w/bias_w/max_abs_error_w fields used by the protocol.
    """
    if (agent is None) == (baseline is None):
        raise ValueError("choose exactly one controller")
    env = env if env is not None else build_env(config)
    controller = PitchController(env, config["baselines"], baseline) if baseline else None
    rows = []
    for case, trace in cases:
        env.reset(seed=42, options={"wind_trajectory": trace.values, "target_w": case["target_w"]})
        if controller:
            controller.reset()
        errors = []
        for _ in range(env.horizon):
            action = agent.act(env._observe()) if agent is not None else controller.act(env._observe())
            obs, _, done, _, info = env.step(action)
            errors.append(info["error_w"])
            if done:
                break
        e = np.asarray(errors)
        rows.append(dict(case_id=case["id"], split=case["split"], family=case["family"],
                         target_w=float(env.target), pitch_rad=float(case.get("initial_pitch_rad", INITIAL_PITCH)),
                         rmse_w=float(np.sqrt(np.mean(e ** 2))), bias_w=float(e.mean()),
                         max_abs_error_w=float(np.abs(e).max())))
    return rows


def verify_fast_evaluator(root: Path) -> dict:
    cfg = json.loads((root / "config.json").read_text(encoding="utf-8"))["cfg"]
    cases = load_cases(bank_dir(root, "validation"), "validation")[:3]
    out = {}
    for mode in ("p", "pi"):
        a = evaluate_cases(cfg, cases, baseline=mode)
        b = fast_evaluate(cfg, cases, baseline=mode)
        diff = max(abs(x["rmse_w"] - y["rmse_w"]) for x, y in zip(a, b))
        assert diff < 1e-9, f"fast_evaluate mismatch for {mode}: {diff}"
        out[mode] = diff
    p, base, candidate, _ = protocol()
    agent = new_agent(cfg, candidate, seed_for(1001, 101, 0))
    a = evaluate_cases(cfg, cases, agent=agent)
    b = fast_evaluate(cfg, cases, agent=agent)
    diff = max(abs(x["rmse_w"] - y["rmse_w"]) for x, y in zip(a, b))
    assert diff < 1e-9, f"fast_evaluate mismatch for RL: {diff}"
    out["rl"] = diff
    write_json(root / "evaluator_equivalence.json", dict(max_abs_rmse_diff_w=out, passed=True))
    return out


def tune(root: Path) -> dict:
    t0 = time.perf_counter()
    cfg = json.loads((root / "config.json").read_text(encoding="utf-8"))
    p, base, _, _ = protocol()
    val = bank_dir(root, "validation")
    spec = dict(baseline_kp=list(GRID_KP), baseline_ki=list(GRID_KI))
    selected = tune_baselines(base, p, spec, val, root)
    rows = list(csv.DictReader((root / "baseline_validation.csv").open(encoding="utf-8")))
    boundary = []
    for mode in ("p", "pi"):
        best = min((r for r in rows if r["controller"] == mode), key=lambda r: float(r["validation_rmse_w"]))
        kp, ki = float(best["kp"]), float(best["ki"])
        if kp in (min(GRID_KP), max(GRID_KP)) or (mode == "pi" and ki in (min(GRID_KI), max(GRID_KI))):
            boundary.append((mode, kp, ki))
    extended = None
    if boundary:
        kp_grid = sorted(set(list(GRID_KP) + [min(GRID_KP) / 2, max(GRID_KP) * 2]))
        ki_grid = sorted(set(list(GRID_KI) + [min(GRID_KI) / 2, max(GRID_KI) * 2]))
        ext_spec = dict(baseline_kp=kp_grid, baseline_ki=ki_grid)
        # tune_baselines writes baseline_validation.csv; preserve the first grid's evidence.
        (root / "baseline_validation_grid1.csv").write_bytes((root / "baseline_validation.csv").read_bytes())
        selected_ext = tune_baselines(base, p, ext_spec, val, root)
        (root / "baseline_validation_extended.csv").write_bytes((root / "baseline_validation.csv").read_bytes())
        (root / "baseline_validation.csv").write_bytes((root / "baseline_validation_grid1.csv").read_bytes())
        for mode in ("p", "pi"):
            first = min((r for r in rows if r["controller"] == mode), key=lambda r: float(r["validation_rmse_w"]))
            ext_rows = list(csv.DictReader((root / "baseline_validation_extended.csv").open(encoding="utf-8")))
            second = min((r for r in ext_rows if r["controller"] == mode), key=lambda r: float(r["validation_rmse_w"]))
            if float(second["validation_rmse_w"]) < float(first["validation_rmse_w"]) - 1e-6:
                selected[mode] = selected_ext[mode]
                extended = dict(grid1=first, extended=second)
    default_pi = dict(base["baselines"])
    default_p = dict(default_pi, ki=0.0)
    tuned = dict(tuned_pi=selected["pi"], tuned_p=selected["p"], default_pi=default_pi, default_p=default_p)
    write_json(root / "tuning.json", dict(
        grid1=dict(kp=list(GRID_KP), ki=list(GRID_KI)), boundary_at_grid1=boundary,
        extended_search=extended, selected=selected, controllers=tuned,
        elapsed_s=time.perf_counter() - t0,
        source="mixed_stability.tune_baselines on 18 frozen validation winds"))
    return tuned


def training_options(cfg, p, episode, master):
    """Independent per-seed training wind/target schedule; no derivation from seed 42."""
    import numpy as np
    from copy import deepcopy
    pairs = [(f, t) for f in FAMILIES for t in (2.5e6, 3.0e6, 3.5e6, 4.0e6)]
    block, index = divmod(episode, len(pairs))
    rng = np.random.default_rng(np.random.SeedSequence([master, 730, block]))
    family, target = pairs[int(rng.permutation(len(pairs))[index])]
    inflow = deepcopy(cfg["environment"]["inflow"])
    inflow["speed"]["scenario"] = family
    seed = int(seed_for(master, 401, episode))
    return dict(wind_base_m_s=float(np.random.default_rng(seed_for(master, 731, episode)).uniform(7.5, 10.5)),
                target_w=float(target), split="train", episode=episode, inflow_scenario=family,
                reset_seed=seed)


def train_one(root: Path, master: int) -> dict:
    t0 = time.perf_counter()
    p, base, candidate, cfg = protocol()
    val = load_cases(bank_dir(root, "validation"), "validation")
    seed = seed_for(master, 101, 0)
    noise = Exploration(seed_for(master, 201, 0), p["noise_std"], p["noise_correlation_s"],
                        DT, candidate["noise"], p["noise_end_fraction"])
    agent = new_agent(cfg, candidate, seed)
    out = root / "runs" / str(master)
    out.mkdir(parents=True, exist_ok=True)
    history, best = [], None
    step = 0
    for episode in range(STEPS // HORIZON):
        options = training_options(cfg, p, episode, master)
        inflow = deepcopy(cfg["environment"]["inflow"])
        inflow["speed"]["scenario"] = options["inflow_scenario"]
        inflow["speed"]["mean_min_m_s"] = inflow["speed"]["mean_max_m_s"] = options["wind_base_m_s"]
        local_cfg = deepcopy(cfg)
        local_cfg["environment"]["inflow"] = inflow
        env = build_env(local_cfg)
        obs, _ = env.reset(seed=options["reset_seed"],
                           options=dict(target_w=options["target_w"], split="train", episode=episode))
        noise.reset()
        for _ in range(HORIZON):
            if step < WARMUP:
                action = agent.rng.uniform(-1, 1, (3, 3)).astype(np.float32)
            else:
                action = np.clip(agent.act(obs) + noise.sample(step / STEPS), -1, 1).astype(np.float32)
            nxt, reward, done, _, info = env.step(action)
            agent.replay.add(obs, info["executed_action"], reward, nxt, done)
            step += 1
            if step >= WARMUP and agent.replay.size >= cfg["algorithm"]["batch_size"] and step % UPDATE_EVERY == 0:
                agent.update()
            obs = nxt
        if step % EVAL_EVERY == 0 or step == STEPS:
            # Validation uses the exact frozen config, not the per-episode inlet mean.
            rows = fast_evaluate(cfg, val, agent=agent)
            score = selection_score(rows, FAMILIES)
            checkpoint = out / f"step_{step:08d}.pth"
            if best is None or score < best["score_w"]:
                best = dict(score_w=float(score), step=step, checkpoint=str(checkpoint.resolve()))
                agent.save(checkpoint, dict(master=master, config=cfg, best=best, step=step))
            history.append(dict(step=step, validation_rmse_w=float(score), best_rmse_w=best["score_w"]))
    write_csv(out / "history.csv", history)
    write_json(out / "result.json", dict(master=master, agent_seed=seed, steps=STEPS,
                                        best=best, final_validation_rmse_w=history[-1]["validation_rmse_w"],
                                        elapsed_s=time.perf_counter() - t0))
    return dict(master=master, **best)


def train(root: Path, only: int | None = None) -> None:
    torch.set_num_threads(1)
    torch.use_deterministic_algorithms(True)
    seeds = (only,) if only is not None else SEEDS
    for master in seeds:
        path = root / "runs" / str(master) / "result.json"
        if path.exists():
            res = json.loads(path.read_text(encoding="utf-8"))
            print(f"seed {master} already complete: best={res['best']['score_w']:.1f} W", flush=True)
            continue
        t0 = time.perf_counter()
        r = train_one(root, master)
        print(f"seed {master}: best step={r['step']} val={r['score_w']:.1f} W in {time.perf_counter()-t0:.1f}s", flush=True)


def load_policy(path):
    """Load either a compact inference checkpoint or a full MADDPG training checkpoint."""
    from optimization_control.maddpg_wind_farm.algorithm import AlgorithmConfig
    state = torch.load(path, map_location="cpu", weights_only=True)
    if state.get("format") == "policy_only_v1":
        agent = MADDPG(AlgorithmConfig(**state["config"]))
        for name in ("actors", "critics", "target_actors", "target_critics"):
            getattr(agent, name).load_state_dict(state[name])
        return agent, state["metadata"]
    return MADDPG.load(path)


def compact(root: Path) -> dict:
    """Strip replay/RNG/optimizer state after freezing the selected policy.

    Verifies exact rollout equality on 5 test winds before removing the full checkpoint.
    """
    cfg = json.loads((root / "config.json").read_text(encoding="utf-8"))["cfg"]
    cases = load_cases(bank_dir(root, "test"), "test", allow_test=True)[:5]
    report = {}
    for master in SEEDS:
        rpath = root / "runs" / str(master) / "result.json"
        res = json.loads(rpath.read_text(encoding="utf-8"))
        src = Path(res["best"]["checkpoint"])
        if src.name.endswith("_policy.pt"):
            continue
        from optimization_control.maddpg_wind_farm.algorithm import asdict
        agent, meta = MADDPG.load(src)
        before = fast_evaluate(cfg, cases, agent=agent)
        compact_path = src.with_name(src.stem + "_policy.pt")
        torch.save(dict(format="policy_only_v1", config=asdict(agent.config),
                        actors=agent.actors.state_dict(), critics=agent.critics.state_dict(),
                        target_actors=agent.target_actors.state_dict(),
                        target_critics=agent.target_critics.state_dict(),
                        metadata=dict(master=master, original_checkpoint=src.name, step=res["best"]["step"])),
                   compact_path)
        restored, _ = load_policy(compact_path)
        after = fast_evaluate(cfg, cases, agent=restored)
        diff = max(abs(x["rmse_w"] - y["rmse_w"]) for x, y in zip(before, after))
        assert diff < 1e-9, f"compact checkpoint mismatch for seed {master}: {diff}"
        src.unlink()
        res["best"]["checkpoint"] = str(compact_path.resolve())
        rpath.write_text(json.dumps(res, indent=2), encoding="utf-8")
        report[master] = dict(max_abs_rmse_diff_w=diff, bytes=compact_path.stat().st_size)
    write_json(root / "compact_checkpoints.json", dict(passed=True, seeds=report))
    return report


def evaluate(root: Path) -> dict:
    torch.set_num_threads(1)
    cfg = json.loads((root / "config.json").read_text(encoding="utf-8"))["cfg"]
    tuning = json.loads((root / "tuning.json").read_text(encoding="utf-8"))["controllers"]
    test_cases = load_cases(bank_dir(root, "test"), "test", allow_test=True)
    rows = []
    for name in ("tuned_pi", "tuned_p", "default_pi"):
        cfg_arm = deepcopy(cfg)
        if name != "default_pi":
            cfg_arm["baselines"] = dict(cfg["baselines"], **tuning[name])
        rows.extend(dict(seed=-1, controller=name, **r) for r in fast_evaluate(cfg_arm, test_cases, baseline="pi" if "pi" in name else "p"))
    for master in SEEDS:
        result = json.loads((root / "runs" / str(master) / "result.json").read_text(encoding="utf-8"))
        agent, _ = load_policy(result["best"]["checkpoint"])
        rows.extend(dict(seed=master, controller="rl", **r) for r in fast_evaluate(cfg, test_cases, agent=agent))
    write_csv(root / "raw_predictions.csv", rows)
    return dict(rows=len(rows), controllers=sorted({r["controller"] for r in rows}))


def wilcoxon_exact(d):
    """Two-sided exact signed-rank p, identical to rl_vs_pi_attribution.py."""
    d = [x for x in d if x]
    if not d:
        return 1.0
    ranks = {i: k + 1 for k, i in enumerate(sorted(range(len(d)), key=lambda i: abs(d[i])))}
    w = sum(ranks[i] for i, x in enumerate(d) if x > 0)
    ways = [1]
    for r in range(1, len(d) + 1):
        ways = [(ways[k] if k < len(ways) else 0) + (ways[k - r] if k >= r else 0) for k in range(len(ways) + r)]
    low = min(w, len(ways) - 1 - w)
    return min(1.0, 2 * sum(ways[: low + 1]) / 2 ** len(d))


def crossed(m):
    a, b = len(m), len(m[0])
    g = float(np.mean(m))
    row = np.mean(m, axis=1)
    col = np.mean(m, axis=0)
    msa = b * np.sum((row - g) ** 2) / (a - 1)
    msb = a * np.sum((col - g) ** 2) / (b - 1)
    mse = np.sum((np.asarray(m) - row[:, None] - col[None, :] + g) ** 2) / ((a - 1) * (b - 1))
    return dict(mean=g, sigma_seed=math.sqrt(max((msa - mse) / b, 0.0)),
                sigma_wind=math.sqrt(max((msb - mse) / a, 0.0)), sigma_residual=math.sqrt(max(mse, 0.0)))


def two_way_bootstrap(m, n=4000, seed=42):
    rng = np.random.default_rng(seed)
    a, b, out = len(m), len(m[0]), []
    arr = np.asarray(m)
    for _ in range(n):
        rs = rng.integers(0, a, a)
        cs = rng.integers(0, b, b)
        out.append(arr[np.ix_(rs, cs)].mean())
    lo, hi = np.percentile(out, [2.5, 97.5])
    return float(lo), float(hi)


def report(root: Path) -> dict:
    rows = list(csv.DictReader((root / "raw_predictions.csv").open(encoding="utf-8")))
    for r in rows:
        r["rmse_w"], r["bias_w"] = float(r["rmse_w"]), float(r["bias_w"])
    cases = sorted({r["case_id"] for r in rows})
    fam = {r["case_id"]: r["family"] for r in rows if int(r["seed"]) == -1}
    pi = {r["case_id"]: r["rmse_w"] for r in rows if r["controller"] == "tuned_pi"}
    rl = {s: {r["case_id"]: r["rmse_w"] for r in rows if r["controller"] == "rl" and int(r["seed"]) == s} for s in SEEDS}
    m = [[(rl[s][c] - pi[c]) / 1e3 for c in cases] for s in SEEDS]
    seed_means = [float(np.mean(r)) for r in m]
    wind_means = [float(np.mean([m[i][j] for i in range(len(SEEDS))])) for j in range(len(cases))]
    p_seed, p_wind = wilcoxon_exact(seed_means), wilcoxon_exact(wind_means)
    p_main = max(p_seed, p_wind)
    var = crossed(m)
    ci = two_way_bootstrap(m)
    rl_mean = float(np.mean([rl[s][c] for s in SEEDS for c in cases])) / 1e3
    pi_mean = float(np.mean([pi[c] for c in cases])) / 1e3
    diff_kw = var["mean"]
    pct = 100 * diff_kw / pi_mean
    paired_sd = float(np.std(seed_means, ddof=1))
    dz = diff_kw / paired_sd if paired_sd else float("inf")
    # Per-family tests with Holm correction
    fam_res = {}
    for f in FAMILIES:
        sub = [j for j, c in enumerate(cases) if fam[c] == f]
        fm = [[m[i][j] for j in sub] for i in range(len(SEEDS))]
        fam_res[f] = dict(winds=len(sub), mean_diff_kw=float(np.mean(fm)),
                          pct_vs_tuned_pi=100 * float(np.mean(fm)) / (np.mean([pi[c] for c in cases if fam[c] == f]) / 1e3),
                          p_seed=wilcoxon_exact([float(np.mean(r)) for r in fm]),
                          p_wind=wilcoxon_exact([float(np.mean([fm[i][j] for i in range(len(SEEDS))])) for j in range(len(sub))]))
    ps = sorted((max(v["p_seed"], v["p_wind"]), k) for k, v in fam_res.items())
    mtests = len(ps)
    running = 0.0
    for rank, (p, k) in enumerate(ps):
        adj = min(1.0, max(running, (mtests - rank) * p))
        running = adj
        fam_res[k]["p_main_holm"] = float(adj)
    # S1-S3 scientific criteria (EVID-2026-009 §6); S4 administrative freeze condition removed.
    tuning = json.loads((root / "tuning.json").read_text(encoding="utf-8"))
    controller_summary = {}
    for name in ("rl", "tuned_pi", "tuned_p", "default_pi"):
        if name == "rl":
            vals = [v / 1e3 for s in SEEDS for v in rl[s].values()]
        else:
            vals = [r["rmse_w"] / 1e3 for r in rows if r["controller"] == name]
        controller_summary[name] = dict(n=len(vals), mean_kw=float(np.mean(vals)),
                                        std_kw=float(np.std(vals, ddof=1)),
                                        min_kw=float(min(vals)), max_kw=float(max(vals)))
    s1 = controller_summary["tuned_pi"]["mean_kw"] <= controller_summary["rl"]["mean_kw"]
    s2 = (ci[1] >= 0) or (abs(pct) < 5.0)
    s3 = sum(x < 0 for x in seed_means) < 9
    any_trigger = bool(s1 or s2 or s3)
    verdict = dict(
        S1_tuned_pi_le_rl=bool(s1),
        S2_ci_upper_ge_zero_or_advantage_lt_5pct=bool(s2),
        S3_fewer_than_9_of_10_seeds_better=bool(s3),
        any_trigger=any_trigger,
        decision=(
            "S1–S3 至少一项触发：保留为次要贡献，不作主创新"
            if any_trigger
            else "S1–S3 在 coupled_integration_mock 简化模拟对象上均未触发；但因 physical_validation=false 且对象形式敏感性不稳健（pitch_decay=0.17 跨 0），仍不作为主创新，保留为次要贡献待真实风场或物理验证"
        ),
        note="全部为【代理·合成标签·coupled_integration_mock 简化模拟对象】，非神经网络、非 CFD、非风洞、非物理验证；已移除原 S4 行政冻结硬编码开关",
    )
    out = dict(protocol="EVID-2026-009 Phase B (10 seeds x 120 winds)",
               shortcut="Release-only 11-05 PINN replaced by in-repo simplified simulator coupled_integration_mock",
               plant_source=json.loads((root / "config.json").read_text(encoding="utf-8"))["cfg"]["plant"]["source"],
               plant_description="repository-internal simplified quasi-static simulator (coupled_integration_mock; not PINN, not CFD, not wind tunnel)",
               physical_validation=False, seeds=list(SEEDS), n_winds=len(cases),
               tuning=tuning, controllers=controller_summary,
               main_test=dict(rl_mean_kw=rl_mean, tuned_pi_mean_kw=pi_mean, diff_kw=diff_kw,
                              pct_vs_tuned_pi=pct, p_seed_exact=p_seed, p_wind_exact=p_wind,
                              p_main=max(p_seed, p_wind), ci95_two_way_bootstrap_kw=list(ci),
                              pseudoreplication_note="p_wind_exact treats 120 winds as independent samples (pseudoreplication); primary inference relies on p_seed_exact (n=10 seeds) and two-way cluster bootstrap CI.",
                              variance_components=var, cohen_dz_seeds=dz,
                              seed_diffs_kw=seed_means, wind_means_kw=wind_means,
                              better_seeds=sum(x < 0 for x in seed_means)),
               per_family=fam_res, verdict=verdict)
    write_json(root / "statistics.json", out)
    write_csv(root / "seed_diffs.csv", [dict(seed=s, diff_kw=d) for s, d in zip(SEEDS, seed_means)])
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--phase", required=True, choices=("prepare", "tune", "verify", "train", "compact", "evaluate", "report", "all"))
    ap.add_argument("--root", required=True)
    ap.add_argument("--seed", type=int)
    args = ap.parse_args()
    root = Path(args.root)
    if args.phase == "prepare":
        if root.exists():
            verify_manifest(root)
        else:
            prepare(root)
    elif args.phase == "tune":
        tune(root)
    elif args.phase == "verify":
        print(json.dumps(verify_fast_evaluator(root), indent=2))
    elif args.phase == "train":
        train(root, args.seed)
    elif args.phase == "compact":
        print(json.dumps(compact(root), indent=2))
    elif args.phase == "evaluate":
        print(json.dumps(evaluate(root), indent=2))
    elif args.phase == "report":
        r = report(root)
        print(json.dumps(dict(main=r["main_test"], verdict=r["verdict"]), ensure_ascii=False, indent=2))
    elif args.phase == "all":
        if not root.exists():
            prepare(root)
        tune(root)
        verify_fast_evaluator(root)
        train(root, args.seed)
        evaluate(root)
        report(root)


if __name__ == "__main__":
    main()
