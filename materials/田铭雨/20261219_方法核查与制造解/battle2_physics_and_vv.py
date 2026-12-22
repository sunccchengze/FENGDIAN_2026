#!/usr/bin/env python3
"""第二战场：单机偏差定量拆解、18 张盘面法医体检、FLORIS TI 敏感性与 3 网格 FD GCI 演示。

数据标签：
  - 20261115 CFD 交付表与法医统计：**代理（粗网 RANS 历史交付，22 项校验 FAIL，严禁作真值）**
  - FLORIS 4.6.6 与 1D 动量/通道阻塞理论：**代理 / 解析估算**
  - 3 网格二维稳态平流-扩散 FD 尾流 V&V：**演示（开源简化 PDE，非 RANS / 非 Fluent）**
"""
from __future__ import annotations

import json
import math
import subprocess
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
CFD_DIR = REPO / "materials/田铭雨/20261115_三机串列CFD数据_PINN交接/cases"
ORACLE_JSON = REPO / "docs/research/oracle/floris_baseline_3d_v1.json"
sys.path.insert(0, str(REPO / "docs/research/scripts"))
from gci_calculator import gci_three, gci_two, ratio

TOL_BLUE = "#4477AA"
TOL_CYAN = "#66CCEE"
TOL_GREEN = "#228833"
TOL_YELLOW = "#CCBB44"
TOL_RED = "#EE6677"
TOL_PURPLE = "#AA3377"
TOL_GREY = "#888888"

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 9,
    "axes.titlesize": 10,
    "axes.labelsize": 9,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.grid": True,
    "grid.alpha": 0.25,
    "grid.linestyle": "--",
    "legend.frameon": False,
    "pdf.fonttype": 42,
    "svg.fonttype": "none",
})

# NREL 5MW reference constants (matches docs/research/GCI网格收敛性验证协议.md)
RHO = 1.225
R_ROTOR = 63.5
A_DISK = math.pi * R_ROTOR ** 2
ETA_GEN = 0.944
T_REF_9MS_KN = 485.21  # NREL_Reference_5MW_126.csv at 9 m/s
DOMAIN_W, DOMAIN_H = 384.0, 300.0
BLOCKAGE_BETA = A_DISK / (DOMAIN_W * DOMAIN_H)


def confined_disk_ct_ratio(a: float, beta: float) -> tuple[float, float, float]:
    """Garrett & Cummins (2007, JFM 588) 1D 受限通道致动盘精确关系。

    给定盘面诱导因子 a（定义为 u_disk = (1-a) U0）和阻塞比 beta = A_disk / A_channel，
    通过连续、动量与伯努利联立求得：
      bypass_ratio = u_bypass / U0, wake_ratio = u_wake / U0, Ct_blk = T / (0.5 rho A_d U0^2).
    """
    # Exact quadratic for wake velocity ratio w = u_w / U0 given bypass b = u_b / U0:
    # Mass conservation: beta*(1-a) + (1-beta)*b_d = 1; downstream: beta_w*w + (1-beta_w)*b = 1,
    # Bernoulli in bypass & core + channel momentum give Garrett-Cummins Eq. (2.8)-(2.12).
    # Parameterize directly by disk speed alpha = u_d / U0 = 1 - a; solve for wake ratio tau = u_w/U0.
    alpha = 1.0 - a
    # Solve exact polynomial from Garrett-Cummins (2007):
    # r = u_4/U_0 (core wake), s = u_b/U_0 (bypass downstream):
    #   s^2 - r^2 = Ct = (1-alpha?) -> exact Eq. (2.9): (1-tau_4)*... use Newton on bypass ratio s >= 1:
    # From Bernoulli: Ct = s^2 - r^2; Momentum: 0.5*beta*(s^2-r^2) = 1 - r*(...)
    # With area of core downstream = beta*alpha/r, continuity: beta*alpha/r + (1 - beta*alpha/r)*s = 1
    # => r = beta*alpha*(s - 1)/(s - 1) wait: beta*alpha*(1/r - 1/s) = 1/s - 1 => r = beta*alpha*s / (1 - (1 - beta*alpha)*s)
    # Better: solve for s > 1 such that momentum balance holds:
    #   0.5*(s^2 - 1) + beta*alpha*(s - r) - 0.5*beta*(s^2 - r^2) = 0  [Wait exact GC Eq. 2.7]
    # Exact Garrett-Cummins Eq. (2.7): beta*alpha*r + (1 - beta*alpha*s?/s) ... simplify with continuity:
    #   m_c = beta*alpha, m_b = 1 - beta*alpha, A_c = m_c/r, A_b = m_b/s, A_c + A_b = 1
    #   => r(s) = m_c * s / (s - m_b)
    # Momentum on control volume (0 -> wake):
    #   (p_0 - p_4) * A_tot - T = rho*U_0^2*A_tot*(m_c*r + m_b*s - 1)
    # Bernoulli in bypass: p_0 - p_4 = 0.5*rho*U_0^2*(s^2 - 1)
    # Bernoulli across disk: T = 0.5*rho*A_d*U_0^2*(s^2 - r^2)
    # Divide by rho*U_0^2*A_tot:
    #   f(s) = 0.5*(s^2 - 1) - 0.5*beta*(s^2 - r(s)^2) - (m_c*r(s) + m_b*s - 1) = 0
    m_c = beta * alpha
    m_b = 1.0 - m_c
    def f(s):
        r = m_c * s / (s - m_b)
        return 0.5 * (s**2 - 1.0) - 0.5 * beta * (s**2 - r**2) - (m_c * r + m_b * s - 1.0)
    # Bracket s just above 1.0 (for beta=0.11, s ~ 1.05..1.3)
    lo, hi = 1.0 + 1e-9, 2.5
    if beta <= 1e-9:
        r = 1.0 - 2.0 * a
        ct = 4.0 * a * (1.0 - a)
        return ct, 4.0 * a * (1.0 - a)**2, 1.0
    # Find upper bracket where f(s) changes sign
    f_lo = f(lo)
    # Exact geometric log-grid above s=1 so tiny beta (e.g. 1e-4) is cleanly bracketed!
    eps_grid = np.geomspace(1e-12, 0.8, 4000)
    ss = 1.0 + eps_grid
    vals = [f(float(x)) for x in ss]
    s_sol = None
    for i in range(len(ss) - 1):
        r1 = m_c * ss[i] / (ss[i] - m_b)
        r2 = m_c * ss[i + 1] / (ss[i + 1] - m_b)
        if 0 < r1 < alpha and 0 < r2 < alpha and vals[i] * vals[i + 1] <= 0:
            a_b, b_b = float(ss[i]), float(ss[i + 1])
            for _ in range(100):
                mid = 0.5 * (a_b + b_b)
                if f(a_b) * f(mid) <= 0:
                    b_b = mid
                else:
                    a_b = mid
            s_sol = 0.5 * (a_b + b_b)
            break
    if s_sol is None:
        return float("nan"), float("nan"), float("nan")
    r_sol = m_c * s_sol / (s_sol - m_b)
    ct_blk = s_sol**2 - r_sol**2
    cp_blk = alpha * ct_blk
    return float(ct_blk), float(cp_blk), float(s_sol)


