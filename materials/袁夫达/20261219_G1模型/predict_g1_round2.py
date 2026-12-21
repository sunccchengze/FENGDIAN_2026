#!/usr/bin/env python3
"""G1 Round 2 盲测前封存预测（29/34 Mod-TI；52/57 High-TI）。

- 只读白名单元数据（TestMatrix 镜像中的 Pitot 风速、时长、测线）与独立单机曲线 / 偏航 LUT。
- 永不打开 DATA_test_*.nc（本文件不导入 netCDF4，不引用任何测量文件）。
- 主轨道 floris_r2：FLORIS 4.7，显式传入 TI，各工况使用其自身 Pitot 风速。
- 辅助对照 pywake_cross_check（两条轨道严格分开记录，不混称）：
    pywake_fixed_ti01   ：旧未修路径（Bastankhah 2014，k=0.04 常数，站点 TI 固定 0.1）
    pywake_explicit_ti  ：已修路径（Niayifar & Porté-Agel 2016，站点 TI 显式传入）
- 等风速反事实：同一对内两工况共用基线 Pitot 风速，量化 Pitot 微差对 g_hat 的模型效应。
- 输出 sealed_r2/g1_round2_prediction_sealed.json 与 SEAL_MANIFEST_R2.sha256；写一次，禁止覆盖。

运行：python predict_g1_round2.py    （需要 floris==4.7、py-wake、numpy）
"""
from __future__ import annotations

import csv
import hashlib
import json
import sys
import warnings
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SEALED_R2 = ROOT / "materials/孙承泽/20261219_G1数据保管/sealed_r2"
OUT_NAME = "g1_round2_prediction_sealed.json"
MANIFEST_NAME = "SEAL_MANIFEST_R2.sha256"
SCRIPT_VERSION = "predict_g1_round2 v1 (2026-12-20)"

D, HUB, RHO, SPACING = 1.1, 0.825, 1.19, 5.5   # SPACING 5500 mm = 5.0 D（WT1 x=-5500, WT2 x=0）
DELTA_PP, EPS_PP = 1.0, 2.0                    # 开盲前锁定，与 Round 1 相同，禁改
YAW_DEG = 30.0
WD_DEG = 270.0
PITOT_NOTE = "TestMatrix 镜像 Pitot_wind_speed_ms-1"

# 白名单元数据与口径（TI / 剪切来自 g1_data_gate_patch_v2.json，WES §2.1.1）
PAIRS = {
    "29_34": dict(base=29, yaw=34, label="Mod-TI", ti=0.060, shear=0.14,
                  U_base=5.77, U_yaw=5.76, duration_base_s=1140, duration_yaw_s=3950,
                  wake_line="10D", literature_exposure_risk=True),
    "52_57": dict(base=52, yaw=57, label="High-TI", ti=0.135, shear=0.21,
                  U_base=5.74, U_yaw=5.76, duration_base_s=1130, duration_yaw_s=1000,
                  wake_line="7.5D", literature_exposure_risk=False),
}
# Round 1 参照（37/42）：按 Round 1 规格重算，不读取 sealed/ 下任何文件
REF_37_42 = dict(base=37, yaw=42, label="High-TI", ti=0.135, shear=0.21, U=5.73)
AUDIT_R1_GHAT_PP = -0.9483   # docs/audits/2026_12_19_g1_37_42.md 中封存 ĝ（仅用于复现核对）

