#!/usr/bin/env python3
"""Blind-safe G1 5D FLORIS forecast from independent single-turbine LUTs.

Never opens the double-wake measurement netCDFs. Requires FLORIS 4.7, NumPy,
CSV files in this directory. Output is a model forecast, not a measurement.
"""
from __future__ import annotations
import csv, hashlib, json
from pathlib import Path
import numpy as np
from floris import FlorisModel

HERE = Path(__file__).resolve().parent
SEALED = HERE.parents[1] / "孙承泽/20261219_G1数据保管/sealed"
D, HUB, U, RHO, SPACING = 1.1, 0.825, 5.73, 1.19, 5.5
TI_NOM, SHEAR = 0.135, 0.21


def read_tables():
    with (HERE / "g1_independent_cp_ct_curve.csv").open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    # One nominal operating point per inflow speed. The file's own source column
    # labels these values as a single-turbine OpenFAST-BEM numerical model.
    by_u = {float(r["U_ms"]): r for r in rows}
    us = sorted(by_u)
    p_kw = [float(by_u[u]["P_W_nom_rho119"]) / 1000.0 for u in us]
    ct = [float(by_u[u]["CT_nom"]) for u in us]
    return us, p_kw, ct


def yaw_factors(rpm: float):
    with (HERE / "g1_independent_yaw_loss_slice.csv").open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    points = [r for r in rows if abs(float(r["k_ver_shear"]) - 0.15) < 1e-8
              and abs(float(r["TSR"]) - 8.25) < 1e-8
              and abs(float(r["pitch_deg"]) - 0.5) < 1e-8
              and abs(float(r["yaw_deg"]) - 30.0) < 1e-8]
    points.sort(key=lambda r: float(r["rpm"]))
    if len(points) < 2 or rpm < float(points[0]["rpm"]) or rpm > float(points[-1]["rpm"]):
        raise ValueError("yaw-LUT rpm interpolation would extrapolate")
    return {
        k: float(np.interp(rpm, [float(r["rpm"]) for r in points],
                           [float(r[k]) for r in points]))
        for k in ("eta_cp", "eta_ct")
    }


def turbine_def(name, us, power, thrust, p_factor=1.0, ct_factor=1.0):
    return {
        "turbine_type": name, "hub_height": HUB, "rotor_diameter": D,
        "TSR": 8.25, "operation_model": "simple",
        "power_thrust_table": {
            "ref_air_density": RHO, "ref_tilt": 0.0,
            "cosine_loss_exponent_tilt": 0.0, "cosine_loss_exponent_yaw": 0.0,
            "wind_speed": us, "power": [x * p_factor for x in power],
            "thrust_coefficient": [x * ct_factor for x in thrust],
        },
        "multi_dimensional_cp_ct": False, "power_thrust_data_file": "",
        "floating_tilt_table": {"wind_speed": [2.0, 25.0], "tilt": [0.0, 0.0]},
        "correct_cp_ct_for_tilt": False,
    }


def simulate(ti: float, yaw_deg: float, velocity_model="gauss", deflection_model="gauss"):
    us, power, thrust = read_tables()
    # At U=5.73 m/s nominal rotor speed is interpolated from the exported curve;
    # hold the independent 5D yaw LUT factors at this target operating point.
    rpm_rows = list(csv.DictReader((HERE / "g1_independent_cp_ct_curve.csv").open(newline="", encoding="utf-8")))
    rpm = float(np.interp(U, [float(r["U_ms"]) for r in rpm_rows],
                          [float(r["omega_rpm_nom"]) for r in rpm_rows]))
    factors = yaw_factors(rpm) if yaw_deg else {"eta_cp": 1.0, "eta_ct": 1.0}
    t0 = turbine_def("G1_LUT_greedy", us, power, thrust)
    t1 = turbine_def("G1_LUT_yawed", us, power, thrust,
                     factors["eta_cp"], factors["eta_ct"])
    config = FlorisModel("defaults").core.as_dict()
    config["flow_field"]["reference_wind_height"] = HUB
    config["farm"]["layout_x"] = [0.0, SPACING]
    config["farm"]["layout_y"] = [0.0, 0.0]
    config["farm"]["turbine_type"] = [t1, t0] if yaw_deg else [t0, t0]
    config["wake"]["model_strings"].update({
        "velocity_model": velocity_model,
        "deflection_model": deflection_model,
        "turbulence_model": "crespo_hernandez",
    })
    m = FlorisModel(config)
    m.set(wind_speeds=[U], wind_directions=[270.0], wind_shear=SHEAR,
          reference_wind_height=HUB, turbulence_intensities=[ti], air_density=RHO,
          layout_x=[0.0, SPACING], layout_y=[0.0, 0.0],
          turbine_type=[t1, t0] if yaw_deg else [t0, t0],
          yaw_angles=[[float(yaw_deg), 0.0]])
    m.run()
    powers = np.asarray(m.get_turbine_powers(), dtype=float).reshape(-1)
    tis = np.asarray(m.get_turbine_TIs(), dtype=float).reshape(-1)
    if not np.isfinite(powers).all() or not np.isfinite(tis).all():
        raise RuntimeError("FLORIS produced non-finite outputs")
    return {"P1_W": float(powers[0]), "P2_W": float(powers[1]),
            "farm_W": float(powers.sum()), "TI_effective": [float(x) for x in tis],
            "yaw_lut_factors": factors, "rpm_at_inflow": rpm}


