#!/usr/bin/env python3
"""模型形式战役（2026-12-17 晚 · skill-commander 调度 · 开源替代推进）。

三模型：FLORIS-GCH（低保真先验）× FLORIS-TurbOPark（高保真代理）× py_wake
Bastankhah2016（独立代码交叉验证）。执行 108 工况 DOE、偏航四策略对比、
导出多保真 npy 数据包（按流场分组划分；〔R2〕108 工况=19/5/9 独立来流，三轨口径见 T-LJF-01）。

⚠️ 标签纪律：全部输出为【代理】级——**不是 RANS、不构成物理验证**；
RANS 层仍待 Fluent（验收清单第 1 条），本战役只证明"架构端到端可跑、
数字可产生"，高保真流未来由 RANS 数据原位替换。

用法：
    mf_campaign.py cross    # 三模型 0° 偏航 5 风速交叉验证 → cross_model.csv
    mf_campaign.py doe      # 108 工况 × GCH+TurbOPark(+py_wake 尝试) → model_form_doe.csv
    mf_campaign.py yawopt   # 贪心/GCH表/TP表(oracle)/代理 四策略 → yaw_policies.csv
    mf_campaign.py export   # 导出 npy 数据包 + 归一化参数 + 实测 rho
    mf_campaign.py sameswitch  # R1·T-YFD-01 GCH 同开关对照（新产物，不动钉死 CSV）
"""
from __future__ import annotations

import argparse
import csv
import importlib.util
import json
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
DOE = ROOT / "materials/袁夫达/20261217_DOE采样与零泄漏划分/doe_cases.csv"
OUTD = ROOT / "docs/research/oracle"
X3 = np.array([0.0, 378.0, 756.0])
Y3 = np.zeros(3)
WS5 = [7.0, 8.0, 8.5, 9.0, 10.0]
# 归一化（导出用，写进 norm_params.json）
NORM = dict(ws=(9.0, 3.0), wd=(270.0, 30.0), ti=(0.10, 0.06), yaw=(0.0, 30.0))
HARNESS = ROOT / "materials/厉今飞/20261217_多保真训练基线/train_multifidelity.py"
DATADIR = ROOT / "materials/厉今飞/20261217_多保真训练基线/data_model_form"


def make(vel: str, sameswitch: bool = False):
    """构造三机模型。

    sameswitch=True（R1·T-YFD-01 同开关对照）：把 GCH 的二级偏转/横流速度/
    偏航附加恢复三开关也关掉，与 TurbOPark 可用开关集一致——消除
    “切模型时开关不一致”混杂（R-3 缺口）。默认 False = 论文口径（GCH 三开关开）。
    """
    from floris import FlorisModel

    m = FlorisModel("defaults")
    d = m.core.as_dict()
    d["wake"]["model_strings"]["velocity_model"] = vel
    if vel != "gauss" or sameswitch:
        # TurbOPark/Jensen 求解器不支持二级偏转/横流速度/偏航附加恢复
        # （solver.py 显式 NotImplementedError）；GCH 默认保持开=论文口径。
        d["wake"]["enable_secondary_steering"] = False
        d["wake"]["enable_transverse_velocities"] = False
        d["wake"]["enable_yaw_added_recovery"] = False
    m = FlorisModel(d)
    m.set(layout_x=X3, layout_y=Y3)
    return m


def ev(m, ws, wd, ti, yaw):
    """批量评估：返回 (farm_power[n], turbine_power[n,3], 秒/条件)。"""
    ws = np.asarray(ws, float)
    yaw = np.asarray(yaw, float).reshape(len(ws), 3)
    m.set(
        wind_speeds=list(ws),
        wind_directions=list(wd),
        turbulence_intensities=list(ti),
        yaw_angles=yaw,
    )
    t0 = time.perf_counter()
    try:
        m.run_aggregate()
    except AttributeError:
        m.run()
    dt = (time.perf_counter() - t0) / max(len(ws), 1)
    pf = np.asarray(m.get_farm_power(), float).ravel()
    pt = np.asarray(m.get_turbine_powers(), float).reshape(len(ws), 3)
    return pf, pt, dt


