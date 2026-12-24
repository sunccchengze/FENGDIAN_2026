#!/usr/bin/env python3
"""EVID-2026-013 复算：共形预测回退规则的四个实验（含 MAPIE / scipy 交叉核对）。

实验（全部用仓内已有代理数据，不下载任何外部数据）：
  A 模型形式区间：GCH（y_lo 前 108 行）为模型、TurbOPark（y_hi）为真值，
    校准 76 条 ID 训练行 → 20 条官方 test / 12 条 OOD 的覆盖率与漂移检测；
  B 训练代理区间：GBR 学 6 维特征 → TP 场功率，fit/cal 按来流分组零泄漏，
    官方 test（ID）与 OOD 分开报覆盖率；
  C MAPIE 1.6.0 交叉核对：同一 fit/cal 数据，split conformal 区间必须逐点一致；
  D 决策级回退规则：yaw_policies.csv 33 来流，锁定规则 min ĝ 的共形下界
    L = ĝ − q 与点估计规则 ĝ > δ 的对照（δ = 1.0 pp，开盲前预设）。

输出：docs/evidence/EVID-2026-013_共形回退_复算.json + stdout 表格。
用法：python3 docs/research/scripts/conformal_fallback_demo.py
依赖：根 requirements.txt + mapie==1.6.0（交叉核对用）。
"""

from __future__ import annotations

import csv
import json
import math
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from optimization_control.trust.conformal_fallback import (  # noqa: E402
    TrustFallbackGate,
    conformal_min_samples,
    conformal_quantile,
    ks_2sample_pvalue,
    ks_2sample_statistic,
)

ALPHA = 0.1
DEADZONE_PP = 1.0
SEED = 20261224
DATA = ROOT / "materials" / "厉今飞" / "20261217_多保真训练基线" / "data_model_form"
DOE = ROOT / "materials" / "袁夫达" / "20261217_DOE采样与零泄漏划分" / "doe_cases.csv"
YAW_POLICIES = ROOT / "docs" / "research" / "oracle" / "yaw_policies.csv"
OUT_JSON = ROOT / "docs" / "evidence" / "EVID-2026-013_共形回退_复算.json"


def load_inputs():
    y_hi = np.load(DATA / "y_hi.npy") / 1000.0          # kW，TurbOPark 真值
    y_lo = np.load(DATA / "y_lo.npy")[: len(y_hi)] / 1000.0  # kW，GCH 模型（前 108 行同 x）
    x_hi = np.load(DATA / "x_hi.npy")
    split_train = np.load(DATA / "split_train.npy")
    is_ood = np.load(DATA / "is_ood_hi.npy")
    rows = list(csv.DictReader(DOE.open(encoding="utf-8")))
    assert len(rows) == len(y_hi) == 108
    for i, r in enumerate(rows):
        assert int(r["is_ood"]) == int(is_ood[i]), "doe 行序与 npy 不一致"
    official_test = np.array([r["split"] == "test" for r in rows])
    official_train = np.array([r["split"] == "train" for r in rows])
    assert np.array_equal(official_train, split_train)
    flows = [r["flow_group_id"] for r in rows]
    ws = np.array([float(r["ambient_wind_speed_m_s"]) for r in rows])
    wd = np.array([float(r["ambient_wind_direction_deg"]) for r in rows])
    ti = np.array([float(r["turbulence_intensity"]) for r in rows])
    return dict(
        y_hi=y_hi, y_lo=y_lo, x=x_hi, split_train=split_train, is_ood=is_ood,
        official_test=official_test, official_train=official_train, flows=flows,
        ws=ws, wd=wd, ti=ti,
    )


def ks_paired(cal, other):
    """本仓渐近 p 值 + scipy 交叉核对（method=asymp 同款渐近）。"""
    from scipy import stats

    d = ks_2sample_statistic(cal, other)
    ours = ks_2sample_pvalue(len(cal), len(other), d)
    ref = float(stats.ks_2samp(cal, other, method="asymp").pvalue)
    return dict(d=d, p_ours=ours, p_scipy=ref, abs_diff=abs(ours - ref))