def main():
    primary = {}
    for yaw in (0.0, 30.0):
        primary[str(int(yaw))] = simulate(TI_NOM, yaw, "gauss", "gauss")
    ghat = 100.0 * (primary["30"]["farm_W"] / primary["0"]["farm_W"] - 1.0)
    # Locked selection rule: select yaw only for a forecast gain exceeding delta=1 pp.
    choice = "30" if ghat > 1.0 else "0"
    alternatives = {}
    for velocity, deflection in (("cc", "gauss"), ("gauss", "jimenez")):
        c0 = simulate(TI_NOM, 0.0, velocity, deflection)
        c30 = simulate(TI_NOM, 30.0, velocity, deflection)
        alternatives[f"{velocity}+{deflection}"] = {
            "yaw0": c0, "yaw30": c30,
            "g_hat_pp": 100.0 * (c30["farm_W"] / c0["farm_W"] - 1.0),
        }
    ti_sensitivity = {}
    for ti in (0.10, TI_NOM, 0.22):
        p0, p30 = simulate(ti, 0.0), simulate(ti, 30.0)
        ti_sensitivity[str(ti)] = {
            "yaw0_farm_W": p0["farm_W"], "yaw30_farm_W": p30["farm_W"],
            "g_hat_pp": 100.0 * (p30["farm_W"] / p0["farm_W"] - 1.0),
            "downstream_effective_TI_yaw0": p0["TI_effective"][1],
        }
    # Assert TI was consumed: downstream effective TI varies across explicit site TI cases.
    ti_out = [v["downstream_effective_TI_yaw0"] for v in ti_sensitivity.values()]
    if max(ti_out) - min(ti_out) < 1e-6:
        raise RuntimeError("TI sensitivity failed: FLORIS did not consume TI")
    out = {
        "status": "SEALED", "g_hat_pp": round(ghat, 6), "rule_choice": choice,
        "model": "FLORIS 4.7; Gaussian velocity + Crespo-Hernandez turbulence; Gaussian deflection",
        "input": {"D_m": D, "hub_height_m": HUB, "spacing_m": SPACING,
                  "wind_speed_m_s": U, "rho_kg_m3": RHO,
                  "TI_nominal": TI_NOM, "shear_alpha": SHEAR,
                  "yaw_cases_deg": [0.0, 30.0], "rotor_speed_rpm_interpolated": primary["30"]["rpm_at_inflow"]},
        "primary_results": primary, "alternative_models": alternatives,
        "TI_sensitivity": ti_sensitivity,
        "provenance": {
            "single_turbine_power_ct": "independent G1 numerical OpenFAST-BEM LUT export, Zenodo 18755240; not wind-tunnel measurements",
            "yaw_factors": "independent single-turbine 5D LUT, Zenodo 18755240; k=0.15, TSR=8.25, pitch=0.5 deg, rpm linearly interpolated; no extrapolation",
            "TI_and_shear": "user-provided gate patch: High-TI nominal 13.5%, shear alpha=0.21; sensitivity 10% and 22%",
            "unavailable_model_note": "FLORIS 4.7 does not expose a model named GCH; primary uses its Gauss velocity model with Crespo-Hernandez turbulence. CC velocity and Jimenez deflection are reported as alternatives, not mislabelled GCH.",
        },
        "assumptions": [
            "CSV nominal power/thrust curves are interpolated on wind speed; pitch/TSR schedule from the CSV is used as supplied.",
            "Yaw LUT is available only at selected RPM values; linear RPM interpolation at target U is used, and factors are held across the turbine power/thrust curve for the 30-degree operating case.",
            "FLORIS steady-state farm model; no dynamic controller, tower/drivetrain response, or experimental labels used.",
            "This is a sealed model forecast under the specified FLORIS model, not a validation result and not a claim that FLORIS GCH was run.",
        ],
        "blind_data_access": "DATA_test_37/42.nc not opened or read",
    }
    SEALED.mkdir(parents=True, exist_ok=True)
    target = SEALED / "g1_prediction_sealed.json"
    target.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    (SEALED / "SEAL_MANIFEST.sha256").write_text(f"{digest}  {target.name}\n", encoding="utf-8")
    print(json.dumps(out, indent=2, ensure_ascii=False))
    print("SHA256", digest)

if __name__ == "__main__":
    main()
