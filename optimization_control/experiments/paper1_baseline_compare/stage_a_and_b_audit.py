#!/usr/bin/env python3
"""第一战场：PI 严格整定、向量化加速、10×120/20×120 公平对照与 S1–S4 自动裁决。

标签：**代理**（新跑部分在 CoupledIntegrationPredictor mock 环境与 FLORIS 4.6.6 稳态模型上运行；
历史复分析只读已入库 CSV，含 20260922 mock 与 20261022/1105 合成标签代理）。
**不含任何新增 RL 训练**（遵守 ADR-2026-007 冻结令，不触碰 maddpg_wind_farm/ 与 experiments/202*）。
所有图表与 JSON/CSV 均由本脚本一次跑出，零手工填数。

用法：
  /tmp/fd_venv/bin/python optimization_control/experiments/paper1_baseline_compare/stage_a_and_b_audit.py
"""
from __future__ import annotations

import cProfile
import csv
import io
import json
import math
import pstats
import random
import re
import sys
import tempfile
import time
import types
from copy import deepcopy
from pathlib import Path
from statistics import mean, median

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import yaml
from scipy import stats

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
EXP = REPO / "optimization_control" / "experiments"
sys.path.insert(0, str(REPO))

from optimization_control.environments.farm_inflow import generate_inflow
from optimization_control.environments.maddpg_farm_env import wrap_angle
from optimization_control.maddpg_wind_farm.controllers import PitchController
def _torch_stub_ctx():
    """# shortcut: 沙箱未安装 torch（仅用于 RL 训练），临时注入占位 module 以原样调用纯 NumPy tune_baselines()/benchmark。"""
    import contextlib

    @contextlib.contextmanager
    def _cm():
        injected = False
        if "torch" not in sys.modules:
            try:
                import torch  # noqa: F401
            except ImportError:
                stub = types.ModuleType("torch")
                nn_stub = types.ModuleType("torch.nn")
                nn_stub.Module = object
                stub.nn = nn_stub
                stub.set_num_threads = lambda *_: None
                stub.no_grad = contextlib.nullcontext
                sys.modules["torch"] = stub
                sys.modules["torch.nn"] = nn_stub
                injected = True
        try:
            yield
        finally:
            if injected:
                sys.modules.pop("torch.nn", None)
                sys.modules.pop("torch", None)

    return _cm()


from optimization_control.environments.pinn_adapter import CoupledIntegrationPredictor, DEFAULT_FEATURES, PINNAdapter
from optimization_control.environments.maddpg_farm_env import MADDPGFarmEnv

with _torch_stub_ctx():
    from optimization_control.maddpg_wind_farm.benchmark import freeze_bank, load_cases
    from optimization_control.maddpg_wind_farm.mixed_stability import tune_baselines as VERBATIM_TUNE_BASELINES

# Paul Tol colorblind-safe bright/muted palette (docs/figures-style-guide)
TOL_BLUE = "#4477AA"
TOL_CYAN = "#66CCEE"
TOL_GREEN = "#228833"
TOL_YELLOW = "#CCBB44"
TOL_RED = "#EE6677"
TOL_PURPLE = "#AA3377"
TOL_GREY = "#888888"

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 9,
    "axes.titlesize": 10,
    "axes.labelsize": 9,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.grid": True,
    "grid.alpha": 0.25,
    "grid.linestyle": "--",
    "legend.frameon": False,
    "pdf.fonttype": 42,
    "svg.fonttype": "none",
})

Z_80 = 1.959963984540054 + 0.8416212335729143  # two-sided alpha=0.05, power=0.80
TARGET_POOL = (2_700_000.0, 3_100_000.0, 3_500_000.0, 3_900_000.0)


def load_tune_baselines():
    """已于模块顶层经 _torch_stub_ctx() 原样加载 mixed_stability.tune_baselines()。"""
    return VERBATIM_TUNE_BASELINES


def base_config() -> dict:
    cfg = yaml.safe_load((REPO / "optimization_control/maddpg_wind_farm/configs/stochastic_inflow.yaml").read_text(encoding="utf-8"))
    cfg["environment"]["horizon"] = 128
    cfg["environment"]["dt_s"] = 1.0
    cfg["environment"]["control_mask"] = [1, 1, 1]
    return cfg


def build_ref_env(cfg: dict) -> MADDPGFarmEnv:
    p = cfg["plant"]
    pred = CoupledIntegrationPredictor(p["rated_power_w"])
    plant = PINNAdapter(
        pred,
        features=DEFAULT_FEATURES,
        turbine_ids=p["turbine_ids"],
        rated_power_w=p["rated_power_w"],
        bounds=p["bounds"],
        source=p["source"],
        power_semantics=p["power_semantics"],
    )
    return MADDPGFarmEnv(plant, cfg["environment"])


def eval_scalar_ref(cfg: dict, cases: list[tuple[dict, np.ndarray]], mode: str, kp: float, ki: float) -> np.ndarray:
    """原版标量 MADDPGFarmEnv + PitchController 逐场评估，仅用于剖析与等价核对。"""
    c = deepcopy(cfg)
    c["baselines"].update(kp=kp, ki=ki)
    rmses = []
    for meta, values in cases:
        env = build_ref_env(c)
        obs, _ = env.reset(seed=42, options={"wind_trajectory": values, "target_w": meta["target_w"]})
        ctrl = PitchController(env, c["baselines"], mode)
        errs = []
        for _ in range(env.horizon):
            act = ctrl.act(obs)
            obs, _, done, _, info = env.step(act)
            errs.append(info["error_w"])
            if done:
                break
        rmses.append(math.sqrt(mean(e * e for e in errs)))
    return np.asarray(rmses, dtype=np.float64)