def flow_means(values, flows, mask):
    """按来流取均值：同一来流的 4 条偏航变体相关，行级检验会夸大显著性。"""
    grouped: dict[str, list[int]] = {}
    for i, f in enumerate(flows):
        grouped.setdefault(f, []).append(i)
    return [
        float(np.mean(np.asarray(values)[idx]))
        for _, idx in sorted(grouped.items())
        if mask[idx[0]]
    ]


def coverage_block(points, truths, q):
    points = np.asarray(points, dtype=float)
    truths = np.asarray(truths, dtype=float)
    lo, hi = points - q, points + q
    covered = (truths >= lo) & (truths <= hi)
    n = len(points)
    from scipy import stats

    k = int(covered.sum())
    return dict(
        n=n,
        covered=int(k),
        coverage=k / n,
        mean_width_kw=float(np.mean(hi - lo)),
        binomial_p_le_coverage=float(stats.binom.cdf(k, n, 1.0 - ALPHA)),
    )


def experiment_a(inp):
    """GCH→TP 模型形式共形区间：ID 校准、ID test 与 OOD 分开验。"""
    cal_scores = np.abs(inp["y_lo"][inp["split_train"]] - inp["y_hi"][inp["split_train"]])
    q = conformal_quantile(cal_scores.tolist(), ALPHA)
    id_points = inp["y_lo"][inp["official_test"]]
    id_truths = inp["y_hi"][inp["official_test"]]
    ood_points = inp["y_lo"][inp["is_ood"]]
    ood_truths = inp["y_hi"][inp["is_ood"]]
    id_scores = np.abs(id_points - id_truths)
    ood_scores = np.abs(ood_points - ood_truths)
    resid_all = np.abs(inp["y_lo"] - inp["y_hi"])
    return dict(
        model="FLORIS-GCH（y_lo 前 108 行）",
        truth="FLORIS-TurbOPark（y_hi）",
        n_cal=int(inp["split_train"].sum()),
        alpha=ALPHA,
        q_kw=float(q),
        id_test=coverage_block(id_points, id_truths, q),
        ood=coverage_block(ood_points, ood_truths, q),
        ks_cal_vs_id=ks_paired(cal_scores.tolist(), id_scores.tolist()),
        ks_cal_vs_ood=ks_paired(cal_scores.tolist(), ood_scores.tolist()),
        ks_flow_clustered_cal_vs_id=ks_paired(
            flow_means(resid_all, inp["flows"], inp["split_train"]),
            flow_means(resid_all, inp["flows"], inp["official_test"]),
        ),
        ks_flow_clustered_cal_vs_ood=ks_paired(
            flow_means(resid_all, inp["flows"], inp["split_train"]),
            flow_means(resid_all, inp["flows"], inp["is_ood"]),
        ),
        feature_ks_cal_vs_id={
            name: ks_paired(
                inp[name][inp["split_train"]].tolist(),
                inp[name][inp["official_test"]].tolist(),
            )
            for name in ("ws", "wd", "ti")
        },
        feature_ks_cal_vs_ood={
            name: ks_paired(
                inp[name][inp["split_train"]].tolist(),
                inp[name][inp["is_ood"]].tolist(),
            )
            for name in ("ws", "wd", "ti")
        },
    )


def flow_split(inp):
    """按来流分组零泄漏的先验划分（不看结果）：train 来流排序后隔一取一做校准。

    隔一取一让校准来流均匀铺在 flow id 序列上，比“XX%4==0”多出一倍校准
    来流（约 10 条 / 40 行），且划分规则只依赖来流编号、不依赖任何功率或
    残差数值——不存在按结果调参。
    """
    train_flows = sorted({f for f, t in zip(inp["flows"], inp["official_train"]) if t})
    cal_flows = set(train_flows[::2])
    fit_rows = [
        i for i, f in enumerate(inp["flows"])
        if f not in cal_flows and inp["official_train"][i]
    ]
    cal_rows = [i for i, f in enumerate(inp["flows"]) if f in cal_flows]
    assert len(cal_rows) >= conformal_min_samples(ALPHA), "校准来流不足"
    return sorted(cal_flows), fit_rows, cal_rows


