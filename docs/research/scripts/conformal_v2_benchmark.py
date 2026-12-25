#!/usr/bin/env python3
"""EVID-2026-015 复算：共形回退 v2 与 EVID-2026-013 同数据公平对照（纯标准库）。

与 EVID-2026-013 同数据、同划分、同 α=0.1，只换区间方法：
  A 模型形式区间（GCH 预测 vs TurbOPark 真值，校准=split_train 76 行）：
     split（v1）vs LACP（KNN 残差尺度）vs LWCP；ID test 与 OOD 分开报。
  B 训练代理区间（std-lib 岭回归复刻 sklearn Ridge(α=1) 口径，flow 隔一取一
     零泄漏划分与 013 完全一致）：split vs LACP vs LWCP vs EnbPI/aEnbPI（岭回归袋子）。
     GBR 变体需 sklearn：本机无 sklearn 时记 BLOCKED 并给出预期命令，不造数字。
  D 决策级（yaw_policies.csv 33 来流，与 013 实验 D 同规则）：split vs LACP，
     报信任数、假信数、下界覆盖。
  S 合成异方差（示意）：σ(x) 变 10 倍时 LACP 是否以同覆盖率换更窄均宽。
  O 在线漂移闸门：实验 A 的 OOD 残差流回放 PluginMartingale+VilleWrapper(20)，
     报首次告警步数；与 013 的静态 KS（聚类 p=0.319，不显著）对照。

输出：docs/evidence/EVID-2026-015_共形v2_复算.json + stdout 表格。
用法：python3 docs/research/scripts/conformal_v2_benchmark.py
依赖：仅标准库（.npy 用最小解析器读取，不 import numpy）。
口径标签：代理（FLORIS GCH/TurbOPark 与风洞代理决策表；无实测风场数据）。
S 实验为合成示意，不入物理结论。
"""

from __future__ import annotations

import csv
import json
import math
import random
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from optimization_control.trust.conformal_fallback import (  # noqa: E402
    conformal_quantile,
    ks_2sample_pvalue,
    ks_2sample_statistic,
)
from optimization_control.trust.conformal_v2 import (  # noqa: E402
    EnbPI,
    GaussianKDEBetting,
    KNNResidualScale,
    LocalAdaptiveConformal,
    LocallyWeightedConformal,
    aEnbPI,
    evaluate_bands,
    first_alarm_index,
)

ALPHA = 0.1
SEED = 20261224
DATA = ROOT / "materials" / "厉今飞" / "20261217_多保真训练基线" / "data_model_form"
DOE = ROOT / "materials" / "袁夫达" / "20261217_DOE采样与零泄漏划分" / "doe_cases.csv"
YAW_POLICIES = ROOT / "docs" / "research" / "oracle" / "yaw_policies.csv"
EVID013_JSON = ROOT / "docs" / "evidence" / "EVID-2026-013_共形回退_复算.json"
OUT_JSON = ROOT / "docs" / "evidence" / "EVID-2026-015_共形v2_复算.json"


# ---------------------------------------------------------------------------
# 最小 .npy 读取器（仅支持 descr <f8 / |b1、fortran_order=False；其余拒绝）
# ---------------------------------------------------------------------------

def read_npy(path: Path):
    raw = path.read_bytes()
    if raw[:6] != b"\x93NUMPY":
        raise ValueError(f"{path}: not a .npy file")
    version = raw[6]
    if version == 1:
        hlen = struct.unpack("<H", raw[8:10])[0]
        header, offset = raw[10:10 + hlen], 10 + hlen
    elif version in (2, 3):
        hlen = struct.unpack("<I", raw[8:12])[0]
        header, offset = raw[12:12 + hlen], 12 + hlen
    else:
        raise ValueError(f"{path}: unsupported npy version {version}")
    text = header.decode("latin1")
    meta = eval(text, {}, {})  # npy 头是字面量 dict；仅在本机仓内文件上用
    descr, shape, fortran = meta["descr"], meta["shape"], meta["fortran_order"]
    if fortran:
        raise ValueError(f"{path}: Fortran-order arrays not supported")
    count = 1
    for d in shape:
        count *= d
    if descr == "<f8":
        vals = list(struct.unpack(f"<{count}d", raw[offset:offset + 8 * count]))
    elif descr == "|b1":
        vals = [bool(b) for b in raw[offset:offset + count]]
    else:
        raise ValueError(f"{path}: unsupported descr {descr!r}")
    if len(shape) == 1:
        return vals
    rows, cols = shape
    return [vals[r * cols:(r + 1) * cols] for r in range(rows)]


