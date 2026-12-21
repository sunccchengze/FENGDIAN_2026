#!/usr/bin/env python3
"""G1 三对合拢程序化汇总（37/42、29/34、52/57）。
标签：代理（分析脚本，不产生测量；输入分别标注 `真实` 实测 与 `代理` 封存预测）。

- 只读：封存 JSON（sealed_r2/g1_round2_prediction_sealed.json）、R2 开盲报告 JSON（unblind_report/）、
  37/42 实测均值（transcribed，见下方常量与审计文档行号）。
- 不打开任何 DATA_test_*.nc；不写入 sealed/ 或 sealed_r2/；不运行开盲脚本。
- 输出：每对的 WT1/WT2/Total（0° 与 +30°）实测与预测、分量残差、ĝ 残差的精确分解、等效 cos^p 指数、
  以及程序化检查（默认 FAIL：仅计算通过才置 true）。

运行：python3 r2_three_pair_summary.py
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent
SEALED = HERE / "sealed_r2" / "g1_round2_prediction_sealed.json"
REPORTS = HERE / "unblind_report"
R2_FILES = {"29_34": REPORTS / "G1_R2_开盲报告_29_34.json", "52_57": REPORTS / "G1_R2_开盲报告_52_57.json"}
SEALED_SHA = "1adf23f33b0b6a4f3fbc89ffaf90caf2a0810ef01e577e1dfe118688c9cd7abd"
YAW_DEG = 30.0

# 37/42 实测（R1）：来自 docs/audits/2026_12_19_g1_37_42.md 第 15–17 行（修复后口径，已转录，四位小数）
M3742 = dict(
    base=dict(WT1_W=39.435, WT2_W=15.144, Total_W=54.560),
    yaw=dict(WT1_W=28.631, WT2_W=24.674, Total_W=53.304),
    g_pub_pp=-2.3015,
)


import sys
sys.path.insert(0, str(HERE.parents[2] / "materials/袁夫达/20261219_G1模型"))
import predict_g1_round2 as LUT  # noqa: E402  只读：Cp/Ct LUT 与偏航因子插值（不运行预测）


def pure_lut_ratio(U_base: float, U_yaw: float):
    """纯 LUT 参照：WT1 偏航/基线功率比 = η_cp(rpm@U_yaw) · P(U_yaw)/P(U_base)（忽略剪切与尾流，二者在两工况相同）。"""
    tab_b, _, _ = LUT._yaw_and_rpm(U_base, 0.0)
    tab_y, _, fac = LUT._yaw_and_rpm(U_yaw, YAW_DEG)
    import numpy as np
    Pb = float(np.interp(U_base, tab_b["us"], tab_b["power_w"]))
    Py = float(np.interp(U_yaw, tab_y["us"], tab_y["power_w"]))
    return fac["eta_cp"] * Py / Pb, fac["eta_cp"], Py / Pb


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def load_sealed():
    return json.loads(SEALED.read_text(encoding="utf-8"))


def pred_for(sealed: dict, pair: str):
    if pair == "37_42":
        r = sealed["reference_37_42_floris_r2"]
        return r["base"], r["yaw"], r["g_hat_pp"]
    pr = sealed["pairs"][pair]["tracks"]["floris_r2"]["primary"]
    return pr["base"], pr["yaw"], pr["g_hat_pp"]


def aux_pred(sealed: dict, pair: str, track: str):
    pr = sealed["pairs"][pair]["tracks"][track]["primary"]
    return pr["base"], pr["yaw"], pr["g_hat_pp"]


def meas_from_json(path: Path):
    r = json.loads(path.read_text(encoding="utf-8-sig"))
    pt = r["P_W"]["per_turbine"]
    base = dict(WT1_W=pt["WT1_base"], WT2_W=pt["WT2_base"], Total_W=r["P_W"]["base_total"])
    yaw = dict(WT1_W=pt["WT1_yaw"], WT2_W=pt["WT2_yaw"], Total_W=r["P_W"]["yaw_total"])
    return base, yaw, r


def gain_pp(b: dict, y: dict) -> float:
    return 100.0 * (y["Total_W"] / b["Total_W"] - 1.0)


def cos_p(ratio: float) -> float:
    return math.log(ratio) / math.log(math.cos(math.radians(YAW_DEG)))


def main() -> int:
    sealed = load_sealed()
    checks: dict[str, tuple[bool, str]] = {}

    def chk(cid, ok, ev):
        checks[cid] = (bool(ok), ev)

    chk("S00", sha256(SEALED) == SEALED_SHA, f"sealed sha {sha256(SEALED)[:16]}…")
    for k, p in R2_FILES.items():
        chk(f"S01-{k}", p.exists(), f"{p.name} exists={p.exists()}")

    pairs = {}
    for pair in ("37_42", "29_34", "52_57"):
        if pair == "37_42":
            mb, my, g_pub = M3742["base"], M3742["yaw"], M3742["g_pub_pp"]
            g_meas_json = None
            verdict = "HOLD（docs/audits/2026_12_19_g1_37_42.md；保管人正式协议裁决）"
        else:
            mb, my, rj = meas_from_json(R2_FILES[pair])
            g_pub = rj["g_meas_pp"]
            g_meas_json = rj
            verdict = rj["verdict"]
        pb, py, ghat = pred_for(sealed, pair)
        g_recalc = gain_pp(mb, my)
        g_meas = g_pub if pair == "37_42" else g_recalc      # 37/42 采用审计文档已发布值（三位小数转录的重算仅作核对）
        pairs[pair] = dict(mb=mb, my=my, pb=pb, py=py, ghat=ghat, g_meas=g_meas, g_pub=g_pub, g_recalc=g_recalc,
                           verdict=verdict, rj=g_meas_json)
        chk(f"S02-{pair}", abs(g_recalc - g_pub) < 1e-3, f"recomputed {g_recalc:+.4f} vs published {g_pub:+.4f}")
        chk(f"S03-{pair}", abs(mb["WT1_W"] + mb["WT2_W"] - mb["Total_W"]) < 0.05
            and abs(my["WT1_W"] + my["WT2_W"] - my["Total_W"]) < 0.05,
            f"sum residual base {mb['WT1_W']+mb['WT2_W']-mb['Total_W']:+.4f} yaw {my['WT1_W']+my['WT2_W']-my['Total_W']:+.4f} W")
        chk(f"S04-{pair}", abs(pb["WT1_W"] + pb["WT2_W"] - pb["Total_W"]) < 1e-6
            and abs(py["WT1_W"] + py["WT2_W"] - py["Total_W"]) < 1e-6,
            "sealed predicted totals = sum of turbines")
        ghat_check = 100.0 * (py["Total_W"] / pb["Total_W"] - 1.0)
        chk(f"S05-{pair}", abs(ghat_check - ghat) < 1e-4, f"ĝ recomputed {ghat_check:+.6f} vs sealed {ghat:+.6f}")

    # 输出 A：功率对齐表
    print("=" * 110)
    print("G1 三对合拢程序化汇总  四标签：真实（实测） / 代理（封存预测）")
    print("=" * 110)
    print("\nA. 功率（W）：实测 vs 封存预测（floris_r2 主轨道）；残差 = 实测 − 预测")
    hdr = f"{'pair':7s}{'case':6s}{'WT1 meas':>10s}{'WT1 pred':>10s}{'ΔWT1':>9s}{'WT2 meas':>10s}{'WT2 pred':>10s}{'ΔWT2':>9s}{'Tot meas':>10s}{'Tot pred':>10s}{'ΔTot':>9s}"
    print(hdr)
    for pair in ("37_42", "29_34", "52_57"):
        d = pairs[pair]
        for case, m, p in (("0°", d["mb"], d["pb"]), ("+30°", d["my"], d["py"])):
            print(f"{pair:7s}{case:6s}{m['WT1_W']:10.3f}{p['WT1_W']:10.3f}{m['WT1_W']-p['WT1_W']:+9.3f}"
                  f"{m['WT2_W']:10.3f}{p['WT2_W']:10.3f}{m['WT2_W']-p['WT2_W']:+9.3f}"
                  f"{m['Total_W']:10.3f}{p['Total_W']:10.3f}{m['Total_W']-p['Total_W']:+9.3f}")

    print("\nB. 净总功率增益 g（pp）与 ĝ 残差")
    print(f"{'pair':7s}{'g_meas':>10s}{'ĝ(pred)':>10s}{'g−ĝ':>10s}{'|g−ĝ|':>9s}{'ε=2.0':>8s}  裁决（协议，主轨道）")
    for pair in ("37_42", "29_34", "52_57"):
        d = pairs[pair]
        r = d["g_meas"] - d["ghat"]
        print(f"{pair:7s}{d['g_meas']:+10.4f}{d['ghat']:+10.4f}{r:+10.4f}{abs(r):9.4f}{'ok' if abs(r)<=2 else 'OVER':>8s}  {d['verdict']}")

    print("\nC. ĝ 残差精确分解（pp，正 = 实测高于预测）：Δg = Σ(WT1 偏航) + Σ(WT2 偏航) + Σ(WT1 基线分母) + Σ(WT2 基线分母)")
    print(f"{'pair':7s}{'WT1 yaw':>10s}{'WT2 yaw':>10s}{'WT1 base':>10s}{'WT2 base':>10s}{'剔除 yaw':>10s}{'剔除 base':>10s}{'合计':>10s}{'直接残差':>10s}{'分解误差':>10s}")
    decomp_all = {}
    for pair in ("37_42", "29_34", "52_57"):
        d = pairs[pair]
        mb, my, pb, py = d["mb"], d["my"], d["pb"], d["py"]
        Bm, Bp, Yp = mb["Total_W"], pb["Total_W"], py["Total_W"]
        # 配对剔除残差：Total − (WT1+WT2)，仅实测侧存在（预测侧逐机之和精确）
        u_b = mb["Total_W"] - mb["WT1_W"] - mb["WT2_W"]
        u_y = my["Total_W"] - my["WT1_W"] - my["WT2_W"]
        t = dict(
            WT1_yaw=100.0 * (my["WT1_W"] - py["WT1_W"]) / Bm,
            WT2_yaw=100.0 * (my["WT2_W"] - py["WT2_W"]) / Bm,
            unpaired_yaw=100.0 * u_y / Bm,
            WT1_base=-100.0 * Yp * (mb["WT1_W"] - pb["WT1_W"]) / (Bm * Bp),
            WT2_base=-100.0 * Yp * (mb["WT2_W"] - pb["WT2_W"]) / (Bm * Bp),
            unpaired_base=-100.0 * Yp * u_b / (Bm * Bp),
        )
        tot = sum(t.values())
        direct = d["g_recalc"] - d["ghat"]          # 分解基于 Total 重算值；已发布值舍入差单列于 B 表
        decomp_all[pair] = t
        print(f"{pair:7s}{t['WT1_yaw']:+10.4f}{t['WT2_yaw']:+10.4f}{t['WT1_base']:+10.4f}{t['WT2_base']:+10.4f}"
              f"{t['unpaired_yaw']:+10.4f}{t['unpaired_base']:+10.4f}{tot:+10.4f}{direct:+10.4f}{tot-direct:+10.2e}")
        chk(f"S06-{pair}", abs(tot - direct) < 1e-6,
            f"分解和 {tot:+.9f} vs 直接残差 {direct:+.9f}（容差 1e-6 pp：封存参考块 Total 与逐机和的浮点差 ≈3.6e-9 W）")
        d["decomp"] = t

    print("\nD. 等效偏航损失指数（WT1 为偏航机）：P1(+30°)/P1(0°) = cos^p(30°)，p = ln(ratio)/ln(cos30°)")
    print(f"{'pair':7s}{'meas ratio':>12s}{'meas p':>9s}{'pred ratio':>12s}{'pred p':>9s}{'Δp':>9s}")
    for pair in ("37_42", "29_34", "52_57"):
        d = pairs[pair]
        rm = d["my"]["WT1_W"] / d["mb"]["WT1_W"]
        rp = d["py"]["WT1_W"] / d["pb"]["WT1_W"]
        pm, pp_ = cos_p(rm), cos_p(rp)
        d["p_meas"], d["p_pred"] = pm, pp_
        print(f"{pair:7s}{rm:12.5f}{pm:9.3f}{rp:12.5f}{pp_:9.3f}{pm-pp_:+9.3f}")

    print("\nD2. 偏航损失指数的来源检查：纯 LUT 参照 η_cp·P(U_偏航)/P(U_基准)（忽略剪切/尾流）")
    print(f"{'pair':7s}{'U基准':>7s}{'U偏航':>7s}{'η_cp':>9s}{'风速比':>9s}{'纯LUT比':>10s}{'预测比':>9s}{'实测比':>9s}{'实测−纯LUT':>12s}")
    for pair, (Ub, Uy) in (("37_42", (5.73, 5.73)), ("29_34", (5.77, 5.76)), ("52_57", (5.74, 5.76))):
        if pair == "37_42":
            Uy = 5.73   # 假设：封存参考块只记录 base_U_ms=5.73，未记录偏航工况风速；此处假设偏航=基准（见审计文档 §5）
        lut_ratio, eta, wind = pure_lut_ratio(Ub, Uy)
        d = pairs[pair]
        rm = d["my"]["WT1_W"] / d["mb"]["WT1_W"]
        rp = d["py"]["WT1_W"] / d["pb"]["WT1_W"]
        d["lut_ratio"], d["eta"], d["wind_ratio"] = lut_ratio, eta, wind
        print(f"{pair:7s}{Ub:7.2f}{Uy:7.2f}{eta:9.5f}{wind:9.5f}{lut_ratio:10.5f}{rp:9.5f}{rm:9.5f}{rm-lut_ratio:+12.5f}")

    print("\nE. 辅助轨道（信息列示，不参与裁决；决策 (b)）：g 与 ĝ − g_meas（pp）")
    for pair in ("29_34", "52_57"):
        d = pairs[pair]
        for track in ("pywake_explicit_ti", "pywake_fixed_ti01"):
            pb, py, gh = aux_pred(sealed, pair, track)
            gm = d["g_meas"]
            print(f"  {pair} {track:20s} ĝ={gh:+.4f}  ĝ−g_meas={gh-gm:+.4f}")

    # 检查
    chk("S07-29_34", abs(pairs["29_34"]["ghat"] - 13.4233) < 1e-4 and pairs["29_34"]["verdict"].startswith("NO-GO"),
        "ĝ=+13.4233 and verdict NO-GO（JSON）")
    chk("S08-52_57", pairs["52_57"]["verdict"].startswith("HOLD"), "verdict HOLD（JSON）")
    chk("S09-37_42", abs(pairs["37_42"]["g_meas"] - (-2.3015)) < 1e-3, f"g_meas {pairs['37_42']['g_meas']:+.4f}（审计文档 −2.3015）")
    chk("S10-37_42", abs(pairs["37_42"]["ghat"] - (-0.948251)) < 1e-6, "ĝ R1 reproduction −0.948251（sealed reference）")
    print("\nF. 程序化检查（默认 FAIL；仅计算通过才为 true）")
    n = 0
    for cid in sorted(checks):
        ok, ev = checks[cid]
        n += ok
        print(f"  [{'x' if ok else ' '}] {cid:10s} {ev}")
    print(f"  通过 {n} / {len(checks)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