def experiment_b(inp, cal_flows, fit_rows, cal_rows):
    """代理预测区间：ridge 与 GBR 双模型全报（不挑好的）+ 漂移检测 + 回退门。

    两个模型都是先验选定、同划分同评估：EVID-2026-007 的 ridge/GBR 双口径
    在这里的延续。覆盖率先看、宽度必须一起读——小样本下过拟合模型会用
    “巨宽区间”换来虚高的覆盖，宽度就是共形区间的诚实度指标。
    """
    from sklearn.ensemble import GradientBoostingRegressor
    from sklearn.linear_model import Ridge

    x, y = inp["x"], inp["y_hi"]
    id_idx = np.where(inp["official_test"])[0]
    ood_idx = np.where(inp["is_ood"])[0]

    variants = {}
    for name, model in (
        ("ridge_alpha1", Ridge(alpha=1.0)),
        (
            "gbr_n200_lr0.05_d3",
            GradientBoostingRegressor(
                n_estimators=200, learning_rate=0.05, max_depth=3, random_state=SEED
            ),
        ),
    ):
        model.fit(x[fit_rows], y[fit_rows])
        cal_scores = np.abs(model.predict(x[cal_rows]) - y[cal_rows])
        q = conformal_quantile(cal_scores.tolist(), ALPHA)
        id_hat, id_truth = model.predict(x[id_idx]), y[id_idx]
        ood_hat, ood_truth = model.predict(x[ood_idx]), y[ood_idx]
        id_scores = np.abs(id_hat - id_truth)
        ood_scores = np.abs(ood_hat - ood_truth)

        gate = TrustFallbackGate(alpha=ALPHA, deadzone=-math.inf)
        gate.calibrate(cal_scores.tolist())
        id_decisions = [
            gate.assess(float(p), recent_scores=id_scores.tolist()) for p in id_hat
        ]
        ood_decisions = [
            gate.assess(float(p), recent_scores=ood_scores.tolist()) for p in ood_hat
        ]

        resid_full = np.full(len(y), np.nan)
        resid_full[cal_rows] = cal_scores
        resid_full[id_idx] = id_scores
        resid_full[ood_idx] = ood_scores
        cal_mask = np.zeros(len(y), dtype=bool)
        cal_mask[cal_rows] = True

        variants[name] = dict(
            model=repr(model),
            q_kw=float(q),
            id_test=coverage_block(id_hat, id_truth, q),
            ood=coverage_block(ood_hat, ood_truth, q),
            ks_cal_vs_id=ks_paired(cal_scores.tolist(), id_scores.tolist()),
            ks_cal_vs_ood=ks_paired(cal_scores.tolist(), ood_scores.tolist()),
            ks_flow_clustered_cal_vs_id=ks_paired(
                flow_means(resid_full, inp["flows"], cal_mask),
                flow_means(resid_full, inp["flows"], inp["official_test"]),
            ),
            gate_id_trust=sum(d.trusted for d in id_decisions),
            gate_id_fallback_reasons=sorted(
                {d.reason for d in id_decisions if not d.trusted}
            ),
            gate_ood_fallback=sum(not d.trusted for d in ood_decisions),
            gate_ood_fallback_reasons=sorted(
                {d.reason for d in ood_decisions if not d.trusted}
            ),
            gate_ood_shift_p=next(
                (d.shift_pvalue for d in ood_decisions if d.shift_pvalue is not None),
                None,
            ),
        )

    # 无标签阶段的漂移检测：对来流特征 (ws/wd/ti) 做 KS，先于任何真值到达。
    feature_drift = {
        "cal_vs_id": {
            n: ks_paired(inp[n][cal_rows].tolist(), inp[n][id_idx].tolist())
            for n in ("ws", "wd", "ti")
        },
        "cal_vs_ood": {
            n: ks_paired(inp[n][cal_rows].tolist(), inp[n][ood_idx].tolist())
            for n in ("ws", "wd", "ti")
        },
    }
    shift_alpha = TrustFallbackGate().shift_alpha
    feature_drift["id_flagged"] = any(
        v["p_ours"] < shift_alpha for v in feature_drift["cal_vs_id"].values()
    )
    feature_drift["ood_flagged"] = any(
        v["p_ours"] < shift_alpha for v in feature_drift["cal_vs_ood"].values()
    )

    return dict(
        truth="FLORIS-TurbOPark（y_hi）",
        split_rule="官方 train 来流排序后隔一取一做校准（只依赖 flow 编号，不看结果）",
        cal_flows=cal_flows,
        n_fit=len(fit_rows),
        n_cal=len(cal_rows),
        alpha=ALPHA,
        feature_drift=feature_drift,
        variants=variants,
    )