LIMITATIONS = [
    "L1 [29/34] secondary_validation_literature_exposure_risk：TestMatrix 中 29/34 关联 "
    "https://wes.copernicus.org/articles/5/647/2020/ （WES 2020, 5/647）；对 29/34 的任何独立验证表述须带此风险标记。",
    "L2 [52/57] 同 5.0D 间距（WT1 x=-5500 mm，WT2 x=0），仅尾流测线由 10D 移至 7.5D；"
    "52/57 不是间距外推测试，不得表述为间距外推。",
    "L3 [全部] 起始时间 Test_Start_Data_Time 均为占位符 01-Jan-2016 00:00:00，无法辨识实验先后与日际漂移。",
    "L4 [52/57] Pitot 风速 +0.02 m/s（5.74→5.76）的模型效应由等风速反事实直接计算，不再使用三次方律一阶估计。",
    "L5 [29/34] Pitot 风速 −0.01 m/s（5.77→5.76）的模型效应同样由等风速反事实直接计算。",
    "L6 [单位] 单机功率均以 W 报告。FLORIS 以 kW 表输入、输出 W（与 Round 1 相同约定）；py_wake 以 W 表输入、输出 W。"
    "两者上游 WT1 基准差异须 < 1%（见 unit_consistency_check）。",
    "L7 [py_wake 辅助对照] PowerCtTabular 关闭内置 SimpleYawModel 与 DensityScale，偏航损失仅由同一 5D LUT 系数施加；"
    "偏航仅通过 Jimenez 偏转进入尾流。py_wake 轨道取轮毂高度风速，剪切指数不改变其轮毂风速。",
    "L8 [代理] 全部预测为独立单机 OpenFAST-BEM 查表 + 尾流模型的代理输出，不是风洞实测，不得称作实测。",
]


# ---------------------------------------------------------------- 独立单机输入（只读）
def read_table() -> dict:
    path = HERE / "g1_independent_cp_ct_curve.csv"
    with path.open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    by_u = {float(r["U_ms"]): r for r in rows}
    us = sorted(by_u)
    return dict(
        us=us,
        power_w=[float(by_u[u]["P_W_nom_rho119"]) for u in us],
        ct=[float(by_u[u]["CT_nom"]) for u in us],
        rpm=[float(by_u[u]["omega_rpm_nom"]) for u in us],
    )


def yaw_factors(rpm: float) -> dict:
    path = HERE / "g1_independent_yaw_loss_slice.csv"
    with path.open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    points = [r for r in rows if abs(float(r["k_ver_shear"]) - 0.15) < 1e-8
              and abs(float(r["TSR"]) - 8.25) < 1e-8
              and abs(float(r["pitch_deg"]) - 0.5) < 1e-8
              and abs(float(r["yaw_deg"]) - 30.0) < 1e-8]
    points.sort(key=lambda r: float(r["rpm"]))
    if len(points) < 2 or rpm < float(points[0]["rpm"]) or rpm > float(points[-1]["rpm"]):
        raise ValueError("yaw-LUT rpm 插值会外推，拒绝计算")
    return {k: float(np.interp(rpm, [float(r["rpm"]) for r in points],
                               [float(r[k]) for r in points]))
            for k in ("eta_cp", "eta_ct")}


def _yaw_and_rpm(U: float, yaw_deg: float):
    tab = read_table()
    rpm = float(np.interp(U, tab["us"], tab["rpm"]))
    fac = yaw_factors(rpm) if yaw_deg else {"eta_cp": 1.0, "eta_ct": 1.0}
    return tab, rpm, fac


# ---------------------------------------------------------------- 主轨道：FLORIS 4.7
def _floris_turbine(name, us, power_w, ct, p_factor=1.0, ct_factor=1.0) -> dict:
    return {
        "turbine_type": name, "hub_height": HUB, "rotor_diameter": D,
        "TSR": 8.25, "operation_model": "simple",
        "power_thrust_table": {
            "ref_air_density": RHO, "ref_tilt": 0.0,
            "cosine_loss_exponent_tilt": 0.0, "cosine_loss_exponent_yaw": 0.0,
            "wind_speed": us,
            "power": [x * p_factor for x in power_w],
            "thrust_coefficient": [x * ct_factor for x in ct],
        },
        "multi_dimensional_cp_ct": False, "power_thrust_data_file": "",
        "floating_tilt_table": {"wind_speed": [2.0, 25.0], "tilt": [0.0, 0.0]},
        "correct_cp_ct_for_tilt": False,
    }


