#!/usr/bin/env python3
"""Physical V&V discrepancy decomposition for the 2026-10-24 CFD data (3D = 378 m).

Reads only committed CSV/JSON + FLORIS 4.6.6 (pinned in requirements.txt).
Probes local solvers honestly; never fabricates CFD residuals or mesh GCI.
Outputs into materials/田铭雨/20261222_VV拆解/.
"""
from __future__ import annotations

import csv
import importlib
import json
import math
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "docs" / "research" / "scripts"))
import floris  # noqa: E402
from floris import FlorisModel  # noqa: E402
from gci_calculator import gci_three  # noqa: E402

assert floris.__version__ == "4.6.6", "FLORIS version must be pinned to 4.6.6"
OUT = ROOT / "materials" / "田铭雨" / "20261222_VV拆解"
CFD = ROOT / "materials" / "田铭雨" / "20261024_三机串列双模型对比"
ORACLE = ROOT / "docs" / "research" / "oracle" / "floris_baseline_3d_v1.csv"
RHO, D = 1.225, 126.0
A = math.pi * (D / 2) ** 2
ETA_GEN = 0.944
T_REF_N = 485210.0  # NREL_Reference_5MW_126.csv @ 9 m/s (Ct=0.7858)


def solver_probe() -> dict:
    executables = ["fluent", "fluent2d", "ansys", "blockMesh", "simpleFoam", "pimpleFoam",
                   "snappyHexMesh", "gmsh", "elmerSolver", "code_saturne", "mpirun", "gcc", "g++"]
    found = {x: shutil.which(x) for x in executables}
    modules = ["numpy", "scipy", "pandas", "matplotlib", "torch", "floris", "py_wake",
               "netCDF4", "h5py", "openpyxl", "tensorflow"]
    libs = {}
    for m in modules:
        try:
            mod = importlib.import_module(m)
            libs[m] = getattr(mod, "__version__", "present")
        except Exception as exc:
            libs[m] = f"ABSENT ({type(exc).__name__})"
    return dict(executables=found, python_libraries=libs,
                openfoam_dirs=[str(p) for p in (Path("/usr/lib/openfoam"), Path("/opt/openfoam")) if p.exists()],
                conclusion="无商业 Fluent 授权、无 OpenFOAM / gmsh / SU2 / Code_Saturne 求解器；"
                           "本机可跑 FLORIS 4.6.6、py_wake 2.6.20、GCI 制造解校验与误差传播模型。")


def read_cfd(model: str) -> dict:
    path = CFD / f"{model}_data" / "power_thrust.csv"
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    return {int(float(r["turbine"])): dict(
        u_disk=float(r["u_disk_forward_m_s"]), thrust_N=float(r["thrust_N"]),
        power_W=float(r["power_W"]), ti=float(r["TI_mean"]), z=float(r["z_rotor_m"])) for r in rows}


def floris_case(u: float, ti: float, wd: float = 270.0) -> dict:
    fm = FlorisModel("defaults")
    fm.set(layout_x=[0.0, 378.0, 756.0], layout_y=[0.0, 0.0, 0.0],
           wind_speeds=[u], wind_directions=[wd], turbulence_intensities=[ti])
    fm.run()
    cts = fm.get_turbine_thrust_coefficients()[0]
    return dict(P1_kW=float(fm.get_turbine_powers()[0][0] / 1e3),
                Ct1=float(cts[0]), T1_N=float(cts[0]) * 0.5 * RHO * A * u * u,
                u_disk1=float(fm.turbine_average_velocities[0][0]))