def experiment_c(inp, cal_flows, fit_rows, cal_rows):
    """MAPIE 1.6.0 split conformal 与本仓实现逐点对拍。"""
    import mapie
    from mapie.regression import SplitConformalRegressor
    from sklearn.ensemble import GradientBoostingRegressor

    x, y = inp["x"], inp["y_hi"]
    model = GradientBoostingRegressor(
        n_estimators=200, learning_rate=0.05, max_depth=3, random_state=SEED
    )
    model.fit(x[fit_rows], y[fit_rows])

    cal_scores = np.abs(model.predict(x[cal_rows]) - y[cal_rows])
    q_ours = conformal_quantile(cal_scores.tolist(), ALPHA)
    id_idx = np.where(inp["official_test"])[0]
    y_hat = model.predict(x[id_idx])
    lo_ours, hi_ours = y_hat - q_ours, y_hat + q_ours

    m = SplitConformalRegressor(
        estimator=model, confidence_level=1.0 - ALPHA,
        conformity_score="absolute", prefit=True,
    )
    m.conformalize(x[cal_rows], y[cal_rows])
    y_hat_m, y_pis = m.predict_interval(x[id_idx])
    pis = np.asarray(y_pis)
    if pis.ndim == 3:            # (n, 2, n_alpha)
        pis = pis[:, :, 0]
    lo_m, hi_m = pis[:, 0], pis[:, 1]
    q_mapie = (hi_m - lo_m) / 2.0
    return dict(
        mapie_version=mapie.__version__,
        n_cal=len(cal_rows),
        alpha=ALPHA,
        q_ours_kw=float(q_ours),
        q_mapie_mean_kw=float(np.mean(q_mapie)),
        max_abs_q_diff_kw=float(np.max(np.abs(q_mapie - q_ours))),
        max_abs_lower_diff_kw=float(np.max(np.abs(lo_m - lo_ours))),
        max_abs_upper_diff_kw=float(np.max(np.abs(hi_m - hi_ours))),
        max_abs_point_diff_kw=float(np.max(np.abs(y_hat_m - y_hat))),
        mapie_coverage=float(
            np.mean((inp["y_hi"][id_idx] >= lo_m) & (inp["y_hi"][id_idx] <= hi_m))
        ),
    )