def floris_power(U: float, ti: float, shear: float, yaw_deg: float) -> dict:
    from floris import FlorisModel

    tab, rpm, fac = _yaw_and_rpm(U, yaw_deg)
    # FLORIS 功率表按 kW 输入并输出 W（与 Round 1 相同约定：P_W/1000）
    p_kw = [x / 1000.0 for x in tab["power_w"]]
    t0 = _floris_turbine("G1_LUT_greedy", tab["us"], p_kw, tab["ct"])
    t1 = _floris_turbine("G1_LUT_yawed", tab["us"], p_kw, tab["ct"],
                         fac["eta_cp"], fac["eta_ct"])
    types = [t1, t0] if yaw_deg else [t0, t0]
    cfg = FlorisModel("defaults").core.as_dict()
    cfg["flow_field"]["reference_wind_height"] = HUB
    cfg["farm"]["layout_x"] = [0.0, SPACING]
    cfg["farm"]["layout_y"] = [0.0, 0.0]
    cfg["farm"]["turbine_type"] = types
    cfg["wake"]["model_strings"].update({
        "velocity_model": "gauss", "deflection_model": "gauss",
        "turbulence_model": "crespo_hernandez",
    })
    m = FlorisModel(cfg)
    m.set(wind_speeds=[U], wind_directions=[WD_DEG], wind_shear=shear,
          reference_wind_height=HUB, turbulence_intensities=[ti], air_density=RHO,
          layout_x=[0.0, SPACING], layout_y=[0.0, 0.0],
          turbine_type=types, yaw_angles=[[float(yaw_deg), 0.0]])
    m.run()
    p = np.asarray(m.get_turbine_powers(), dtype=float).reshape(-1)
    tis = np.asarray(m.get_turbine_TIs(), dtype=float).reshape(-1)
    if not (np.isfinite(p).all() and np.isfinite(tis).all()):
        raise RuntimeError("FLORIS 输出非有限值")
    return dict(WT1_W=float(p[0]), WT2_W=float(p[1]), Total_W=float(p.sum()),
                TI_downstream=float(tis[1]), rpm_at_inflow=rpm, yaw_lut_factors=fac)


# ---------------------------------------------------------------- 辅助对照：py_wake
def pywake_power(kind: str, U: float, ti: float, yaw_deg: float) -> dict:
    """kind = 'fixed'（旧未修路径，TI 固定 0.1）或 'explicit'（已修路径，TI 显式）。"""
    from py_wake.deflection_models import JimenezWakeDeflection
    from py_wake.literature.gaussian_models import Bastankhah_PorteAgel_2014, Niayifar_PorteAgel_2016
    from py_wake.site import UniformSite
    from py_wake.wind_turbines import WindTurbines
    from py_wake.wind_turbines.power_ct_functions import PowerCtTabular

    warnings.filterwarnings("ignore")
    tab, rpm, fac = _yaw_and_rpm(U, yaw_deg)
    ws = np.asarray(tab["us"], float)
    p = np.asarray(tab["power_w"], float)
    ct = np.asarray(tab["ct"], float)
    # additional_models=[]：关闭 py_wake 内置 SimpleYawModel(exp=2) 与 DensityScale，
    # 否则偏航损失被重复计入（探针：30° 时上游功率比 0.502）。偏航损失仅由同一 LUT 系数施加。
    pc_greedy = PowerCtTabular(ws=ws, power=p, power_unit="W", ct=ct, additional_models=[])
    pc_yawed = PowerCtTabular(ws=ws, power=p * fac["eta_cp"], power_unit="W", ct=ct * fac["eta_ct"],
                              additional_models=[])
    wts = WindTurbines(names=["G1_LUT_greedy", "G1_LUT_yawed"], diameters=[D, D],
                       hub_heights=[HUB, HUB], powerCtFunctions=[pc_greedy, pc_yawed])
    if kind == "fixed":
        site = UniformSite(p_wd=[1.0], ti=0.1, ws=[U])
        wf = Bastankhah_PorteAgel_2014(site=site, windTurbines=wts, k=0.04,
                                       deflectionModel=JimenezWakeDeflection())
    elif kind == "explicit":
        site = UniformSite(p_wd=[1.0], ti=float(ti), ws=[U])
        wf = Niayifar_PorteAgel_2016(site=site, windTurbines=wts,
                                     deflectionModel=JimenezWakeDeflection())
    else:
        raise ValueError(kind)
    types = [1, 0] if yaw_deg else [0, 0]
    yaw = np.array([[float(yaw_deg)], [0.0]])
    sim = wf(x=[0.0, SPACING], y=[0.0, 0.0], wd=[WD_DEG], ws=[U],
             type=types, yaw=yaw, tilt=np.zeros((2, 1)))
    pw = np.asarray(sim.Power.values, dtype=float).reshape(-1)
    if not np.isfinite(pw).all():
        raise RuntimeError("py_wake 输出非有限值")
    return dict(WT1_W=float(pw[0]), WT2_W=float(pw[1]), Total_W=float(pw.sum()),
                rpm_at_inflow=rpm, yaw_lut_factors=fac)