def read_doe():
    rows = list(csv.DictReader(open(DOE, encoding="utf-8-sig")))
    g = lambda k, r: float(r[k])
    ws = np.array([g("ambient_wind_speed_m_s", r) for r in rows])
    wd = np.array([g("ambient_wind_direction_deg", r) for r in rows])
    ti = np.array([g("turbulence_intensity", r) for r in rows])
    yaw = np.array([[g(f"yaw{i}_deg", r) for i in (1, 2, 3)] for r in rows])
    meta = dict(
        case_id=[r["case_id"] for r in rows],
        flow_group=[r["flow_group_id"] for r in rows],
        split=[r["split"] for r in rows],
        is_ood=np.array([int(r["is_ood"]) for r in rows]),
    )
    return ws, wd, ti, yaw, meta


def curves_from(m):
    td = m.core.farm.turbine_definitions[0]["power_thrust_table"]
    # FLORIS 4.6 表键：wind_speed / power / thrust_coefficient
    ws = np.asarray(td["wind_speed"], float)
    pw = np.asarray(td["power"], float)
    ct = np.asarray(td["thrust_coefficient"], float)
    d = m.core.farm.turbine_definitions[0]
    return ws, pw, ct, float(d["rotor_diameter"]), float(d["hub_height"])


def pywake_wf():
    """py_wake 独立模型：NREL5MW 表（取自 FLORIS 机组定义）+
    Bastankhah & Porté-Agel 2014 文献实现（k=0.04 常数，文档注明）+
    Jimenez 尾流偏转（yaw/tilt 必须显式传入，含 0）。
    返回 (wf, 输入工厂)：调用方统一传 yaw/tilt 形状 (n_turbines, n_cases)。
    """
    from py_wake.deflection_models import JimenezWakeDeflection
    from py_wake.literature.gaussian_models import Bastankhah_PorteAgel_2014
    from py_wake.site import UniformSite
    from py_wake.wind_turbines import WindTurbine
    from py_wake.wind_turbines.power_ct_functions import PowerCtTabular

    ws_c, pw_c, ct_c, dia, hub = curves_from(make("gauss"))
    # FLORIS power_thrust_table 功率单位为 kW（表 max=5000）
    wt = WindTurbine(name="nrel_5MW", diameter=dia, hub_height=hub,
                     powerCtFunction=PowerCtTabular(ws=ws_c, power=pw_c,
                                                    power_unit="kW", ct=ct_c))
    wf = Bastankhah_PorteAgel_2014(site=UniformSite(p_wd=[1.0], ti=0.1, ws=[9.0]),
                                   windTurbines=wt, k=0.04,
                                   deflectionModel=JimenezWakeDeflection())
    return wf


# ---------------- cross ----------------
def cmd_cross(_):
    out = []
    res = {}
    for vel, name in [("gauss", "FLORIS-GCH"), ("turbopark", "FLORIS-TurbOPark"),
                      ("jensen", "FLORIS-Jensen")]:
        m = make(vel)
        pf, pt, dt = ev(m, WS5, [270.0] * 5, [0.10] * 5, np.zeros((5, 3)))
        res[name] = pf
        for i, w in enumerate(WS5):
            out.append(dict(model=name, ws=w, P1=pt[i, 0], P2=pt[i, 1], P3=pt[i, 2],
                            Pfarm=pf[i], P2P1=pt[i, 1] / pt[i, 0], s_per_case=dt))
    # py_wake 交叉（独立代码）
    pw_skip = None
    try:
        wf = pywake_wf()
        z = np.zeros((3, len(WS5)))
        r = wf(x=X3, y=Y3, wd=[270.0] * 5, ws=WS5, time=True, yaw=z, tilt=z)
        # r.Power 维度 (n_turbines, n_cases)
        pf = np.asarray(r.Power, float).sum(axis=0)
        res["py_wake-BP2014"] = pf
        for i, w in enumerate(WS5):
            out.append(dict(model="py_wake-BP2014", ws=w, P1=np.nan, P2=np.nan, P3=np.nan,
                            Pfarm=pf[i], P2P1=np.nan, s_per_case=np.nan))
    except Exception as e:  # noqa: BLE001
        pw_skip = f"{type(e).__name__}: {e}"
    # 汇总打印（相对 GCH 的偏差）
    print("== cross-model @ 9 m/s (TI 10%, 0 yaw) ==")
    g = res.get("FLORIS-GCH")
    for k, v in res.items():
        d = (v[3] / g[3] - 1) * 100 if g is not None else np.nan
        print(f"  {k:20s} Pfarm={v[3]/1e3:9.1f} kW   vs GCH {d:+6.2f}%")
    if pw_skip:
        print("  py_wake SKIP:", pw_skip[:200])
    p = OUTD / "cross_model.csv"
    with open(p, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0].keys()))
        w.writeheader(); w.writerows(out)
    print("wrote", p)
    return 0


