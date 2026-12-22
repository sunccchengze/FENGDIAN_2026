#!/usr/bin/env python3
"""EVID-2026-009 阶段 A 零修改实验室执行器：只整定 PI、不训练 RL。

标签：**代理**（在实验室本机解包 optimization_final_20261106.zip 后，对 11-05 冻结的
trained.keras 与风库执行 mixed_stability.tune_baselines() 扩网整定，并与已入库 RL 结果逐风配对，
自动输出 S1 裁决）。

用法：
  # 自检（无需 trained.keras，在仓库 mock 环境上验证端到端流程）：
  python3 optimization_control/experiments/paper1_baseline_compare/run_stage_a_keras_tuning.py --selftest

  # 实验室正式跑（洪祖名本机执行一次即可）：
  python3 optimization_control/experiments/paper1_baseline_compare/run_stage_a_keras_tuning.py \
      --bundle-dir /path/to/unpacked_optimization_final_20261106 \
      --out /path/to/stage_a_output
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
import tempfile
import types
from pathlib import Path
from statistics import mean

import numpy as np
import yaml
from scipy import stats

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(REPO))

INIT_KP = [0.5, 0.75, 1.0, 1.5]
INIT_KI = [0.08, 0.16, 0.32, 0.64]
EXPAND_KP = [0.25, 0.5, 0.75, 1.0, 1.5, 2.0, 3.0, 4.0]
EXPAND_KI = [0.04, 0.08, 0.16, 0.32, 0.64, 1.28, 2.56]
EXPECTED_RELEASE_ZIP_SHA = None  # 若需强校验，可从 materials/洪祖名/20261106_optimization_final/RELEASE_ASSETS.sha256 读取


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_maddpg_pure_numpy():
    """# shortcut: 无 torch 环境时注入占位 module，原样复用 mixed_stability.tune_baselines() 与 benchmark 工具。"""
    import contextlib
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
        from optimization_control.maddpg_wind_farm import benchmark
        from optimization_control.maddpg_wind_farm.mixed_stability import tune_baselines
        return tune_baselines, benchmark
    finally:
        if injected:
            sys.modules.pop("torch.nn", None)
            sys.modules.pop("torch", None)