def load_inputs():
    y_hi = [v / 1000.0 for v in read_npy(DATA / "y_hi.npy")]            # kW, TurbOPark
    y_lo = [v / 1000.0 for v in read_npy(DATA / "y_lo.npy")[:len(y_hi)]]  # kW, GCH
    x_hi = read_npy(DATA / "x_hi.npy")
    split_train = read_npy(DATA / "split_train.npy")
    is_ood = read_npy(DATA / "is_ood_hi.npy")
    rows = list(csv.DictReader(DOE.open(encoding="utf-8")))
    assert len(rows) == len(y_hi) == 108
    for i, r in enumerate(rows):
        assert int(r["is_ood"]) == int(is_ood[i]), "doe 行序与 npy 不一致"
    official_test = [r["split"] == "test" for r in rows]
    flows = [r["flow_group_id"] for r in rows]
    return dict(y_hi=y_hi, y_lo=y_lo, x=x_hi, split_train=split_train,
                is_ood=is_ood, official_test=official_test, flows=flows)


def standardize(train_x, all_x):
    """按 train 统计量标准化（零泄漏：只用 train 行的均值/标准差）。"""
    d = len(train_x[0])
    means, sds = [], []
    for j in range(d):
        col = [row[j] for row in train_x]
        mu = sum(col) / len(col)
        sd = math.sqrt(sum((v - mu) ** 2 for v in col) / len(col)) or 1.0
        means.append(mu)
        sds.append(sd)
    return [[(row[j] - means[j]) / sds[j] for j in range(d)] for row in all_x]


# ---------------------------------------------------------------------------
# 纯标准库岭回归（复刻 sklearn Ridge(α) 的中心化 + 正则口径）
# ---------------------------------------------------------------------------

def solve_linear(A, b):
    n = len(b)
    M = [row[:] + [b[i]] for i, row in enumerate(A)]
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(M[r][col]))
        if abs(M[piv][col]) < 1e-14:
            raise ValueError("singular ridge system")
        M[col], M[piv] = M[piv], M[col]
        for r in range(col + 1, n):
            f = M[r][col] / M[col][col]
            for c in range(col, n + 1):
                M[r][c] -= f * M[col][c]
    x = [0.0] * n
    for i in range(n - 1, -1, -1):
        x[i] = (M[i][n] - sum(M[i][j] * x[j] for j in range(i + 1, n))) / M[i][i]
    return x


class StdRidge:
    def __init__(self, alpha=1.0):
        self.alpha = alpha

    def fit(self, X, y):
        d = len(X[0])
        self._xm = [sum(r[j] for r in X) / len(X) for j in range(d)]
        self._ym = sum(y) / len(y)
        Xc = [[r[j] - self._xm[j] for j in range(d)] for r in X]
        yc = [v - self._ym for v in y]
        A = [[sum(Xc[i][a] * Xc[i][b] for i in range(len(Xc))) + (self.alpha if a == b else 0.0)
              for b in range(d)] for a in range(d)]
        rhs = [sum(Xc[i][a] * yc[i] for i in range(len(Xc))) for a in range(d)]
        self._w = solve_linear(A, rhs)
        return self

    def predict(self, x):
        return self._ym + sum(w * (float(v) - m) for w, v, m in zip(self._w, x, self._xm))


# ---------------------------------------------------------------------------
# 实验 A：模型形式区间
# ---------------------------------------------------------------------------