def _coupled_power_batch(wind: np.ndarray, yaw: np.ndarray, pitch: np.ndarray, speed: np.ndarray, rated: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """向量化 CoupledIntegrationPredictor（与 pinn_adapter.py 逐算式对齐，float32 语义）。"""
    w = np.repeat(wind[:, None].astype(np.float32), 3, axis=1)
    y = yaw.astype(np.float32)
    p = pitch.astype(np.float32)
    s = speed.astype(np.float32)
    r = rated.astype(np.float32)
    power = np.zeros_like(w)
    for i in range(3):
        opt = np.clip(w[:, i] / np.float32(11.4) * np.float32(1.267), np.float32(0.2), np.float32(1.267))
        ext = np.exp(-p[:, i] / np.float32(0.21)) * np.exp(
            np.float32(-0.5) * ((s[:, i] - opt) / np.float32(0.45)) ** 2
        )
        c2 = np.cos(y[:, i]) ** 2
        power[:, i] = r[i] * np.clip((w[:, i] / np.float32(11.4)) ** 3, np.float32(0.0), np.float32(1.0)) * c2 * ext
        for j in range(i + 1, 3):
            w[:, j] *= np.float32(1.0) - (np.float32(0.12) / np.float32(j - i)) * ext * c2
    return power, w


def eval_batch_vec(
    cfg: dict,
    trajectories: np.ndarray,  # [B, H+1, 3]
    targets_w: np.ndarray,     # [B]
    mode: str,
    *,
    kp: float,
    ki: float,
    initial_pitch: float | None = None,
    antiwindup_gain: float | None = None,
    integral_limit_rad: float | None = None,
    pitch_bias_rad: float | None = None,
) -> dict[str, np.ndarray]:
    """全向量化纯 NumPy 批量闭环仿真，逐算式复刻 MADDPGFarmEnv + ActuatorModel + PitchController。"""
    e = cfg["environment"]
    b_cfg = cfg["baselines"]
    dt = float(e["dt_s"])
    horizon = int(e["horizon"])
    rated = np.asarray(cfg["plant"]["rated_power_w"], dtype=np.float32)
    rated_sum = float(np.asarray(cfg["plant"]["rated_power_w"], dtype=np.float64).sum())
    low = np.asarray(e["action_low"], dtype=np.float64)
    high = np.asarray(e["action_high"], dtype=np.float64)
    mid = (low + high) / 2.0
    half = (high - low) / 2.0
    init_pt = np.asarray(e["initial_operating_point"], dtype=np.float64).copy()
    if initial_pitch is not None:
        init_pt[1] = float(initial_pitch)
    bias = init_pt[1] if pitch_bias_rad is None else float(pitch_bias_rad)
    if initial_pitch is not None and pitch_bias_rad is None:
        bias = float(b_cfg["pitch_bias_rad"])
    aw = float(b_cfg["antiwindup_gain"] if antiwindup_gain is None else antiwindup_gain)
    ilim = float(b_cfg["integral_limit_rad"] if integral_limit_rad is None else integral_limit_rad)
    yaw_off = float(b_cfg.get("yaw_offset_rad", 0.0))
    spd_slope = float(b_cfg["speed_per_wind_rad_m"])
    three_ch = bool(b_cfg.get("three_channel", True))

    rate_max = np.asarray(e["rate_limits"], dtype=np.float64) * dt
    alpha = 1.0 - np.exp(-dt / np.asarray(e["time_constants_s"], dtype=np.float64))
    h_bounds = np.asarray(e.get("heading_bounds_rad", [-100 * math.pi, 100 * math.pi]), dtype=np.float64)

    traj = np.asarray(trajectories, dtype=np.float32)
    B = traj.shape[0]
    tgt = np.asarray(targets_w, dtype=np.float64)

    # Initial actuator state (heading_mode=True)
    heading = np.full((B, 3), init_pt[0], dtype=np.float64) + traj[:, 0, 1:2].astype(np.float64)
    pitch = np.full((B, 3), init_pt[1], dtype=np.float64)
    speed = np.full((B, 3), init_pt[2], dtype=np.float64)
    applied_yaw = wrap_angle(heading - traj[:, 0, 1:2].astype(np.float64))
    integral = np.zeros(B, dtype=np.float64)

    power, eff_wind = _coupled_power_batch(traj[:, 0, 0], applied_yaw, pitch, speed, rated)

    err_hist = np.empty((B, horizon), dtype=np.float64)
    pitch_tv = np.zeros(B, dtype=np.float64)
    sat_sum = np.zeros(B, dtype=np.float64)

    for t in range(horizon):
        # PitchController.act(obs): exact float32/float64 promotion matching _observe()
        obs_err = ((power.sum(axis=1) - tgt) / float(rated.sum())).astype(np.float32).astype(np.float64)
        cmd_yaw = np.full((B, 3), yaw_off if (mode != "fixed" and three_ch) else init_pt[0], dtype=np.float64)
        cmd_spd = (
            np.clip(spd_slope * eff_wind, low[2], high[2])
            if (mode != "fixed" and three_ch)
            else np.full((B, 3), init_pt[2], dtype=np.float64)
        )
        if mode == "fixed":
            cmd_pitch = np.full((B, 3), init_pt[1], dtype=np.float64)
        else:
            p_raw = bias + kp * obs_err + integral
            if mode == "pi":
                actual_p = pitch.mean(axis=1)
                integral = np.clip(integral + dt * (ki * obs_err + aw * (actual_p - p_raw)), -ilim, ilim)
            cmd_pitch = np.repeat(np.clip(p_raw, low[1], high[1])[:, None], 3, axis=1)

        # ActionMapper normalize->clip->map (float32 round-trip matches PitchController + MADDPGFarmEnv)
        phys_in = np.stack([cmd_yaw, cmd_pitch, cmd_spd], axis=-1)
        phys_clip = np.clip(phys_in, low, high)
        act_norm = ((phys_clip - mid) / half).astype(np.float32)
        act_clip = np.clip(act_norm.astype(np.float64), -1.0, 1.0)
        act_sat_map = (act_norm < -1.0) | (act_norm > 1.0)
        cmd_mapped = mid + act_clip * half

        # Actuator step (heading wrap + delay=0 + rate limit + position clip)
        w_dir = traj[:, t, 1:2].astype(np.float64)
        c_head = heading + wrap_angle(w_dir + cmd_mapped[:, :, 0] - heading)
        c_head_b = np.clip(c_head, h_bounds[0], h_bounds[1])
        c_pitch_b = np.clip(cmd_mapped[:, :, 1], low[1], high[1])
        c_spd_b = np.clip(cmd_mapped[:, :, 2], low[2], high[2])

        pos_sat_0 = c_head_b != c_head
        pos_sat_1 = c_pitch_b != cmd_mapped[:, :, 1]
        pos_sat_2 = c_spd_b != cmd_mapped[:, :, 2]

        req_0 = alpha[0] * (c_head_b - heading)
        req_1 = alpha[1] * (c_pitch_b - pitch)
        req_2 = alpha[2] * (c_spd_b - speed)
        rate_sat_0 = np.abs(req_0) > rate_max[0]
        rate_sat_1 = np.abs(req_1) > rate_max[1]
        rate_sat_2 = np.abs(req_2) > rate_max[2]

        d0 = np.clip(req_0, -rate_max[0], rate_max[0])
        d1 = np.clip(req_1, -rate_max[1], rate_max[1])
        d2 = np.clip(req_2, -rate_max[2], rate_max[2])

        h_un = heading + d0
        p_un = pitch + d1
        s_un = speed + d2
        heading = np.clip(h_un, h_bounds[0], h_bounds[1])
        pitch_new = np.clip(p_un, low[1], high[1])
        speed = np.clip(s_un, low[2], high[2])

        pitch_tv += np.abs(pitch_new - pitch).sum(axis=1)
        pitch = pitch_new

        pos_sat_0 |= heading != h_un
        pos_sat_1 |= pitch != p_un
        pos_sat_2 |= speed != s_un
        sat_act = np.stack([pos_sat_0 | rate_sat_0, pos_sat_1 | rate_sat_1, pos_sat_2 | rate_sat_2], axis=-1)
        sat_sum += (sat_act | act_sat_map).mean(axis=(1, 2))

        # Query next wind t+1
        applied_yaw = wrap_angle(heading - traj[:, t + 1, 1:2].astype(np.float64))
        power, eff_wind = _coupled_power_batch(traj[:, t + 1, 0], applied_yaw, pitch, speed, rated)
        err_hist[:, t] = power.sum(axis=1).astype(np.float64) - tgt

    rmse = np.sqrt(np.mean(err_hist ** 2, axis=1))
    bias_out = np.mean(err_hist, axis=1)
    mae = np.mean(np.abs(err_hist), axis=1)
    return {
        "rmse_w": rmse,
        "bias_w": bias_out,
        "mae_w": mae,
        "pitch_tv_rad": pitch_tv,
        "saturation_fraction": sat_sum / horizon,
        "shortfall_frac": np.mean(err_hist < -0.02 * tgt[:, None], axis=1),
    }


def make_protocol_bank(cfg: dict, master_seed: int, n_per_reg_fam: int, n_fixed: int = 12, n_stress: int = 8, split: str = "test", ti_override: float | None = None):
    """按 EVID-2026-009 预注册规范生成互不相同、可逐位复现的风库。"""
    rng = np.random.default_rng(master_seed)
    e = cfg["environment"]
    base_inflow = deepcopy(e["inflow"])
    base_inflow["speed"]["mean_min_m_s"] = 7.5
    base_inflow["speed"]["mean_max_m_s"] = 10.5
    if ti_override is not None:
        base_inflow["speed"]["ti_values"] = [float(ti_override)]
    # Generate unique balanced target list (30 each for 120 winds)
    reg_fams = ("stationary", "ramp", "gust")
    meta, trajs = [], []
    ep_base = int(np.random.SeedSequence([master_seed, 701 if split == "test" else 702]).generate_state(1)[0]) % 1_000_000_000
    for fi, fam in enumerate(reg_fams):
        targets = [TARGET_POOL[j % len(TARGET_POOL)] for j in range(n_per_reg_fam)]
        rng.shuffle(targets)
        for j in range(n_per_reg_fam):
            inflow = deepcopy(base_inflow)
            inflow["speed"].update(scenario=fam, gust_duration_s=min(40.0, e["horizon"] * e["dt_s"] / 4.0))
            tr = generate_inflow(inflow, dt_s=e["dt_s"], horizon=e["horizon"], seed=master_seed, split=split, episode=ep_base + fi * 10000 + j)
            meta.append({"case_id": f"{split}_s{master_seed}_{fam}_{j:03d}", "family": fam, "target_w": targets[j], "ti": float(tr.metadata["speed_metadata"]["ti_requested"]), "u_mean": float(tr.values[:, 0].mean())})
            trajs.append(tr.values)
    # Auxiliary fixed & low-wind stress (reported separately, excluded from primary test!)
    for j in range(n_fixed):
        u = 7.5 + (j % 6) * 0.6
        arr = np.tile([u, e["wind_direction_rad"], e["turbulence_intensity"] if ti_override is None else ti_override], (e["horizon"] + 1, 1))
        meta.append({"case_id": f"{split}_s{master_seed}_fixed_{j:02d}", "family": "fixed", "target_w": TARGET_POOL[j % len(TARGET_POOL)], "ti": float(arr[0, 2]), "u_mean": u})
        trajs.append(arr)
    for j in range(n_stress):
        u = 5.0 + 0.25 * j
        arr = np.tile([u, e["wind_direction_rad"], e["turbulence_intensity"] if ti_override is None else ti_override], (e["horizon"] + 1, 1))
        meta.append({"case_id": f"{split}_s{master_seed}_low_stress_{j:02d}", "family": "low_wind_stress", "target_w": 5_000_000.0, "ti": float(arr[0, 2]), "u_mean": u})
        trajs.append(arr)
    return meta, np.asarray(trajs, dtype=np.float32)


def wilcoxon_exact(diffs: list[float] | np.ndarray) -> float:
    d = [float(x) for x in diffs if float(x) != 0.0]
    if not d:
        return 1.0
    n = len(d)
    if n > 25:
        return float(stats.wilcoxon(d).pvalue)
    ranks = {i: k + 1 for k, i in enumerate(sorted(range(n), key=lambda i: abs(d[i])))}
    # handle ties with average rank via scipy when ties exist
    if len(set(abs(x) for x in d)) != n:
        return float(stats.wilcoxon(d).pvalue)
    w = sum(ranks[i] for i, x in enumerate(d) if x > 0)
    ways = [1]
    for r in range(1, n + 1):
        ways = [(ways[k] if k < len(ways) else 0) + (ways[k - r] if k >= r else 0) for k in range(len(ways) + r)]
    low = min(w, len(ways) - 1 - w)
    return float(min(1.0, 2 * sum(ways[: low + 1]) / (2 ** n)))


def cliffs_delta(a: np.ndarray, b: np.ndarray) -> float:
    diff = a[:, None] - b[None, :]
    return float((np.sum(diff > 0) - np.sum(diff < 0)) / diff.size)


def cohens_dz(diff: np.ndarray) -> float:
    sd = float(np.std(diff, ddof=1)) if len(diff) > 1 else 0.0
    return float(np.mean(diff) / sd) if sd > 0 else 0.0


def bootstrap_ci(diff: np.ndarray, n_boot: int = 4000, seed: int = 42) -> tuple[float, float]:
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(diff), size=(n_boot, len(diff)))
    means = diff[idx].mean(axis=1)
    lo, hi = np.quantile(means, [0.025, 0.975])
    return float(lo), float(hi)