TRACKS = {
    "floris_r2": lambda U, ti, shear, yaw: floris_power(U, ti, shear, yaw),
    "pywake_fixed_ti01": lambda U, ti, shear, yaw: pywake_power("fixed", U, ti, yaw),
    "pywake_explicit_ti": lambda U, ti, shear, yaw: pywake_power("explicit", U, ti, yaw),
}


# ---------------------------------------------------------------- 计算（纯计算，不写文件）
def pair_prediction(track_fn, *, U_base: float, U_yaw: float, ti: float, shear: float) -> dict:
    base = track_fn(U_base, ti, shear, 0.0)
    yaw = track_fn(U_yaw, ti, shear, YAW_DEG)
    g = 100.0 * (yaw["Total_W"] / base["Total_W"] - 1.0)
    return dict(
        U_base_ms=U_base, U_yaw_ms=U_yaw, TI=ti, shear=shear,
        base=dict(WT1_W=base["WT1_W"], WT2_W=base["WT2_W"], Total_W=base["Total_W"]),
        yaw=dict(WT1_W=yaw["WT1_W"], WT2_W=yaw["WT2_W"], Total_W=yaw["Total_W"]),
        g_hat_pp=g,
    )


def action_from_ghat(g_hat_pp: float) -> str:
    """锁定规则：仅当预测增益超过 δ=1 pp 时选 +30，否则 0。HOLD 只在开盲后由判据给出。"""
    return "+30" if g_hat_pp > DELTA_PP else "0"


def decision_block(g_hat_pp: float) -> dict:
    return dict(
        action=action_from_ghat(g_hat_pp),
        eps_pp=EPS_PP,
        delta_pp=DELTA_PP,
        decision_boundary_pp=[-DELTA_PP, DELTA_PP],
        tolerance_band_pp=[round(g_hat_pp - EPS_PP, 6), round(g_hat_pp + EPS_PP, 6)],
        verdict_rule="HOLD/GO/NO-GO 由 g1_unblind_r2.decide（锁定判据）在开盲后给出，本封存文件不预先给出裁决",
    )


def ti_consumption_checks() -> dict:
    """QC：显式 TI 必须被 FLORIS 与 py_wake explicit 轨道消费；py_wake fixed 轨道不消费（记录，不作断言失败）。"""
    U, sh, yaw = 5.77, 0.14, 0.0
    f_lo = floris_power(U, 0.060, sh, yaw)
    f_hi = floris_power(U, 0.135, sh, yaw)
    e_lo = pywake_power("explicit", U, 0.060, yaw)
    e_hi = pywake_power("explicit", U, 0.135, yaw)
    x_lo = pywake_power("fixed", U, 0.060, yaw)
    x_hi = pywake_power("fixed", U, 0.135, yaw)
    out = dict(
        floris_r2=dict(TI_downstream_lo=f_lo["TI_downstream"], TI_downstream_hi=f_hi["TI_downstream"],
                       WT2_lo_W=f_lo["WT2_W"], WT2_hi_W=f_hi["WT2_W"]),
        pywake_explicit_ti=dict(WT2_lo_W=e_lo["WT2_W"], WT2_hi_W=e_hi["WT2_W"]),
        pywake_fixed_ti01=dict(WT2_lo_W=x_lo["WT2_W"], WT2_hi_W=x_hi["WT2_W"]),
    )
    out["floris_r2"]["ti_consumed"] = bool(abs(f_hi["TI_downstream"] - f_lo["TI_downstream"]) > 1e-9)
    out["pywake_explicit_ti"]["ti_consumed"] = bool(abs(e_hi["WT2_W"] - e_lo["WT2_W"]) > 1.0)
    out["pywake_fixed_ti01"]["ti_consumed"] = bool(abs(x_hi["WT2_W"] - x_lo["WT2_W"]) > 1.0)
    if not out["floris_r2"]["ti_consumed"]:
        raise RuntimeError("TI 自检失败：FLORIS 未消费显式 TI")
    if not out["pywake_explicit_ti"]["ti_consumed"]:
        raise RuntimeError("TI 自检失败：py_wake explicit 未消费显式 TI")
    return out