def experiment_a(inp):
    cal = [i for i in range(108) if inp["split_train"][i]]
    test = [i for i, t in enumerate(inp["official_test"]) if t]
    ood = [i for i, o in enumerate(inp["is_ood"]) if o]
    pts = inp["y_lo"]
    ys = inp["y_hi"]
    cal_scores = [abs(pts[i] - ys[i]) for i in cal]
    q_split = conformal_quantile(cal_scores, ALPHA)

    xs = standardize([inp["x"][i] for i in cal], inp["x"])
    scale = KNNResidualScale(k=5).fit([xs[i] for i in cal], cal_scores)
    lacp = LocalAdaptiveConformal(ALPHA)
    lacp.calibrate([pts[i] for i in cal], [ys[i] for i in cal], [scale.sigma(xs[i]) for i in cal])
    lwcp = LocallyWeightedConformal(ALPHA, k_neighbors=5).calibrate(
        [xs[i] for i in cal], cal_scores)

    def bands(idx, method):
        out = []
        for i in idx:
            if method == "split":
                out.append((pts[i] - q_split, pts[i] + q_split))
            elif method == "lacp":
                out.append(lacp.band(pts[i], scale.sigma(xs[i])))
            else:
                out.append(lwcp.band(pts[i], xs[i]))
        return out

    result = {"q_split_kw": q_split, "n_cal": len(cal),
              "q_lacp_normalized": lacp.q_normalized, "methods": {}}
    for m in ("split", "lacp", "lwcp"):
        result["methods"][m] = dict(
            id_test=evaluate_bands(bands(test, m), [ys[i] for i in test]),
            ood=evaluate_bands(bands(ood, m), [ys[i] for i in ood]),
        )
    return result


# ---------------------------------------------------------------------------
# 实验 B：岭回归代理（与 013 完全相同的 flow 划分）
# ---------------------------------------------------------------------------

def flow_split(inp):
    train_flows = sorted({f for f, t in zip(inp["flows"], inp["split_train"]) if t})
    cal_flows = set(train_flows[::2])
    fit_rows = [i for i, f in enumerate(inp["flows"]) if f not in cal_flows and inp["split_train"][i]]
    cal_rows = [i for i, f in enumerate(inp["flows"]) if f in cal_flows]
    return sorted(cal_flows), fit_rows, cal_rows


def experiment_b(inp, cal_flows, fit_rows, cal_rows):
    x, y = inp["x"], inp["y_hi"]
    id_idx = [i for i, t in enumerate(inp["official_test"]) if t]
    ood_idx = [i for i, o in enumerate(inp["is_ood"]) if o]
    model = StdRidge(alpha=1.0).fit([x[i] for i in fit_rows], [y[i] for i in fit_rows])
    cal_scores = [abs(model.predict(x[i]) - y[i]) for i in cal_rows]
    q_split = conformal_quantile(cal_scores, ALPHA)

    xs = standardize([x[i] for i in fit_rows + cal_rows], x)
    scale = KNNResidualScale(k=5).fit([xs[i] for i in cal_rows], cal_scores)
    lacp = LocalAdaptiveConformal(ALPHA)
    lacp.calibrate([model.predict(x[i]) for i in cal_rows], [y[i] for i in cal_rows],
                   [scale.sigma(xs[i]) for i in cal_rows])
    lwcp = LocallyWeightedConformal(ALPHA, k_neighbors=5).calibrate(
        [xs[i] for i in cal_rows], cal_scores)
    enbpi = EnbPI(lambda: StdRidge(1.0), n_bags=30, seed=SEED).fit(
        [x[i] for i in fit_rows + cal_rows], [y[i] for i in fit_rows + cal_rows])
    # aEnbPI 全程在标准化特征空间（fit 与 band 必须同一空间；v1 误把标准化向量喂给原始空间模型，已修正）
    aenbpi = aEnbPI(lambda: StdRidge(1.0), n_bags=30, seed=SEED, k_neighbors=5).fit(
        [xs[i] for i in fit_rows + cal_rows], [y[i] for i in fit_rows + cal_rows])

    def bands(idx, method):
        out = []
        for i in idx:
            p = model.predict(x[i])
            if method == "split":
                out.append((p - q_split, p + q_split))
            elif method == "lacp":
                out.append(lacp.band(p, scale.sigma(xs[i])))
            elif method == "lwcp":
                out.append(lwcp.band(p, xs[i]))
            elif method == "enbpi":
                out.append(enbpi.band(x[i], ALPHA))
            else:
                out.append(aenbpi.band(xs[i], ALPHA))
        return out

    methods = {}
    for m in ("split", "lacp", "lwcp", "enbpi", "aenbpi"):
        methods[m] = dict(
            id_test=evaluate_bands(bands(id_idx, m), [y[i] for i in id_idx]),
            ood=evaluate_bands(bands(ood_idx, m), [y[i] for i in ood_idx]),
        )

    # GBR 变体：需 sklearn。缺失则 BLOCKED（预期在装有 sklearn 的科研环境补跑）。
    try:
        import sklearn  # noqa: F401
        gbr_status = "READY: sklearn present but GBR-B not re-run in stdlib benchmark; run docs/research/scripts/conformal_fallback_demo.py in research env"
    except ImportError:
        gbr_status = ("BLOCKED: sklearn not installed in this sandbox; "
                      "GBR B-group width (EVID-2026-013: 10607 kW) cannot be re-run here. "
                      "Ridge (std-lib replica) results above are the portable half; "
                      "run conformal_fallback_demo.py in the research env for GBR.")

    return dict(split_rule="官方 train 来流排序后隔一取一做校准（与 EVID-2026-013 完全一致）",
                cal_flows=cal_flows, n_fit=len(fit_rows), n_cal=len(cal_rows),
                q_split_kw=q_split, q_lacp_normalized=lacp.q_normalized,
                methods=methods, gbr_status=gbr_status)