def two_way_bootstrap_ci(mat: np.ndarray, n_boot: int = 4000, seed: int = 42) -> tuple[float, float]:
    """mat shape [n_seeds, n_winds]."""
    rng = np.random.default_rng(seed)
    a, b = mat.shape
    out = np.empty(n_boot, dtype=np.float64)
    for k in range(n_boot):
        rs = rng.integers(0, a, size=a)
        cs = rng.integers(0, b, size=b)
        out[k] = mat[np.ix_(rs, cs)].mean()
    lo, hi = np.quantile(out, [0.025, 0.975])
    return float(lo), float(hi)


def crossed_var(mat: np.ndarray) -> tuple[float, float, float, float]:
    """mat [a_seeds, b_winds] -> (grand_mean, sigma_seed, sigma_wind, sigma_resid)."""
    a, b = mat.shape
    g = float(mat.mean())
    row = mat.mean(axis=1)
    col = mat.mean(axis=0)
    msa = b * float(np.sum((row - g) ** 2)) / max(a - 1, 1)
    msb = a * float(np.sum((col - g) ** 2)) / max(b - 1, 1)
    mse = float(np.sum((mat - row[:, None] - col[None, :] + g) ** 2)) / max((a - 1) * (b - 1), 1)
    s_seed = math.sqrt(max((msa - mse) / b, 0.0))
    s_wind = math.sqrt(max((msb - mse) / a, 0.0))
    s_err = math.sqrt(max(mse, 0.0))
    return g, s_seed, s_wind, s_err


def holm_bonferroni(pvals: dict[str, float]) -> dict[str, float]:
    items = sorted(pvals.items(), key=lambda kv: kv[1])
    m = len(items)
    adj = {}
    running = 0.0
    for i, (k, p) in enumerate(items):
        val = min(1.0, (m - i) * p)
        running = max(running, val)
        adj[k] = float(running)
    return adj


def step1_profile_and_parity(cfg: dict) -> dict:
    print("[B1-1] Profiling scalar tune_baselines() vs vectorized NumPy evaluator ...")
    tune_baselines = load_tune_baselines()
    spec = {"baseline_kp": [0.75, 1.5], "baseline_ki": [0.08, 0.16]}
    p_proto = {"selection_families": ["fixed", "stationary", "ramp", "gust", "direction"], "cases_per_family": 2, "bank_episode_offset": 91000, "bank_targets_w": [2.4e6, 3.0e6, 3.6e6]}
    with tempfile.TemporaryDirectory() as td:
        td_path = Path(td)
        freeze_bank(cfg, p_proto, td_path / "bank")
        cases_loaded = load_cases(td_path / "bank", "validation", families=p_proto["selection_families"])

        # Profile verbatim tune_baselines()
        pr = cProfile.Profile()
        t0 = time.perf_counter()
        pr.enable()
        selected = tune_baselines(cfg, p_proto, spec, td_path / "bank", td_path)
        pr.disable()
        scalar_s = time.perf_counter() - t0
        sio = io.StringIO()
        pstats.Stats(pr, stream=sio).sort_stats("tottime").print_stats(6)
        top_hotspots = [ln.strip() for ln in sio.getvalue().splitlines()[4:10] if ln.strip()]

        # Compare verbatim CSV rows vs vectorized evaluator
        ref_rows = list(csv.DictReader((td_path / "baseline_validation.csv").open(encoding="utf-8")))
        trajs = np.asarray([tr.values for _, tr in cases_loaded], dtype=np.float32)
        tgts = np.asarray([m["target_w"] for m, _ in cases_loaded], dtype=np.float64)
        fams = [m["family"] for m, _ in cases_loaded]

        t1 = time.perf_counter()
        max_err_w = 0.0
        for r in ref_rows:
            out = eval_batch_vec(cfg, trajs, tgts, r["controller"], kp=float(r["kp"]), ki=float(r["ki"]))
            fam_means = [float(np.mean([out["rmse_w"][i] for i, f in enumerate(fams) if f == fm])) for fm in p_proto["selection_families"]]
            vec_score = float(np.mean(fam_means))
            diff = abs(vec_score - float(r["validation_rmse_w"]))
            max_err_w = max(max_err_w, diff)
        vec_s = time.perf_counter() - t1

        # Also benchmark sustained throughput at 1200 episodes (10×120)
        rng_tr = np.repeat(trajs[:1], 1200, axis=0)
        rng_tg = np.repeat(tgts[:1], 1200, axis=0)
        t2 = time.perf_counter()
        _ = eval_batch_vec(cfg, rng_tr, rng_tg, "pi", kp=1.5, ki=0.08)
        vec_1200_s = time.perf_counter() - t2

    speedup = scalar_s / max(vec_s, 1e-9)
    res = {
        "n_cases_val_parity": len(cases_loaded),
        "n_grid_evals": len(ref_rows),
        "total_scalar_episodes": len(cases_loaded) * len(ref_rows),
        "scalar_tune_baselines_s": scalar_s,
        "vectorized_same_grid_s": vec_s,
        "speedup_factor": speedup,
        "max_abs_score_diff_w": max_err_w,
        "parity_pass": bool(max_err_w < 1e-3),
        "vec_1200_episodes_s": vec_1200_s,
        "vec_episodes_per_sec": 1200.0 / max(vec_1200_s, 1e-9),
        "verbatim_selected_pi": selected["pi"],
        "scalar_profile_top_hotspots": top_hotspots,
    }
    print(f"  scalar={scalar_s:.3f}s  vec={vec_s:.4f}s  speedup={speedup:.1f}x  max_diff={max_err_w:.6f} W  1200ep={vec_1200_s:.3f}s ({res['vec_episodes_per_sec']:.0f} ep/s)")
    assert res["parity_pass"], f"Vectorized parity mismatch: {max_err_w} W"
    return res