def unit_consistency_check() -> dict:
    """单位与口径自检：上游 WT1（无尾流）在两条模型上的基准功率应一致（同一表、同一风速）。"""
    f = floris_power(5.77, 0.060, 0.14, 0.0)
    x = pywake_power("fixed", 5.77, 0.1, 0.0)
    rel = abs(f["WT1_W"] / x["WT1_W"] - 1.0)
    out = dict(U_ms=5.77, floris_WT1_W=f["WT1_W"], pywake_WT1_W=x["WT1_W"],
               rel_diff=round(rel, 6), tolerance=0.01,
               note="FLORIS 与 py_wake 的 WT1 基准差异来自风速处理（py_wake 取轮毂风速）；须 < 1%。")
    if rel >= 0.01:
        raise RuntimeError(f"单位/口径自检失败：WT1 相对差 {rel:.4%} ≥ 1%")
    return out


def relative_to(ref: dict, cur: dict) -> dict:
    def pct(a, b):
        return round(100.0 * (a / b - 1.0), 6)
    return dict(
        g_hat_pp_R1=round(ref["g_hat_pp"], 6),
        delta_g_pp=round(cur["g_hat_pp"] - ref["g_hat_pp"], 6),
        base_Total_pct_vs_R1=pct(cur["base"]["Total_W"], ref["base"]["Total_W"]),
        yaw_Total_pct_vs_R1=pct(cur["yaw"]["Total_W"], ref["yaw"]["Total_W"]),
        base_WT1_pct_vs_R1=pct(cur["base"]["WT1_W"], ref["base"]["WT1_W"]),
        base_WT2_pct_vs_R1=pct(cur["base"]["WT2_W"], ref["base"]["WT2_W"]),
        yaw_WT1_pct_vs_R1=pct(cur["yaw"]["WT1_W"], ref["yaw"]["WT1_W"]),
        yaw_WT2_pct_vs_R1=pct(cur["yaw"]["WT2_W"], ref["yaw"]["WT2_W"]),
    )


def reference_37_42(track_name: str) -> dict:
    r = REF_37_42
    return pair_prediction(TRACKS[track_name], U_base=r["U"], U_yaw=r["U"], ti=r["ti"], shear=r["shear"])


