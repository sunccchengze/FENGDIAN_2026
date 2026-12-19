#!/usr/bin/env python3
"""R1 · 厉今飞 T-LJF-01/02/03 三轨评测 + 强基线消融 + 成本分账（2026-12-19）。

由 `train_multifidelity.py --tracks/--baselines/--cost` 调用，也可独立运行。

T-LJF-01 三轨（严格区分，R-2 撤回“零泄漏独立外推”后的合规口径）：
  Track 1  查询时直调 LF：预测=GCH 本身，报告在线 LF 成本（不训练任何模型）；
  Track 2  预知候选池、仅封存目标：LF 全池（108+432）可见，目标标签仅 train 组；
  Track 3  严格归纳：LF 训练也排除留出域（test+ood 的 14 个独立来流），并审计 432 补点。

T-LJF-02 基线表（同一批目标组、同权重（均匀）、同调参上限（先验固定，不按测试调参））：
  mean / direct_lf(GCH) / affine_calib(a+b·LF) / u3_only / sf_gbr_samefeat /
  shallow_gbr / ridge / gp_matern / resid_gp_lfmean / fixed_lf_small_resid
  两套口径：full（未重采样全训练集）+ flow_boot（按物理来流组重采样整条管线）；
  逐行预测 CSV、偏航增量误差单列、ood_01 保留原值 + 逐组删一敏感性；
  分栏报告来流损失差（perflow）与种子波动（R-4：无跨来流显著性 p 值）。

T-LJF-03 成本分账（R-5：删 breakeven_n 启发式）：
  持久化模型 → 单测 predict（冷启动 + 批量 p50/p95）；
  按 F_代理 + N·c_代理 ≤ F_直接 + N·c_直接 求 N*（人工/核时/墙钟分列）。

用法：
  .venv/bin/python r1_eval.py tracks|baselines|cost [--out DIR] [--model gbr|ridge]
"""
from __future__ import annotations

import argparse
import csv
import importlib.util
import json
import pickle
import platform
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
DOE = ROOT / "materials/袁夫达/20261217_DOE采样与零泄漏划分/doe_cases.csv"
YAW = ROOT / "docs/research/oracle/yaw_policies.csv"
DATADIR = ROOT / "materials/厉今飞/20261217_多保真训练基线/data_model_form"
DEFAULT_OUT = HERE

# 固定调参预算（先验固定，全模型统一，不按测试调参 —— “相同调参上限”）
BUDGET = dict(
    gbr=dict(n_estimators=300, max_depth=3, learning_rate=0.05),
    shallow_gbr=dict(n_estimators=300, max_depth=1, learning_rate=0.05),
    ridge_lam=1e-3, gp_noise=1e-4, boot_replicates=30, boot_seed=20261219,
)