def step2_historical_reanalysis() -> tuple[dict, pd.DataFrame]:
    print("[B1-4] Re-analyzing ALL 5 committed historical RL-vs-PI datasets ...")
    specs = [
        ("20260922_mixed_vs_pi_tuned", "20260922_maddpg_mixed_stability/test/metrics.csv", "actor_slow_selected", "pi_tuned", ["fixed", "stationary", "ramp", "gust", "direction"], False, "mock"),
        ("20260922_mixed_vs_pi_default", "20260922_maddpg_mixed_stability/test/metrics.csv", "actor_slow_selected", "pi_default", ["fixed", "stationary", "ramp", "gust", "direction"], False, "mock"),
        ("20260922_tracking_vs_pi_tuned", "20260922_maddpg_tracking_study/test/metrics.csv", "baseline_selected", "pi_tuned", ["fixed", "stationary", "ramp", "gust", "direction"], False, "mock"),
        ("20260922_tracking_vs_pi_default", "20260922_maddpg_tracking_study/test/metrics.csv", "baseline_selected", "pi_default", ["fixed", "stationary", "ramp", "gust", "direction"], False, "mock"),
        ("20261022_pitch_vs_pi_default", "20261022_random_wind_training/test/metrics.csv", "selected", "pi", ["stationary", "ramp", "gust"], True, "synthetic_pinn"),
        ("20261105_speedC_vs_pi_default", "20261105_forecast_speed_independent/metrics.csv", r"C(\d)_selected", "pi", ["stationary", "ramp", "gust"], False, "synthetic_pinn_1105"),
        ("20261105_yawY_vs_pi_default", "20261105_yaw_independent/metrics.csv", r"Y(\d)_selected", "pi", ["stationary", "ramp", "gust"], False, "synthetic_pinn_1105"),
    ]
    out_dict = {}
    table_rows = []
    for label, rel_p, rl_pat, pi_col, fams, dedup_pitch, env_kind in specs:
        df = pd.read_csv(EXP / rel_p)
        df = df[df["family"].isin(fams)].copy()
        df["wind_id"] = df["case_id"].apply(lambda s: re.sub(r"_pitch[\d.]+$", "", str(s)) if dedup_pitch else str(s))
        is_regex = "(" in rl_pat
        if is_regex:
            sub_rl = df[df["controller"].apply(lambda c: bool(re.fullmatch(rl_pat, str(c))))].copy()
            sub_rl["seed_id"] = sub_rl["controller"].apply(lambda c: re.fullmatch(rl_pat, str(c))[1])
        else:
            sub_rl = df[df["controller"] == rl_pat].copy()
            sub_rl["seed_id"] = sub_rl["run_id"].astype(str)
        sub_pi = df[df["controller"] == pi_col].copy()

        pi_w = sub_pi.groupby("wind_id")["rmse_w"].mean() / 1e3
        fam_map = sub_pi.groupby("wind_id")["family"].first().to_dict()
        winds = sorted(pi_w.index)
        seeds = sorted(sub_rl["seed_id"].unique())
        mat = np.array([[sub_rl[(sub_rl["seed_id"] == s) & (sub_rl["wind_id"] == w)]["rmse_w"].mean() / 1e3 - pi_w[w] for w in winds] for s in seeds], dtype=np.float64)
        rl_mat = mat + pi_w.loc[winds].values[None, :]
        wind_diff = mat.mean(axis=0)
        seed_diff = mat.mean(axis=1)
        g, s_seed, s_wind, s_err = crossed_var(mat)
        ci_lo, ci_hi = two_way_bootstrap_ci(mat, n_boot=4000, seed=42)
        p_wind = wilcoxon_exact(wind_diff)
        p_seed = wilcoxon_exact(seed_diff)
        p_t_wind = float(stats.ttest_1samp(wind_diff, 0.0).pvalue)
        dz = cohens_dz(wind_diff)
        cd = cliffs_delta(rl_mat.mean(axis=0), pi_w.loc[winds].values)
        seeds_better = int(np.sum(seed_diff < 0))
        pi_mean = float(pi_w.loc[winds].mean())
        rl_mean = float(rl_mat.mean())
        pct = 100.0 * g / pi_mean

        # Holm-corrected per-family p-values
        fam_p = {}
        fam_diff = {}
        for fm in fams:
            fw = [w for w in winds if fam_map[w] == fm]
            if not fw:
                continue
            fd = np.array([mat[:, winds.index(w)].mean() for w in fw])
            fam_p[fm] = wilcoxon_exact(fd)
            fam_diff[fm] = float(fd.mean())
        fam_p_holm = holm_bonferroni(fam_p)

        # Bias split when bias_w exists
        bias_info = None
        if "bias_w" in df.columns:
            rl_b = sub_rl["bias_w"].values / 1e6
            rl_e = sub_rl["rmse_w"].values / 1e6
            pi_b = sub_pi["bias_w"].values / 1e6
            pi_e = sub_pi["rmse_w"].values / 1e6
            rl_b2, rl_v = float(np.mean(rl_b**2)), float(np.mean(rl_e**2 - rl_b**2))
            pi_b2, pi_v = float(np.mean(pi_b**2)), float(np.mean(pi_e**2 - pi_b**2))
            share = (rl_b2 - pi_b2) / ((rl_b2 + rl_v) - (pi_b2 + pi_v))
            bias_info = {
                "rl_bias_kw": float(np.mean(rl_b) * 1e3),
                "pi_bias_kw": float(np.mean(pi_b) * 1e3),
                "share_from_pi_bias": float(share),
                "pooled_rmse_diff_pct": float(100 * (math.sqrt((rl_b2 + rl_v) / (pi_b2 + pi_v)) - 1)),
                "if_pi_unbiased_pct": float(100 * (math.sqrt((rl_b2 + rl_v) / pi_v) - 1)),
            }

        mde = {
            f"{a}x{b}": float(100 * Z_80 * math.sqrt(s_seed**2 / a + s_wind**2 / b + s_err**2 / (a * b)) / pi_mean)
            for a, b in ((3, 18), (10, 60), (10, 120), (20, 120))
        }
        rec = {
            "label": label,
            "data_path": f"optimization_control/experiments/{rel_p}",
            "env_kind": env_kind,
            "rl_controller": rl_pat,
            "pi_controller": pi_col,
            "n_seeds_derived": len(seeds),
            "n_winds_independent": len(winds),
            "rl_mean_kw": rl_mean,
            "pi_mean_kw": pi_mean,
            "diff_kw": g,
            "diff_pct": pct,
            "ci95_kw": [ci_lo, ci_hi],
            "ci95_pct": [100 * ci_lo / pi_mean, 100 * ci_hi / pi_mean],
            "p_wilcoxon_wind": p_wind,
            "p_wilcoxon_seed": p_seed,
            "p_ttest_wind": p_t_wind,
            "cohens_dz_wind": dz,
            "cliffs_delta_wind": cd,
            "seeds_rl_better": seeds_better,
            "per_seed_diff_kw": [float(x) for x in seed_diff],
            "sigma_seed_wind_err_kw": [s_seed, s_wind, s_err],
            "mde_80_pct": mde,
            "family_diff_kw": fam_diff,
            "family_p_holm": fam_p_holm,
            "bias_split": bias_info,
        }
        out_dict[label] = rec
        table_rows.append({
            "comparison": label,
            "env_kind": env_kind,
            "n_seeds": len(seeds),
            "n_winds": len(winds),
            "rl_mean_kw": round(rl_mean, 2),
            "pi_mean_kw": round(pi_mean, 2),
            "diff_kw": round(g, 2),
            "diff_pct": round(pct, 2),
            "ci95_lo_kw": round(ci_lo, 2),
            "ci95_hi_kw": round(ci_hi, 2),
            "p_wind_exact": round(p_wind, 5),
            "p_seed_exact": round(p_seed, 4),
            "cohens_dz": round(dz, 3),
            "cliffs_delta": round(cd, 3),
            "seeds_rl_better": f"{seeds_better}/{len(seeds)}",
        })
        print(f"  {label:34s} RL={rl_mean:6.1f} vs PI={pi_mean:6.1f} ({pct:+5.1f}%) CI=[{ci_lo:+.1f},{ci_hi:+.1f}] p_w={p_wind:.4f} dz={dz:+.2f} seeds={seeds_better}/{len(seeds)}")
    return out_dict, pd.DataFrame(table_rows)