# ---------------------------------------------------------------------------
# 实验 D：决策级（与 013 实验 D 同数据/同规则）
# ---------------------------------------------------------------------------

def experiment_d():
    rows = list(csv.DictReader(YAW_POLICIES.open(encoding="utf-8")))
    P = {}
    feat = {}
    for r in rows:
        f = int(r["flow"])
        P[(f, r["policy"], r["truth"])] = float(r["pfarm"])
        feat[f] = (float(r["ws"]), float(r["wd"]), float(r["ti"]))
    flows = sorted(feat)
    policies = ("table_GCH", "table_TP", "surrogate")
    records = {}
    for f in flows:
        gains = {p: {t: 100.0 * (P[(f, p, t)] / P[(f, "greedy", t)] - 1.0) for t in ("GCH", "TP")}
                 for p in policies}
        pred_min = {p: min(gains[p].values()) for p in policies}
        best = max(policies, key=lambda p: pred_min[p])
        records[f] = dict(pred_min=pred_min, chosen=best,
                          true_gain_tp=gains[best]["TP"],
                          score=abs(pred_min[best] - gains[best]["TP"]))
    cal_flows, test_flows = flows[:22], flows[22:]
    cal_scores = [records[f]["score"] for f in cal_flows]
    q_split = conformal_quantile(cal_scores, ALPHA)

    all_feat = [feat[f] for f in flows]
    mus = [sum(c) / len(c) for c in zip(*all_feat)]
    sds = []
    for j in range(3):
        col = [r[j] for r in all_feat]
        sds.append(math.sqrt(sum((v - mus[j]) ** 2 for v in col) / len(col)) or 1.0)
    z = {f: tuple((feat[f][j] - mus[j]) / sds[j] for j in range(3)) for f in flows}
    scale = KNNResidualScale(k=5).fit([z[f] for f in cal_flows], cal_scores)
    lacp = LocalAdaptiveConformal(ALPHA)
    lacp.calibrate([records[f]["pred_min"][records[f]["chosen"]] for f in cal_flows],
                   [records[f]["true_gain_tp"] for f in cal_flows],
                   [scale.sigma(z[f]) for f in cal_flows])

    out = {"split": [], "lacp": []}
    band_store = {"split": [], "lacp": []}
    truth_store = []
    for f in test_flows:
        r = records[f]
        point = r["pred_min"][r["chosen"]]
        band_store["split"].append((point - q_split, point + q_split))
        band_store["lacp"].append(lacp.band(point, scale.sigma(z[f])))
        truth_store.append(r["true_gain_tp"])
        for m in ("split", "lacp"):
            lo, _ = band_store[m][-1]
            out[m].append(dict(flow=f, chosen=r["chosen"], pred_min_pp=point,
                               true_gain_tp_pp=r["true_gain_tp"], lower=lo,
                               trusted=bool(lo > 1.0),
                               false_trust=bool(lo > 1.0 and r["true_gain_tp"] <= 1.0),
                               lower_holds=bool(r["true_gain_tp"] >= lo)))
    summary = {}
    for m in ("split", "lacp"):
        ev = evaluate_bands(band_store[m], truth_store, deadzone=1.0)
        summary[m] = dict(ev,
                          trust_count=sum(d["trusted"] for d in out[m]),
                          lower_bound_coverage=sum(d["lower_holds"] for d in out[m]) / len(out[m]))
    return dict(n_cal_flows=len(cal_flows), n_test_flows=len(test_flows),
                q_split_pp=q_split, q_lacp_normalized=lacp.q_normalized,
                summary=summary, detail=out)