# ---------------- doe ----------------
def cmd_doe(_):
    ws, wd, ti, yaw, meta = read_doe()
    n = len(ws)
    cols = dict(meta)
    t = {}
    for vel, key in [("gauss", "gch"), ("turbopark", "tp")]:
        pf, pt, dt = ev(make(vel), ws, wd, ti, yaw)
        cols[f"pf_{key}"] = pf
        for j in range(3):
            cols[f"p{j+1}_{key}"] = pt[:, j]
        t[key] = dt
        print(f"{key}: {n} cases in {dt*n:.1f} s ({dt*1e3:.1f} ms/case)")
    # py_wake 逐工况（带偏航；API 不支持则如实跳过）
    try:
        wf = pywake_wf()
        r = wf(x=X3, y=Y3, wd=list(wd), ws=list(ws), time=True,
               yaw=yaw.T, tilt=np.zeros_like(yaw.T))
        cols["pf_pywake"] = np.asarray(r.Power, float).sum(axis=0)
        print("py_wake per-case: OK")
    except Exception as e:  # noqa: BLE001
        print(f"py_wake per-case SKIPPED (如实): {type(e).__name__}: {str(e)[:160]}")
    # rho：亚毫秒级墙钟噪声大 → 同批 108 工况各计时 3 次取最小
    tt = {}
    for key, vel in [("gch", "gauss"), ("tp", "turbopark")]:
        m = make(vel)
        best = np.inf
        for _ in range(3):
            _, _, dt = ev(m, ws, wd, ti, yaw)
            best = min(best, dt)
        tt[key] = best
    rho = tt["tp"] / tt["gch"]
    print(f"实测 rho = t_TP/t_GCH = {rho:.3f} (3 次取最小)")
    keys = ["case_id", "flow_group_id", "split", "is_ood"] if False else None
    header = ["case_id", "flow_group", "split", "is_ood", "ws", "wd", "ti",
              "yaw1", "yaw2", "yaw3"] + [k for k in cols if k.startswith(("pf_", "p1_", "p2_", "p3_", "pf_pywake"))]
    p = OUTD / "model_form_doe.csv"
    with open(p, "w", newline="") as f:
        w = csv.writer(f); w.writerow(header)
        for i in range(n):
            row = [meta["case_id"][i], meta["flow_group"][i], meta["split"][i],
                   int(meta["is_ood"][i]), ws[i], wd[i], ti[i], *yaw[i]]
            row += [cols[k][i] for k in header if k.startswith(("pf_", "p1_", "p2_", "p3_", "pf_pywake"))]
            w.writerow(row)
    print("wrote", p, "| rho =", round(rho, 3))
    (OUTD / "model_form_rho.json").write_text(json.dumps(
        dict(rho=float(rho), t_gch_s=float(tt["gch"]), t_tp_s=float(tt["tp"]),
             note="实测每条件墙钟，3 次取最小；亚毫秒量级，仅供代理层 break-even"), indent=1))
    return 0