def step1_live_validator() -> dict:
    print("[B2-1] Running live validate_cfd_export.py on 20261115/cases ...")
    cmd = [sys.executable, str(REPO / "docs/research/scripts/validate_cfd_export.py"), str(CFD_DIR)]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    log = proc.stdout + ("\n" + proc.stderr if proc.stderr else "")
    (HERE / "battle2_validate_cfd_log.txt").write_text(log, encoding="utf-8")
    n_pass = sum(1 for ln in log.splitlines() if ln.startswith("[PASS]"))
    n_fail = sum(1 for ln in log.splitlines() if ln.startswith("[FAIL]"))
    n_gap = sum(1 for ln in log.splitlines() if ln.startswith("[GAP]"))
    print(f"  exit={proc.returncode}  PASS={n_pass}  FAIL={n_fail}  GAP={n_gap}")
    return {"exit_code": proc.returncode, "n_pass": n_pass, "n_fail": n_fail, "n_gap": n_gap}


def step2_bias_decomposition() -> tuple[dict, pd.DataFrame]:
    print("[B2-2] Quantitative bias decomposition across all 6 CFD cases ...")
    oracle = json.loads(ORACLE_JSON.read_text(encoding="utf-8"))
    by_u = {float(r["wind_speed_m_s"]): r for r in oracle["baseline_3d"]}

    rows = []
    for cdir in sorted(CFD_DIR.iterdir()):
        if not cdir.is_dir():
            continue
        meta = json.loads((cdir / "case_meta.json").read_text(encoding="utf-8"))
        pt = pd.read_csv(cdir / "power_thrust.csv")
        u_inf = float(meta["inlet_velocity_m_s"])
        fl = by_u[u_inf]
        t1 = pt.iloc[0]
        p_cfd_kw = float(t1["power_W"]) / 1e3
        t_cfd_kn = float(t1["thrust_N"]) / 1e3
        u_d1_cfd = float(t1["u_disk_forward_m_s"])
        ti1 = float(t1["TI_mean"]) * 100.0
        ti2 = float(pt.iloc[1]["TI_mean"]) * 100.0
        ti3 = float(pt.iloc[2]["TI_mean"]) * 100.0

        p_fl_elec_kw = float(fl["P1_kW"])
        p_fl_mech_kw = p_fl_elec_kw / ETA_GEN
        ct_fl = float(fl["Ct1"])
        t_fl_kn = 0.5 * RHO * A_DISK * (u_inf ** 2) * ct_fl / 1e3
        # Exact 1D momentum induction factor for reference Ct
        a_1d = 0.5 * (1.0 - math.sqrt(max(1.0 - ct_fl, 0.0)))
        u_disk_1d = u_inf * (1.0 - a_1d)
        p_t_udisk_ref_kw = t_fl_kn * u_disk_1d
        # Separate factor decomposition at WT1:
        # P_cfd / P_mech_ref = (T_cfd / T_ref) * (u_disk_cfd / u_disk_1d) * (p_t_udisk_ref / P_mech_ref)
        gap_elec_pct = 100.0 * (p_cfd_kw / p_fl_elec_kw - 1.0)
        gap_mech_pct = 100.0 * (p_cfd_kw / p_fl_mech_kw - 1.0)
        gap_thrust_pct = 100.0 * (t_cfd_kn / t_fl_kn - 1.0)
        udisk_ratio = u_d1_cfd / u_disk_1d
        def_factor = p_t_udisk_ref_kw / p_fl_mech_kw
        reconst_ratio = (t_cfd_kn / t_fl_kn) * udisk_ratio * def_factor
        # Verify exact algebraic identity!
        assert abs(reconst_ratio - p_cfd_kw / p_fl_mech_kw) < 1e-6

        rows.append({
            "case": cdir.name,
            "turbulence": meta["turbulence"],
            "U_inf_m_s": u_inf,
            "P1_cfd_kW": round(p_cfd_kw, 2),
            "P1_floris_elec_kW": round(p_fl_elec_kw, 2),
            "P1_floris_mech_kW": round(p_fl_mech_kw, 2),
            "gap_vs_elec_pct": round(gap_elec_pct, 2),
            "gap_vs_mech_pct": round(gap_mech_pct, 2),
            "eta_shift_pp": round(gap_mech_pct - gap_elec_pct, 2),
            "T1_cfd_kN": round(t_cfd_kn, 2),
            "T1_floris_kN": round(t_fl_kn, 2),
            "gap_thrust_pct": round(gap_thrust_pct, 2),
            "Ct1_cfd": round(t_cfd_kn * 1e3 / (0.5 * RHO * A_DISK * u_inf**2), 4),
            "Ct1_floris": round(ct_fl, 4),
            "u_disk1_cfd_m_s": round(u_d1_cfd, 3),
            "u_disk1_1d_m_s": round(u_disk_1d, 3),
            "P_T_udisk_ref_kW": round(p_t_udisk_ref_kw, 1),
            "def_overestimate_pct": round(100.0 * (def_factor - 1.0), 2),
            "T_ratio_x_udisk_ratio_x_def": round(reconst_ratio, 5),
            "P2_over_P1_cfd": round(float(pt.iloc[1]["power_W"] / t1["power_W"]), 4),
            "P3_over_P1_cfd": round(float(pt.iloc[2]["power_W"] / t1["power_W"]), 4),
            "P2_over_P1_floris": round(float(fl["P2_over_P1"]), 4),
            "P3_over_P1_floris": round(float(fl["P3_over_P1"]), 4),
            "TI1_pct": round(ti1, 2),
            "TI2_pct": round(ti2, 2),
            "TI3_pct": round(ti3, 2),
            "P_farm_cfd_kW": round(float(pt["power_W"].sum() / 1e3), 2),
            "P_farm_floris_kW": round(float(fl["farm_kW"]), 2),
        })

    df = pd.DataFrame(rows)
    # Exact Garrett-Cummins blockage check at NREL 5MW 9 m/s Ct=0.7859 (a_open = 0.2687)
    ct_open_9 = 0.7859
    a_9 = 0.5 * (1.0 - math.sqrt(1.0 - ct_open_9))
    ct_blk, cp_blk, s_bypass = confined_disk_ct_ratio(a_9, BLOCKAGE_BETA)
    cp_open = 4.0 * a_9 * (1.0 - a_9) ** 2
    blk_info = {
        "domain_m": [DOMAIN_W, DOMAIN_H],
        "rotor_area_m2": A_DISK,
        "blockage_ratio_beta": BLOCKAGE_BETA,
        "a_1d_open": a_9,
        "ct_open_ref": ct_open_9,
        "ct_blocked_garrett_cummins": ct_blk,
        "ct_inflation_pct": 100.0 * (ct_blk / ct_open_9 - 1.0),
        "cp_open_1d": cp_open,
        "cp_blocked_garrett_cummins": cp_blk,
        "cp_inflation_pct": 100.0 * (cp_blk / cp_open - 1.0),
        "bypass_speed_ratio": s_bypass,
        "sign_check": "BLOCKAGE_INFLATES_T_AND_P: 若将 11.0% 阻塞算例修正回无界自由来流，推力与功率会进一步降低，单机负偏差绝对值更大（而非缩小）！",
    }
    # Check 9 m/s exact match to protocol v2 numbers
    r_ko = df[df["case"] == "case_09_komega"].iloc[0]
    r_ke = df[df["case"] == "case_09_keps"].iloc[0]
    print(f"  9m/s k-omega: gap_elec={r_ko['gap_vs_elec_pct']:+.2f}% -> gap_mech={r_ko['gap_vs_mech_pct']:+.2f}%  T_gap={r_ko['gap_thrust_pct']:+.2f}%")
    print(f"  9m/s k-eps  : gap_elec={r_ke['gap_vs_elec_pct']:+.2f}% -> gap_mech={r_ke['gap_vs_mech_pct']:+.2f}%  T_gap={r_ke['gap_thrust_pct']:+.2f}%")
    print(f"  Blockage 11.0% (Garrett-Cummins 2007): Ct +{blk_info['ct_inflation_pct']:.2f}%, Cp +{blk_info['cp_inflation_pct']:.2f}%, bypass u/U0={s_bypass:.4f}")
    return {"case_table": rows, "blockage_analysis": blk_info, "nrel_9ms_ref": {"T_kN": T_REF_9MS_KN, "eta_gen": ETA_GEN}}, df