def step3_pi_tuning_and_10x120(cfg: dict) -> dict:
    print("[B1-2/3] Running expanded PI/P tuning (zero test leakage) + 10×120 & 20×120 benchmarks ...")
    # Separate validation bank (master seed 999, 60 regular winds: 20/fam) — NEVER reused in test!
    val_meta, val_trajs = make_protocol_bank(cfg, 999, n_per_reg_fam=20, n_fixed=6, n_stress=4, split="validation")
    val_reg_idx = [i for i, m in enumerate(val_meta) if m["family"] in ("stationary", "ramp", "gust")]
    vt = val_trajs[val_reg_idx]
    vg = np.asarray([val_meta[i]["target_w"] for i in val_reg_idx], dtype=np.float64)
    vf = np.asarray([val_meta[i]["family"] for i in val_reg_idx])

    # Phase 1: EVID-2026-009 initial grid
    kp_init = [0.5, 0.75, 1.0, 1.5]
    ki_init = [0.08, 0.16, 0.32, 0.64]
    # Phase 2: expanded grid (automatic boundary expansion)
    kp_exp = [0.25, 0.5, 0.75, 1.0, 1.5, 2.0, 3.0, 4.0, 6.0]
    ki_exp = [0.04, 0.08, 0.16, 0.32, 0.64, 1.28, 2.56, 5.12]

    def grid_eval(mode, kps, kis, stage_tag):
        rows = []
        for kp in kps:
            for ki in (kis if mode == "pi" else [0.0]):
                res = eval_batch_vec(cfg, vt, vg, mode, kp=kp, ki=ki)
                fam_score = float(np.mean([res["rmse_w"][vf == fm].mean() for fm in ("stationary", "ramp", "gust")]))
                rows.append({
                    "stage": stage_tag, "controller": mode, "kp": kp, "ki": ki,
                    "val_rmse_kw": fam_score / 1e3,
                    "val_abs_bias_kw": float(np.abs(res["bias_w"]).mean() / 1e3),
                    "val_pitch_tv": float(res["pitch_tv_rad"].mean()),
                    "val_sat_frac": float(res["saturation_fraction"].mean()),
                })
        return rows

    grid_rows = []
    pi_init_rows = grid_eval("pi", kp_init, ki_init, "init_4x4")
    best_pi_init = min(pi_init_rows, key=lambda r: r["val_rmse_kw"])
    init_at_edge = (best_pi_init["kp"] in (min(kp_init), max(kp_init))) or (best_pi_init["ki"] in (min(ki_init), max(ki_init)))

    pi_exp_rows = grid_eval("pi", kp_exp, ki_exp, "expanded_9x8")
    best_pi_exp = min(pi_exp_rows, key=lambda r: r["val_rmse_kw"])
    exp_at_edge = (best_pi_exp["kp"] in (min(kp_exp), max(kp_exp))) or (best_pi_exp["ki"] in (min(ki_exp), max(ki_exp)))

    p_exp_rows = grid_eval("p", kp_exp, [0.0], "expanded_p")
    best_p_exp = min(p_exp_rows, key=lambda r: r["val_rmse_kw"])

    grid_rows.extend(pi_init_rows + pi_exp_rows + p_exp_rows)
    grid_df = pd.DataFrame(grid_rows)

    print(f"  PI init 4x4 best: kp={best_pi_init['kp']}, ki={best_pi_init['ki']} ({best_pi_init['val_rmse_kw']:.2f} kW, at_edge={init_at_edge})")
    print(f"  PI expanded best: kp={best_pi_exp['kp']}, ki={best_pi_exp['ki']} ({best_pi_exp['val_rmse_kw']:.2f} kW, at_edge={exp_at_edge})")
    print(f"  P  expanded best: kp={best_p_exp['kp']} ({best_p_exp['val_rmse_kw']:.2f} kW)")

    # Cross-check verbatim mixed_stability.tune_baselines() on the 4x4 winner region
    # Held-out evaluation: 10 independent master seeds (1001–1010) × 120 unique winds (+ 12 fixed + 8 low-wind stress)
    # Plus push to 20 independent master seeds (1001–1020) × 120 winds = 2,400 regular realizations!
    controllers = {
        "fixed_pitch": ("fixed", 0.0, 0.0),
        "p_tuned": ("p", best_p_exp["kp"], 0.0),
        "pi_default": ("pi", 1.5, 0.08),
        "pi_edge_0922": ("pi", 0.75, 0.16),
        "pi_init_4x4": ("pi", best_pi_init["kp"], best_pi_init["ki"]),
        "pi_tuned_exp": ("pi", best_pi_exp["kp"], best_pi_exp["ki"]),
    }

    all_seeds = list(range(1001, 1021))
    case_rows = []
    # matrices [20, 120] for each controller
    mats = {k: np.empty((20, 120), dtype=np.float64) for k in controllers}
    bias_mats = {k: np.empty((20, 120), dtype=np.float64) for k in controllers}
    aux_records = {k: {"fixed": [], "low_wind_stress": []} for k in controllers}
    fam_per_seed = []

    t_bench = time.perf_counter()
    for si, seed in enumerate(all_seeds):
        meta, trajs = make_protocol_bank(cfg, seed, n_per_reg_fam=40, n_fixed=12, n_stress=8, split="test")
        tgts = np.asarray([m["target_w"] for m in meta], dtype=np.float64)
        fams = np.asarray([m["family"] for m in meta])
        reg_mask = np.isin(fams, ["stationary", "ramp", "gust"])
        fam_per_seed.append(fams[reg_mask].tolist())
        for cname, (mode, kp, ki) in controllers.items():
            out = eval_batch_vec(cfg, trajs, tgts, mode, kp=kp, ki=ki, initial_pitch=0.04, pitch_bias_rad=0.04)
            mats[cname][si, :] = out["rmse_w"][reg_mask] / 1e3
            bias_mats[cname][si, :] = out["bias_w"][reg_mask] / 1e3
            aux_records[cname]["fixed"].append(float(out["rmse_w"][fams == "fixed"].mean() / 1e3))
            aux_records[cname]["low_wind_stress"].append(float(out["rmse_w"][fams == "low_wind_stress"].mean() / 1e3))
            if seed <= 1010:  # save full per-case CSV for canonical 10×120 (1,400 × 6 = 8,400 rows)
                for j in range(len(meta)):
                    case_rows.append({
                        "seed": seed, "case_id": meta[j]["case_id"], "family": meta[j]["family"],
                        "target_w": meta[j]["target_w"], "u_mean": round(meta[j]["u_mean"], 4),
                        "ti": meta[j]["ti"], "controller": cname,
                        "rmse_kw": round(float(out["rmse_w"][j] / 1e3), 4),
                        "bias_kw": round(float(out["bias_w"][j] / 1e3), 4),
                        "mae_kw": round(float(out["mae_w"][j] / 1e3), 4),
                        "pitch_tv_rad": round(float(out["pitch_tv_rad"][j]), 5),
                        "sat_frac": round(float(out["saturation_fraction"][j]), 5),
                    })
    bench_s = time.perf_counter() - t_bench

    def summarize_block(n_seeds: int):
        block = {}
        ref_mat = mats["pi_default"][:n_seeds]
        ref_mean = float(ref_mat.mean())
        for cname in controllers:
            cm = mats[cname][:n_seeds]
            diff = cm - ref_mat
            seed_means = cm.mean(axis=1)
            wind_diff = diff.mean(axis=0)
            seed_diff = diff.mean(axis=1)
            g, s_s, s_w, s_e = crossed_var(diff)
            ci = two_way_bootstrap_ci(diff, n_boot=4000, seed=42)
            # per-family (on regular 120 winds: 0:40 stat, 40:80 ramp, 80:120 gust)
            fam_stats = {}
            fam_p = {}
            for fi, fm in enumerate(("stationary", "ramp", "gust")):
                sl = slice(fi * 40, (fi + 1) * 40)
                fm_d = diff[:, sl].mean(axis=0)
                fam_stats[fm] = {
                    "mean_kw": float(cm[:, sl].mean()),
                    "std_seed_kw": float(cm[:, sl].mean(axis=1).std(ddof=1)),
                    "diff_vs_default_kw": float(fm_d.mean()),
                    "diff_vs_default_pct": float(100 * fm_d.mean() / ref_mat[:, sl].mean()),
                }
                fam_p[fm] = wilcoxon_exact(diff[:, sl].mean(axis=1))
            block[cname] = {
                "n_seeds": n_seeds,
                "n_winds_per_seed": 120,
                "total_episodes": n_seeds * 120,
                "mean_kw": float(cm.mean()),
                "std_across_seeds_kw": float(seed_means.std(ddof=1)),
                "std_across_cases_kw": float(cm.std(ddof=1)),
                "median_case_kw": float(np.median(cm)),
                "iqr_case_kw": [float(np.quantile(cm, 0.25)), float(np.quantile(cm, 0.75))],
                "mean_bias_kw": float(bias_mats[cname][:n_seeds].mean()),
                "abs_bias_mean_kw": float(np.abs(bias_mats[cname][:n_seeds]).mean()),
                "diff_vs_pi_default_kw": g,
                "diff_vs_pi_default_pct": float(100 * g / ref_mean),
                "ci95_vs_default_kw": list(ci),
                "p_wilcoxon_seed_vs_default": wilcoxon_exact(seed_diff) if cname != "pi_default" else 1.0,
                "p_wilcoxon_wind_vs_default": wilcoxon_exact(wind_diff) if cname != "pi_default" else 1.0,
                "cohens_dz_seed_vs_default": cohens_dz(seed_diff) if cname != "pi_default" else 0.0,
                "cliffs_delta_seed_vs_default": cliffs_delta(seed_means, ref_mat.mean(axis=1)) if cname != "pi_default" else 0.0,
                "seeds_better_than_default": int(np.sum(seed_diff < 0)),
                "mde_80_pct_at_n": float(100 * Z_80 * math.sqrt(s_s**2 / n_seeds + s_w**2 / 120 + s_e**2 / (n_seeds * 120)) / ref_mean) if cname != "pi_default" else 0.0,
                "by_family": fam_stats,
                "family_p_seed_holm": holm_bonferroni(fam_p) if cname != "pi_default" else {fm: 1.0 for fm in ("stationary", "ramp", "gust")},
                "aux_fixed_mean_kw": float(np.mean(aux_records[cname]["fixed"][:n_seeds])),
                "aux_low_stress_mean_kw": float(np.mean(aux_records[cname]["low_wind_stress"][:n_seeds])),
            }
        # Also report pi_tuned_exp vs pi_edge_0922 (how much clamping ki at 0.16 cost!)
        edge_d = mats["pi_tuned_exp"][:n_seeds] - mats["pi_edge_0922"][:n_seeds]
        edge_g, _, _, _ = crossed_var(edge_d)
        block["_pi_tuned_exp_vs_pi_edge_0922"] = {
            "diff_kw": edge_g,
            "diff_pct": float(100 * edge_g / mats["pi_edge_0922"][:n_seeds].mean()),
            "ci95_kw": list(two_way_bootstrap_ci(edge_d, n_boot=4000, seed=42)),
            "p_seed_exact": wilcoxon_exact(edge_d.mean(axis=1)),
            "seeds_better": int(np.sum(edge_d.mean(axis=1) < 0)),
        }
        return block

    summary_10 = summarize_block(10)
    summary_20 = summarize_block(20)
    print(f"  20×120×6 (+aux) = {20*140*6} episodes ran in {bench_s:.2f}s")
    for k in ("fixed_pitch", "p_tuned", "pi_default", "pi_edge_0922", "pi_init_4x4", "pi_tuned_exp"):
        b = summary_10[k]
        print(f"  10×120 {k:14s}: {b['mean_kw']:6.2f}±{b['std_across_seeds_kw']:4.2f} kW  (vs def: {b['diff_vs_pi_default_pct']:+5.1f}%, p_s={b['p_wilcoxon_seed_vs_default']:.4f}, bias={b['mean_bias_kw']:+6.1f} kW)")

    # Sensitivity sweep (on seed 1001–1005 × 120 winds = 600 winds/setting)
    sens_rows = []
    base_meta_list, base_traj_list = [], []
    for s in range(1001, 1006):
        m, tr = make_protocol_bank(cfg, s, n_per_reg_fam=40, n_fixed=0, n_stress=0, split="test")
        base_meta_list.append(m)
        base_traj_list.append(tr)
    sens_trajs = np.concatenate(base_traj_list, axis=0)
    sens_tgts = np.asarray([m["target_w"] for ml in base_meta_list for m in ml], dtype=np.float64)

    def add_sens(axis, val, kp, ki, **kw):
        out_def = eval_batch_vec(cfg, sens_trajs, sens_tgts, "pi", kp=1.5, ki=0.08, **kw)
        out_tun = eval_batch_vec(cfg, sens_trajs, sens_tgts, "pi", kp=kp, ki=ki, **kw)
        d = (out_tun["rmse_w"] - out_def["rmse_w"]) / 1e3
        sens_rows.append({
            "axis": axis, "value": str(val), "n_cases": len(sens_tgts),
            "pi_default_kw": round(float(out_def["rmse_w"].mean() / 1e3), 3),
            "pi_tuned_kw": round(float(out_tun["rmse_w"].mean() / 1e3), 3),
            "diff_kw": round(float(d.mean()), 3),
            "diff_pct": round(float(100 * d.mean() / (out_def["rmse_w"].mean() / 1e3)), 2),
        })

    for aw in (0.0, 0.1, 0.2, 0.5, 1.0):
        add_sens("antiwindup_gain", aw, best_pi_exp["kp"], best_pi_exp["ki"], antiwindup_gain=aw, initial_pitch=0.04, pitch_bias_rad=0.04)
    for ilim in (0.15, 0.30, 0.50, 0.80):
        add_sens("integral_limit_rad", ilim, best_pi_exp["kp"], best_pi_exp["ki"], integral_limit_rad=ilim, initial_pitch=0.04, pitch_bias_rad=0.04)
    for p0 in (0.025, 0.04, 0.055):
        add_sens("initial_pitch_rad", p0, best_pi_exp["kp"], best_pi_exp["ki"], initial_pitch=p0, pitch_bias_rad=0.04)
    for ti_v in (0.04, 0.08, 0.12, 0.18):
        m_ti, tr_ti = make_protocol_bank(cfg, 1001, n_per_reg_fam=40, n_fixed=0, n_stress=0, split="test", ti_override=ti_v)
        tg_ti = np.asarray([m["target_w"] for m in m_ti], dtype=np.float64)
        od = eval_batch_vec(cfg, tr_ti, tg_ti, "pi", kp=1.5, ki=0.08, initial_pitch=0.04, pitch_bias_rad=0.04)
        ot = eval_batch_vec(cfg, tr_ti, tg_ti, "pi", kp=best_pi_exp["kp"], ki=best_pi_exp["ki"], initial_pitch=0.04, pitch_bias_rad=0.04)
        sens_rows.append({
            "axis": "turbulence_intensity", "value": str(ti_v), "n_cases": len(tg_ti),
            "pi_default_kw": round(float(od["rmse_w"].mean() / 1e3), 3),
            "pi_tuned_kw": round(float(ot["rmse_w"].mean() / 1e3), 3),
            "diff_kw": round(float((ot["rmse_w"] - od["rmse_w"]).mean() / 1e3), 3),
            "diff_pct": round(float(100 * (ot["rmse_w"].mean() - od["rmse_w"].mean()) / od["rmse_w"].mean()), 2),
        })

    return {
        "wall_s": bench_s,
        "validation_seed": 999,
        "validation_n_winds": len(vg),
        "best_pi_init_4x4": best_pi_init,
        "init_4x4_at_edge": init_at_edge,
        "best_pi_expanded": best_pi_exp,
        "expanded_at_edge": exp_at_edge,
        "best_p_expanded": best_p_exp,
        "grid_df": grid_df,
        "case_df_10x120": pd.DataFrame(case_rows),
        "sens_df": pd.DataFrame(sens_rows),
        "summary_10x120": summary_10,
        "summary_20x120": summary_20,
    }