# ---------------- yawopt ----------------
def load_harness():
    spec = importlib.util.spec_from_file_location("tmf", HARNESS)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def norm_x(x_raw):
    out = np.empty_like(x_raw, dtype=float)
    out[:, 0] = (x_raw[:, 0] - NORM["ws"][0]) / NORM["ws"][1]
    out[:, 1] = (x_raw[:, 1] - NORM["wd"][0]) / NORM["wd"][1]
    out[:, 2] = (x_raw[:, 2] - NORM["ti"][0]) / NORM["ti"][1]
    out[:, 3:] = x_raw[:, 3:] / NORM["yaw"][1]
    return out


def grid_opt(pred_fn, starts_stage1=True):
    """粗网格 ±30 step10 (7^3) + 精修 step5 (5^3)，返回最优 yaw。"""
    g1 = np.arange(-30, 31, 10.0)
    c1 = np.array(np.meshgrid(g1, g1, g1)).reshape(3, -1).T          # 343
    best, bv = c1[0], -np.inf
    for yaw in c1:
        v = pred_fn(yaw)
        if v > bv:
            bv, best = v, yaw
    c2 = best + np.array(np.meshgrid(*[np.arange(-5, 6, 5.0)] * 3)).reshape(3, -1).T
    c2 = np.clip(c2, -30, 30)
    for yaw in c2:
        v = pred_fn(yaw)
        if v > bv:
            bv, best = v, yaw
    return best, bv


