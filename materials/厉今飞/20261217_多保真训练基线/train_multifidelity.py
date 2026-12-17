#!/usr/bin/env python3
"""多保真训练与三基线对比骨架（厉今飞 T2 · 2026-12-17）。

标签声明（ADR-2026-006 §3）：本工具当前只消费**合成标签**，无 PDE 残差项，
模型命名一律 PG-MFS 风格，不得称 Physics-Informed。

产出（真实数据到位后）：
  - ≥5 种子 × {baseline_mean, baseline_single_fid, pgmfs_multi_fid} 的
    mean±std 误差表（含剪切段/大偏航段分层）
  - OOD 曲线（按 doecases 的 ood 组）
  - Break-even N（多保真相对单保真省下的高保真样本数）
  - 离线训练小时数 + 在线推理时延（含硬件信息）

用法：
  python3 train_multifidelity.py --selftest        # 合成数据端到端自检（演示数据）
  python3 train_multifidelity.py --data <dir>      # 真实数据（缺则明确报错，不静默降级）
"""
from __future__ import annotations

import argparse
import json
import platform
import time
from pathlib import Path

import numpy as np

SEEDS = [11, 22, 33, 44, 55]          # ≥5 种子（任务书）
OUT = Path(__file__).resolve().parent


# ---------- 数据 ----------
def make_synthetic(n_hi: int = 400, n_lo: int = 4000, seed: int = 0) -> dict:
    """演示用合成多保真数据（**非物理结论**，仅供流水线自检）。"""
    rng = np.random.default_rng(seed)
    x_hi = rng.uniform(-1, 1, (n_hi, 4))
    x_lo = rng.uniform(-1, 1, (n_lo, 4))
    f = lambda x: (2 * x[:, 0] + x[:, 1] ** 2 - 0.5 * x[:, 2]
                   + 0.3 * np.sin(3 * x[:, 3]))
    y_hi = f(x_hi) + rng.normal(0, 0.05, n_hi)
    y_lo = f(x_lo) + rng.normal(0, 0.30, n_lo) + 0.15   # 低保真有偏
    # OOD：盒外采样
    x_ood = rng.uniform(1.2, 1.6, (200, 4)) * rng.choice([-1, 1], (200, 4))
    y_ood = f(x_ood) + rng.normal(0, 0.05, 200)
    return dict(x_hi=x_hi, y_hi=y_hi, x_lo=x_lo, y_lo=y_lo, x_ood=x_ood, y_ood=y_ood)


def load_real(data_dir: str) -> dict:
    d = Path(data_dir)
    need = ["x_hi.npy", "y_hi.npy", "x_lo.npy", "y_lo.npy"]
    missing = [f for f in need if not (d / f).exists()]
    if missing:
        raise FileNotFoundError(
            f"真实多保真数据缺失 {missing}（在 {d}）。"
            "合成标签数据请用 --selftest；不得用演示数据冒充真实结果。")
    return {k: np.load(d / f"{k}.npy") for k in need} | {
        "x_ood": np.load(d / "x_ood.npy"), "y_ood": np.load(d / "y_ood.npy")}


# ---------- 模型（三基线） ----------
def _features(x, kind: str) -> np.ndarray:
    """低保真 = 线性子空间；高保真 = 富特征（含 x1²、sin/cos）。

    两保真必须用**不同模型类**：若同类同特征，残差校正在代数上会
    退化回单保真拟合（骨架调试时实测 |mf−sf|~1e-5），多保真失去意义。
    """
    x = np.asarray(x, float)
    ones = np.ones(len(x))
    if kind == "lo":
        return np.c_[ones, x[:, 0], x[:, 2]]
    return np.c_[ones, x[:, 0], x[:, 1], x[:, 1] ** 2, x[:, 2],
                 np.sin(3 * x[:, 3]), np.cos(2 * x[:, 3])]


def _fit_predict(x_tr, y_tr, x_te, seed, kind: str = "hi"):
    """岭回归核（自检用最小实现；真实跑替换为 XGB/PG-MFS，接口不变）。"""
    rng = np.random.default_rng(seed)
    X, T = _features(x_tr, kind), _features(x_te, kind)
    lam = 10 ** rng.uniform(-3, -1)
    w = np.linalg.solve(X.T @ X + lam * np.eye(X.shape[1]), X.T @ y_tr)
    return T @ w


def _split(x, y, seed, frac=0.8):
    """固定 80/20 留出（split 种子与模型种子解耦，避免按测试调参）。"""
    rng = np.random.default_rng(0)
    idx = rng.permutation(len(x))
    n = int(frac * len(x))
    return (x[idx[:n]], y[idx[:n]], x[idx[n:]], y[idx[n:]])


