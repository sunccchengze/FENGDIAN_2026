#!/usr/bin/env python3
"""T-YFD-01 核查套件（袁夫达 · 2026-12-19）：R1 清单要求的四项事实核查。

1. **py_wake BP2014 `UniformSite` 是否真实消费 TI**：原 `pywake_wf()` 固定
   `ti=0.1, ws=[9.0]`——本脚本实测 TI=0.04/0.10/0.20 三档输出是否变化，
   并测试逐例传参（site ti 数组）是否被接受。
2. **正负偏航**：GCH 下 WT1 yaw = ±15° 的场功率与 WT2/WT3 分配，验证偏转
   方向与符号约定（wd=270 来流）。
3. **风向坐标**：wd = 264/270/276°（±6°）0 yaw 场功率对称性，验证风向定义。
4. **单机 yaw-power 曲线**：单机 0→30° 扫描，功率应单调不增（cosine 损失 +
   尾流偏转；若反向则符号约定有误）。

输出：打印 + `oracle/yfd01_checks.json`。
用法：`.venv/bin/python docs/research/scripts/verify_switches_and_ti.py`
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "docs/research/oracle/yfd01_checks.json"

spec = importlib.util.spec_from_file_location(
    "mf", ROOT / "docs/research/scripts/mf_campaign.py")
mf = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mf)


def check_pywake_ti() -> dict:
    """UniformSite TI 消费实测。"""
    from py_wake.deflection_models import JimenezWakeDeflection
    from py_wake.literature.gaussian_models import Bastankhah_PorteAgel_2014
    from py_wake.site import UniformSite
    from py_wake.wind_turbines import WindTurbine
    from py_wake.wind_turbines.power_ct_functions import PowerCtTabular

    ws_c, pw_c, ct_c, dia, hub = mf.curves_from(mf.make("gauss"))
    wt = WindTurbine(name="nrel_5MW", diameter=dia, hub_height=hub,
                     powerCtFunction=PowerCtTabular(ws=ws_c, power=pw_c,
                                                    power_unit="kW", ct=ct_c))
    out = {"site_ti_sweep": {}, "note": []}
    # (a) 三档 site ti —— 若输出全同 => TI 未被消费（或不影响该模型）
    for ti in (0.04, 0.10, 0.20):
        wf = Bastankhah_PorteAgel_2014(
            site=UniformSite(p_wd=[1.0], ti=ti, ws=[9.0]),
            windTurbines=wt, k=0.04,
            deflectionModel=JimenezWakeDeflection())
        z = np.zeros((3, 1))
        r = wf(x=mf.X3, y=mf.Y3, wd=[270.0], ws=[9.0], time=True, yaw=z, tilt=z)
        pf = float(np.asarray(r.Power, float).sum())
        out["site_ti_sweep"][str(ti)] = pf
    vals = list(out["site_ti_sweep"].values())
    out["ti_consumed"] = bool(max(vals) - min(vals) > 1.0)  # >1 W 视为消费
    # (b) 逐例 ti（数组）是否被接受
    try:
        wf = Bastankhah_PorteAgel_2014(
            site=UniformSite(p_wd=[1.0], ti=[0.05, 0.10, 0.15], ws=[9.0]),
            windTurbines=wt, k=0.04,
            deflectionModel=JimenezWakeDeflection())
        z = np.zeros((3, 1))
        r = wf(x=mf.X3, y=mf.Y3, wd=[270.0, 270.0, 270.0],
               ws=[9.0, 9.0, 9.0], time=True, yaw=z, tilt=z)
        out["per_case_ti_array"] = "accepted"
        out["per_case_ti_powers"] = [float(np.asarray(r.Power, float).sum(axis=0)[i])
                                     for i in range(3)]
    except Exception as e:  # noqa: BLE001
        out["per_case_ti_array"] = f"REJECTED: {type(e).__name__}: {str(e)[:160]}"
    # (c) 原脚本口径判定
    out["note"].append(
        "原 pywake_wf() 固定 ti=0.1、ws=[9.0]：DOE 逐例 TI∈[0.03,0.20] 未传入"
        "——若 (a) 显示 TI 影响输出，则原 py_wake 列存在 TI 未消费偏差（如实记）。")
    return out


def check_yaw_sign() -> dict:
    """正负偏航：GCH 默认开关下 WT1 ±15°。"""
    gch = mf.make("gauss")
    out = {}
    for y1 in (15.0, -15.0):
        pf, pt, _ = mf.ev(gch, [9.0], [270.0], [0.10],
                          np.array([[y1, 0.0, 0.0]]))
        out[f"yaw{y1:+.0f}"] = dict(
            pfarm=float(pf[0]), p1=float(pt[0, 0]), p2=float(pt[0, 1]),
            p3=float(pt[0, 2]))
    pf0, pt0, _ = mf.ev(gch, [9.0], [270.0], [0.10], np.zeros((1, 3)))
    out["yaw0"] = dict(pfarm=float(pf0[0]), p1=float(pt0[0, 0]),
                       p2=float(pt0[0, 1]), p3=float(pt0[0, 2]))
    # 期望：偏航改变 P2/P3 分配；正负偏航效应不对称（尾流偏转方向相反）
    out["symmetry_ratio"] = (out["yaw+15"]["pfarm"] / out["yaw0"]["pfarm"]) / (
        out["yaw-15"]["pfarm"] / out["yaw0"]["pfarm"])
    return out


def check_wd_coords() -> dict:
    """风向坐标：±6° 风向偏差 0 yaw 场功率。"""
    gch = mf.make("gauss")
    out = {}
    for wd in (264.0, 270.0, 276.0):
        pf, _, _ = mf.ev(gch, [9.0], [wd], [0.10], np.zeros((1, 3)))
        out[f"wd{wd:.0f}"] = float(pf[0])
    out["delta_pct_264"] = (out["wd264"] / out["wd270"] - 1) * 100
    out["delta_pct_276"] = (out["wd276"] / out["wd270"] - 1) * 100
    return out


def check_single_yaw_curve() -> dict:
    """单机 yaw-power 曲线：单机 0→30°，功率应单调不增（cosine 损失）。"""
    from floris import FlorisModel

    m = FlorisModel("defaults")
    m.set(layout_x=[0.0], layout_y=[0.0])
    yaws = np.arange(0.0, 31.0, 5.0)
    pw = []
    for y in yaws:
        m.set(wind_speeds=[9.0], wind_directions=[270.0],
              turbulence_intensities=[0.10], yaw_angles=[[float(y)]])
        try:
            m.run_aggregate()
        except AttributeError:
            m.run()
        pw.append(float(np.asarray(m.get_farm_power(), float).ravel()[0]))
    mono = all(pw[i + 1] <= pw[i] + 1e-6 for i in range(len(pw) - 1))
    return dict(yaw_deg=yaws.tolist(), power_W=pw,
                monotonic_nonincreasing=bool(mono),
                p30_over_p0_pct=(pw[-1] / pw[0] - 1) * 100)


def main() -> int:
    res = {}
    res["pywake_ti"] = check_pywake_ti()
    print("pywake TI:", json.dumps(res["pywake_ti"], indent=1))
    res["yaw_sign"] = check_yaw_sign()
    print("yaw sign:", json.dumps(res["yaw_sign"], indent=1))
    res["wd_coords"] = check_wd_coords()
    print("wd coords:", json.dumps(res["wd_coords"], indent=1))
    res["single_yaw_curve"] = check_single_yaw_curve()
    print("single yaw curve:", json.dumps(res["single_yaw_curve"], indent=1))
    OUT.write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    print("wrote", OUT)
    # 退出码：TI 未消费 + 单机曲线非单调 => FAIL（需修 pywake_wf 逐例传参）
    ok = (res["single_yaw_curve"]["monotonic_nonincreasing"])
    print("CHECKS", "PASS" if ok else "FAIL",
          f"(pywake_ti_consumed={res['pywake_ti']['ti_consumed']})")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