def compute_all() -> dict:
    ref_floris = reference_37_42("floris_r2")
    repro = dict(
        g_hat_R1_recomputed_pp=round(ref_floris["g_hat_pp"], 6),
        audit_doc_R1_ghat_pp=AUDIT_R1_GHAT_PP,
        abs_diff_pp=round(abs(ref_floris["g_hat_pp"] - AUDIT_R1_GHAT_PP), 6),
        note="仅用于代码复现核对；37/42 由 Round 1 规格重算，未读取 sealed/。",
    )
    pairs = {}
    for name, p in PAIRS.items():
        tracks = {}
        for tname in ("floris_r2", "pywake_fixed_ti01", "pywake_explicit_ti"):
            fn = TRACKS[tname]
            main = pair_prediction(fn, U_base=p["U_base"], U_yaw=p["U_yaw"], ti=p["ti"], shear=p["shear"])
            eq = pair_prediction(fn, U_base=p["U_base"], U_yaw=p["U_base"], ti=p["ti"], shear=p["shear"])
            ref = reference_37_42(tname)
            block = dict(
                track=tname,
                primary=dict(main, **decision_block(main["g_hat_pp"])),
                equal_U_counterfactual=dict(
                    U_both_ms=p["U_base"], g_hat_pp=round(eq["g_hat_pp"], 6),
                    pitot_effect_pp=round(main["g_hat_pp"] - eq["g_hat_pp"], 6),
                    base=eq["base"], yaw=eq["yaw"],
                ),
                vs_37_42=relative_to(ref, main),
                reference_37_42=dict(g_hat_pp=round(ref["g_hat_pp"], 6), base=ref["base"], yaw=ref["yaw"]),
            )
            tracks[tname] = block
        pairs[name] = dict(
            base_test=p["base"], yaw_test=p["yaw"], label=p["label"],
            wake_line=p["wake_line"], duration_base_s=p["duration_base_s"], duration_yaw_s=p["duration_yaw_s"],
            pitot_source=PITOT_NOTE,
            literature_exposure_risk=p["literature_exposure_risk"],
            tracks=tracks,
        )
    return dict(
        pairs=pairs,
        reference_37_42_floris_r2=dict(base_U_ms=REF_37_42["U"], TI=REF_37_42["ti"],
                                       shear=REF_37_42["shear"], g_hat_pp=round(ref_floris["g_hat_pp"], 6),
                                       base=ref_floris["base"], yaw=ref_floris["yaw"]),
        reproduction_check=repro,
        ti_consumption_checks=ti_consumption_checks(),
        unit_consistency_check=unit_consistency_check(),
    )


# ---------------------------------------------------------------- 封存（写一次）
def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


MANIFEST_LIMITS = [LIMITATIONS[0], LIMITATIONS[1], LIMITATIONS[2]]  # L1 文献暴露；L2 同间距换测线；L3 时间占位符


def manifest_text(digest: str, target_name: str) -> str:
    """manifest：哈希行 + 3 条限制（以 # 开头的注释行，不影响哈希校验）。"""
    lines = [f"{digest}  {target_name}"]
    lines += [f"# {x}" for x in MANIFEST_LIMITS]
    return "\n".join(lines) + "\n"


def build_document(result: dict) -> dict:
    return dict(
        status="SEALED",
        schema="g1_round2_prediction_v1",
        script=SCRIPT_VERSION,
        scope="G1 Round 2：29/34（Mod-TI）与 52/57（High-TI）。代理预测，不是风洞测量。",
        label="代理",
        primary_track="floris_r2",
        auxiliary_track_group="pywake_cross_check（pywake_fixed_ti01 与 pywake_explicit_ti 分开记录，不混称）",
        locked=dict(delta_pp=DELTA_PP, eps_pp=EPS_PP, yaw_deg=YAW_DEG, wd_deg=WD_DEG,
                    spacing_m=SPACING, D_m=D, hub_height_m=HUB, rho_kg_m3=RHO),
        inputs=dict(
            source_matrix="materials/孙承泽/20261219_G1数据保管/raw/TestMatrix_xlsx_镜像.md",
            tables="g1_independent_cp_ct_curve.csv; g1_independent_yaw_loss_slice.csv（独立单机 OpenFAST-BEM LUT，Zenodo 18755240，非风洞测量）",
            TI_shear_source="g1_data_gate_patch_v2.json（WES §2.1.1）：Mod-TI 6.0% / 0.14；High-TI 13.5% / 0.21",
            ref_37_42="按 Round 1 规格（U=5.73 m/s，TI=13.5%，α=0.21）重算；未读取 sealed/",
        ),
        **result,
        limitations=LIMITATIONS,
        blind_data_access="DATA_test_29.nc / DATA_test_34.nc / DATA_test_52.nc / DATA_test_57.nc 未打开、未读取；无任何功率通道读取",
    )


def main() -> int:
    target = SEALED_R2 / OUT_NAME
    manifest = SEALED_R2 / MANIFEST_NAME
    if target.exists() or manifest.exists():
        print(f"[REFUSE] 已存在封存文件，拒绝覆盖：{target.name} / {manifest.name}", file=sys.stderr)
        return 3
    result = compute_all()
    doc = build_document(result)
    SEALED_R2.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    digest = sha256_file(target)
    manifest.write_text(manifest_text(digest, target.name), encoding="utf-8")
    print(f"sealed: {target}")
    print(f"SHA256 {digest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