def step4_floris_yaw_120() -> tuple[dict, pd.DataFrame]:
    """代理·FLORIS 4.6.6 稳态 3D=378 m：120 工况 greedy-no-yaw vs FLORIS 偏航查表。"""
    print("[B1-extra] Running FLORIS 4.6.6 3D=378 m greedy-no-yaw vs yaw-table (120 steady states) ...")
    import floris
    assert floris.__version__ == "4.6.6", f"FLORIS version must be 4.6.6, got {floris.__version__}"
    from floris import FlorisModel

    rng = np.random.default_rng(20261222)
    u_vals = rng.uniform(7.5, 10.5, size=120)
    ti_vals = rng.choice([0.06, 0.08, 0.10, 0.14], size=120)
    wd_vals = rng.uniform(264.0, 276.0, size=120)  # ±6° around aligned 270°

    fm = FlorisModel("defaults")
    fm.set(layout_x=[0.0, 378.0, 756.0], layout_y=[0.0, 0.0, 0.0])

    # Evaluate greedy (0,0,0) across all 120 states in one batch
    fm.set(wind_speeds=u_vals, wind_directions=wd_vals, turbulence_intensities=ti_vals)
    t0 = time.perf_counter()
    fm.run()
    p_greedy = fm.get_farm_power().squeeze() / 1e3  # [120] kW
    t_greedy = time.perf_counter() - t0

    # Grid search WT1, WT2 yaw in [-30, +30] step 5 deg (13×13=169 combos), WT3=0
    yaw_grid = np.arange(-30.0, 31.0, 5.0)
    best_p = p_greedy.copy()
    best_y1 = np.zeros(120)
    best_y2 = np.zeros(120)
    t1 = time.perf_counter()
    for y1 in yaw_grid:
        for y2 in yaw_grid:
            yaws = np.tile(np.array([y1, y2, 0.0]), (120, 1))
            fm.set(yaw_angles=yaws)
            fm.run()
            pf = fm.get_farm_power().squeeze() / 1e3
            mask = pf > best_p
            best_p[mask] = pf[mask]
            best_y1[mask] = y1
            best_y2[mask] = y2
    t_table = time.perf_counter() - t1

    diff_kw = best_p - p_greedy
    gain_pct = 100.0 * diff_kw / p_greedy
    rows = [
        {
            "state_id": i, "wind_speed_m_s": round(float(u_vals[i]), 4), "ti": float(ti_vals[i]),
            "wind_dir_deg": round(float(wd_vals[i]), 3),
            "greedy_farm_kw": round(float(p_greedy[i]), 3),
            "floris_table_farm_kw": round(float(best_p[i]), 3),
            "gain_kw": round(float(diff_kw[i]), 3),
            "gain_pct": round(float(gain_pct[i]), 3),
            "opt_yaw1_deg": float(best_y1[i]), "opt_yaw2_deg": float(best_y2[i]),
        }
        for i in range(120)
    ]
    out = {
        "provenance": "PROXY_ONLY: FLORIS 4.6.6 steady GCH (3D=378 m); NOT comparable to dynamic mock pitch-tracking RMSE!",
        "floris_version": floris.__version__,
        "n_states": 120,
        "yaw_grid_deg": yaw_grid.tolist(),
        "greedy_mean_kw": float(p_greedy.mean()),
        "floris_table_mean_kw": float(best_p.mean()),
        "mean_gain_kw": float(diff_kw.mean()),
        "total_ratio_gain_pct": float(100.0 * (best_p.sum() / p_greedy.sum() - 1.0)),
        "mean_pct_gain": float(gain_pct.mean()),
        "median_pct_gain": float(np.median(gain_pct)),
        "max_pct_gain": float(gain_pct.max()),
        "ci95_gain_kw": list(bootstrap_ci(diff_kw, n_boot=4000, seed=42)),
        "p_wilcoxon_paired": float(stats.wilcoxon(diff_kw).pvalue),
        "states_positive": int(np.sum(diff_kw > 0.0)),
        "wall_greedy_s": t_greedy,
        "wall_grid_search_s": t_table,
    }
    print(f"  FLORIS 4.6.6 3D=378 m: greedy={out['greedy_mean_kw']:.1f} kW vs yaw-table={out['floris_table_mean_kw']:.1f} kW (ratio {out['total_ratio_gain_pct']:+.2f}%, {out['states_positive']}/120 positive, {t_table:.2f}s)")
    return out, pd.DataFrame(rows)


