#!/usr/bin/env python3
"""多保真训练与三基线对比骨架（厉今飞 T2 · 2026-12-17）。

标签声明（ADR-2026-006 §3）：本工具当前只消费**合成标签**，无 PDE 残差项，
模型命名一律 PG-MFS 风格，不得称 Physics-Informed。

产出（真实数据到位后）：
  - ≥5 种子 × {baseline_mean, baseline_single_fid, pgmfs_multi_fid} 的
    mean±std 误差表（含剪切段/大偏航段分层）
  - OOD 曲线（按 doecases 的 ood 组）
  - 离线训练小时数 + 在线推理时延（含硬件信息）
  - 〔R1·T-LJF-01/02/03〕三轨评测（--tracks）、强基线两套口径（--baselines）、
    真实成本分账（--cost，替代已撤回的 Break-even N* 启发式）

用法：
  python3 train_multifidelity.py --selftest        # 合成数据端到端自检（演示数据）
  python3 train_multifidelity.py --data <dir>      # 真实数据（缺则明确报错，不静默降级）
  python3 train_multifidelity.py --tracks          # R1 三轨评测（委托 r1_eval.py）
  python3 train_multifidelity.py --baselines       # R1 强基线两套口径
  python3 train_multifidelity.py --cost            # R1 持久化+predict 单测+分账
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
# 模型核选择：ridge（自检冻结口径）/ gbr（--data 实跑口径，sklearn
# GradientBoostingRegressor——harness 预留的"替换为 XGB/PG-MFS，接口不变"
# 的同族兑现；XGBoost 未安装，报告如实记录）。main 中按模式设置。
MODEL = "ridge"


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
    data = {k.removesuffix(".npy"): np.load(d / k) for k in need} | {
        "x_ood": np.load(d / "x_ood.npy"), "y_ood": np.load(d / "y_ood.npy")}
    # 可选战役产物（2026-12-17）：流场分组零泄漏掩码 + 实测 break-even rho；
    # 缺省时回退固定随机留出/占位 rho，自检口径不变。
    if (d / "split_train.npy").exists():
        data["split_train"] = np.load(d / "split_train.npy").astype(bool)
    if (d / "is_ood_hi.npy").exists():
        data["is_ood_hi"] = np.load(d / "is_ood_hi.npy").astype(bool)
    if (d / "rho.json").exists():
        data["rho"] = float(json.loads((d / "rho.json").read_text())["rho"])
    return data


# ---------- 模型（三基线） ----------
def _features(x, kind: str) -> np.ndarray:
    """低保真 = 线性子空间；高保真 = 富特征（含 x1²、sin/cos）。

    两保真必须用**不同模型类**：若同类同特征，残差校正在代数上会
    退化回单保真拟合（骨架调试时实测 |mf−sf|~1e-5），多保真失去意义。
    """
    x = np.asarray(x, float)
    ones = np.ones(len(x))
    if kind == "lo":
        if x.shape[1] >= 6:
            # 战役口径：低保真先验 = P(ws) 三次多项式（物理 P~v³ 段）
            # + wd 二次（行式电场：wd≠270° ≡ 等效偏航，主导项，缺了会让
            # 残差模型从稀缺 hi 样本里重学整个 wd 结构——诊断实测 lo rmse
            # 1487 kW 且同 ws 预测恒定）+ ti
            return np.c_[ones, x[:, 0], x[:, 0] ** 2, x[:, 0] ** 3,
                         x[:, 1], x[:, 1] ** 2, x[:, 2]]
        # 自检口径（4 维）：保持原线性子空间，回归锚不动
        return np.c_[ones, x[:, 0], x[:, 2]]
    if x.shape[1] >= 6:
        # 模型形式战役（2026-12-17）：6 维特征 = 二阶/三次 Taylor 物理形式
        # （P~ws³ 主导 + wd 二次 + yaw 线性/二次/上下游交互）
        y1, y2, y3 = x[:, 3], x[:, 4], x[:, 5]
        return np.c_[ones, x[:, 0], x[:, 0] ** 2, x[:, 0] ** 3,
                     x[:, 1], x[:, 1] ** 2, x[:, 2], x[:, 0] * x[:, 1],
                     y1, y2, y3, y1 ** 2 + y2 ** 2 + y3 ** 2, y1 * y2]
    return np.c_[ones, x[:, 0], x[:, 1], x[:, 1] ** 2, x[:, 2],
                 np.sin(3 * x[:, 3]), np.cos(2 * x[:, 3])]


def _fit_model(x_tr, y_tr, seed, kind: str = "hi"):
    """返回 predict 函数（ridge/gbr 统一入口，接口不变）。"""
    if MODEL == "gbr":
        from sklearn.ensemble import GradientBoostingRegressor

        m = GradientBoostingRegressor(n_estimators=300, max_depth=3,
                                      learning_rate=0.05, random_state=seed)
        m.fit(_features(x_tr, kind), y_tr)
        return lambda x: m.predict(_features(x, kind))
    rng = np.random.default_rng(seed)
    X = _features(x_tr, kind)
    lam = 10 ** rng.uniform(-3, -1)
    w = np.linalg.solve(X.T @ X + lam * np.eye(X.shape[1]), X.T @ y_tr)
    return lambda x: _features(x, kind) @ w


def _fit_predict(x_tr, y_tr, x_te, seed, kind: str = "hi"):
    """拟合并预测（原岭回归核；MODEL 切换后语义不变）。"""
    return _fit_model(x_tr, y_tr, seed, kind)(x_te)


def _split(x, y, seed, frac=0.8, mask=None, is_ood=None):
    """固定 80/20 留出（split 种子与模型种子解耦，避免按测试调参）。

    战役口径：mask（split_train.npy，袁夫达 DOE 流场分组 manifest）存在时
    按组零泄漏划分——训练 76，in-dist 留出 20（is_ood_hi 标记的 12 条 OOD
    不入留出集，只经 x_ood/y_ood 单独评估，三路口径互斥）。
    """
    if mask is not None:
        tr = np.asarray(mask, bool)
        te = ~tr
        if is_ood is not None:
            te = te & ~np.asarray(is_ood, bool)
        return x[tr], y[tr], x[te], y[te]
    rng = np.random.default_rng(0)
    idx = rng.permutation(len(x))
    n = int(frac * len(x))
    return (x[idx[:n]], y[idx[:n]], x[idx[n:]], y[idx[n:]])


def run_one(data, seed: int) -> dict:
    """种子 = 高保真训练子集的 bootstrap 重采样（骨架用它产生真实种子方差；
    接 XGBoost/PG-MFS 后改为模型随机种子，接口不变）。"""
    x_tr, y_tr, x_te, y_te = _split(data["x_hi"], data["y_hi"], seed,
                                    mask=data.get("split_train"),
                                    is_ood=data.get("is_ood_hi"))
    rng = np.random.default_rng(seed)
    boot = rng.integers(0, len(x_tr), len(x_tr))   # bootstrap
    x_b, y_b = x_tr[boot], y_tr[boot]

    t0 = time.perf_counter()
    pred_sf = _fit_predict(x_b, y_b, x_te, seed, "hi")     # 单保真基线（富特征）
    t_sf = time.perf_counter() - t0

    # 多保真：低保真先验 + 仿射校准（a+b·lo，2 参数由 hi 训练点拟合，
    # 校正模型形式尺度偏差——诊断实测 lo 相对 hi 偏 +933 kW）+ 高保真残差
    # 校正（PG-MFS-lite）
    pred_lo_tr = _fit_predict(data["x_lo"], data["y_lo"], x_b, seed, "lo")
    A = np.column_stack((np.ones(len(pred_lo_tr)), pred_lo_tr))
    a_c, b_c = np.linalg.lstsq(A, y_b, rcond=None)[0]
    resid_b = y_b - (a_c + b_c * pred_lo_tr)
    pred_lo_te = a_c + b_c * _fit_predict(data["x_lo"], data["y_lo"], x_te, seed, "lo")
    pred_mf = pred_lo_te + _fit_predict(x_b, resid_b, x_te, seed, "hi")

    t0 = time.perf_counter()
    pred_lo_ood = (a_c + b_c * _fit_predict(data["x_lo"], data["y_lo"], data["x_ood"], seed, "lo")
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


def main(argv) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--data")
    ap.add_argument("--model", choices=["ridge", "gbr"], default=None,
                    help="实跑模型核（缺省 gbr；selftest 恒 ridge）")
    ap.add_argument("--tracks", action="store_true", help="R1 三轨评测")
    ap.add_argument("--baselines", action="store_true", help="R1 强基线两套口径")
    ap.add_argument("--cost", action="store_true", help="R1 成本分账（R-5）")
    a = ap.parse_args(argv)
    global MODEL
    if a.tracks or a.baselines or a.cost:
        import importlib.util as _iu
        _spec = _iu.spec_from_file_location(
            "r1_eval", Path(__file__).resolve().parent.parent
            / "20261219_三轨重构与基线/r1_eval.py")
        _m = _iu.module_from_spec(_spec); _spec.loader.exec_module(_m)
        mode = "tracks" if a.tracks else ("baselines" if a.baselines else "cost")
        return _m.main([mode])
    if a.selftest:
        data = make_synthetic()
        label = "SYNTHETIC-DEMO（合成标签，非物理结论）"
        MODEL = "ridge"                # 自检回归锚：冻结 ridge，不随 --model 变
    elif a.data:
        data = load_real(a.data)
        MODEL = a.model or "gbr"       # 实跑默认 gbr（可 --model ridge 覆盖）
        label = f"REAL {a.data}"
    else:
        ap.print_help(); return 2

    t_all = time.perf_counter()
    runs = [run_one(data, s) for s in SEEDS]
    offline_h = (time.perf_counter() - t_all) / 3600
    summ = summarize(runs)
    report = dict(
        label=label, seeds=SEEDS, metrics=summ, runs=runs,
        offline_hours=offline_h,
        hardware=dict(platform=platform.platform(),
                      processor=platform.processor() or "unknown",
                      python=platform.python_version()),
        versions=dict(numpy=np.__version__),
        notes=["合成标签/无PDE残差项（ADR-2026-006 §3）",
               f"model={MODEL}（selftest 恒 ridge；gbr=sklearn GBR，XGB 同族未装）",
               "误差表分层（剪切段/大偏航段）与 OOD 曲线出图待真实数据字段就位",
               "online_ms 为单样本批推理时延均值"])
    out = OUT / ("report_selftest.json" if a.selftest
                 else f"report_real_{MODEL}.json")
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"[{label}] 5 种子 mean±std：")
    for k, v in summ.items():
        print(f"  {k:20s} {v['mean']:.4f} ± {v['std']:.4f}")
    # R-5（2026-12-19 撤回旧启发式 breakeven_n）：成本只认真实分账
    print("  成本口径：R-5 分账见 r1_eval.py --cost → cost_ledger.csv"
          "（F_代理+N·c_代理 ≤ F_直接+N·c_直接；旧 breakeven_n 已删除）")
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