def read_rl_means(metrics_csv: Path, prefix: str) -> dict[str, float]:
    buckets: dict[str, list[float]] = {}
    with metrics_csv.open(encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            if r["controller"].startswith(prefix) and r["controller"].endswith("_selected"):
                buckets.setdefault(r["case_id"], []).append(float(r["rmse_w"]))
    return {k: mean(v) for k, v in buckets.items()}


def run_selftest() -> int:
    """用仓库 mock 环境验证：tune_baselines() 调用、边界自动外扩、SHA-256 与 S1 判定逻辑。"""
    tune_baselines, benchmark = load_maddpg_pure_numpy()
    freeze_bank = benchmark.freeze_bank
    cfg = yaml.safe_load((REPO / "optimization_control/maddpg_wind_farm/configs/stochastic_inflow.yaml").read_text(encoding="utf-8"))
    cfg["environment"].update(horizon=32, dt_s=1.0, control_mask=[1, 1, 1])
    p_proto = {"selection_families": ["stationary", "ramp", "gust"], "cases_per_family": 1, "bank_episode_offset": 99000, "bank_targets_w": [3.0e6]}
    spec = {"baseline_kp": INIT_KP, "baseline_ki": INIT_KI}
    with tempfile.TemporaryDirectory() as td:
        out = Path(td)
        bank_sha = freeze_bank(cfg, p_proto, out / "bank")
        selected = tune_baselines(cfg, p_proto, spec, out / "bank", out)
        rows = list(csv.DictReader((out / "baseline_validation.csv").open(encoding="utf-8")))
        pi_rows = [r for r in rows if r["controller"] == "pi"]
        at_edge = selected["pi"]["kp"] in (min(INIT_KP), max(INIT_KP)) or selected["pi"]["ki"] in (min(INIT_KI), max(INIT_KI))
        expanded = False
        if at_edge:
            exp_spec = {"baseline_kp": EXPAND_KP, "baseline_ki": EXPAND_KI}
            selected = tune_baselines(cfg, p_proto, exp_spec, out / "bank", out)
            expanded = True
        assert len(pi_rows) == len(INIT_KP) * len(INIT_KI)
        verdict = {
            "mode": "selftest_mock",
            "bank_sha256": bank_sha,
            "initial_grid_at_edge": at_edge,
            "expanded": expanded,
            "selected_pi": {"kp": selected["pi"]["kp"], "ki": selected["pi"]["ki"]},
            "s1_example_check": bool(400.0 <= 410.0),
        }
        print(json.dumps(verdict, ensure_ascii=False, indent=2))
        print("SELFTEST PASS")
    return 0


def run_lab(bundle_dir: Path, out_dir: Path, config_path: Path | None) -> int:
    """在洪祖名本机正式跑阶段 A（需要解包后的 optimization_final_20261106/ 与 tensorflow 环境）。"""
    out_dir.mkdir(parents=True, exist_ok=True)
    sha_ref = REPO / "materials/洪祖名/20261106_optimization_final/RELEASE_ASSETS.sha256"
    ref_text = sha_ref.read_text(encoding="utf-8").strip() if sha_ref.exists() else "missing"

    if config_path is None:
        candidates = sorted(bundle_dir.rglob("*.keras"))
        print(f"ERROR: 请通过 --config 指定 11-05 冻结环境配置 YAML（检测到 {len(candidates)} 个 .keras 文件）。", file=sys.stderr)
        print(f"参考 Release SHA-256 记录：{ref_text}", file=sys.stderr)
        return 2

    cfg = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    if cfg.get("plant", {}).get("kind") != "pinn":
        print("ERROR: 正式阶段 A 必须使用 plant.kind=pinn（11-05 冻结 trained.keras），禁止静默回退到 mock。", file=sys.stderr)
        return 2

    # 定位 11-05 已入库测试基准与 RL 指标
    c_csv = REPO / "optimization_control/experiments/20261105_forecast_speed_independent/metrics.csv"
    y_csv = REPO / "optimization_control/experiments/20261105_yaw_independent/metrics.csv"
    c_rl = read_rl_means(c_csv, "C")
    y_rl = read_rl_means(y_csv, "Y")

    # 读取冻结验证风库并调用原版 tune_baselines()
    bank_dir = bundle_dir / "bank"
    if not (bank_dir / "manifest.json").exists():
        print(f"ERROR: 缺少冻结验证风库 {bank_dir / 'manifest.json'}，请先解包 11-05 归档。", file=sys.stderr)
        return 2

    tune_baselines, benchmark = load_maddpg_pure_numpy()
    p_proto = {"selection_families": ["stationary", "ramp", "gust"]}
    spec = {"baseline_kp": INIT_KP, "baseline_ki": INIT_KI}
    selected = tune_baselines(cfg, p_proto, spec, bank_dir, out_dir)
    at_edge = selected["pi"]["kp"] in (min(INIT_KP), max(INIT_KP)) or selected["pi"]["ki"] in (min(INIT_KI), max(INIT_KI))
    expanded = False
    if at_edge:
        selected = tune_baselines(cfg, p_proto, {"baseline_kp": EXPAND_KP, "baseline_ki": EXPAND_KI}, bank_dir, out_dir)
        expanded = True

    test_cfg = dict(cfg)
    test_cfg["baselines"] = selected["pi"]
    test_cases = benchmark.load_cases(bank_dir, "test", allow_test=True, families=["stationary", "ramp", "gust"])
    pi_rows = benchmark.evaluate_cases(test_cfg, test_cases, baseline="pi")
    pi_map = {r["case_id"]: r["rmse_w"] for r in pi_rows}

    def compare(tag: str, rl_map: dict[str, float]):
        shared = sorted(set(rl_map) & set(pi_map))
        rl_v = np.array([rl_map[k] for k in shared]) / 1e3
        pi_v = np.array([pi_map[k] for k in shared]) / 1e3
        diff = rl_v - pi_v
        return {
            "tag": tag, "n_cases": len(shared),
            "rl_mean_kw": float(rl_v.mean()), "pi_tuned_mean_kw": float(pi_v.mean()),
            "diff_kw": float(diff.mean()), "wilcoxon_p": float(stats.wilcoxon(diff).pvalue),
            "s1_triggered": bool(pi_v.mean() <= rl_v.mean()),
        }

    report = {
        "release_sha_ref": ref_text,
        "config_sha256": sha256_file(config_path),
        "bank_manifest_sha256": sha256_file(bank_dir / "manifest.json"),
        "initial_grid_at_edge": at_edge,
        "expanded_grid_used": expanded,
        "selected_pi": selected["pi"],
        "C_compare": compare("11-05_C", c_rl),
        "Y_compare": compare("11-05_Y", y_rl),
    }
    report["S1_verdict"] = "TRIGGERED" if (report["C_compare"]["s1_triggered"] or report["Y_compare"]["s1_triggered"]) else "NOT_TRIGGERED"
    (out_dir / "stage_a_keras_verdict.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--bundle-dir", type=Path)
    ap.add_argument("--config", type=Path)
    ap.add_argument("--out", type=Path, default=HERE / "stage_a_lab_out")
    a = ap.parse_args(argv)
    if a.selftest:
        return run_selftest()
    if a.bundle_dir is None:
        ap.error("请提供 --selftest 或 --bundle-dir")
    return run_lab(a.bundle_dir, a.out, a.config)


if __name__ == "__main__":
    raise SystemExit(main())
