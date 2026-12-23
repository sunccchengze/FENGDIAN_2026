#!/usr/bin/env python3
"""Supplementary 480-wind power analysis and plant-form sensitivity scans.

Reads the frozen 10-seed campaign produced by campaign_10x120.py; never modifies
the preregistered 120-wind primary test. Every result is 【代理·合成标签】.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
import csv
import json
from pathlib import Path
import time

import numpy as np
import torch

from campaign_10x120 import (
    FAMILIES, SEEDS, TARGETS, DT, HORIZON, INITIAL_PITCH,
    bank_dir, digest, fast_evaluate, load_policy, make_case, protocol, wilcoxon_exact,
    crossed, two_way_bootstrap, write_csv, write_json,
)
from optimization_control.maddpg_wind_farm.algorithm import MADDPG
from optimization_control.maddpg_wind_farm.benchmark import load_cases
from optimization_control.maddpg_wind_farm.workflow import build_env
from optimization_control.environments.maddpg_farm_env import MADDPGFarmEnv
from optimization_control.environments.pinn_adapter import PINNAdapter, DEFAULT_FEATURES


class PerturbedPredictor:
    """Explicit sensitivity wrapper around the frozen coupled_integration_mock."""
    def __init__(self, rated, wake_loss=0.12, pitch_decay=0.21, yaw_exp=2.0, speed_width=0.45):
        self.rated = np.asarray(rated, dtype=np.float32)
        self.wake_loss, self.pitch_decay = float(wake_loss), float(pitch_decay)
        self.yaw_exp, self.speed_width = float(yaw_exp), float(speed_width)

    def __call__(self, x):
        if x.shape[1] != 12:
            raise ValueError("requires 12 physical features")
        yaw, pitch, speed = x[:, 3:6], x[:, 6:9], x[:, 9:12]
        wind = np.repeat(x[:, :1], 3, axis=1)
        power = np.zeros_like(wind)
        for i in range(3):
            optimum = np.clip(wind[:, i] / 11.4 * 1.267, 0.2, 1.267)
            extraction = (np.exp(-pitch[:, i] / self.pitch_decay)
                          * np.exp(-0.5 * ((speed[:, i] - optimum) / self.speed_width) ** 2))
            power[:, i] = self.rated[i] * np.clip((wind[:, i] / 11.4) ** 3, 0, 1) * np.cos(yaw[:, i]) ** self.yaw_exp * extraction
            for j in range(i + 1, 3):
                wind[:, j] *= 1 - (self.wake_loss / (j - i)) * extraction * np.cos(yaw[:, i]) ** self.yaw_exp
        return np.concatenate((power, wind), axis=1).astype(np.float32)


def perturbed_env(cfg, params):
    plant_cfg = cfg["plant"]
    predictor = PerturbedPredictor(plant_cfg["rated_power_w"], **params)
    plant = PINNAdapter(predictor, features=plant_cfg["features"], turbine_ids=plant_cfg["turbine_ids"],
                        rated_power_w=plant_cfg["rated_power_w"], bounds=plant_cfg["bounds"],
                        source=plant_cfg["source"], power_semantics=plant_cfg["power_semantics"])
    return MADDPGFarmEnv(plant, cfg["environment"])


def make_extended(root: Path):
    cfg = json.loads((root / "config.json").read_text(encoding="utf-8"))["cfg"]
    cases_dir = root / "cases"
    sub = cases_dir / "test_ext"
    sub.mkdir(parents=True, exist_ok=True)
    if (root / "extended_manifest.json").exists():
        rows = json.loads((root / "extended_manifest.json").read_text(encoding="utf-8"))["cases"]
    else:
        rows = []
        for i in range(360):
            family = FAMILIES[i % 3]
            target = TARGETS[(i // 3) % 4]
            rows.append(make_case(cases_dir, "test_ext", i, family, target, cfg, 610000 + i))
        write_json(root / "extended_manifest.json", dict(version="campaign_10x120_ext_v1", cases=rows,
                                                        note="360 independent supplementary winds, disjoint from preregistered 120"))
    view = dict(version="farm_benchmark_v1", seed=42,
                cases=[dict(c, split="test", path=f"../../cases/{c['path']}") for c in rows])
    out = root / "banks" / "test_ext"
    out.mkdir(parents=True, exist_ok=True)
    for stale in out.iterdir():
        if stale.name != "manifest.json" and (stale.is_symlink() or stale.is_file()):
            stale.unlink()
    write_json(out / "manifest.json", view)
    return load_cases(out, "test", allow_test=True)


def eval_chunk(args):
    root, params, name, arm, case_split, ckpt = args
    torch.set_num_threads(1)
    cfg = json.loads((root / "config.json").read_text(encoding="utf-8"))["cfg"]
    tuning = json.loads((root / "tuning.json").read_text(encoding="utf-8"))["controllers"]
    cases = load_cases(root / "banks" / case_split, "test", allow_test=True)
    arm_cfg = deepcopy(cfg)
    if arm in tuning:
        arm_cfg["baselines"] = dict(cfg["baselines"], **tuning[arm])
    env = perturbed_env(arm_cfg, params) if params else build_env(arm_cfg)
    agent = None
    if arm == "rl":
        agent, _ = load_policy(ckpt[0])
    controller_mode = "pi" if "pi" in arm else "p" if arm != "rl" else None
    rows = fast_evaluate(arm_cfg, cases, agent=agent, baseline=controller_mode, env=env)
    for r in rows:
        r.update(seed=ckpt[1] if arm == "rl" else -1, controller=arm, variant=name)
    return rows


def stats_from_rows(rows, label):
    pi = {r["case_id"]: r["rmse_w"] for r in rows if r["controller"] == "tuned_pi"}
    rl = {int(r["seed"]): {r["case_id"]: r["rmse_w"] for r in rows if r["controller"] == "rl" and int(r["seed"]) == int(r["seed"])} for r in rows if r["controller"] == "rl"}
    rl = {s: {r["case_id"]: r["rmse_w"] for r in rows if r["controller"] == "rl" and int(r["seed"]) == s} for s in SEEDS}
    cases = sorted(pi)
    m = [[(rl[s][c] - pi[c]) / 1e3 for c in cases] for s in SEEDS]
    seed_means = [float(np.mean(r)) for r in m]
    wind_means = [float(np.mean([m[i][j] for i in range(len(SEEDS))])) for j in range(len(cases))]
    p_seed, p_wind = wilcoxon_exact(seed_means), wilcoxon_exact(wind_means)
    var = crossed(m)
    ci = two_way_bootstrap(m)
    pi_mean = float(np.mean(list(pi.values()))) / 1e3
    rl_mean = float(np.mean([v for s in rl.values() for v in s.values()])) / 1e3
    return dict(label=label, winds=len(cases), seeds=len(SEEDS),
                rl_mean_kw=rl_mean, tuned_pi_mean_kw=pi_mean,
                diff_kw=var["mean"], pct_vs_tuned_pi=100 * var["mean"] / pi_mean,
                p_seed_exact=p_seed, p_wind_exact=p_wind, p_main=max(p_seed, p_wind),
                ci95_kw=list(ci), variance_components=var,
                better_seeds=sum(x < 0 for x in seed_means), seed_diffs_kw=seed_means)


def extend(root: Path):
    t0 = time.perf_counter()
    cases = make_extended(root)
    print(f"generated {len(cases)} supplementary winds", flush=True)
    tuning = json.loads((root / "tuning.json").read_text(encoding="utf-8"))["controllers"]
    ckpts = {s: (str((root / "runs" / str(s) / "result.json")).__str__(), s) for s in SEEDS}
    tasks = []
    for arm in ("tuned_pi", "tuned_p", "default_pi"):
        tasks.append((root, None, "nominal", arm, "test_ext", None))
    for s in SEEDS:
        result = json.loads((root / "runs" / str(s) / "result.json").read_text(encoding="utf-8"))
        tasks.append((root, None, "nominal", "rl", "test_ext", (result["best"]["checkpoint"], s)))
    with ProcessPoolExecutor(max_workers=2) as pool:
        parts = list(pool.map(eval_chunk, tasks))
    rows = [r for part in parts for r in part]
    write_csv(root / "extended_predictions.csv", rows)
    primary = list(csv.DictReader((root / "raw_predictions.csv").open(encoding="utf-8")))
    for r in primary:
        r["rmse_w"], r["variant"] = float(r["rmse_w"]), "nominal"
    combined = primary + rows
    out = dict(note="supplementary 480-wind power (120 preregistered + 360 disjoint)",
               shortcut="frozen in-repo coupled_integration_mock; synthetic labels only",
               primary_120=stats_from_rows(primary, "primary_120"),
               supplementary_360=stats_from_rows(rows, "supplementary_360"),
               combined_480=stats_from_rows(combined, "combined_480"),
               elapsed_s=time.perf_counter() - t0)
    write_json(root / "extended_statistics.json", out)
    print(json.dumps(dict(primary=out["primary_120"]["p_main"], combined=out["combined_480"]["p_main"],
                          combined_pct=out["combined_480"]["pct_vs_tuned_pi"],
                          combined_ci=out["combined_480"]["ci95_kw"], elapsed_s=out["elapsed_s"]), indent=2), flush=True)


def perturb(root: Path):
    t0 = time.perf_counter()
    variants = {
        "nominal": dict(wake_loss=0.12, pitch_decay=0.21, yaw_exp=2.0, speed_width=0.45),
        "wake_0.06": dict(wake_loss=0.06, pitch_decay=0.21, yaw_exp=2.0, speed_width=0.45),
        "wake_0.18": dict(wake_loss=0.18, pitch_decay=0.21, yaw_exp=2.0, speed_width=0.45),
        "pitch_0.17": dict(wake_loss=0.12, pitch_decay=0.17, yaw_exp=2.0, speed_width=0.45),
        "pitch_0.26": dict(wake_loss=0.12, pitch_decay=0.26, yaw_exp=2.0, speed_width=0.45),
        "yaw_1.5": dict(wake_loss=0.12, pitch_decay=0.21, yaw_exp=1.5, speed_width=0.45),
    }
    tasks = []
    for name, params in variants.items():
        tasks.append((root, params, name, "tuned_pi", "test", None))
        for s in SEEDS:
            result = json.loads((root / "runs" / str(s) / "result.json").read_text(encoding="utf-8"))
            tasks.append((root, params, name, "rl", "test", (result["best"]["checkpoint"], s)))
    with ProcessPoolExecutor(max_workers=2) as pool:
        parts = list(pool.map(eval_chunk, tasks))
    rows = [r for part in parts for r in part]
    write_csv(root / "sensitivity_predictions.csv", rows)
    variants_out = {}
    for v in variants:
        entry = stats_from_rows([r for r in rows if r["variant"] == v], v)
        entry["is_effective_perturbation"] = (v != "yaw_1.5")
        entry["perturbation_role"] = (
            "near_null_control_yaw_cmd_fixed_zero" if v == "yaw_1.5"
            else ("nominal" if v == "nominal" else "effective_perturbation")
        )
        variants_out[v] = entry
    out = dict(note="6 sensitivity variants (1 nominal + 4 effective plant-form perturbations + 1 near-null control yaw_1.5) x (10 RL + tuned PI) on 120 preregistered winds",
               shortcut="perturbations of simplified simulator coupled_integration_mock only; synthetic labels only",
               effective_variants=[v for v in variants if v != "yaw_1.5"],
               noop_variants={"yaw_1.5": "近空扰动对照（MASK=(0,1,1) 下偏航指令固定为 0，仅风向微小跟踪残差导致 <0.002 kW 数值差，实质等价于 nominal）"},
               variants=variants_out,
               elapsed_s=time.perf_counter() - t0)
    write_json(root / "sensitivity_statistics.json", out)
    print(json.dumps({k: dict(pct=round(v["pct_vs_tuned_pi"], 2), p=round(v["p_main"], 6),
                              ci=[round(x, 1) for x in v["ci95_kw"]], better=v["better_seeds"])
                      for k, v in out["variants"].items()}, indent=2), flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--phase", required=True, choices=("extend", "perturb"))
    ap.add_argument("--root", required=True)
    args = ap.parse_args()
    root = Path(args.root)
    if args.phase == "extend":
        extend(root)
    else:
        perturb(root)