def experiment_d():
    """决策级：33 来流上“共形下界 L=ĝ−q > δ”与点规则“ĝ > δ”的对照。"""
    rows = list(csv.DictReader(YAW_POLICIES.open(encoding="utf-8")))
    P = {}
    for r in rows:
        P[(int(r["flow"]), r["policy"], r["truth"])] = float(r["pfarm"])
    flows = sorted({f for f, _, _ in P})
    policies = ("table_GCH", "table_TP", "surrogate")

    records = {}
    for f in flows:
        gains = {
            p: {
                t: 100.0 * (P[(f, p, t)] / P[(f, "greedy", t)] - 1.0)
                for t in ("GCH", "TP")
            }
            for p in policies
        }
        pred_min = {p: min(gains[p].values()) for p in policies}
        best = max(policies, key=lambda p: pred_min[p])
        records[f] = dict(
            pred_min=pred_min, chosen=best,
            true_gain_tp=gains[best]["TP"],
            score=abs(pred_min[best] - gains[best]["TP"]),
        )

    cal_flows, test_flows = flows[:22], flows[22:]
    cal_scores = [records[f]["score"] for f in cal_flows]
    q = conformal_quantile(cal_scores, ALPHA)

    gate = TrustFallbackGate(alpha=ALPHA, deadzone=DEADZONE_PP)
    gate.calibrate(cal_scores)
    test_scores = [records[f]["score"] for f in test_flows]
    shift_p = ks_2sample_pvalue(len(cal_scores), len(test_scores),
                                ks_2sample_statistic(cal_scores, test_scores))

    detail = []
    for f in test_flows:
        r = records[f]
        point = r["pred_min"][r["chosen"]]
        decision = gate.assess(point, recent_scores=test_scores)
        g = r["true_gain_tp"]
        detail.append(dict(
            flow=f, chosen=r["chosen"], pred_min_gain_pp=point,
            true_gain_tp_pp=g, lower_bound=decision.lower_bound,
            lower_bound_holds=bool(g >= decision.lower_bound),
            gate_trusted=decision.trusted, gate_reason=decision.reason,
            point_rule_trusted=bool(point > DEADZONE_PP),
            false_trust_conformal=bool(decision.trusted and g <= DEADZONE_PP),
            false_trust_point=bool(point > DEADZONE_PP and g <= DEADZONE_PP),
        ))

    return dict(
        source="docs/research/oracle/yaw_policies.csv（33 来流 × 4 策略 × GCH/TP 双真值，代理）",
        operative_truth="TP（与 EVID-007 hi=TP 同口径）",
        rule="共形下界 L = min(ĝ_GCH, ĝ_TP) − q > δ 才偏航，否则回退 0°",
        delta_pp=DEADZONE_PP,
        alpha=ALPHA,
        n_cal_flows=len(cal_flows),
        n_test_flows=len(test_flows),
        q_pp=float(q),
        cal_flows=cal_flows,
        test_flows=test_flows,
        ks_cal_vs_test_shift_p=float(shift_p),
        lower_bound_coverage=sum(d["lower_bound_holds"] for d in detail) / len(detail),
        gate_trust_count=sum(d["gate_trusted"] for d in detail),
        point_rule_trust_count=sum(d["point_rule_trusted"] for d in detail),
        false_trust_conformal=sum(d["false_trust_conformal"] for d in detail),
        false_trust_point=sum(d["false_trust_point"] for d in detail),
        fallback_reasons=sorted({d["gate_reason"] for d in detail if not d["gate_trusted"]}),
        detail=detail,
        g1_sample_size_note=dict(
            g1_pairs=3,
            max_feasible_confidence=1.0 - 1.0 / (3 + 1),
            min_pairs_for_90pct=conformal_min_samples(0.1),
        ),
    )