def cmd_yawopt(_):
    ws, wd, ti, yaw0, meta = read_doe()
    cols = ["ws", "wd", "ti", "yaw1", "yaw2", "yaw3"]
    x_raw = np.c_[ws, wd, ti, yaw0]
    # 唯一流场（用首个出现的 case 代表）
    flows, idx = [], []
    seen = set()
    for i in range(len(ws)):
        k = (round(ws[i], 6), round(wd[i], 6), round(ti[i], 6))
        if k not in seen:
            seen.add(k); flows.append(k); idx.append(i)
    flows = np.array(flows)
    nf = len(flows)
    print(f"unique flows: {nf}")
    gch, tp = make("gauss"), make("turbopark")

    def eval_batch(model, yaws, sel=None):   # yaws (n_sel,3)；sel 缺省=全部 flows
        f = flows if sel is None else flows[sel]
        pf, _, _ = ev(model, f[:, 0], f[:, 1], f[:, 2], yaws)
        return pf

    pol = {}
    pol["greedy"] = np.zeros((nf, 3))
    # 表最优：批量网格搜索（每阶段一次批量 set）
    def table_opt(model):
        g1 = np.arange(-30, 31, 10.0)
        c1 = np.array(np.meshgrid(g1, g1, g1)).reshape(3, -1).T       # 343
        best = np.zeros((nf, 3)); bv = np.full(nf, -np.inf)
        for yaw in c1:
            y = np.tile(yaw, (nf, 1))
            pf = eval_batch(model, y)
            m = pf > bv
            bv[m] = pf[m]; best[m] = yaw
        g2 = np.arange(-5, 6, 5.0)
        c2 = np.array(np.meshgrid(g2, g2, g2)).reshape(3, -1).T       # 125
        for yaw in c2:
            y = np.clip(best + yaw, -30, 30)
            pf = eval_batch(model, y)
            m = pf > bv
            bv[m] = pf[m]; best[m] = y[m]
        return best, bv
    t0 = time.perf_counter()
    pol["table_GCH"], _ = table_opt(gch)
    pol["table_TP"], _ = table_opt(tp)
    print(f"table opts in {time.perf_counter()-t0:.1f}s")
    # 代理策略：PG-MFS-lite（harness 同款 _fit_model + 仿射校准，seed 11，
    # train 掩码；MODEL=gbr 与实跑口径一致）
    mod = load_harness()
    mod.MODEL = "gbr"
    tr = np.array([s == "train" for s in meta["split"]])
    x_tr = norm_x(x_raw[tr])
    pf_tp, _, _ = ev(tp, ws, wd, ti, yaw0)
    y_tr = pf_tp[tr]
    lo_ok = (DATADIR / "x_lo.npy").exists()
    if lo_ok:
        x_lo = np.load(DATADIR / "x_lo.npy"); y_lo = np.load(DATADIR / "y_lo.npy")
        f_lo = mod._fit_model(x_lo, y_lo, 11, "lo")
        lo_b = f_lo(x_tr)
        A = np.column_stack((np.ones(len(lo_b)), lo_b))
        a_c, b_c = np.linalg.lstsq(A, y_tr, rcond=None)[0]
        resid = y_tr - (a_c + b_c * lo_b)
        f_res = mod._fit_model(x_tr, resid, 11, "hi")

        def pred(xn):
            return a_c + b_c * f_lo(xn) + f_res(xn)
    else:
        f_u = mod._fit_model(x_tr, y_tr, 11, "hi")

        def pred(xn):
            return f_u(xn)
    best_s = np.zeros((nf, 3))
    for i in range(nf):
        base = flows[i]

        def obj(yawv, i=i, base=base):
            xr = np.array([[base[0], base[1], base[2], *yawv]])
            return float(pred(norm_x(xr))[0])
        b, _ = grid_opt(obj)
        best_s[i] = b
    pol["surrogate"] = best_s
    # 全策略 × 双真值 批量评估
    rows, summary = [], {}
    for pname, yaws in pol.items():
        for tname, model in [("GCH", gch), ("TP", tp)]:
            pf = eval_batch(model, yaws)
            summary[f"{pname}|{tname}"] = dict(mean=float(pf.mean()), gain_vs_greedy=None)
            for i in range(nf):
                rows.append(dict(flow=i, ws=flows[i, 0], wd=flows[i, 1], ti=flows[i, 2],
                                 policy=pname, truth=tname,
                                 yaw1=yaws[i, 0], yaw2=yaws[i, 1], yaw3=yaws[i, 2],
                                 pfarm=pf[i]))
    for tname in ("GCH", "TP"):
        g0 = summary[f"greedy|{tname}"]["mean"]
        orc = summary[f"table_{tname}|{tname}"]["mean"]   # oracle = 该真值自己的表最优
        for pname in pol:
            s = summary[f"{pname}|{tname}"]
            s["gain_vs_greedy"] = (s["mean"] / g0 - 1) * 100
            s["regret_vs_oracle"] = (s["mean"] / orc - 1) * 100
    print(json.dumps(summary, indent=1))
    # 按 split 分解（代理策略的诚实口径：其拟合只见 train 流场）
    sp = {}
    flow_split = []
    seen2 = set()
    for i in range(len(ws)):
        k = (round(ws[i], 6), round(wd[i], 6), round(ti[i], 6))
        if k not in seen2:
            seen2.add(k); flow_split.append(meta["split"][i])
    for si, sname in enumerate(["train", "test", "ood"]):
        sel = [j for j, s in enumerate(flow_split) if s == sname]
        if not sel:
            continue
        for pname, yaws in pol.items():
            for tname, model in [("GCH", gch), ("TP", tp)]:
                pf = eval_batch(model, yaws[sel], sel)
                g0 = eval_batch(model, np.zeros((len(sel), 3)), sel)
                key = f"{pname}|{tname}|{sname}"
                sp[key] = dict(n_flows=len(sel),
                               gain_vs_greedy=float((pf.mean() / g0.mean() - 1) * 100))
    print("per-split:", json.dumps(sp, indent=1))
    (OUTD / "yaw_summary_split.json").write_text(json.dumps(sp, indent=1))
    p = OUTD / "yaw_policies.csv"
    with open(p, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader(); w.writerows(rows)
    (OUTD / "yaw_summary.json").write_text(json.dumps(summary, indent=1))
    print("wrote", p)
    return 0


# ---------------- sameswitch (R1 · T-YFD-01) ----------------
def cmd_sameswitch(_):
    """GCH 同开关对照（R-3 缺口修复）：108 工况 × {GCH默认, GCH同开关, TurbOPark}
    + 9 m/s 锚点四模型交叉（含 py_wake Jimenez 经验证偏转交叉）。

    产物（**不触碰哈希钉死的 model_form_doe.csv / yaw_policies.csv**）：
      oracle/model_form_doe_sameswitch.csv、oracle/sameswitch_summary.json
    """
    ws, wd, ti, yaw, meta = read_doe()
    n = len(ws)
    cols = dict(meta)
    cfgs = [("gauss", False, "gch_default"),
            ("gauss", True, "gch_sameswitch"),
            ("turbopark", False, "tp")]
    t = {}
    for vel, ss, key in cfgs:
        pf, pt, dt = ev(make(vel, sameswitch=ss), ws, wd, ti, yaw)
        cols[f"pf_{key}"] = pf
        for j in range(3):
            cols[f"p{j+1}_{key}"] = pt[:, j]
        t[key] = dt
        print(f"{key}: {n} cases, {dt*1e3:.1f} ms/case")
    # 逐工况配对差（开关效应 = gch_default − gch_sameswitch；模型效应 = tp − gch_default）
    sw = (cols["pf_gch_default"] / cols["pf_gch_sameswitch"] - 1) * 100
    mf = (cols["pf_tp"] / cols["pf_gch_default"] - 1) * 100
    mf_ss = (cols["pf_tp"] / cols["pf_gch_sameswitch"] - 1) * 100
    print(f"开关效应 (GCH默认 vs 同开关): mean {sw.mean():+.3f}%  max|·| {abs(sw).max():.3f}%")
    print(f"模型效应 (TP vs GCH默认)   : mean {mf.mean():+.3f}%  max|·| {abs(mf).max():.3f}%")
    print(f"模型效应 (TP vs GCH同开关) : mean {mf_ss.mean():+.3f}%  max|·| {abs(mf_ss).max():.3f}%")
    # 9 m/s 锚点交叉（0 yaw）+ 偏航交叉（yaw1=15°，经验证偏转模型对照）
    anchors = []
    for label, (vel, ss), yaws in [
            ("gch_default", ("gauss", False), np.zeros((1, 3))),
            ("gch_sameswitch", ("gauss", True), np.zeros((1, 3))),
            ("tp", ("turbopark", False), np.zeros((1, 3)))]:
        pf, _, _ = ev(make(vel, sameswitch=ss), [9.0], [270.0], [0.10], yaws)
        anchors.append(dict(model=label, yaw="0", pfarm=float(pf[0])))
    # 偏航 15°（WT1）锚点：GCH 默认 / GCH 同开关 / TP / py_wake Jimenez
    y15 = np.array([[15.0, 0.0, 0.0]])
    for label, (vel, ss) in [("gch_default", ("gauss", False)),
                             ("gch_sameswitch", ("gauss", True)),
                             ("tp", ("turbopark", False))]:
        pf, _, _ = ev(make(vel, sameswitch=ss), [9.0], [270.0], [0.10], y15)
        anchors.append(dict(model=label, yaw="15", pfarm=float(pf[0])))
    try:
        wf = pywake_wf()
        z = np.zeros((3, 1))
        r = wf(x=X3, y=Y3, wd=[270.0], ws=[9.0], time=True,
               yaw=np.array([[15.0], [0.0], [0.0]]), tilt=z)
        anchors.append(dict(model="pywake_BP2014_Jimenez", yaw="15",
                            pfarm=float(np.asarray(r.Power, float).sum())))
        r0 = wf(x=X3, y=Y3, wd=[270.0], ws=[9.0], time=True, yaw=z, tilt=z)
        anchors.append(dict(model="pywake_BP2014_Jimenez", yaw="0",
                            pfarm=float(np.asarray(r0.Power, float).sum())))
    except Exception as e:  # noqa: BLE001
        print("py_wake anchor SKIPPED:", type(e).__name__, str(e)[:160])
    print("anchors:", json.dumps(anchors, indent=1))
    # 写 CSV（新文件）
    header = ["case_id", "flow_group", "split", "is_ood", "ws", "wd", "ti",
              "yaw1", "yaw2", "yaw3"] + [k for k in cols if k.startswith(("pf_", "p1_", "p2_", "p3_"))]
    out = OUTD / "model_form_doe_sameswitch.csv"
    with open(out, "w", newline="") as f:
        w = csv.writer(f); w.writerow(header)
        for i in range(n):
            row = [meta["case_id"][i], meta["flow_group"][i], meta["split"][i],
                   int(meta["is_ood"][i]), ws[i], wd[i], ti[i], *yaw[i]]
            row += [cols[k][i] for k in header if k.startswith(("pf_", "p1_", "p2_", "p3_"))]
            w.writerow(row)
    summary = dict(
        n_cases=n,
        switch_effect_pct=dict(mean=float(sw.mean()), max_abs=float(abs(sw).max())),
        model_effect_tp_vs_gch_default_pct=dict(mean=float(mf.mean()), max_abs=float(abs(mf).max())),
        model_effect_tp_vs_gch_sameswitch_pct=dict(mean=float(mf_ss.mean()), max_abs=float(abs(mf_ss).max())),
        anchors=anchors,
        s_per_case=t,  # 秒/例（dt=Δt/n；勿再写 ms_per_case——键名须与单位一致）
        note=("R1 T-YFD-01 同开关对照：GCH同开关=关二级偏转/横流/偏航附加恢复，"
              "与 TurbOPark 可用开关集一致；代理层口径，非 RANS"))
    (OUTD / "sameswitch_summary.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False))
    print("wrote", out, "and sameswitch_summary.json")
    return 0


# ---------------- export ----------------
def cmd_export(_):
    ws, wd, ti, yaw, meta = read_doe()
    x_raw = np.c_[ws, wd, ti, yaw]
    n = len(ws)
    # hi = TP on 108
    pf_tp, _, t_tp = ev(make("turbopark"), ws, wd, ti, yaw)
    # lo = GCH on 108 + 432 额外均匀样本
    rng = np.random.default_rng(20261217)
    ext = np.c_[rng.uniform(6, 12, 432), rng.uniform(240, 300, 432),
                rng.uniform(0.04, 0.16, 432),
                rng.uniform(-30, 30, 432), rng.uniform(-30, 30, 432),
                rng.uniform(-30, 30, 432)]
    x_lo_raw = np.vstack([x_raw, ext])
    pf_lo_ext, _, t_lo = ev(make("gauss"), ext[:, 0], ext[:, 1], ext[:, 2], ext[:, 3:])
    pf_lo, _, _ = ev(make("gauss"), ws, wd, ti, yaw)
    y_lo = np.concatenate([pf_lo, pf_lo_ext])
    mask = np.array([s == "train" for s in meta["split"]])
    ood = meta["is_ood"] == 1
    DATADIR.mkdir(exist_ok=True)
    np.save(DATADIR / "x_hi.npy", norm_x(x_raw))
    np.save(DATADIR / "y_hi.npy", pf_tp)
    np.save(DATADIR / "x_lo.npy", norm_x(x_lo_raw))
    np.save(DATADIR / "y_lo.npy", y_lo)
    np.save(DATADIR / "x_ood.npy", norm_x(x_raw[ood]))
    np.save(DATADIR / "y_ood.npy", pf_tp[ood])
    np.save(DATADIR / "split_train.npy", mask)
    np.save(DATADIR / "is_ood_hi.npy", ood)
    # rho 单源：优先用 doe 的 3 次取最小测量（model_form_rho.json）
    _rp = OUTD / "model_form_rho.json"
    rho = float(json.loads(_rp.read_text())["rho"]) if _rp.exists() else float(t_tp / t_lo)
    (DATADIR / "rho.json").write_text(json.dumps(dict(rho=rho, t_tp=float(t_tp),
                                                      t_gch=float(t_lo),
                                                      source=str(_rp) if _rp.exists() else "export 自测"), indent=1))
    (DATADIR / "norm_params.json").write_text(json.dumps(NORM, indent=1))
    print(f"exported {DATADIR}: hi={n} lo={len(y_lo)} ood={ood.sum()} train={mask.sum()} rho={rho:.3f}")
    return 0


# ---------------- hi 子采样（MF 经典卖点曲线） ----------------
def cmd_hiablate(_):
    """固定 ID test（20 条），hi 训练子集 N ∈ {10,20,40,76} × 5 种子。

    与 run_one 口径差异（如实注明）：无 bootstrap 重采样，直接子集拟合；
    lo 全量 540 不变。目的：展示 hi 稀缺时多保真优势增大。
    """
    mod = load_harness()
    data = mod.load_real(str(DATADIR))
    x_hi, y_hi = data["x_hi"], data["y_hi"]
    tr_all = np.where(data["split_train"])[0]
    ood = data["is_ood_hi"]
    te = (~ood) & (~data["split_train"])          # 固定 ID test 20 条
    x_te, y_te = x_hi[te], y_hi[te]
    x_lo, y_lo = data["x_lo"], data["y_lo"]
    rows = []
    for model in ("ridge", "gbr"):
        mod.MODEL = model
        for N in (10, 20, 40, 76):
            for seed in (11, 22, 33, 44, 55):
                rng = np.random.default_rng(seed)
                keep = rng.choice(tr_all, min(N, len(tr_all)), replace=False)
                x_b, y_b = x_hi[keep], y_hi[keep]
                pred_sf = mod._fit_predict(x_b, y_b, x_te, seed, "hi")
                pred_lo_b = mod._fit_predict(x_lo, y_lo, x_b, seed, "lo")
                # 仿射校准 + 残差（与 run_one 同口径）
                A = np.column_stack((np.ones(len(pred_lo_b)), pred_lo_b))
                a_c, b_c = np.linalg.lstsq(A, y_b, rcond=None)[0]
                resid = y_b - (a_c + b_c * pred_lo_b)
                pred_mf = (a_c + b_c * mod._fit_predict(x_lo, y_lo, x_te, seed, "lo")
                           + mod._fit_predict(x_b, resid, x_te, seed, "hi"))
                rows.append(dict(
                    model=model, n_hi=N, seed=seed,
                    rmse_sf=float(np.sqrt(np.mean((pred_sf - y_te) ** 2))),
                    rmse_mf=float(np.sqrt(np.mean((pred_mf - y_te) ** 2)))))
    # 汇总
    out = {}
    for model in ("ridge", "gbr"):
        for N in (10, 20, 40, 76):
            sub = [r for r in rows if r["n_hi"] == N and r["model"] == model]
            for k in ("rmse_sf", "rmse_mf"):
                v = np.array([r[k] for r in sub])
                out[f"{model}_N{N}_{k}"] = dict(mean=float(v.mean()),
                                                std=float(v.std(ddof=1)))
            out[f"{model}_N{N}_gain_pct"] = float(
                (1 - out[f"{model}_N{N}_rmse_mf"]["mean"]
                 / out[f"{model}_N{N}_rmse_sf"]["mean"]) * 100)
    p = OUTD / "hi_ablation.csv"
    with open(p, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader(); w.writerows(rows)
    (OUTD / "hi_ablation.json").write_text(json.dumps(out, indent=1))
    for model in ("ridge", "gbr"):
        for N in (10, 20, 40, 76):
            print(f"{model:5s} N={N:3d}  sf={out[f'{model}_N{N}_rmse_sf']['mean']/1e3:8.1f}±"
                  f"{out[f'{model}_N{N}_rmse_sf']['std']/1e3:6.1f} kW  "
                  f"mf={out[f'{model}_N{N}_rmse_mf']['mean']/1e3:8.1f}±"
                  f"{out[f'{model}_N{N}_rmse_mf']['std']/1e3:6.1f} kW  "
                  f"gain={out[f'{model}_N{N}_gain_pct']:+.1f}%")
    print("wrote", p)
    return 0


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["cross", "doe", "yawopt", "export", "hiablate", "sameswitch"])
    a = ap.parse_args(argv)
    return {"cross": cmd_cross, "doe": cmd_doe, "yawopt": cmd_yawopt,
            "export": cmd_export, "hiablate": cmd_hiablate,
            "sameswitch": cmd_sameswitch}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