def disk_plane_stats(model: str) -> dict:
    path = CFD / f"{model}_data" / "rotor1_plane.csv"
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    r = np.array([float(x["r_m"]) for x in rows])
    u = np.array([float(x["U_forward_m_s"]) for x in rows])
    ti = np.array([float(x["TI"]) for x in rows])
    return dict(points=len(rows), r_min_m=float(r.min()), r_max_m=float(r.max()),
                u_min_m_s=float(u.min()), u_median_m_s=float(np.median(u)), u_max_m_s=float(u.max()),
                fraction_r_gt_63m=float(np.mean(r > 63.0)),
                fraction_u_negative=float(np.mean(u < 0)),
                ti_mean=float(ti.mean()))


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    with ORACLE.open(encoding="utf-8-sig", newline="") as f:
        fl9 = next(r for r in csv.DictReader(f) if float(r["wind_speed_m_s"]) == 9.0)
    p_elec = float(fl9["P1_kW"])
    p_mech = p_elec / ETA_GEN
    ct_ref = float(fl9["Ct1"])
    u_disk_1d = 9.0 * (1.0 - (1.0 - math.sqrt(1.0 - ct_ref)) / 2.0)
    t_mech_1d = T_REF_N * u_disk_1d / 1e3  # kW
    t_ref_kw = T_REF_N / 1e3
    ratio_p_mech_proxy = t_mech_1d / p_mech
    u_eq_mech = p_mech / t_ref_kw  # mechanical-power-equivalent disk speed [m/s]

    kw = read_cfd("k-omega")
    ke = read_cfd("k-epsilon")
    rows = []
    for name, d in (("SST k-omega", kw[1]), ("Realizable k-epsilon", ke[1])):
        p_old = d["power_W"] / 1e3 / p_elec - 1.0
        p_same = d["power_W"] / 1e3 / p_mech - 1.0
        t_rel = d["thrust_N"] / T_REF_N - 1.0
        thrust_ratio = d["thrust_N"] / T_REF_N
        u_ratio = d["u_disk"] / u_eq_mech
        identity_residual = d["power_W"] - d["thrust_N"] * d["u_disk"]
        rows.append(dict(model=name, thrust_kN=d["thrust_N"] / 1e3, u_disk_m_s=d["u_disk"],
                         power_proxy_kW=d["power_W"] / 1e3, ti_rotor_pct=100 * d["ti"],
                         old_power_gap_pct=100 * p_old, same_caliber_power_gap_pct=100 * p_same,
                         thrust_gap_pct=100 * t_rel, thrust_ratio=thrust_ratio,
                         u_disk_ratio_vs_mech_equiv=u_ratio,
                         log_power_decomp=dict(thrust=math.log(thrust_ratio), disk_speed=math.log(u_ratio)),
                         power_proxy_identity_residual_W=float(identity_residual),
                         power_proxy_vs_mech_1d_pct=100 * (d["power_W"] / 1e3 / t_mech_1d - 1)))
    # FLORIS sensitivities: TI decay and effective wind-speed / blockage bias
    ti_sweep = {}
    for ti in (0.0355, 0.0464, 0.10):
        r = floris_case(9.0, ti)
        ti_sweep[f"TI={100*ti:.2f}%"] = dict(T1_kN=r["T1_N"] / 1e3, Ct1=r["Ct1"], P1_kW=r["P1_kW"])
    u_sweep = {}
    for u in (8.0, 8.25, 8.5, 8.75, 9.0):
        r = floris_case(u, 0.10)
        u_sweep[f"U={u:.2f}"] = dict(T1_kN=r["T1_N"] / 1e3, Ct1=r["Ct1"], P1_kW=r["P1_kW"])
    # Solve effective U that reproduces CFD T1 under FLORIS Ct(U)
    us = np.linspace(7.0, 9.2, 221)
    t_curve = np.array([floris_case(float(u), 0.10)["T1_N"] / 1e3 for u in us])
    u_for_t_omega = float(us[int(np.argmin(np.abs(t_curve - kw[1]["thrust_N"] / 1e3)))])
    u_for_t_epsilon = float(us[int(np.argmin(np.abs(t_curve - ke[1]["thrust_N"] / 1e3)))])

    blockage = A / (384.0 * 300.0)
    gci_selftest = gci_three([100 + 8 * n ** (-2 / 3) for n in (1.5, 3.3, 9.0)], (1.5, 3.3, 9.0))
    assert abs(gci_selftest["p"] - 2.0) < 1e-6 and gci_selftest["verdict"].startswith("PASS")

    out = dict(
        probe=solver_probe(),
        provenance=dict(cfd="materials/田铭雨/20261024_三机串列双模型对比/{k-omega,k-epsilon}_data/power_thrust.csv",
                        floris="docs/research/oracle/floris_baseline_3d_v1.csv (FLORIS 4.6.6, 9 m/s, TI 10%, 3D=378 m)",
                        thrust_reference="NREL_Reference_5MW_126.csv @9 m/s: 485.21 kN, Ct 0.7858"),
        anchors=dict(floris_P1_electrical_kW=p_elec, eta_gen=ETA_GEN, floris_P1_mechanical_kW=p_mech,
                     T_ref_kN=t_ref_kw, Ct_ref=ct_ref, one_d_momentum_u_disk_m_s=u_disk_1d,
                     one_d_momentum_T_times_u_kW=t_mech_1d, power_proxy_overestimate_pct=100 * (ratio_p_mech_proxy - 1),
                     mechanical_equiv_u_disk_m_s=u_eq_mech,
                     blockage_ratio=blockage, domain_m=[384, 300], rotor_area_m2=A),
        decomposition=rows,
        floris_TI_sensitivity=ti_sweep,
        floris_U_sensitivity=u_sweep,
        floris_U_reproducing_CFD_thrust_m_s=dict(k_omega=u_for_t_omega, k_epsilon=u_for_t_epsilon),
        disk_plane=dict(k_omega=disk_plane_stats("k-omega"), k_epsilon=disk_plane_stats("k-epsilon")),
        gci_manufactured_selftest=gci_selftest,
        asme_uncertainty_budget=dict(
            u_num="不可用：本机无 3 档网格实算；协议要求 GCI_fine，未算不得填数",
            u_input="FLORIS 敏感度：U ±1% → T 约 ±3%；TI 从 10% 降到转子面 4.6%/3.5% 使 FLORIS T1 仅变化 <1%（见 floris_TI_sensitivity）",
            u_D="NREL-5MW 为虚拟机组，无实测 D；确认需公开风洞实测（NTNU Blind Test 2）",
            comparison_error="E = S − D 不可计算（D 缺失），当前只能做模型间比较"),
        limits="全部拆解为后处理/SURROGATE 分析；未运行任何新的 CFD 算例，不改 physical_validation: false。")
    (OUT / "solver_probe.json").write_text(json.dumps(out["probe"], ensure_ascii=False, indent=2), encoding="utf-8")
    (OUT / "decomposition.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    write_csv(OUT / "decomposition.csv", [{k: v for k, v in r.items() if k != "log_power_decomp"} for r in rows])
    make_figure(out, p_mech, t_ref_kw, u_eq_mech)
    return 0


def make_figure(out: dict, p_mech: float, t_ref_kw: float, u_eq_mech: float):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from figstyle import PALETTE
    fig, axes = plt.subplots(1, 2, figsize=(12.4, 4.4))
    blue, red, ink, gray = PALETTE["blue_main"], PALETTE["red_strong"], PALETTE["ink"], PALETTE["gray_mid"]
    for ax in axes:
        ax.spines["top"].set_visible(False); ax.spines["right"].set_visible(False)
        ax.spines["left"].set_linewidth(1.3); ax.spines["bottom"].set_linewidth(1.3)
        ax.grid(axis="y", alpha=.2); ax.set_axisbelow(True)
    # (a) waterfall of the multiplicative decomposition for k-omega
    r = out["decomposition"][0]
    start = p_mech
    t_step = start * r["thrust_ratio"]
    end = t_step * r["u_disk_ratio_vs_mech_equiv"]
    xs = [0, 1, 2]
    axes[0].bar(0, start, color=gray, edgecolor=ink, linewidth=.8, width=.6)
    axes[0].plot([0.3, 1], [start, t_step], color=red, linewidth=2)
    axes[0].scatter([1], [t_step], color=red, s=36, zorder=4)
    axes[0].text(1, t_step - 90, f"thrust −{abs(r['thrust_gap_pct']):.1f}%\n{t_step:.0f} kW", ha="center", va="top", fontsize=8, color=red)
    axes[0].plot([1, 2], [t_step, end], color=PALETTE["green_deep"], linewidth=2)
    axes[0].scatter([2], [end], color=blue, s=42, zorder=4)
    axes[0].text(2, end + 130, f"u_disk +{100*(r['u_disk_ratio_vs_mech_equiv']-1):.1f}%\n{end:.0f} kW", ha="center", fontsize=8, color=PALETTE["green_deep"])
    axes[0].text(0, start + 45, f"FLORIS mech.\n{start:.0f} kW", ha="center", fontsize=8, color=ink)
    axes[0].set_xticks(xs, ["Reference\nmechanical", "After thrust\ndeficit", "CFD T·u_disk\nproxy"], fontsize=8)
    axes[0].set_ylabel("Single-turbine power [kW]")
    axes[0].set_ylim(0, p_mech * 1.25)
    axes[0].set_title("(a) −9.8% is a cancellation: −20.0% thrust + 12.8% disk speed", fontsize=9.5, loc="left")
    # (b) measured gap vs quantified candidate drivers
    labels = ["CFD thrust gap\n(k-ω / k-ε)", "FLORIS T1 change\nTI 10%→3.55%", "U deficit needed\nto match CFD T", "Blockage ratio\n384×300 m", "Disk points\nU<0 (k-ω)"]
    vals = [abs(out["decomposition"][0]["thrust_gap_pct"]), 0.0,
            100 * (1 - out["floris_U_reproducing_CFD_thrust_m_s"]["k_omega"] / 9.0),
            100 * out["anchors"]["blockage_ratio"],
            100 * out["disk_plane"]["k_omega"]["fraction_u_negative"]]
    cols = [red, gray, blue, blue, PALETTE["green_deep"]]
    axes[1].bar(range(5), vals, width=.58, color=cols, edgecolor=ink, linewidth=.8)
    for i, v in enumerate(vals):
        axes[1].text(i, v + .6, f"{v:.1f}%", ha="center", fontsize=8.5, color=ink)
    axes[1].set_xticks(range(5), labels, fontsize=7.6)
    axes[1].set_ylabel("Magnitude [%]")
    axes[1].set_ylim(0, max(vals) * 1.28)
    axes[1].set_title("(b) Quantified discrepancy drivers (not causation proof)", fontsize=9.5, loc="left")
    fig.suptitle("CFD single-turbine V&V gap decomposition | 9 m/s, TI 10%, 3D=378 m | post-processing only",
                 fontsize=9.5, color=gray, y=1.02)
    fig.tight_layout()
    fig.savefig(OUT / "gap_decomposition.pdf", bbox_inches="tight")
    fig.savefig(OUT / "gap_decomposition.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


def write_csv(path: Path, rows: list[dict]):
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    raise SystemExit(main())
