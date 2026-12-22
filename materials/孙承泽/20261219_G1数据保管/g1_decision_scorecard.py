#!/usr/bin/env python3
"""G1 三对盲测的决策记分卡：模型幅值错了，"偏不偏航"的决定对不对？

输入只读：两轮封存预测（开盲前提交）+ 实测均值。规则与阈值沿用开盲前锁定值，不调参。
同时用论文 Table 1 的扭矩/转速不确定度，推出功率增益 g 的仪器误差量级。
只用标准库：python3 g1_decision_scorecard.py
"""
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent
DELTA, EPS = 1.0, 2.0  # pp，开盲前锁定，与 g1_unblind.py 一致
D_Q, D_OMEGA_REL = 0.005, 0.002  # WES 11, 4005 (2026) Table 1，95%：N·m，相对值
RATED_W, RATED_RPM = 46.0, 850.0


def load():
    """返回 {pair: {pred: {模型: ĝ}, g: 实测 pp, P: (WT1@0, WT2@0, WT1@30, WT2@30) W}}。"""
    r1 = json.loads((HERE / "sealed/g1_prediction_sealed.json").read_text(encoding="utf-8"))
    r2 = json.loads((HERE / "sealed_r2/g1_round2_prediction_sealed.json").read_text(encoding="utf-8"))
    pairs = {
        "37/42": dict(
            pred={"主模型": r1["g_hat_pp"], **{k: v["g_hat_pp"] for k, v in r1["alternative_models"].items()}},
            # docs/audits/2026_12_19_g1_37_42.md §一（修复 250 Hz 索引与 NaN 后的复算值）
            g=-2.3015, P=(39.435, 15.144, 28.631, 24.674),
        )
    }
    for key in ("29_34", "52_57"):
        rep = json.loads((HERE / f"unblind_report/G1_R2_开盲报告_{key}.json").read_text(encoding="utf-8-sig"))
        t = rep["P_W"]["per_turbine"]
        tracks = r2["pairs"][key]["tracks"]
        pairs[key.replace("_", "/")] = dict(
            pred={("主模型" if k == r2["primary_track"] else k): v["primary"]["g_hat_pp"] for k, v in tracks.items()},
            g=rep["g_meas_pp"], P=(t["WT1_base"], t["WT2_base"], t["WT1_yaw"], t["WT2_yaw"]),
        )
    return pairs


# 返回 True = 上游偏航 30°，False = 退回对风
RULES = {
    "一律对风": lambda p: False,
    "一律偏航 30°": lambda p: True,
    "只信主模型，说赚就偏 (ĝ>0)": lambda p: p["主模型"] > 0,
    "任一模型说赚就偏 (max ĝ>δ)": lambda p: max(p.values()) > DELTA,
    "分歧超 ε 就退回 (T-HZM-04 H5)": lambda p: max(p.values()) - min(p.values()) <= EPS and min(p.values()) > DELTA,
    "锁定规则：都说赚过死区才偏 (min ĝ>δ)": lambda p: min(p.values()) > DELTA,
}


def score(pairs):
    out = {}
    for name, rule in RULES.items():
        acts = {k: rule(v["pred"]) for k, v in pairs.items()}
        out[name] = dict(
            acts=acts,
            right=sum(acts[k] == (v["g"] > DELTA) for k, v in pairs.items()),
            mean_gain=sum(v["g"] for k, v in pairs.items() if acts[k]) / len(pairs),
        )
    return out


def instrument_pp(P):
    """g 的 95% 仪器误差（pp）：(各次独立, 全部同向最坏, 同一传感器固定偏置)。转速按区域 II 的 P∝Ω³ 换算。"""
    om = [RATED_RPM * 2 * math.pi / 60 * (p / RATED_W) ** (1 / 3) for p in P]
    dP = [math.hypot(w * D_Q, p * D_OMEGA_REL) for w, p in zip(om, P)]
    t0, t30 = P[0] + P[1], P[2] + P[3]
    s0, s30 = 100 * t30 / t0**2, 100 / t0  # |∂g/∂T0|, ∂g/∂T30
    rss = math.hypot(s0 * math.hypot(*dP[:2]), s30 * math.hypot(*dP[2:]))
    worst = s0 * (dP[0] + dP[1]) + s30 * (dP[2] + dP[3])
    offset = math.hypot(*((s30 * om[i + 2] - s0 * om[i]) * D_Q for i in (0, 1)))
    return rss, worst, offset


if __name__ == "__main__":
    pairs = load()
    for k, v in pairs.items():
        i = instrument_pp(v["P"])
        print(f"{k}  实测 {v['g']:+.2f} pp | 预测 " + ", ".join(f"{m} {g:+.2f}" for m, g in v["pred"].items()))
        print(f"       仪器误差 95%：独立 ±{i[0]:.2f}，最坏 ±{i[1]:.2f}，固定偏置 ±{i[2]:.2f} pp（预登记情景 ±2.00）")
    print()
    for name, r in score(pairs).items():
        acts = " ".join(f"{k}:{'30°' if a else '0°'}" for k, a in r["acts"].items())
        print(f"{r['right']}/3 对  平均实得 {r['mean_gain']:+.2f} pp  {acts}  {name}")