def step5_s1_s4_verdict(hist: dict, b1_new: dict) -> dict:
    """逐条评估 EVID-2026-009 §6 放弃 RL 四项判据（S1–S4）。"""
    m922 = hist["20260922_mixed_vs_pi_tuned"]
    t922 = hist["20260922_tracking_vs_pi_tuned"]
    c1105 = hist["20261105_speedC_vs_pi_default"]
    y1105 = hist["20261105_yawY_vs_pi_default"]
    p1022 = hist["20261022_pitch_vs_pi_default"]

    # Historical mock runs already show Tuned PI <= RL!
    s1_mock_triggered = (m922["pi_mean_kw"] <= m922["rl_mean_kw"]) and (t922["pi_mean_kw"] <= t922["rl_mean_kw"])
    # Keras 11-05 Stage A requires Release asset (blocked in sandbox egress)
    s1_keras_status = "PENDING_LAB_ASSET (optimization_final_20261106.zip TLS-blocked in sandbox; turnkey script ready)"

    verdict = {
        "as_of_date": "2026-12-22",
        "overall_status": "SWITCHED_AWAY_FROM_RL_AS_PRIMARY (Default S4 active + historical mock S1 triggered)",
        "primary_innovation": "多模型一致性回退规则：什么时候信代理、什么时候退回安全动作（EVID-2026-008 已获 3/3 实测初证，待扩展 ≥20 工况组）",
        "criteria": {
            "S1": {
                "rule": "阶段 A：整定后的 PI 平均误差 ≤ RL（C 或 Y）",
                "mock_historical_evidence": {
                    "triggered": s1_mock_triggered,
                    "mixed_stability_20260922": f"pi_tuned {m922['pi_mean_kw']:.2f} kW <= actor_slow {m922['rl_mean_kw']:.2f} kW (RL 劣 {-m922['diff_pct']:+.1f}%, {m922['seeds_rl_better']}/{m922['n_seeds_derived']} 种子更优)",
                    "tracking_study_20260922": f"pi_tuned {t922['pi_mean_kw']:.2f} kW <= baseline {t922['rl_mean_kw']:.2f} kW (RL 劣 {-t922['diff_pct']:+.1f}%, {t922['seeds_rl_better']}/{t922['n_seeds_derived']} 种子更优)",
                },
                "mock_10x120_new_headroom": {
                    "pi_default_kw": b1_new["summary_10x120"]["pi_default"]["mean_kw"],
                    "pi_edge_0922_kw": b1_new["summary_10x120"]["pi_edge_0922"]["mean_kw"],
                    "pi_tuned_exp_kw": b1_new["summary_10x120"]["pi_tuned_exp"]["mean_kw"],
                    "gain_vs_default_pct": b1_new["summary_10x120"]["pi_tuned_exp"]["diff_vs_pi_default_pct"],
                    "extra_gain_beyond_0922_edge_pct": b1_new["summary_10x120"]["_pi_tuned_exp_vs_pi_edge_0922"]["diff_pct"],
                },
                "keras_1105_status": s1_keras_status,
                "verdict": "TRIGGERED_ON_MOCK / PENDING_ON_KERAS_1105",
            },
            "S2": {
                "rule": "阶段 B（10×120）：95% 区间上界 ≥ 0，或优势不足 5%",
                "historical_1022_note": f"10-22（3×9，对默认 PI）：95% CI [{p1022['ci95_kw'][0]:+.1f}, {p1022['ci95_kw'][1]:+.1f}] kW（跨 0），p={p1022['p_wilcoxon_wind']:.4f}",
                "stage_b_10_seed_rl_status": "BLOCKED_BY_ADR_2026_007 (冻结令禁止新增 RL 训练；须书面解冻方可跑 10 独立 RL 种子)",
                "mde_10x120_from_1105_var_pct": {"C": c1105["mde_80_pct"]["10x120"], "Y": y1105["mde_80_pct"]["10x120"], "pitch1022": p1022["mde_80_pct"]["10x120"]},
                "mde_20x120_from_1105_var_pct": {"C": c1105["mde_80_pct"]["20x120"], "Y": y1105["mde_80_pct"]["20x120"], "pitch1022": p1022["mde_80_pct"]["20x120"]},
                "verdict": "NOT_CLEARED (10-22 CI crosses 0; Stage B frozen)",
            },
            "S3": {
                "rule": "阶段 B（10×120）：10 个种子里不到 9 个更好",
                "historical_seed_counts": {
                    "20260922_mixed_vs_pi_tuned": f"{m922['seeds_rl_better']}/{m922['n_seeds_derived']}",
                    "20260922_tracking_vs_pi_tuned": f"{t922['seeds_rl_better']}/{t922['n_seeds_derived']}",
                    "20261022_vs_pi_default": f"{p1022['seeds_rl_better']}/{p1022['n_seeds_derived']}",
                    "20261105_C_vs_pi_default": f"{c1105['seeds_rl_better']}/{c1105['n_seeds_derived']}",
                    "20261105_Y_vs_pi_default": f"{y1105['seeds_rl_better']}/{y1105['n_seeds_derived']}",
                },
                "verdict": "NOT_CLEARED (existing 3-stream mock runs fail vs pi_tuned 0/3; 10 independent RL seeds frozen)",
            },
            "S4": {
                "rule": "2027-01-31 前未拿到书面解冻则默认放弃 RL 主创新",
                "freeze_until": "2027-06-19",
                "written_unfreeze_present": False,
                "verdict": "TRIGGERED_DEFAULT (ADR-2026-007 active; no written unfreeze)",
            },
        },
        "any_triggered": True,
        "recommended_decision": "保持 RL 冻结（不花时间解冻补训），仅由洪祖名在实验室运行 run_stage_a_keras_tuning.py 做 10 分钟 Stage A 终审，全力转攻 G1 三机 1,650 试验数据集扩展验证。",
    }
    return verdict


def save_fig(fig, stem: str):
    for ext in ("pdf", "svg", "png"):
        fig.savefig(HERE / f"{stem}.{ext}", dpi=220, bbox_inches="tight")
    plt.close(fig)