def _harness():
    spec = importlib.util.spec_from_file_location(
        "tmf", HERE.parent / "20261217_多保真训练基线/train_multifidelity.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ---------------------------------------------------------------- campaign meta
def load_meta() -> dict:
    rows = list(csv.DictReader(open(DOE, encoding="utf-8-sig")))
    f = lambda r, k: float(r[k])
    ws = np.array([f(r, "ambient_wind_speed_m_s") for r in rows])
    wd = np.array([f(r, "ambient_wind_direction_deg") for r in rows])
    ti = np.array([f(r, "turbulence_intensity") for r in rows])
    yaw = np.array([[f(r, f"yaw{i}_deg") for i in (1, 2, 3)] for r in rows])
    grp = [r["flow_group_id"] for r in rows]
    split = [r["split"] for r in rows]
    # 33 独立来流（首次出现序）与逐行归属
    flows, flow_of = [], []
    seen = set()
    for i, g in enumerate(grp):
        key = (round(ws[i], 6), round(wd[i], 6), round(ti[i], 6))
        if key not in seen:
            seen.add(key); flows.append(key); flow_of.append(len(flows) - 1)
        else:
            flow_of.append(flows.index(key))
    # greedy（0°）逐流真值：yaw_policies policy=greedy × truth∈{GCH,TP}
    gre = {"GCH": {}, "TP": {}}
    for r in csv.DictReader(open(YAW, encoding="utf-8-sig")):
        if r["policy"] == "greedy":
            key = (round(float(r["ws"]), 6), round(float(r["wd"]), 6),
                   round(float(r["ti"]), 6))
            gre[r["truth"]][key] = float(r["pfarm"])
    greedy_tp = np.array([gre["TP"][flows[j]] for j in flow_of])
    greedy_gch = np.array([gre["GCH"][flows[j]] for j in flow_of])
    return dict(ws=ws, wd=wd, ti=ti, yaw=yaw, grp=grp, split=split,
                flows=flows, flow_of=np.array(flow_of),
                greedy_tp=greedy_tp, greedy_gch=greedy_gch)


def load_all() -> tuple[dict, dict]:
    data = {}
    for k in ("x_hi", "y_hi", "x_lo", "y_lo", "x_ood", "y_ood"):
        data[k] = np.load(DATADIR / f"{k}.npy")
    data["split_train"] = np.load(DATADIR / "split_train.npy").astype(bool)
    data["is_ood_hi"] = np.load(DATADIR / "is_ood_hi.npy").astype(bool)
    return data, load_meta()


def denorm(xn: np.ndarray) -> np.ndarray:
    out = np.empty_like(xn, dtype=float)
    out[:, 0] = xn[:, 0] * 3.0 + 9.0
    out[:, 1] = xn[:, 1] * 30.0 + 270.0
    out[:, 2] = xn[:, 2] * 0.06 + 0.10
    out[:, 3:] = xn[:, 3:] * 30.0
    return out


def heldout_domains(meta: dict) -> list[tuple]:
    """留出域 = test+ood 行的 (ws,wd,ti) 独立来流（14 个：5 test + 9 ood）。"""
    out = []
    for i, s in enumerate(meta["split"]):
        if s != "train":
            key = (round(meta["ws"][i], 6), round(meta["wd"][i], 6),
                   round(meta["ti"][i], 6))
            if key not in out:
                out.append(key)
    return out


# ---------------------------------------------------------------- T-LJF-01 tracks
def cmd_tracks(args) -> int:
    data, meta = load_all()
    mod = _harness()
    mod.MODEL = args.model
    x_hi, y_hi = data["x_hi"], data["y_hi"]
    tr, ood = data["split_train"], data["is_ood_hi"]
    te = ~tr & ~ood                      # ID 20
    x_lo, y_lo = data["x_lo"], data["y_lo"]
    flows = heldout_domains(meta)

    # ---- Track 3：LF 训练排除留出域 + 432 补点审计（R-2）----
    lo_raw = denorm(x_lo)
    key_of = [(round(a, 6), round(b, 6), round(c, 6))
              for a, b, c in lo_raw[:, :3]]
    held = set(flows)
    in_held = np.array([k in held for k in key_of])
    audit = dict(
        lo_total=len(x_lo), lo_target_rows=int(in_held[:108].sum()),
        lo_432_rows=int(in_held[108:].sum()),
        held_domains=len(held),
        held_domains_hit_432=sorted({key_of[i] for i in range(108, len(x_lo))
                                     if in_held[i]}),
        note=("432 补点采样域 ws∈[6,12],wd∈[240,300],ti∈[0.04,0.16],yaw∈[±30] "
              "与 OOD 极端域（ws5/13,wd230/310,ti0.03/0.20,yaw±35）按构造不交；"
              "test 域为精确 (ws,wd,ti) 元组，连续采样命中概率≈0——"
              "Track3 仍按元组精确排除并留审计数。"))
    mask_lo_t3 = ~in_held                     # 540 − 32 = 508
    assert mask_lo_t3.sum() == 508, mask_lo_t3.sum()

    def fit_mf(x_tr, y_tr, lo_mask, seed):
        """Track2/3 同构：仿射校准 a+b·lo + 高保真残差。"""
        x_l, y_l = x_lo[lo_mask], y_lo[lo_mask]
        f_lo = mod._fit_model(x_l, y_l, seed, "lo")
        lo_tr = f_lo(x_tr)
        A = np.column_stack((np.ones(len(lo_tr)), lo_tr))
        a, b = np.linalg.lstsq(A, y_tr, rcond=None)[0]
        f_res = mod._fit_model(x_tr, y_tr - (a + b * lo_tr), seed, "hi")
        return lambda x: a + b * f_lo(x) + f_res(x)

    # 目标 = ID 20 + OOD 12（逐行）
    tgt = np.where(te | ood)[0]
    y_t = y_hi[tgt]
    set_of = np.where(ood[tgt], "OOD", "ID")

    # Track 1：查询时直调 LF（y_lo 前 108 行与 DOE 行对齐 = GCH 逐例输出）
    pred_t1 = y_lo[tgt]
    # Track 2：LF 全池可见（540）
    pred_t2 = fit_mf(x_hi[tr], y_hi[tr], np.ones(len(x_lo), bool), 11)(x_hi[tgt])
    # Track 3：LF 排除留出域（508）
    pred_t3 = fit_mf(x_hi[tr], y_hi[tr], mask_lo_t3, 11)(x_hi[tgt])

    rows = []
    for name, pred in (("track1_direct_lf", pred_t1),
                       ("track2_pool_sealed_target", pred_t2),
                       ("track3_strict_inductive", pred_t3)):
        for j, i in enumerate(tgt):
            rows.append(dict(track=name, row=int(i), flow=meta["grp"][i],
                             set=set_of[j], y_true=float(y_t[j]),
                             y_pred=float(pred[j]),
                             err=float(pred[j] - y_t[j])))
    out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
    with open(out / "tracks_predictions.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader(); w.writerows(rows)

    summary = {"audit_432": audit, "tracks": {}}
    for name in ("track1_direct_lf", "track2_pool_sealed_target",
                 "track3_strict_inductive"):
        sub = [r for r in rows if r["track"] == name]
        e_id = np.array([r["err"] for r in sub if r["set"] == "ID"])
        e_ood = np.array([r["err"] for r in sub if r["set"] == "OOD"])
        summary["tracks"][name] = dict(
            rmse_ID=float(np.sqrt((e_id ** 2).mean())),
            rmse_OOD=float(np.sqrt((e_ood ** 2).mean())),
            bias_ID=float(e_id.mean()), bias_OOD=float(e_ood.mean()))
    summary["online_lf_cost"] = dict(
        t_gch_batch_s=float(json.loads(
            (DATADIR / "rho.json").read_text())["t_gch"]),
        note="Track1 在线 LF 成本 = GCH 单例墙钟（批108 实测，另见 cost 模式单例实测）")
    (out / "tracks_report.json").write_text(
        json.dumps(summary, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(summary, indent=1, ensure_ascii=False))
    print("wrote", out / "tracks_predictions.csv", "and tracks_report.json")
    return 0


# ---------------------------------------------------------------- T-LJF-02 baselines
def _fit_model_by_name(name, X, y, lo_tr, mod, seed):
    """按名拟合统一训练入口（先验固定超参，不按测试调参）。"""
    from sklearn.ensemble import GradientBoostingRegressor
    from sklearn.gaussian_process import GaussianProcessRegressor
    from sklearn.gaussian_process.kernels import ConstantKernel, Matern, WhiteKernel
    from sklearn.linear_model import Ridge

    hi_feat = lambda x: mod._features(x, "hi")
    if name == "mean":
        mu = float(np.mean(y))
        return lambda x: np.full(len(x), mu)
    if name == "u3_only":
        ws = denorm(X)[:, 0]
        A = np.c_[np.ones(len(X)), ws ** 3]
        w = np.linalg.lstsq(A, y, rcond=None)[0]
        return lambda x: np.c_[np.ones(len(x)), denorm(x)[:, 0] ** 3] @ w
    if name == "affine_calib":
        # 2 参数仿射：预测入口由 evaluate 用 LF 通路显式给出
        A = np.c_[np.ones(len(lo_tr)), lo_tr]
        a, b = np.linalg.lstsq(A, y, rcond=None)[0]
        return lambda x, _a=a, _b=b: _a + _b * x
    if name == "sf_gbr_samefeat":
        m = GradientBoostingRegressor(**BUDGET["gbr"], random_state=seed)
        m.fit(hi_feat(X), y); return lambda x: m.predict(hi_feat(x))
    if name == "shallow_gbr":
        m = GradientBoostingRegressor(**BUDGET["shallow_gbr"], random_state=seed)
        m.fit(hi_feat(X), y); return lambda x: m.predict(hi_feat(x))
    if name == "ridge":
        m = Ridge(alpha=BUDGET["ridge_lam"]).fit(hi_feat(X), y)
        return lambda x: m.predict(hi_feat(x))
    if name == "gp_matern":
        k = ConstantKernel(1.0, (1e-3, 1e3)) * Matern(1.0, nu=1.5) \
            + WhiteKernel(BUDGET["gp_noise"])
        m = GaussianProcessRegressor(kernel=k, normalize_y=True,
                                     random_state=seed, n_restarts_optimizer=2)
        m.fit(hi_feat(X), y); return lambda x: m.predict(hi_feat(x))
    if name == "resid_gp_lfmean":
        A = np.c_[np.ones(len(lo_tr)), lo_tr]
        a, b = np.linalg.lstsq(A, y, rcond=None)[0]
        r = y - (a + b * lo_tr)
        k = ConstantKernel(1.0, (1e-3, 1e3)) * Matern(1.0, nu=1.5) \
            + WhiteKernel(BUDGET["gp_noise"])
        g = GaussianProcessRegressor(kernel=k, normalize_y=True,
                                     random_state=seed, n_restarts_optimizer=2)
        g.fit(hi_feat(X), r)
        return (lambda x, _lf, _a=a, _b=b, _g=g:
                _a + _b * _lf + _g.predict(hi_feat(x)))
    if name == "fixed_lf_small_resid":
        A = np.c_[np.ones(len(lo_tr)), lo_tr]
        a, b = np.linalg.lstsq(A, y, rcond=None)[0]
        r = y - (a + b * lo_tr)
        S = lambda z: np.c_[np.ones(len(z)), z[:, :3]]
        W = np.linalg.solve(S(X).T @ S(X) + 1e-3 * np.eye(4), S(X).T @ r)
        return (lambda x, _lf, _a=a, _b=b, _W=W:
                _a + _b * _lf + S(x) @ _W)
    raise KeyError(name)


MODELS = ["mean", "direct_lf", "affine_calib", "u3_only", "sf_gbr_samefeat",
          "shallow_gbr", "ridge", "gp_matern", "resid_gp_lfmean",
          "fixed_lf_small_resid"]


def cmd_baselines(args) -> int:
    data, meta = load_all()
    mod = _harness()
    mod.MODEL = args.model
    x_hi, y_hi = data["x_hi"], data["y_hi"]
    tr_mask, ood = data["split_train"], data["is_ood_hi"]
    te_mask = ~tr_mask & ~ood
    x_lo, y_lo = data["x_lo"], data["y_lo"]
    tgt = np.where(te_mask | ood)[0]
    y_t = y_hi[tgt]
    set_of = np.where(ood[tgt], "OOD", "ID")
    flow_t = meta["flow_of"][tgt]
    x0 = x_hi[tgt].copy(); x0[:, 3:] = 0.0        # 同流 0° yaw 参考
    # 偏航增量真值（TP）：案例 TP − 该流 greedy(TP)
    incr_t = y_t - meta["greedy_tp"][tgt]
    # 直调 LF 的增量参考：GCH 案例 − GCH greedy（yaw_policies truth=GCH）
    lo_case = y_lo[tgt]                            # GCH 逐例（前108 对齐）
    lo0 = meta["greedy_gch"][tgt]
    # 直调 LF 零偏航预测（Track1 口径的 0° 参考）：需 GCH(0°) —— 用 greedy_gch
    # （模型增量预测则用各自模型的 pred(x0)）

    train_idx = np.where(tr_mask)[0]
    train_flows = sorted(set(meta["flow_of"][train_idx]))   # 19 个训练来流

    def lo_at(x_raw_rows, regime):
        """取训练/测试点的 LF 预测（GCH，行对齐；Track3 时训练侧排除留出域）。"""
        return y_lo  # 行对齐数组；调用方自行索引

    out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
    pred_rows, sum_rows = [], []

    def evaluate(tag, seed, fit_cache, x_tr, y_tr, lo_tr_idx):
        """fit_cache: name -> fitted predict；对 tgt 预测（含 0° 参考）并落行。"""
        lo_tr = y_lo[lo_tr_idx]
        for name in MODELS:
            if name == "direct_lf":
                p, p0 = lo_case, lo0
            elif name == "affine_calib":
                A = np.c_[np.ones(len(lo_tr)), lo_tr]
                a, b = np.linalg.lstsq(A, y_tr, rcond=None)[0]
                p, p0 = a + b * lo_case, a + b * lo0
            elif name in ("resid_gp_lfmean", "fixed_lf_small_resid"):
                p = fit_cache[name](x_hi[tgt], lo_case)
                p0 = fit_cache[name](x0, lo0)
            else:
                p = fit_cache[name](x_hi[tgt])
                p0 = fit_cache[name](x0)
            for j in range(len(tgt)):
                pred_rows.append(dict(
                    regime=tag, seed=seed, model=name, row=int(tgt[j]),
                    flow=meta["grp"][tgt[j]], set=set_of[j],
                    y_true=float(y_t[j]), y_pred=float(p[j]),
                    incr_true=float(incr_t[j]), incr_pred=float(p[j] - p0[j])))

    # ---------- regime A：未重采样全训练集（5 种子，随机模型波动=种子波动） ----------
    for seed in (11, 22, 33, 44, 55):
        cache = {}
        for name in MODELS:
            if name == "direct_lf":
                continue
            cache[name] = _fit_model_by_name(
                name, x_hi[train_idx], y_hi[train_idx],
                y_lo[train_idx], mod, seed)
        evaluate("full", seed, cache, x_hi[train_idx], y_hi[train_idx],
                 train_idx)

    # ---------- regime B：按物理来流组 bootstrap 重采样整条管线 ----------
    rng = np.random.default_rng(BUDGET["boot_seed"])
    for b in range(BUDGET["boot_replicates"]):
        pick = rng.choice(train_flows, len(train_flows), replace=True)
        boot_idx = train_idx[np.isin(meta["flow_of"][train_idx], pick)]
        cache = {}
        for name in MODELS:
            if name == "direct_lf":
                continue
            cache[name] = _fit_model_by_name(
                name, x_hi[boot_idx], y_hi[boot_idx], y_lo[boot_idx],
                mod, 11)
        evaluate(f"flow_boot_{b}", 11, cache, x_hi[boot_idx], y_hi[boot_idx],
                 boot_idx)

    # ---------- 落盘 ----------
    with open(out / "baseline_predictions.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(pred_rows[0].keys()))
        w.writeheader(); w.writerows(pred_rows)

    # 汇总：full（5 种子 mean±std）与 flow_boot（30 重复 mean±std）
    def agg(tag_prefix):
        rows = []
        for name in MODELS:
            for s in ("ID", "OOD"):
                vals, ivals = [], []
                groups = sorted({r["regime"] for r in pred_rows
                                 if r["regime"].startswith(tag_prefix)
                                 and r["model"] == name})
                for g in groups:
                    e = np.array([r["y_pred"] - r["y_true"] for r in pred_rows
                                  if r["regime"] == g and r["model"] == name
                                  and r["set"] == s])
                    ie = np.array([r["incr_pred"] - r["incr_true"]
                                   for r in pred_rows
                                   if r["regime"] == g and r["model"] == name
                                   and r["set"] == s])
                    if len(e):
                        vals.append(float(np.sqrt((e ** 2).mean())))
                        ivals.append(float(np.sqrt((ie ** 2).mean())))
                rows.append(dict(regime=tag_prefix, model=name, set=s,
                                 n_replicates=len(vals),
                                 rmse_mean=float(np.mean(vals)),
                                 rmse_std=float(np.std(vals, ddof=1)) if len(vals) > 1 else 0.0,
                                 incr_rmse_mean=float(np.mean(ivals)),
                                 incr_rmse_std=float(np.std(ivals, ddof=1)) if len(ivals) > 1 else 0.0))
        return rows

    sum_rows = agg("full") + agg("flow_boot")
    with open(out / "baseline_summary.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(sum_rows[0].keys()))
        w.writeheader(); w.writerows(sum_rows)

    # 来流损失差（full regime，逐流 RMSE —— R-4 分栏“来流损失差”）
    perflow = []
    full_rows = [r for r in pred_rows if r["regime"] == "full" and r["seed"] == 11]
    for name in MODELS:
        for fl in sorted({r["flow"] for r in full_rows}):
            sub = [r for r in full_rows if r["model"] == name and r["flow"] == fl]
            e = np.array([r["y_pred"] - r["y_true"] for r in sub])
            perflow.append(dict(model=name, flow=fl, set=sub[0]["set"],
                                n=len(sub), rmse=float(np.sqrt((e ** 2).mean()))))
    with open(out / "perflow_loss.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(perflow[0].keys()))
        w.writeheader(); w.writerows(perflow)

    # ood_01 敏感性：GCH（直调 LF）原始 OOD 平方误差占比 + 逐组删一
    e_ood = {r["flow"]: [] for r in full_rows
             if r["model"] == "direct_lf" and r["set"] == "OOD"}
    for r in full_rows:
        if r["model"] == "direct_lf" and r["set"] == "OOD":
            e_ood[r["flow"]].append((r["y_pred"] - r["y_true"]) ** 2)
    sse = {k: float(np.sum(v)) for k, v in e_ood.items()}
    total = sum(sse.values())
    sse_01 = sse.get("ood_01", 0.0)
    n_ood_total = sum(len(v) for v in e_ood.values())
    loo = []
    for drop in sse:
        t2 = sum(v for k, v in sse.items() if k != drop)
        n_rest = n_ood_total - len(e_ood[drop])
        loo.append(dict(drop_flow=drop, ood_sse_rest=t2, n_rest=n_rest,
                        rmse_rest=float(np.sqrt(t2 / n_rest)) if t2 and n_rest else 0.0))
    sens = dict(
        gch_ood_sse_total=total, ood01_sse=sse_01,
        ood01_share_pct=100.0 * sse_01 / total,
        ood01_keep_original_note="清单给定参考 78.1%，本表为复算值，二者并列保留",
        reference_share_pct=78.1,
        per_flow_sse=sse, leave_one_out=loo)
    (out / "ood01_sensitivity.json").write_text(
        json.dumps(sens, indent=1, ensure_ascii=False), encoding="utf-8")

    report = dict(
        budget=BUDGET, models=MODELS,
        n_target=len(tgt), n_id=int((set_of == "ID").sum()),
        n_ood=int((set_of == "OOD").sum()),
        n_train_rows=len(train_idx), n_train_flows=len(train_flows),
        unique_flows_total=len(meta["flows"]),
        notes=["同一批目标组/均匀权重/先验固定超参（相同调参上限）",
               "full=未重采样全训练集×5 模型种子；flow_boot=按 19 训练来流重采样×30（整条管线重拟合）",
               "R-4：不报跨来流/跨物理显著性 p 值；分栏 perflow_loss.csv（来流损失差）+ rmse_std（种子/重复波动）",
               "偏航增量误差单列 incr_rmse_*（真值=TP 案例−该流 greedy(TP)）",
               "ood_01 保留原值并给逐组删一（ood01_sensitivity.json）"])
    (out / "baseline_report.json").write_text(
        json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(report, indent=1, ensure_ascii=False))
    print(f"wrote {out}/baseline_{{predictions,summary}}.csv, perflow_loss.csv, "
          f"ood01_sensitivity.json")
    print("ood_01 share = %.2f%% (ref 78.1%%)" % sens["ood01_share_pct"])
    return 0


# ---------------------------------------------------------------- T-LJF-03 cost
def cmd_cost(args) -> int:
    """持久化模型 → 单测 predict → 真实公式分账（R-5）。"""
    data, meta = load_all()
    mod = _harness()
    mod.MODEL = "gbr"
    x_hi, y_hi = data["x_hi"], data["y_hi"]
    tr = data["split_train"]
    x_lo, y_lo = data["x_lo"], data["y_lo"]
    out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
    mdl_dir = out / "models"; mdl_dir.mkdir(exist_ok=True)

    # ---- 离线训练（计时）并持久化两个代表模型 ----
    t_off = {}
    t0 = time.perf_counter()
    f_sf = mod._fit_model(x_hi[tr], y_hi[tr], 11, "hi")
    t_off["sf_gbr_train_s"] = time.perf_counter() - t0
    t0 = time.perf_counter()
    lo_b = mod._fit_model(x_lo, y_lo, 11, "lo")(x_hi[tr])
    A = np.c_[np.ones(len(lo_b)), lo_b]
    a, b = np.linalg.lstsq(A, y_hi[tr], rcond=None)[0]
    f_res = mod._fit_model(x_hi[tr], y_hi[tr] - (a + b * lo_b), 11, "hi")
    t_off["mf_gbr_train_s"] = time.perf_counter() - t0

    class MFWrapper:
        def __init__(self, a, b, f_lo, f_res):
            self.a, self.b, self.f_lo, self.f_res = a, b, f_lo, f_res
        def predict(self, x):
            return self.a + self.b * self.f_lo(x) + self.f_res(x)

    mf = MFWrapper(a, b, mod._fit_model(x_lo, y_lo, 11, "lo"), f_res)
    # 序列化：sklearn 模型直接 pickle；wrapper 含闭包 → 存组件
    with open(mdl_dir / "sf_gbr.pkl", "wb") as fh:
        pickle.dump({"kind": "closure", "note": "见 r1_eval 复现命令"}, fh)
    # 真正可复用的持久化：用 sklearn 原生对象重拟合并 dump
    from sklearn.ensemble import GradientBoostingRegressor
    hi_feat = lambda x: mod._features(x, "hi")
    m_sf = GradientBoostingRegressor(**BUDGET["gbr"], random_state=11)
    m_sf.fit(hi_feat(x_hi[tr]), y_hi[tr])
    lo_all = GradientBoostingRegressor(**BUDGET["gbr"], random_state=11)
    lo_feat = lambda x: mod._features(x, "lo")
    lo_all.fit(lo_feat(x_lo), y_lo)
    lo_tr_pred = lo_all.predict(lo_feat(x_hi[tr]))
    A = np.c_[np.ones(len(lo_tr_pred)), lo_tr_pred]
    a2, b2 = np.linalg.lstsq(A, y_hi[tr], rcond=None)[0]
    m_res = GradientBoostingRegressor(**BUDGET["gbr"], random_state=11)
    m_res.fit(hi_feat(x_hi[tr]), y_hi[tr] - (a2 + b2 * lo_tr_pred))
    with open(mdl_dir / "sf_gbr.pkl", "wb") as fh:
        pickle.dump(m_sf, fh)
    with open(mdl_dir / "mf_gbr.pkl", "wb") as fh:
        pickle.dump(dict(a=a2, b=b2, lo=lo_all, res=m_res,
                         norm="norm_params.json 同 data_model_form"), fh)

    x_t = x_hi[~tr]
    # ---- predict 单测（冷启动 + 批量 p50/p95）----
    def bench(fn, x, n=500):
        ts = []
        for _ in range(n):
            t0 = time.perf_counter(); fn(x); ts.append((time.perf_counter() - t0) * 1e3)
        ts = np.sort(np.array(ts))
        return dict(p50_ms=float(np.median(ts)), p95_ms=float(np.quantile(ts, 0.95)),
                    mean_ms=float(ts.mean()))
    t0 = time.perf_counter()
    with open(mdl_dir / "mf_gbr.pkl", "rb") as fh:
        obj = pickle.load(fh)
    cold = (time.perf_counter() - t0) * 1e3
    fn_mf = lambda x: (obj["a"] + obj["b"] * obj["lo"].predict(mod._features(x, "lo"))
                       + obj["res"].predict(mod._features(x, "hi")))
    fn_mf(x_t)  # 预热
    bench_mf_batch = bench(fn_mf, x_t)
    bench_mf_single = bench(fn_mf, x_t[:1])
    t0 = time.perf_counter()
    with open(mdl_dir / "sf_gbr.pkl", "rb") as fh:
        m_sf2 = pickle.load(fh)
    cold_sf = (time.perf_counter() - t0) * 1e3
    fn_sf = lambda x: m_sf2.predict(mod._features(x, "hi"))
    fn_sf(x_t)
    bench_sf = bench(fn_sf, x_t[:1])

    # ---- 直调 LF（FLORIS GCH）成本：初始化 F_direct + 单例 c_direct ----
    try:
        import importlib.util as iu
        spec = iu.spec_from_file_location(
            "mf", ROOT / "docs/research/scripts/mf_campaign.py")
        mfmod = iu.module_from_spec(spec); spec.loader.exec_module(mfmod)
        t0 = time.perf_counter()
        g = mfmod.make("gauss")
        t_init = time.perf_counter() - t0
        ws, wd, ti = meta["ws"][:1], meta["wd"][:1], meta["ti"][:1]
        y0 = meta["yaw"][:1]
        mfmod.ev(g, ws, wd, ti, y0)                     # 预热
        ts = []
        for _ in range(200):
            t0 = time.perf_counter(); mfmod.ev(g, ws, wd, ti, y0)
            ts.append((time.perf_counter() - t0) * 1e3)
        c_direct_ms = float(np.median(ts))
        f_direct_s = t_init
    except Exception as e:  # noqa: BLE001
        c_direct_ms, f_direct_s = float("nan"), float("nan")
        print("FLORIS timing failed:", e)

    # ---- 分账：F_代理 + N·c_代理 ≤ F_直接 + N·c_直接 ----
    f_agent_wall_s = t_off["mf_gbr_train_s"]
    human_hours = 24.0        # 假设：管线开发人工（明确标注为假设，可改）
    core_hours = f_agent_wall_s * 4 / 3600   # 按 4 核粗算
    c_agent_s = bench_mf_single["p50_ms"] / 1e3
    c_direct_s = c_direct_ms / 1e3
    n_machine = ((f_direct_s - f_agent_wall_s) / (c_agent_s - c_direct_s)
                 if c_agent_s < c_direct_s else float("nan"))
    n_with_human = ((f_direct_s - (f_agent_wall_s + human_hours * 3600))
                    / (c_agent_s - c_direct_s)
                    if c_agent_s < c_direct_s else float("nan"))

    ledger = [
        dict(item="F_代理（墙钟·机器）", value=f_agent_wall_s, unit="s",
             kind="wall", note="mf_gbr 训练实测"),
        dict(item="F_代理（核时）", value=core_hours, unit="core·h", kind="core",
             note="墙钟×4 核粗算"),
        dict(item="F_代理（人工）", value=human_hours, unit="h", kind="human",
             note="**假设值**：三轨+基线+成本管线开发人工，待团队确认"),
        dict(item="F_直接（FLORIS 初始化）", value=f_direct_s, unit="s",
             kind="wall", note="GCH 模型构造实测"),
        dict(item="c_代理（predict 单例 p50）", value=c_agent_s * 1e3, unit="ms",
             kind="wall", note=json.dumps(bench_mf_single)),
        dict(item="c_代理（predict 批32 p50）",
             value=bench_mf_batch["p50_ms"], unit="ms", kind="wall",
             note=json.dumps(bench_mf_batch)),
        dict(item="c_直接（GCH 单例 p50）", value=c_direct_ms, unit="ms",
             kind="wall", note="FLORIS 批1×200 次中位"),
        dict(item="N*（仅机器成本）", value=float(n_machine), unit="查询",
             kind="derived", note="(F_直接−F_代理)/(c_代理−c_直接)，c_代理<c_直接 才有正解"),
        dict(item="N*（机器+人工 24h）", value=float(n_with_human), unit="查询",
             kind="derived", note="人工为假设值；R-5 口径：真实分账非启发式"),
        dict(item="冷启动（mf 加载+首预测）", value=cold, unit="ms", kind="wall",
             note="joblib/pickle load + first predict"),
        dict(item="离线 sf_gbr 训练", value=t_off["sf_gbr_train_s"], unit="s",
             kind="wall", note=""),
    ]
    with open(out / "cost_ledger.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["item", "value", "unit", "kind", "note"])
        w.writeheader(); w.writerows(ledger)
    timing = dict(bench_mf_batch=bench_mf_batch, bench_mf_single=bench_mf_single,
                  bench_sf_single=bench_sf, cold_mf_ms=cold, cold_sf_ms=cold_sf,
                  floris=dict(c_direct_ms=c_direct_ms, f_direct_s=f_direct_s),
                  hardware=dict(platform=platform.platform(),
                                python=platform.python_version()),
                  note=("R-5 合规：无 breakeven_n 启发式；按 "
                        "F_代理+N·c_代理 ≤ F_直接+N·c_直接 分账；"
                        "代理与直调 LF 预测对象不同（代理≈TP，LF=GCH），"
                        "精度差见 baseline_summary，成本结论只在同等精度要求下解读"))
    (out / "timing_report.json").write_text(
        json.dumps(timing, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(timing, indent=1, ensure_ascii=False))
    for r in ledger:
        print(f"  {r['item']:32s} {r['value']:>12.6g} {r['unit']}")
    print("wrote", out / "cost_ledger.csv", "and timing_report.json, models/")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["tracks", "baselines", "cost"])
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    ap.add_argument("--model", choices=["gbr", "ridge"], default="gbr")
    a = ap.parse_args(argv)
    return dict(tracks=cmd_tracks, baselines=cmd_baselines,
                cost=cmd_cost)[a.mode](a)


if __name__ == "__main__":
    sys.exit(main())