def step3_rotor_wake_forensics() -> tuple[dict, pd.DataFrame]:
    print("[B2-3] Forensic audit of ALL 18 rotor*_plane.csv (11,664 pts) & 6 wake_profiles.csv (13,824 pts) ...")
    rows = []
    tot_rotor_pts = 0
    tot_wake_pts = 0
    case_summaries = {}
    for cdir in sorted(CFD_DIR.iterdir()):
        if not cdir.is_dir():
            continue
        meta = json.loads((cdir / "case_meta.json").read_text(encoding="utf-8"))
        u_inf = float(meta["inlet_velocity_m_s"])
        hi_r = 1.05 * u_inf
        hi_w = 1.20 * u_inf
        r_stats = {}
        for k in (1, 2, 3):
            rp = pd.read_csv(cdir / f"rotor{k}_plane.csv")
            tot_rotor_pts += len(rp)
            u = rp["U_forward_m_s"].values
            oob = (u < 0.0) | (u > hi_r)
            in_band = u[~oob]
            # Check raw vs trimmed vs in-band mean
            q10, q90 = np.quantile(u, [0.10, 0.90])
            trim_u = u[(u >= q10) & (u <= q90)]
            r_stats[f"rotor{k}"] = {
                "n_pts": int(len(u)),
                "oob_frac_pct": round(100.0 * float(oob.mean()), 2),
                "neg_frac_pct": round(100.0 * float((u < 0).mean()), 2),
                "over_105_frac_pct": round(100.0 * float((u > hi_r).mean()), 2),
                "min_m_s": round(float(u.min()), 2),
                "max_m_s": round(float(u.max()), 2),
                "raw_mean_m_s": round(float(u.mean()), 3),
                "median_m_s": round(float(np.median(u)), 3),
                "iqr_m_s": round(float(np.quantile(u, 0.75) - np.quantile(u, 0.25)), 3),
                "trimmed_10_90_mean_m_s": round(float(trim_u.mean()), 3),
                "inband_mean_m_s": round(float(in_band.mean()) if len(in_band) else float("nan"), 3),
                "ti_mean_pct": round(100.0 * float(rp["TI"].mean()), 2),
                "ti_outer_r50_pct": round(100.0 * float(rp[rp["r_m"] >= 50.0]["TI"].mean()), 2),
            }
            rows.append({"case": cdir.name, "surface": f"rotor{k}", **r_stats[f"rotor{k}"]})

        wp = pd.read_csv(cdir / "wake_profiles.csv")
        tot_wake_pts += len(wp)
        wu = wp["U_forward_m_s"].values
        oob_w = (wu < 0.0) | (wu > hi_w)
        n_dup_pairs = 0
        n_pairs = 0
        t3_8d_const = False
        collision_spikes = {}
        for (turb, dD), g in wp.groupby(["turbine", "dist_D"]):
            vals = g["U_forward_m_s"].values
            n_dup_pairs += int(np.sum(np.diff(vals) == 0))
            n_pairs += len(vals) - 1
            if int(turb) == 3 and float(dD) == 8.0 and len(np.unique(vals)) == 1:
                t3_8d_const = True
            if (int(turb), float(dD)) in ((1, 3.0), (1, 6.0), (2, 3.0)):
                collision_spikes[f"T{int(turb)}_{int(dD)}D"] = [round(float(vals.min()), 2), round(float(vals.max()), 2)]
        edge_ti = float(wp[wp["dy_m"].abs() > 100.0]["TI"].mean() * 100.0)
        # Check wake_centerline length and outlet bounds
        wc = pd.read_csv(cdir / "wake_centerline.csv")
        case_summaries[cdir.name] = {
            "U_inf": u_inf,
            "rotors": r_stats,
            "wake_profiles": {
                "n_pts": int(len(wp)),
                "n_unique_U": int(wp["U_forward_m_s"].nunique()),
                "oob_pct": round(100.0 * float(oob_w.mean()), 2),
                "min_m_s": round(float(wu.min()), 2),
                "max_m_s": round(float(wu.max()), 2),
                "adj_dup_rate_pct": round(100.0 * n_dup_pairs / max(n_pairs, 1), 2),
                "edge_abs_dy_gt100_TI_pct": round(edge_ti, 3),
                "T3_8D_all_128_identical": t3_8d_const,
                "downstream_rotor_collision_ranges_m_s": collision_spikes,
            },
            "wake_centerline_pts": int(len(wc)),
            "shaft_tilt_deg": round(math.degrees(math.asin(float(meta["axis"][1]))), 2),
        }
    print(f"  Audited {tot_rotor_pts} rotor points (18 files) & {tot_wake_pts} wake_profile points (6 files)")
    return {"total_rotor_pts": tot_rotor_pts, "total_wake_pts": tot_wake_pts, "cases": case_summaries}, pd.DataFrame(rows)