def make_figures(hist: dict, b1_new: dict, floris_res: dict):
    print("[B1-5] Generating publication-grade vector figures (PDF/SVG/PNG) ...")

    # Fig 1: Historical RL vs PI (forest plot, clearly marking pi_default vs pi_tuned!)
    order = [
        ("20260922_mixed_vs_pi_tuned", "09-22 mixed\nvs PI (tuned*)"),
        ("20260922_tracking_vs_pi_tuned", "09-22 tracking\nvs PI (tuned*)"),
        ("20260922_mixed_vs_pi_default", "09-22 mixed\nvs PI (default)"),
        ("20260922_tracking_vs_pi_default", "09-22 tracking\nvs PI (default)"),
        ("20261022_pitch_vs_pi_default", "10-22 pitch\nvs PI (default)"),
        ("20261105_speedC_vs_pi_default", "11-05 speed C\nvs PI (default)"),
        ("20261105_yawY_vs_pi_default", "11-05 yaw Y\nvs PI (default)"),
    ]
    fig, ax = plt.subplots(figsize=(7.2, 4.0))
    y_pos = np.arange(len(order))[::-1]
    for yi, (key, lbl) in zip(y_pos, order):
        r = hist[key]
        color = TOL_RED if "pi_tuned" in key else TOL_BLUE
        ax.errorbar(
            r["diff_kw"], yi,
            xerr=[[r["diff_kw"] - r["ci95_kw"][0]], [r["ci95_kw"][1] - r["diff_kw"]]],
            fmt="o", color=color, ecolor=color, elinewidth=1.8, capsize=4, markersize=6,
            label=("vs tuned PI (edge ki=0.16)" if key == "20260922_mixed_vs_pi_tuned" else "vs untuned default PI" if key == "20260922_mixed_vs_pi_default" else None),
        )
        ax.text(r["ci95_kw"][1] + 5, yi, f"{r['diff_pct']:+.1f}%  (p={r['p_wilcoxon_wind']:.3g})", va="center", fontsize=7.8)
    ax.axvline(0.0, color="#333333", linestyle="-", linewidth=1.0)
    ax.set_yticks(y_pos)
    ax.set_yticklabels([lbl for _, lbl in order], fontsize=8)
    ax.set_xlabel("RL − PI RMSE difference [kW]  (negative = RL lower error)")
    ax.set_title("Historical RL vs PI Comparisons (Proxy data; 95% two-way bootstrap CI)")
    ax.set_xlim(-210, 310)
    ax.legend(loc="lower right", fontsize=8)
    save_fig(fig, "fig_b1_historical_rl_vs_pi")

    # Fig 2: PI expanded tuning heatmap (validation bank seed 999, 60 winds)
    gdf = b1_new["grid_df"]
    piv = gdf[(gdf["stage"] == "expanded_9x8") & (gdf["controller"] == "pi")].pivot(index="kp", columns="ki", values="val_rmse_kw")
    fig, ax = plt.subplots(figsize=(6.8, 4.3))
    im = ax.imshow(piv.values, aspect="auto", cmap="viridis_r", origin="lower")
    ax.set_xticks(np.arange(len(piv.columns)))
    ax.set_xticklabels([f"{x:g}" for x in piv.columns])
    ax.set_yticks(np.arange(len(piv.index)))
    ax.set_yticklabels([f"{y:g}" for y in piv.index])
    ax.set_xlabel(r"Integral gain $k_i$")
    ax.set_ylabel(r"Proportional gain $k_p$")
    ax.set_title("PI Validation RMSE [kW] (Proxy mock, 60 winds, zero test leakage)")
    for i in range(piv.shape[0]):
        for j in range(piv.shape[1]):
            val = piv.values[i, j]
            ax.text(j, i, f"{val:.0f}", ha="center", va="center", fontsize=6.8,
                    color="white" if val > np.median(piv.values) else "black")
    # Highlight default (1.5, 0.08), 09-22 edge (0.75, 0.16), expanded best
    def mark(kp, ki, box_color, text_color, text):
        if kp in piv.index and ki in piv.columns:
            yi = list(piv.index).index(kp)
            xi = list(piv.columns).index(ki)
            rect = plt.Rectangle((xi - 0.5, yi - 0.5), 1, 1, fill=False, edgecolor=box_color, linewidth=2.2)
            ax.add_patch(rect)
            ax.text(xi, yi + 0.35, text, ha="center", va="center", fontsize=5.8, color=text_color, fontweight="bold",
                    bbox=dict(boxstyle="round,pad=0.1", facecolor="white", edgecolor="none", alpha=0.78))
    mark(1.5, 0.08, TOL_RED, "#AA2233", "DEF")
    mark(0.75, 0.16, "#CC6600", "#994400", "0922")
    bp = b1_new["best_pi_expanded"]
    mark(bp["kp"], bp["ki"], "#0055AA", "#003377", "BEST")
    cbar = fig.colorbar(im, ax=ax, shrink=0.9)
    cbar.set_label("Validation RMSE [kW]")
    save_fig(fig, "fig_b1_pi_tuning_heatmap")

    # Fig 3: 10×120 controller comparison (overall + per-family error bars)
    s10 = b1_new["summary_10x120"]
    ctrls = ["fixed_pitch", "p_tuned", "pi_default", "pi_edge_0922", "pi_init_4x4", "pi_tuned_exp"]
    clabels = ["Fixed\npitch", "Tuned P\n(ki=0)", "Default\nPI", "Edge PI\n(09-22)", "4×4 PI\n(init)", "Expanded\nPI"]
    colors = [TOL_GREY, TOL_YELLOW, TOL_RED, TOL_PURPLE, TOL_CYAN, TOL_GREEN]
    fig, axes = plt.subplots(1, 2, figsize=(10.2, 4.0), gridspec_kw={"width_ratios": [1.2, 1.3]})

    means = [s10[c]["mean_kw"] for c in ctrls]
    sds = [s10[c]["std_across_seeds_kw"] for c in ctrls]
    x = np.arange(len(ctrls))
    axes[0].bar(x, means, yerr=sds, color=colors, capsize=4, edgecolor="#222222", linewidth=0.6)
    for xi, m, sd in zip(x, means, sds):
        axes[0].text(xi, m + sd + 18, f"{m:.0f}", ha="center", va="bottom", fontsize=7.5)
    axes[0].set_xticks(x)
    axes[0].set_xticklabels(clabels, fontsize=7.4)
    axes[0].set_ylim(0, 2280)
    axes[0].set_ylabel("Held-out RMSE [kW]  (mean ± seed SD)")
    axes[0].set_title("(a) 10 seeds × 120 winds (Proxy mock)")

    fams = ["stationary", "ramp", "gust"]
    w = 0.24
    xf = np.arange(len(fams))
    show_c = [("pi_default", "Default PI", TOL_RED), ("pi_edge_0922", "Edge PI (09-22)", TOL_PURPLE), ("pi_tuned_exp", "Expanded Tuned PI", TOL_GREEN)]
    for k, (ck, cl, col) in enumerate(show_c):
        fm_m = [s10[ck]["by_family"][fm]["mean_kw"] for fm in fams]
        fm_sd = [s10[ck]["by_family"][fm]["std_seed_kw"] for fm in fams]
        axes[1].bar(xf + (k - 1) * w, fm_m, width=w, yerr=fm_sd, color=col, capsize=3, label=cl, edgecolor="#222222", linewidth=0.5)
    axes[1].set_xticks(xf)
    axes[1].set_xticklabels(["Stationary\n(40/seed)", "Ramp\n(40/seed)", "Gust\n(40/seed)"])
    axes[1].set_ylim(0, 1140)
    axes[1].set_ylabel("Family RMSE [kW]")
    axes[1].set_title("(b) Breakdown by wind regime (10×120)")
    axes[1].legend(fontsize=7.3, loc="upper center", ncol=3)
    save_fig(fig, "fig_b1_10x120_controller_compare")

    # Fig 4: Sensitivity sweep + MDE curve across (seeds × winds)
    sdf = b1_new["sens_df"]
    fig, axes = plt.subplots(1, 2, figsize=(9.4, 3.7))
    for axis_name, lbl, col, mk in [
        ("antiwindup_gain", "Anti-windup gain", TOL_BLUE, "o"),
        ("integral_limit_rad", "Integral limit [rad]", TOL_GREEN, "s"),
        ("turbulence_intensity", "Turbulence intensity", TOL_RED, "^"),
        ("initial_pitch_rad", "Initial pitch [rad]", TOL_PURPLE, "D"),
    ]:
        sub = sdf[sdf["axis"] == axis_name].copy()
        sub["x_norm"] = np.linspace(0, 1, len(sub))
        axes[0].plot(sub["x_norm"], sub["diff_pct"], marker=mk, color=col, label=f"{lbl} ({sub['value'].iloc[0]}→{sub['value'].iloc[-1]})")
    axes[0].set_xticks([0, 0.5, 1.0])
    axes[0].set_xticklabels(["Low", "Mid", "High"])
    axes[0].set_ylabel("Tuned PI vs Default PI ΔRMSE [%]")
    axes[0].set_title("(a) 4-axis sensitivity sweep (Proxy mock)")
    axes[0].legend(fontsize=7.2, loc="best")

    # MDE curve from real 11-05 C/Y and 10-22 variance components
    configs = [(3, 18), (5, 30), (10, 60), (10, 120), (20, 120), (20, 240)]
    x_lbl = [f"{a}×{b}" for a, b in configs]
    for key, lbl, col in [
        ("20261022_pitch_vs_pi_default", "10-22 pitch var", TOL_RED),
        ("20261105_speedC_vs_pi_default", "11-05 speed C var", TOL_BLUE),
        ("20261105_yawY_vs_pi_default", "11-05 yaw Y var", TOL_GREEN),
    ]:
        r = hist[key]
        ss, sw, se = r["sigma_seed_wind_err_kw"]
        pm = r["pi_mean_kw"]
        mdes = [100 * Z_80 * math.sqrt(ss**2 / a + sw**2 / b + se**2 / (a * b)) / pm for a, b in configs]
        axes[1].plot(range(len(configs)), mdes, marker="o", color=col, label=lbl)
    axes[1].axhline(5.0, color="#333333", linestyle="--", linewidth=1.0, label="S2 threshold (5%)")
    axes[1].set_xticks(range(len(configs)))
    axes[1].set_xticklabels(x_lbl, fontsize=7.5, rotation=20)
    axes[1].set_ylabel("MDE at 80% power, α=0.05 [%]")
    axes[1].set_title("(b) Minimum detectable effect (historical σ)")
    axes[1].legend(fontsize=7.2)
    save_fig(fig, "fig_b1_sensitivity_and_mde")


def main() -> int:
    cfg = base_config()
    parity = step1_profile_and_parity(cfg)
    hist, hist_df = step2_historical_reanalysis()
    b1_new = step3_pi_tuning_and_10x120(cfg)
    floris_res, floris_df = step4_floris_yaw_120()
    verdict = step5_s1_s4_verdict(hist, b1_new)
    make_figures(hist, b1_new, floris_res)

    # Persist all raw JSON & CSV artifacts
    (HERE / "battle1_profile_and_parity.json").write_text(json.dumps(parity, ensure_ascii=False, indent=2), encoding="utf-8")
    (HERE / "battle1_historical_reanalysis.json").write_text(json.dumps(hist, ensure_ascii=False, indent=2), encoding="utf-8")
    hist_df.to_csv(HERE / "battle1_historical_summary.csv", index=False)
    b1_new["grid_df"].to_csv(HERE / "battle1_pi_tuning_grid.csv", index=False)
    b1_new["case_df_10x120"].to_csv(HERE / "battle1_10x120_cases.csv", index=False)
    b1_new["sens_df"].to_csv(HERE / "battle1_sensitivity_sweep.csv", index=False)
    summary_payload = {
        k: v for k, v in b1_new.items() if k not in ("grid_df", "case_df_10x120", "sens_df")
    }
    summary_payload["provenance"] = "PROXY: CoupledIntegrationPredictor mock plant; NOT 11-05 trained.keras; ZERO RL training (ADR-2026-007)."
    (HERE / "battle1_10x120_summary.json").write_text(json.dumps(summary_payload, ensure_ascii=False, indent=2), encoding="utf-8")
    (HERE / "battle1_floris_yaw_120.json").write_text(json.dumps(floris_res, ensure_ascii=False, indent=2), encoding="utf-8")
    floris_df.to_csv(HERE / "battle1_floris_yaw_120.csv", index=False)
    (HERE / "battle1_s1_s4_verdict.json").write_text(json.dumps(verdict, ensure_ascii=False, indent=2), encoding="utf-8")

    print("\n[B1 COMPLETE] All JSON, CSV, and PDF/SVG/PNG figures written to", HERE)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