# ---------------------------------------------------------------------------
# 实验 S：合成异方差（示意）
# ---------------------------------------------------------------------------

def experiment_synthetic():
    rng = random.Random(20261225)
    def gen(n):
        rows = []
        for _ in range(n):
            x = rng.uniform(0.0, 10.0)
            sigma = 1.0 + x  # 1..11，10 倍跨度
            y = 2.0 * x + rng.gauss(0.0, sigma)
            rows.append((x, 2.0 * x, y, sigma))
        return rows
    cal = gen(400)
    test = gen(2000)
    q_split = conformal_quantile([abs(y - p) for _, p, y, _ in cal], ALPHA)
    lacp = LocalAdaptiveConformal(ALPHA)
    lacp.calibrate([p for _, p, _, _ in cal], [y for _, _, y, _ in cal], [s for _, _, _, s in cal])
    bands_split = [(p - q_split, p + q_split) for _, p, _, _ in test]
    bands_lacp = [lacp.band(p, s) for _, p, _, s in test]
    truths = [y for _, _, y, _ in test]
    return dict(
        note="合成数据（示意）：y=2x+ε, ε~N(0,1+x)，σ 跨度 10 倍；校准 400 / 测试 2000（种子固定）。同覆盖目标下均宽对比。",
        split=evaluate_bands(bands_split, truths),
        lacp=evaluate_bands(bands_lacp, truths),
        q_split=q_split, q_lacp_normalized=lacp.q_normalized)


# ---------------------------------------------------------------------------
# 实验 O：在线漂移闸门回放
# ---------------------------------------------------------------------------

def experiment_online(inp):
    cal = [i for i in range(108) if inp["split_train"][i]]
    test = [i for i, t in enumerate(inp["official_test"]) if t]
    ood = [i for i, o in enumerate(inp["is_ood"]) if o]
    cal_scores = [abs(inp["y_lo"][i] - inp["y_hi"][i]) for i in cal]
    id_scores = [abs(inp["y_lo"][i] - inp["y_hi"][i]) for i in test]
    ood_scores = [abs(inp["y_lo"][i] - inp["y_hi"][i]) for i in ood]
    stream = id_scores + ood_scores
    t_alarm = first_alarm_index(stream, cal_scores, threshold=20.0,
                                strategy=GaussianKDEBetting())
    # v1 对照：同一流上的静态 KS（校准 vs 全流）与 013 的聚类口径 p 值（引自其复算 JSON）
    d = ks_2sample_statistic(cal_scores, stream)
    ks_p = ks_2sample_pvalue(len(cal_scores), len(stream), d)
    evid013 = json.loads(EVID013_JSON.read_text(encoding="utf-8"))
    ks_clustered_p_013 = evid013["experiment_a_model_form"]["ks_flow_clustered_cal_vs_id"]["p_ours"]
    return dict(
        stream_order="先 ID test 残差（流内前段）后 OOD 残差（后段），共 %d 步" % len(stream),
        n_id=len(id_scores), n_ood=len(ood_scores),
        ville_threshold=20.0, ville_false_alarm_bound=0.05,
        first_alarm_step=t_alarm,
        alarm_during="OOD 段" if (t_alarm is not None and t_alarm > len(id_scores)) else
                     ("ID 段（误报式告警）" if t_alarm is not None else "未告警"),
        delay_after_ood_start=(t_alarm - len(id_scores)) if t_alarm is not None else None,
        ks_static_p_this_stream=ks_p,
        ks_flow_clustered_p_evid013_id=ks_clustered_p_013,
        note="KS=一次性秩检验（013 聚类后 p=0.319 不显著）；Ville 鞅=逐点累积证据+任意时刻误报界 5%。",
    )