def step4_floris_ti_and_3grid_fd_gci() -> dict:
    print("[B2-4] FLORIS 4.6.6 TI/u_input sensitivity + 3-grid (r=1.5) FD wake V&V demo ...")
    import floris
    from floris import FlorisModel
    assert floris.__version__ == "4.6.6"

    # (a) FLORIS 4.6.6 3D=378 m TI sweep (matching decayed CFD TI 3.55% / 4.64% up to nominal 10%!)
    fm = FlorisModel("defaults")
    fm.set(layout_x=[0.0, 378.0, 756.0], layout_y=[0.0, 0.0, 0.0])
    ti_grid = [0.0355, 0.0464, 0.06, 0.08, 0.10, 0.12]
    ti_rows = []
    for ti in ti_grid:
        fm.set(wind_speeds=[9.0], wind_directions=[270.0], turbulence_intensities=[ti])
        fm.run()
        tp = fm.get_turbine_powers().squeeze() / 1e3
        ti_rows.append({
            "TI": ti, "P1_kW": round(float(tp[0]), 2), "P2_kW": round(float(tp[1]), 2), "P3_kW": round(float(tp[2]), 2),
            "farm_kW": round(float(tp.sum()), 2),
            "P2_over_P1": round(float(tp[1] / tp[0]), 4), "P3_over_P1": round(float(tp[2] / tp[0]), 4),
        })

    # (b) FLORIS u_input sensitivity (±5%, ±10% around 9.0 m/s)
    u_rows = []
    for scale in (0.90, 0.95, 1.00, 1.05, 1.10):
        u_in = 9.0 * scale
        fm.set(wind_speeds=[u_in], wind_directions=[270.0], turbulence_intensities=[0.10])
        fm.run()
        tp = fm.get_turbine_powers().squeeze() / 1e3
        u_rows.append({
            "u_scale": scale, "U_m_s": round(u_in, 2),
            "P1_kW": round(float(tp[0]), 2), "farm_kW": round(float(tp.sum()), 2),
            "P2_over_P1": round(float(tp[1] / tp[0]), 4), "P3_over_P1": round(float(tp[2] / tp[0]), 4),
        })

    # (c) Open-source 3-grid (r = 1.50 exact!) steady 2D advection-diffusion wake FD V&V demo
    # PDE: U0 * du/dx = nu_t * d^2u/dy^2 on x in [0, 8], y in [-6, 6]
    # Exact analytical solution for Gaussian inlet deficit d(0,y) = A0 * exp(-y^2 / (2*sigma0^2)):
    #   d(x,y) = A0 * (sigma0 / s(x)) * exp(-y^2 / (2*s(x)^2)),  s(x)^2 = sigma0^2 + 2*(nu_t/U0)*x
    # Discretization: Crank-Nicolson in x, 2nd-order central difference in y -> O(dx^2 + dy^2)!
    # EXPLICITLY LABELED: simplified 2D advection-diffusion FD demo (NOT RANS, NOT Fluent!)
    U0, nu_t, A0, sigma0 = 9.0, 0.9, 3.0, 0.8
    Lx, Ly = 8.0, 6.0

    def solve_fd(nx: int, ny: int) -> dict:
        dx = Lx / nx
        dy = 2.0 * Ly / ny
        y = np.linspace(-Ly, Ly, ny + 1)
        d = A0 * np.exp(-0.5 * (y / sigma0) ** 2)
        d[0] = 0.0
        d[-1] = 0.0
        r_cn = 0.5 * (nu_t / U0) * dx / (dy ** 2)
        m = ny - 1  # interior points
        # Tridiagonal matrices (I - r*L) d_new = (I + r*L) d_old
        A_mat = (1.0 + 2.0 * r_cn) * np.eye(m) - r_cn * (np.eye(m, k=1) + np.eye(m, k=-1))
        B_mat = (1.0 - 2.0 * r_cn) * np.eye(m) + r_cn * (np.eye(m, k=1) + np.eye(m, k=-1))
        for _ in range(nx):
            d[1:-1] = np.linalg.solve(A_mat, B_mat @ d[1:-1])
        # Exact solution at x = Lx
        sx = math.sqrt(sigma0**2 + 2.0 * (nu_t / U0) * Lx)
        exact = A0 * (sigma0 / sx) * np.exp(-0.5 * (y / sx) ** 2)
        center_deficit = float(d[ny // 2])
        # Integrated momentum deficit proxy int_y (U0-d)*d dy
        u_prof = U0 - d
        flux = float(np.trapezoid(u_prof * d, y))
        l2_err = float(math.sqrt(np.mean((d - exact) ** 2)))
        return {
            "nx": nx, "ny": ny, "cells_2d": nx * ny, "h_norm": 1.0 / nx,
            "center_deficit_m_s": center_deficit, "center_exact_m_s": float(exact[ny // 2]),
            "momentum_deficit_flux": flux, "l2_err_m_s": l2_err,
        }

    # Exact refinement factor r = 1.5 in both x and y (2D cells scale by r^2 = 2.25; pass equivalent 3D cells = nx^3 to gci_three)
    grids_spec = [(40, 40), (60, 60), (90, 90)]
    fd_runs = [solve_fd(nx, ny) for nx, ny in grids_spec]
    equiv_cells_3d = [nx ** 3 for nx, _ in grids_spec]
    gci_center = gci_three([g["center_deficit_m_s"] for g in fd_runs], equiv_cells_3d)
    gci_flux = gci_three([g["momentum_deficit_flux"] for g in fd_runs], equiv_cells_3d)
    # Observed global L2 error slope
    hs = np.array([g["h_norm"] for g in fd_runs])
    errs = np.array([g["l2_err_m_s"] for g in fd_runs])
    l2_slope = float(np.polyfit(np.log(hs), np.log(errs), 1)[0])

    # (d) Check planned Fluent mesh ratios: v2 (1.5 / 3.3 / 7.3 M) vs v1 (1.5 / 3.5 / 6.0 M)
    mesh_ratio_check = {
        "v1_1.5_3.5_6.0M": {"r32": round(ratio(3.5, 1.5), 4), "r21": round(ratio(6.0, 3.5), 4), "pass_ge_1.3": min(ratio(3.5, 1.5), ratio(6.0, 3.5)) >= 1.3},
        "v2_1.5_3.3_7.3M": {"r32": round(ratio(3.3, 1.5), 4), "r21": round(ratio(7.3, 3.3), 4), "pass_ge_1.3": min(ratio(3.3, 1.5), ratio(7.3, 3.3)) >= 1.3},
        "two_grid_sensitivity_note_k_eps_3.3_7.3M_example_1pct": round(gci_two(100.0, 101.0, 7.3, 3.3, p=2.0), 3),
    }

    print(f"  FD 3-grid (r=1.5) center_deficit: p={gci_center['p']:.4f}, GCI_fine={gci_center['gci_fine']:.4f}% ({gci_center['verdict']}), L2 slope={l2_slope:.4f}")
    print(f"  Mesh ratios: v1 r21={mesh_ratio_check['v1_1.5_3.5_6.0M']['r21']} (PASS={mesh_ratio_check['v1_1.5_3.5_6.0M']['pass_ge_1.3']}), v2 r32={mesh_ratio_check['v2_1.5_3.3_7.3M']['r32']}, r21={mesh_ratio_check['v2_1.5_3.3_7.3M']['r21']} (PASS={mesh_ratio_check['v2_1.5_3.3_7.3M']['pass_ge_1.3']})")
    return {
        "floris_ti_sweep_9ms_3d": ti_rows,
        "floris_u_input_sensitivity_3d": u_rows,
        "fd_3grid_adv_diff_demo": {
            "LABEL": "DEMO_ONLY: 2D steady advection-diffusion Crank-Nicolson FD wake (NOT RANS, NOT Fluent!)",
            "refinement_ratio": 1.5,
            "runs": fd_runs,
            "l2_order_slope": l2_slope,
            "gci_center_deficit": gci_center,
            "gci_momentum_flux": gci_flux,
        },
        "planned_fluent_mesh_ratios": mesh_ratio_check,
    }


def save_fig(fig, stem: str):
    for ext in ("pdf", "svg", "png"):
        fig.savefig(HERE / f"{stem}.{ext}", dpi=220, bbox_inches="tight")
    plt.close(fig)


def make_figures(bias_res: dict, foren_res: dict, vv_res: dict):
    print("[B2-5] Generating Battle 2 vector figures (PDF/SVG/PNG) ...")
    # Fig 1: Single-turbine 9 m/s bias waterfall (k-omega & k-eps)
    df = pd.DataFrame(bias_res["case_table"])
    ko = df[df["case"] == "case_09_komega"].iloc[0]
    ke = df[df["case"] == "case_09_keps"].iloc[0]
    blk = bias_res["blockage_analysis"]

    fig, axes = plt.subplots(1, 2, figsize=(10.8, 4.1))
    cats = ["vs Elec.\n(mixed)", "η_gen\nshift", "vs Mech.\n(same)", "Thrust\n(494 kN*)", "T·u_disk\n(1D ref)", "11% blk.\n(open corr.)"]
    ko_vals = [ko["gap_vs_elec_pct"], ko["eta_shift_pp"], ko["gap_vs_mech_pct"], ko["gap_thrust_pct"], ko["def_overestimate_pct"], -blk["ct_inflation_pct"]]
    ke_vals = [ke["gap_vs_elec_pct"], ke["eta_shift_pp"], ke["gap_vs_mech_pct"], ke["gap_thrust_pct"], ke["def_overestimate_pct"], -blk["ct_inflation_pct"]]
    x = np.arange(len(cats))
    w = 0.36
    axes[0].bar(x - w / 2, ko_vals, width=w, color=TOL_BLUE, edgecolor="#222", linewidth=0.5, label="SST k-ω (9 m/s)")
    axes[0].bar(x + w / 2, ke_vals, width=w, color=TOL_RED, edgecolor="#222", linewidth=0.5, label="Real. k-ε (9 m/s)")
    for xi, v1, v2 in zip(x, ko_vals, ke_vals):
        y1_off = 0.9 if v1 >= 0 else -1.1
        y2_off = (3.1 if abs(v1 - v2) < 0.2 else 0.9) if v2 >= 0 else (-3.3 if abs(v1 - v2) < 0.2 else -1.1)
        axes[0].text(xi - w / 2, v1 + y1_off, f"{v1:+.1f}", ha="center", va="bottom" if v1 >= 0 else "top", fontsize=6.4)
        axes[0].text(xi + w / 2, v2 + y2_off, f"{v2:+.1f}", ha="center", va="bottom" if v2 >= 0 else "top", fontsize=6.4)
    axes[0].axhline(0, color="#333", linewidth=0.9)
    axes[0].set_xticks(x)
    axes[0].set_xticklabels(cats, fontsize=7.3)
    axes[0].set_ylim(-33, 30)
    axes[0].set_ylabel("Bias / Correction [%]")
    axes[0].set_title("(a) 9 m/s single-turbine bias decomposition (Proxy)")
    axes[0].legend(fontsize=7.5, loc="upper left")

    # Right: V^2 / V^3 scaling across 5 k-eps speeds
    ke_all = df[df["turbulence"] == "epsilon"].sort_values("U_inf_m_s")
    axes[1].plot(ke_all["U_inf_m_s"], ke_all["gap_vs_mech_pct"], marker="o", color=TOL_RED, label="Power gap vs FLORIS mech.")
    axes[1].plot(ke_all["U_inf_m_s"], ke_all["gap_thrust_pct"], marker="s", color=TOL_BLUE, label="Thrust gap vs FLORIS ref.")
    axes[1].axhline(-10.0, color=TOL_GREY, linestyle="--", linewidth=0.9, label="Protocol v2 ±10% gate")
    axes[1].axhline(0.0, color="#333", linewidth=0.8)
    axes[1].set_xlabel(r"Inlet wind speed $U_\infty$ [m/s]")
    axes[1].set_ylabel("Single-turbine CFD − Ref [%]")
    axes[1].set_ylim(-30, 5)
    axes[1].set_title("(b) k-ε bias across 7–10 m/s (1.056M coarse mesh)")
    axes[1].legend(fontsize=7.5, loc="lower right")
    save_fig(fig, "fig_b2_bias_waterfall")

    # Fig 2: Rotor1 & wake_profiles forensics (case_09_keps)
    rp1 = pd.read_csv(CFD_DIR / "case_09_keps/rotor1_plane.csv")
    wp = pd.read_csv(CFD_DIR / "case_09_keps/wake_profiles.csv")
    fig, axes = plt.subplots(1, 2, figsize=(10.2, 3.9))
    axes[0].scatter(rp1["r_m"], rp1["U_forward_m_s"], s=11, alpha=0.55, color=TOL_BLUE, label="648 sample points")
    axes[0].axhspan(0.0, 9.45, color=TOL_GREEN, alpha=0.14, label="Physical band [0, 1.05 U∞]")
    axes[0].axhline(6.131, color=TOL_RED, linestyle="--", linewidth=1.2, label="Reported u_disk = 6.13 m/s")
    axes[0].set_xlabel("Radius r [m]")
    axes[0].set_ylabel(r"$U_{\mathrm{forward}}$ [m/s]")
    axes[0].set_title("(a) case_09_keps rotor1_plane (44.1% out-of-band)")
    axes[0].legend(fontsize=7.3, loc="upper right")

    for turb, dD, col, lbl in [(1, 1.0, TOL_BLUE, "T1 1D"), (1, 3.0, TOL_RED, "T1 3D (hits WT2!)"), (3, 8.0, TOL_PURPLE, "T3 8D (flat 8.44!)")]:
        sub = wp[(wp["turbine"] == turb) & (wp["dist_D"] == dD)].sort_values("dy_m")
        axes[1].plot(sub["dy_m"], sub["U_forward_m_s"], color=col, linewidth=1.3, label=lbl)
    axes[1].axhspan(0.0, 10.8, color=TOL_GREEN, alpha=0.10)
    axes[1].set_xlabel("Lateral offset dy [m]")
    axes[1].set_ylabel(r"$U_{\mathrm{forward}}$ [m/s]")
    axes[1].set_title("(b) wake_profiles anomalies (77.6% adj. duplicates)")
    axes[1].legend(fontsize=7.3, loc="upper right")
    save_fig(fig, "fig_b2_rotor_wake_forensics")

    # Fig 3: 3-grid FD GCI Demo + FLORIS 4.6.6 TI decay impact
    fd = vv_res["fd_3grid_adv_diff_demo"]
    hs = [g["h_norm"] for g in fd["runs"]]
    errs = [g["l2_err_m_s"] for g in fd["runs"]]
    fig, axes = plt.subplots(1, 2, figsize=(9.8, 3.8))
    axes[0].loglog(hs, errs, "o-", color=TOL_BLUE, linewidth=1.8, markersize=7, label=f"2D FD CN (slope={fd['l2_order_slope']:.2f})")
    ref_y = errs[0] * (np.array(hs) / hs[0]) ** 2
    axes[0].loglog(hs, ref_y, "--", color=TOL_RED, linewidth=1.2, label="O(h²) theoretical line")
    axes[0].set_xticks(hs)
    axes[0].set_xticklabels(["1/40\n(coarse)", "1/60\n(medium)", "1/90\n(fine)"], fontsize=7.8)
    axes[0].minorticks_off()
    axes[0].set_xlabel("Normalized grid spacing h = 1/Nx")
    axes[0].set_ylabel("L2 error vs exact Green's sol. [m/s]")
    axes[0].set_title("(a) DEMO ONLY (not RANS): 3-grid r=1.5 FD GCI")
    axes[0].legend(fontsize=7.5)

    ti_df = pd.DataFrame(vv_res["floris_ti_sweep_9ms_3d"])
    axes[1].plot(ti_df["TI"] * 100, ti_df["P2_over_P1"], "o-", color=TOL_BLUE, label="FLORIS P2/P1")
    axes[1].plot(ti_df["TI"] * 100, ti_df["P3_over_P1"], "s-", color=TOL_GREEN, label="FLORIS P3/P1")
    axes[1].axvline(3.55, color=TOL_RED, linestyle=":", linewidth=1.2, label="CFD k-ε TI1=3.55%")
    axes[1].axvline(4.64, color=TOL_PURPLE, linestyle=":", linewidth=1.2, label="CFD k-ω TI1=4.64%")
    axes[1].axvline(10.0, color=TOL_GREY, linestyle="--", linewidth=1.1, label="Nominal TI=10%")
    axes[1].set_xlabel("Turbulence intensity TI [%]")
    axes[1].set_ylabel("Power ratio P_i / P_1")
    axes[1].set_title("(b) FLORIS 4.6.6 3D=378 m wake-ratio TI sensitivity")
    axes[1].legend(fontsize=7.0, loc="upper left")
    save_fig(fig, "fig_b2_fd_gci_and_ti_sweep")


def main() -> int:
    val = step1_live_validator()
    bias_res, bias_df = step2_bias_decomposition()
    foren_res, foren_df = step3_rotor_wake_forensics()
    vv_res = step4_floris_ti_and_3grid_fd_gci()
    make_figures(bias_res, foren_res, vv_res)

    (HERE / "battle2_bias_decomposition.json").write_text(json.dumps(bias_res, ensure_ascii=False, indent=2), encoding="utf-8")
    bias_df.to_csv(HERE / "battle2_bias_decomposition.csv", index=False)
    (HERE / "battle2_rotor_wake_forensics.json").write_text(json.dumps(foren_res, ensure_ascii=False, indent=2), encoding="utf-8")
    foren_df.to_csv(HERE / "battle2_rotor_wake_forensics.csv", index=False)
    (HERE / "battle2_floris_and_fd_gci.json").write_text(json.dumps({"validator": val, **vv_res}, ensure_ascii=False, indent=2), encoding="utf-8")

    print("\n[B2 COMPLETE] All JSON, CSV, log, and PDF/SVG/PNG figures written to", HERE)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