def main() -> int:
    import mapie  # noqa: F401  版本在 experiment_c 里记录
    import scipy
    import sklearn

    inp = load_inputs()
    cal_flows, fit_rows, cal_rows = flow_split(inp)
    results = dict(
        meta=dict(
            title="EVID-2026-013 共形预测回退规则复算",
            seed=SEED,
            alpha=ALPHA,
            deadzone_pp=DEADZONE_PP,
            python=sys.version.split()[0],
            numpy=np.__version__,
            scipy=scipy.__version__,
            sklearn=sklearn.__version__,
            inputs=dict(
                data_model_form=str(DATA.relative_to(ROOT)),
                doe_cases=str(DOE.relative_to(ROOT)),
                yaw_policies=str(YAW_POLICIES.relative_to(ROOT)),
            ),
            data_label="代理（FLORIS GCH/TurbOPark 与风洞代理决策表；无实测风场数据）",
        ),
        experiment_a_model_form=experiment_a(inp),
        experiment_b_surrogate=experiment_b(inp, cal_flows, fit_rows, cal_rows),
        experiment_c_mapie=experiment_c(inp, cal_flows, fit_rows, cal_rows),
        experiment_d_decision_rule=experiment_d(),
    )

    a, b, c, d = (results[k] for k in (
        "experiment_a_model_form", "experiment_b_surrogate",
        "experiment_c_mapie", "experiment_d_decision_rule",
    ))
    print("== A 模型形式区间（GCH 模型 vs TP 真值，α=0.1）==")
    print(f"   q={a['q_kw']:.1f} kW | ID test 覆盖 {a['id_test']['covered']}/{a['id_test']['n']}"
          f"={a['id_test']['coverage']:.2f}（二项 p={a['id_test']['binomial_p_le_coverage']:.3f}）"
          f" | OOD 覆盖 {a['ood']['covered']}/{a['ood']['n']}={a['ood']['coverage']:.2f}")
    print(f"   残差 KS 行级 cal-ID p={a['ks_cal_vs_id']['p_ours']:.4f}"
          f" → 按来流聚类 p={a['ks_flow_clustered_cal_vs_id']['p_ours']:.3f}"
          f" | 特征 KS cal-OOD：ws p={a['feature_ks_cal_vs_ood']['ws']['p_ours']:.3f}"
          f" wd p={a['feature_ks_cal_vs_ood']['wd']['p_ours']:.4g}"
          f" ti p={a['feature_ks_cal_vs_ood']['ti']['p_ours']:.4g}")
    print("== B 代理预测区间（ridge 与 GBR 双模型，fit/cal 按来流隔一取一零泄漏）==")
    print(f"   fit={b['n_fit']} cal={b['n_cal']} 来流划分 | cal_flows={b['cal_flows']}")
    for vname, v in b["variants"].items():
        print(f"   [{vname}] q={v['q_kw']:.1f} kW"
              f" | ID 覆盖 {v['id_test']['covered']}/{v['id_test']['n']}"
              f"（二项 p={v['id_test']['binomial_p_le_coverage']:.3f}，"
              f"均宽 {v['id_test']['mean_width_kw']:.0f} kW）"
              f" | OOD 覆盖 {v['ood']['covered']}/{v['ood']['n']}"
              f"（均宽 {v['ood']['mean_width_kw']:.0f} kW）")
        print(f"      残差 KS 行级 cal-ID p={v['ks_cal_vs_id']['p_ours']:.4f}"
              f" → 聚类 p={v['ks_flow_clustered_cal_vs_id']['p_ours']:.3f}"
              f" | 门：ID 信任 {v['gate_id_trust']}/{v['id_test']['n']}"
              f" OOD 回退 {v['gate_ood_fallback']}/{v['ood']['n']}"
              f"（{v['gate_ood_fallback_reasons']}，shift p={v['gate_ood_shift_p']:.4g}）")
    fd = b["feature_drift"]
    print(
        "   无标签特征 KS：ID flag={} ".format(fd["id_flagged"])
        + " | ".join(f"{n} p={fd['cal_vs_id'][n]['p_ours']:.3f}" for n in ("ws", "wd", "ti"))
    )
    print(
        "                   OOD flag={} ".format(fd["ood_flagged"])
        + " | ".join(f"{n} p={fd['cal_vs_ood'][n]['p_ours']:.4g}" for n in ("ws", "wd", "ti"))
    )
    print("== C MAPIE 交叉核对 ==")
    print(f"   mapie {c['mapie_version']} | q 本仓={c['q_ours_kw']:.6f} kW"
          f" MAPIE 均值={c['q_mapie_mean_kw']:.6f} kW"
          f" | 区间端点最大偏差={max(c['max_abs_lower_diff_kw'], c['max_abs_upper_diff_kw']):.3e} kW")
    print("== D 决策级回退规则（33 来流，δ=1.0 pp）==")
    print(f"   cal={d['n_cal_flows']} test={d['n_test_flows']} q={d['q_pp']:.3f} pp"
          f" | 下界覆盖 {d['lower_bound_coverage']:.2f}"
          f" | 共形规则信任 {d['gate_trust_count']}/{d['n_test_flows']}"
          f"（假信任 {d['false_trust_conformal']}）"
          f" vs 点规则信任 {d['point_rule_trust_count']}/{d['n_test_flows']}"
          f"（假信任 {d['false_trust_point']}）")
    print(f"   G1 样本量：n=3 最高置信度 {d['g1_sample_size_note']['max_feasible_confidence']:.0%}"
          f"，90% 区间至少需要 {d['g1_sample_size_note']['min_pairs_for_90pct']} 对")

    OUT_JSON.write_text(
        json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"written: {OUT_JSON.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