def main() -> int:
    inp = load_inputs()
    cal_flows, fit_rows, cal_rows = flow_split(inp)
    a = experiment_a(inp)
    b = experiment_b(inp, cal_flows, fit_rows, cal_rows)
    d = experiment_d()
    s = experiment_synthetic()
    o = experiment_online(inp)
    results = dict(
        meta=dict(
            title="EVID-2026-015 共形回退 v2 同数据对照复算",
            alpha=ALPHA, seed=SEED,
            python=sys.version.split()[0],
            inputs=dict(data_model_form=str(DATA.relative_to(ROOT)),
                        doe=str(DOE.relative_to(ROOT)),
                        yaw_policies=str(YAW_POLICIES.relative_to(ROOT)),
                        baseline_json=str(EVID013_JSON.relative_to(ROOT))),
            data_label="代理（FLORIS GCH/TurbOPark + 风洞代理决策表）；实验 S 为合成示意",
            implementation="纯标准库 conformal_v2.py（接口/公式按 puncc 与 online-cp 上游复刻，未 import puncc/online-cp 本体）",
        ),
        experiment_a_model_form=a,
        experiment_b_surrogate_ridge=b,
        experiment_d_decision=d,
        experiment_s_synthetic=s,
        experiment_o_online_gate=o,
    )
    OUT_JSON.write_text(json.dumps(results, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
                        encoding="utf-8")

    def fmt(ev):
        w = ev["mean_width_kw"]
        return (f"覆盖 {ev['covered']}/{ev['n']}={ev['coverage']:.2f} "
                f"均宽 {'inf' if w is None else format(w, '.0f')} kW")
    print("== A 模型形式区间（GCH vs TP，α=0.1，同 EVID-2026-013 数据/划分）==")
    print(f"   split q={a['q_split_kw']:.1f} kW")
    for m, v in a["methods"].items():
        print(f"   [{m}] ID {fmt(v['id_test'])} | OOD {fmt(v['ood'])}")
    print("== B 岭回归代理（std-lib 复刻，013 宽度 7776 kW 为 sklearn Ridge 口径）==")
    print(f"   fit={b['n_fit']} cal={b['n_cal']} split q={b['q_split_kw']:.1f} kW（宽 {2*b['q_split_kw']:.0f}）")
    for m, v in b["methods"].items():
        print(f"   [{m}] ID {fmt(v['id_test'])} | OOD {fmt(v['ood'])}")
    print(f"   GBR: {b['gbr_status']}")
    print("== D 决策级（33 来流 δ=1.0pp，同 013 实验 D）==")
    for m, v in d["summary"].items():
        print(f"   [{m}] 信任 {v['trust_count']}/{d['n_test_flows']} 假信 {v['false_trust']} "
              f"下界覆盖 {v['lower_bound_coverage']:.2f} 均宽 {v['mean_width_kw']:.2f} pp")
    print("== S 合成异方差（示意）==")
    print(f"   split 覆盖 {s['split']['coverage']:.3f} 均宽 {s['split']['mean_width_kw']:.2f} | "
          f"LACP 覆盖 {s['lacp']['coverage']:.3f} 均宽 {s['lacp']['mean_width_kw']:.2f}")
    print("== O 在线漂移闸门 ==")
    print(f"   Ville(20) 首次告警步={o['first_alarm_step']}（{o['alarm_during']}，"
          f"OOD 段起始后延迟 {o['delay_after_ood_start']} 步）| 静态 KS p={o['ks_static_p_this_stream']:.3f}，"
          f"013 聚类 KS p={o['ks_flow_clustered_p_evid013_id']:.3f}")
    print(f"written: {OUT_JSON.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