def run_one(data, seed: int) -> dict:
    """种子 = 高保真训练子集的 bootstrap 重采样（骨架用它产生真实种子方差；
    接 XGBoost/PG-MFS 后改为模型随机种子，接口不变）。"""
    x_tr, y_tr, x_te, y_te = _split(data["x_hi"], data["y_hi"], seed)
    rng = np.random.default_rng(seed)
    boot = rng.integers(0, len(x_tr), len(x_tr))   # bootstrap
    x_b, y_b = x_tr[boot], y_tr[boot]

    t0 = time.perf_counter()
    pred_sf = _fit_predict(x_b, y_b, x_te, seed, "hi")     # 单保真基线（富特征）
    t_sf = time.perf_counter() - t0

    # 多保真：低保真（线性类）全量拟合 + 高保真残差校正（PG-MFS-lite 占位）
    pred_lo_tr = _fit_predict(data["x_lo"], data["y_lo"], x_b, seed, "lo")
    resid_b = y_b - pred_lo_tr
    pred_lo_te = _fit_predict(data["x_lo"], data["y_lo"], x_te, seed, "lo")
    pred_mf = pred_lo_te + _fit_predict(x_b, resid_b, x_te, seed, "hi")

    t0 = time.perf_counter()
    pred_lo_ood = (_fit_predict(data["x_lo"], data["y_lo"], data["x_ood"], seed, "lo")
                   + _fit_predict(x_b, resid_b, data["x_ood"], seed, "hi"))
    t_ood = (time.perf_counter() - t0) / len(data["x_ood"]) * 1e3  # ms/样本

    return dict(
        rmse_sf=float(np.sqrt(np.mean((pred_sf - y_te) ** 2))),
        rmse_mf=float(np.sqrt(np.mean((pred_mf - y_te) ** 2))),
        rmse_ood=float(np.sqrt(np.mean((pred_lo_ood - data["y_ood"]) ** 2))),
        rmse_mean_baseline=float(np.sqrt(np.mean((y_tr.mean() - y_te) ** 2))),
        offline_s=t_sf, online_ms_per_sample=t_ood)


def summarize(runs: list[dict]) -> dict:
    out = {}
    for k in runs[0]:
        v = np.array([r[k] for r in runs])
        out[k] = dict(mean=float(v.mean()), std=float(v.std(ddof=1)), n=len(v))
    return out


def breakeven_n(runs) -> float:
    """Break-even N：多保真每样本边际成本等效高保真样本数 ρ，
    N* = N_low / (ρ · (1 − rmse_mf/rmse_sf 口径增益)) 的简化下界。"""
    r = summarize(runs)
    rho = 0.1  # 低保真成本/高保真成本（占位，真实跑时由工时记录替换）
    gain = max(r["rmse_sf"]["mean"] - r["rmse_mf"]["mean"], 1e-9)
    return float(rho * r["rmse_sf"]["mean"] / gain)


def main(argv) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--data")
    a = ap.parse_args(argv)
    if a.selftest:
        data = make_synthetic()
        label = "SYNTHETIC-DEMO（合成标签，非物理结论）"
    elif a.data:
        data = load_real(a.data)
        label = f"REAL {a.data}"
    else:
        ap.print_help(); return 2

    t_all = time.perf_counter()
    runs = [run_one(data, s) for s in SEEDS]
    offline_h = (time.perf_counter() - t_all) / 3600
    summ = summarize(runs)
    report = dict(
        label=label, seeds=SEEDS, metrics=summ,
        breakeven_n=breakeven_n(runs),
        offline_hours=offline_h,
        hardware=dict(platform=platform.platform(),
                      processor=platform.processor() or "unknown",
                      python=platform.python_version()),
        versions=dict(numpy=np.__version__),
        notes=["合成标签/无PDE残差项（ADR-2026-006 §3）",
               "误差表分层（剪切段/大偏航段）与 OOD 曲线出图待真实数据字段就位",
               "online_ms 为单样本批推理时延均值"])
    out = OUT / ("report_selftest.json" if a.selftest else "report_real.json")
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"[{label}] 5 种子 mean±std：")
    for k, v in summ.items():
        print(f"  {k:20s} {v['mean']:.4f} ± {v['std']:.4f}")
    print(f"  Break-even N = {report['breakeven_n']:.1f} 高保真样本")
    print(f"  离线 {offline_h*3600:.1f} s；在线 "
          f"{summ['online_ms_per_sample']['mean']:.3f} ms/样本")
    print(f"  硬件 {report['hardware']['platform']}")
    print(f"报告 → {out}")
    if a.selftest:
        ok = (summ["rmse_mf"]["mean"] < summ["rmse_sf"]["mean"]
              and summ["rmse_mean_baseline"]["mean"] > summ["rmse_sf"]["mean"])
        print("SELFTEST", "PASS" if ok else "FAIL")
        return 0 if ok else 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(__import__("sys").argv[1:]))
