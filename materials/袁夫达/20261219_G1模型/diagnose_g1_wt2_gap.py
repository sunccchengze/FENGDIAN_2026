#!/usr/bin/env python3
"""G1 Round 2 · WT2 功率分歧诊断（只读；不是预测，不改封存件）。

范围与约束
- 不打开任何 DATA_test_*.nc；不写入 sealed/ 或 sealed_r2/；不运行开盲脚本。
- 读取：predict_g1_round2.py（复用其 LUT、配置与封存轨道函数）、封存 JSON（只读，核对哈希与数值）、
  两个 Python 库的源码（用于取行号）。
- 输出：源码锚点（文件:行号）、库内中间量对照表、解析高斯重构与 7 因子 Shapley 消融、
  库默认项敏感性、默认失败检查清单（全部初始 false，仅凭计算结果置 true）、二元判定。

运行（需 floris==4.7、py-wake==2.6.20、h5py、h5netcdf、numpy、scipy）：
    python diagnose_g1_wt2_gap.py
"""
from __future__ import annotations

import hashlib
import inspect
import itertools
import json
import sys
import warnings
from math import factorial
from pathlib import Path

import numpy as np
from scipy.optimize import curve_fit

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import predict_g1_round2 as P  # noqa: E402  只读复用：LUT、配置、封存轨道函数

warnings.filterwarnings("ignore")
ROOT = HERE.parents[2]
SEALED_JSON = ROOT / "materials/孙承泽/20261219_G1数据保管/sealed_r2/g1_round2_prediction_sealed.json"
SEALED_SHA = "1adf23f33b0b6a4f3fbc89ffaf90caf2a0810ef01e577e1dfe118688c9cd7abd"
TOL_LIB_W = 0.02          # 端点重构容差（W），约占 WT2 功率的 0.2 %

D, H, RHO, DW = P.D, P.HUB, P.RHO, P.SPACING          # DW = 5.5 m = 5.0 D
TAB = P.read_table()
US = np.asarray(TAB["us"], float)
PT = np.asarray(TAB["power_w"], float)                 # W（rho = 1.19）
CT = np.asarray(TAB["ct"], float)
YS = np.linspace(-0.55, 0.55, 41)
PAIRS = {"29_34": P.PAIRS["29_34"], "52_57": P.PAIRS["52_57"]}
TRACK_KEYS = {"floris_r2": "floris_r2", "pywake_explicit_ti": "pywake_explicit_ti", "pywake_fixed_ti01": "pywake_fixed_ti01"}

KEYS = ["sig0", "origin", "k", "shear_wt1", "shear_wt2", "foot", "rule"]
FACTORS = ["F1 初始宽度 σ0 (ε·D vs D/2√2)", "F2 远场起点 x0", "F3 扩展率 k",
           "F4 WT1 剪切→有效风速/ct", "F5 WT2 剪切→剖面", "F6 转子采样覆盖", "F7 速度平均规则"]
FLOR_VAL = dict(sig0="F", origin="F", k="F", shear_wt1="F", shear_wt2="F", foot="floris3x3", rule="cubic")
PY_VAL = dict(sig0="P", origin="P", k="P", shear_wt1="P", shear_wt2="P", foot="disc", rule="linear")

CHECKS: dict[str, dict] = {}


def check(cid: str, desc: str, ok: bool, ev: str) -> None:
    """Default-FAIL：ok 必须由调用处的计算结果给出。"""
    CHECKS[cid] = dict(desc=desc, ok=bool(ok), ev=ev)


def src_ref(path: Path, pattern: str) -> str:
    for i, line in enumerate(path.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
        if pattern in line:
            return f"{path.name}:{i}"
    return "NOT FOUND"


# ----------------------------------------------------------------- FLORIS（与封存口径一致的参数化）
from floris import FlorisModel  # noqa: E402


def floris_run(U, TI, shear, yaw=0.0, wd=270.0, x=(0.0, DW), flags=None, defl="gauss", turb="crespo_hernandez"):
    tab, rpm, fac = P._yaw_and_rpm(U, yaw)
    p_kw = [v / 1000.0 for v in TAB["power_w"]]
    t0 = P._floris_turbine("G1_LUT_greedy", TAB["us"], p_kw, TAB["ct"])
    t1 = P._floris_turbine("G1_LUT_yawed", TAB["us"], p_kw, TAB["ct"], fac["eta_cp"], fac["eta_ct"])
    types = [t1, t0] if yaw else [t0, t0]
    cfg = FlorisModel("defaults").core.as_dict()
    cfg["flow_field"]["reference_wind_height"] = H
    cfg["farm"]["layout_x"] = list(x)
    cfg["farm"]["layout_y"] = [0.0, 0.0]
    cfg["farm"]["turbine_type"] = types
    cfg["wake"]["model_strings"].update({"velocity_model": "gauss", "deflection_model": defl,
                                         "turbulence_model": turb})
    for k, v in (flags or {}).items():
        cfg["wake"][k] = v
    m = FlorisModel(cfg)
    m.set(wind_speeds=[U], wind_directions=[wd], wind_shear=shear, reference_wind_height=H,
          turbulence_intensities=[TI], air_density=RHO, layout_x=list(x), layout_y=[0.0, 0.0],
          turbine_type=types, yaw_angles=[[yaw, 0.0]])
    m.run()
    return m


def floris_out(m) -> dict:
    p = np.asarray(m.get_turbine_powers()).reshape(-1)
    ti = np.asarray(m.get_turbine_TIs()).reshape(-1)
    ct = np.asarray(m.get_turbine_thrust_coefficients()).reshape(-1)
    ue = np.asarray(m.turbine_average_velocities).reshape(-1)
    return dict(P1=float(p[0]), P2=float(p[1]), TI1=float(ti[0]), TI2=float(ti[1]),
                ct1=float(ct[0]), ct2=float(ct[1]), U1=float(ue[0]), U2=float(ue[1]))


def fit_profile(ys, u, Uref):
    f = lambda y, A, s, y0: Uref * (1 - A * np.exp(-(y - y0) ** 2 / (2 * s ** 2)))  # noqa: E731
    (A, s, y0), _ = curve_fit(f, ys, u, p0=[0.5, 0.4, 0.0])
    return dict(A=float(A), sigma=float(abs(s)), y0=float(y0), maxres=float(np.max(np.abs(f(ys, A, s, y0) - u))))


def floris_profile(m, U) -> dict:
    u = np.array([m.sample_flow_at_points(np.array([DW - 0.1]), np.array([y]), np.array([H]))[0][0] for y in YS])
    return fit_profile(YS, u, U)


# ----------------------------------------------------------------- py_wake（与封存 pywake_power 相同的构造）
from py_wake.deflection_models import JimenezWakeDeflection  # noqa: E402
from py_wake.flow_map import XYGrid  # noqa: E402
from py_wake.literature.gaussian_models import Bastankhah_PorteAgel_2014, Niayifar_PorteAgel_2016  # noqa: E402
from py_wake.rotor_avg_models.rotor_avg_model import RotorCenter  # noqa: E402
from py_wake.site import UniformSite  # noqa: E402
from py_wake.wind_turbines import WindTurbines  # noqa: E402
from py_wake.wind_turbines.power_ct_functions import PowerCtTabular  # noqa: E402


def py_run(U, TI, kind="explicit", yaw=0.0, defl=True, eff_ti=True, rotor_avg=True):
    """kind='explicit'：Niayifar 2016（封存 pywake_explicit_ti）；kind='fixed'：Bastankhah 2014，k=0.04，站点 TI=0.1（封存 pywake_fixed_ti01）。"""
    tab, rpm, fac = P._yaw_and_rpm(U, yaw)
    pc_g = PowerCtTabular(ws=US, power=PT, power_unit="W", ct=CT, additional_models=[])
    pc_y = PowerCtTabular(ws=US, power=PT * fac["eta_cp"], power_unit="W", ct=CT * fac["eta_ct"], additional_models=[])
    wts = WindTurbines(names=["g", "y"], diameters=[D, D], hub_heights=[H, H], powerCtFunctions=[pc_g, pc_y])
    dm = JimenezWakeDeflection() if defl else None
    if kind == "explicit":
        site = UniformSite(p_wd=[1.0], ti=float(TI), ws=[U])
        kw = dict(site=site, windTurbines=wts, deflectionModel=dm, use_effective_ti=eff_ti)
        if not rotor_avg:
            kw["rotorAvgModel"] = RotorCenter()
        wf = Niayifar_PorteAgel_2016(**kw)
    else:
        site = UniformSite(p_wd=[1.0], ti=0.1, ws=[U])
        wf = Bastankhah_PorteAgel_2014(site=site, windTurbines=wts, k=0.04, deflectionModel=dm)
    types = [1, 0] if yaw else [0, 0]
    yawarr = np.array([[float(yaw)], [0.0]])
    call = dict(x=[0.0, DW], y=[0.0, 0.0], wd=[P.WD_DEG], ws=[U], type=types)
    if defl:                                 # py_wake 仅在启用偏转模型时接受 yaw/tilt 关键字
        call.update(yaw=yawarr, tilt=np.zeros((2, 1)))
    sim = wf(**call)
    pw = np.asarray(sim.Power.values, float).reshape(-1)
    return dict(P1=float(pw[0]), P2=float(pw[1]),
                WS2=float(np.asarray(sim.WS_eff.values).reshape(-1)[1]),
                TI2=float(np.asarray(sim.TI_eff.values).reshape(-1)[1]),
                ct1=float(np.asarray(sim.CT.values).reshape(-1)[0]),
                ct2=float(np.asarray(sim.CT.values).reshape(-1)[1]), sim=sim)


def py_profile(sim, U) -> dict:
    fm = sim.flow_map(grid=XYGrid(x=[DW - 0.1], y=YS, h=H))
    ws = np.asarray(fm.WS_eff.values, float).reshape(-1)
    return fit_profile(YS, ws, U)


# ----------------------------------------------------------------- 解析重构（同一高斯族的显式公式）
def footprint(kind: str):
    if kind == "floris3x3":                                   # FLORIS TurbineGrid：±R/2 的 3×3 等权网格
        g = np.array([-R_ / 2, 0.0, R_ / 2])
        yy, zz = np.meshgrid(g, g, indexing="ij")
        return yy.ravel(), zz.ravel(), np.full(9, 1 / 9)
    xr, wr = np.polynomial.legendre.leggauss(40)              # 全盘：径向 Gauss-Legendre（r∈[0,R]）× 方位均匀
    r = R_ * (xr + 1) / 2
    wr = R_ / 2 * wr
    th = np.linspace(0, 2 * np.pi, 72, endpoint=False)
    rr, tt = np.meshgrid(r, th, indexing="ij")
    W = np.outer(wr * r, np.full(72, 2 * np.pi / 72)) / (np.pi * R_ ** 2)   # ∑W = 1（面积平均）
    return (rr * np.cos(tt)).ravel(), (rr * np.sin(tt)).ravel(), W.ravel()


R_ = D / 2


def rule_avg(u, w, rule: str) -> float:
    return float(np.cbrt(np.sum(w * u ** 3))) if rule == "cubic" else float(np.sum(w * u))


def recon(U, TI, alpha, sw: dict, ct_override=None) -> dict:
    y, z_rel, w = footprint(sw["foot"])
    z = H + z_rel
    prof = (z / H) ** alpha if alpha else np.ones_like(z)
    u_wt1 = U * prof if sw["shear_wt1"] == "F" else np.full_like(z, U)
    U1 = rule_avg(u_wt1, w, sw["rule"])
    ct1 = float(np.interp(U1, US, CT)) if ct_override is None else float(ct_override)
    P1 = float(np.interp(U1, US, PT))
    if sw["sig0"] == "F":
        a = D / (2 * np.sqrt(2))              # FLORIS gauss.py:80 对任意 ct 化简为 D/(2√2)（K09 验证）
    else:
        beta = 0.5 * (1 + np.sqrt(1 - ct1)) / np.sqrt(1 - ct1)
        a = 0.2 * np.sqrt(beta) * D           # py_wake gaussian.py:41 ε·D，ceps=0.2
    if sw["origin"] == "F":
        s = np.sqrt(1 - ct1)
        b = D * (1 + s) / (np.sqrt(2) * (4 * 0.58 * TI + 2 * 0.077 * (1 - s)))  # gauss.py:90-94（x0−x_i）
    else:
        b = 0.0                               # py_wake：σ = k·Δx + ε·D，Δx 自源起算（gaussian.py:45）
    k = (0.38 * TI + 0.004) if sw["k"] == "F" else (0.3837 * TI + 0.003678)  # gauss.py:158；literature/gaussian_models.py:86
    if sw["origin"] == "F" and DW < b:
        raise ValueError("WT2 落在近尾流区，本重构未覆盖")
    sig = a + k * (DW - b)
    C = 1 - np.sqrt(np.clip(1 - ct1 * D ** 2 / (8 * sig ** 2), 0, 1))  # gauss.py:224；gaussian.py:57-59（经 min(1,·) 等价）
    d = C * np.exp(-(y ** 2 + z_rel ** 2) / (2 * sig ** 2))
    u_wt2 = (U * prof if sw["shear_wt2"] == "F" else np.full_like(z, U)) * (1 - d)
    U2 = rule_avg(u_wt2, w, sw["rule"])
    return dict(U1=U1, ct1=ct1, P1=P1, sig0=a, x0_minus_xi=b, k=k, sigma=sig, C_centre=C,
                U2=U2, P2=float(np.interp(U2, US, PT)))


def sw_from_set(S: set) -> dict:
    return {kk: (FLOR_VAL[kk] if i in S else PY_VAL[kk]) for i, kk in enumerate(KEYS)}


def shapley(vfun, n: int) -> np.ndarray:
    phi = np.zeros(n)
    for i in range(n):
        others = [j for j in range(n) if j != i]
        for r in range(n):
            wgt = factorial(r) * factorial(n - r - 1) / factorial(n)
            for S in itertools.combinations(others, r):
                phi[i] += wgt * (vfun(set(S) | {i}) - vfun(set(S)))
    return phi


# ----------------------------------------------------------------- 主流程
def main() -> int:
    print("=" * 100)
    print("G1 Round 2 · WT2 功率分歧诊断（只读）")
    print("=" * 100)

    # §0 封存件与数据范围
    sealed_sha = hashlib.sha256(SEALED_JSON.read_bytes()).hexdigest()
    sealed = json.loads(SEALED_JSON.read_text(encoding="utf-8"))
    check("K00", "封存 JSON 哈希与登记一致", sealed_sha == SEALED_SHA, sealed_sha[:16] + "…")
    import subprocess
    gs = subprocess.run(["git", "-C", str(ROOT), "status", "--porcelain", "--",
                         "materials/孙承泽/20261219_G1数据保管/sealed", "materials/孙承泽/20261219_G1数据保管/sealed_r2"],
                        capture_output=True, text=True, check=False)
    check("K17", "sealed/ 与 sealed_r2/ 无未提交改动（git status 为空）",
          gs.returncode == 0 and gs.stdout.strip() == "",
          f"git returncode={gs.returncode}，改动行数={len(gs.stdout.strip().splitlines()) if gs.stdout.strip() else 0}")

    # §1 源码锚点（文件:行号，由脚本检索）
    fl = Path(sys.modules["floris"].__file__).parent
    pyw = Path(sys.modules["py_wake"].__file__).parent
    anchors = [
        ("FLORIS 初始宽度 σz0", fl / "core/wake_velocity/gauss.py", "sigma_z0 = rotor_diameter_i * 0.5"),
        ("FLORIS 远场起点 x0 分子", fl / "core/wake_velocity/gauss.py", "x0 *= rotor_diameter_i * cosd(yaw_angle) * (1 + np.sqrt(1 - ct_i) )"),
        ("FLORIS 扩展率 ky", fl / "core/wake_velocity/gauss.py", "ky = self.ka * turbulence_intensity_i + self.kb"),
        ("FLORIS 远场 alpha 默认 0.58", fl / "core/wake_velocity/gauss.py", "alpha: float = field(default=0.58)"),
        ("FLORIS 亏损中心 d", fl / "core/wake_velocity/gauss.py", "d = np.clip(1 - (Ct"),
        ("FLORIS 转子网格覆盖比 0.5", fl / "core/grid.py", "radius_ratio = 0.5"),
        ("FLORIS 默认 cubic-mean（TurbineGrid）", fl / "core/grid.py", "average_method = \"cubic-mean\""),
        ("FLORIS 立方平均实现", fl / "core/rotor_velocity.py", "return np.cbrt(np.mean(array ** 3.0, axis=axis))"),
        ("FLORIS 功率插值 interp1d", fl / "core/turbine/operation_models.py", "power_interpolator = interp1d("),
        ("FLORIS 默认 次级转向 true", fl / "default_inputs.yaml", "enable_secondary_steering: true"),
        ("FLORIS 默认 偏航附加恢复 true", fl / "default_inputs.yaml", "enable_yaw_added_recovery: true"),
        ("FLORIS 默认 横向速度 true", fl / "default_inputs.yaml", "enable_transverse_velocities: true"),
        ("py ε = ceps·√β", pyw / "deficit_models/gaussian.py", "return self._ceps * np.sqrt(beta_ilk)"),
        ("py σ = k·Δx + ε·D", pyw / "deficit_models/gaussian.py", "self.epsilon_ilk(ct_ilk, **kwargs)[:, na] * D_src_il[:, na, :, na]"),
        ("py 亏损中心 min(1,·)", pyw / "deficit_models/gaussian.py", "deficit_centre_ijlk = WS_ref_ijlk * np.minimum(1,"),
        ("py 剖面指数", pyw / "deficit_models/gaussian.py", "exponent_ijlk = -1 / (2 * sigma_sqr_ijlk) * cw_ijlk**2"),
        ("py Niayifar k = a1·TI + a2", pyw / "deficit_models/gaussian.py", "k_ilk = k_ilk + self.a[0] * TI_ref_ilk"),
        ("py Niayifar a 默认", pyw / "literature/gaussian_models.py", "a=[0.3837, 0.003678]"),
        ("py ct2a_mom1d", pyw / "deficit_models/utils.py", "return 0.5 * (1. - np.sqrt(1. - np.minimum(1, ct)))"),
        ("py Niayifar 默认转子平均=GaussianOverlap", pyw / "literature/gaussian_models.py", "rotorAvgModel=GaussianOverlapAvgModel(),"),
        ("py 重叠平均类", pyw / "rotor_avg_models/gaussian_overlap_model.py", "class GaussianOverlapAvgModel(RotorAvgModel):"),
        ("py 功率插值 linear", pyw / "wind_turbines/power_ct_functions.py", "method='linear'"),
        ("py UniformSite（无剪切）", pyw / "site/xrsite.py", "class UniformSite(XRSite):"),
        ("predict：kW 输入（P_W/1000）", HERE / "predict_g1_round2.py", "p_kw = [x / 1000.0 for x in tab[\"power_w\"]]"),
        ("predict：FLORIS 剪切参数", HERE / "predict_g1_round2.py", "wind_shear=shear"),
    ]
    refs = {}
    print("\n§1 源码锚点（文件:行号）")
    for name, path, pat in anchors:
        ref = src_ref(path, pat)
        refs[name] = ref
        print(f"  {name:42s} {ref}")
    check("K24", "全部源码锚点可检索到（否则下列引用不可信）", all(v != "NOT FOUND" for v in refs.values()),
          f"{sum(v != 'NOT FOUND' for v in refs.values())}/{len(refs)} 找到")
    py_bast_src = inspect.getsource(Bastankhah_PorteAgel_2014.__init__)
    py_bast_rot = "rotorAvgModel=None" in py_bast_src
    check("K25", "py fixed 轨道（Bastankhah 2014）转子平均为 None（点中心）", py_bast_rot,
          f"Bastankhah_PorteAgel_2014.__init__ 含 rotorAvgModel=None：{py_bast_rot}（gaussian_models.py:31）")

    # 封存复现（直接调用封存脚本的函数）
    lib = {}
    print("\n§2 封存复现与库内中间量（x=5.4 m 剖面拟合；Uref=自由流轮毂风速）")
    for pname, p in PAIRS.items():
        U, TI, al = p["U_base"], p["ti"], p["shear"]
        sf = P.floris_power(U, TI, al, 0.0)
        se = P.pywake_power("explicit", U, TI, 0.0)
        sx = P.pywake_power("fixed", U, TI, 0.0)
        sb = sealed["pairs"][pname]["tracks"]
        ok = (abs(sf["WT2_W"] - sb["floris_r2"]["primary"]["base"]["WT2_W"]) < 1e-6
              and abs(se["WT2_W"] - sb["pywake_explicit_ti"]["primary"]["base"]["WT2_W"]) < 1e-6
              and abs(sx["WT2_W"] - sb["pywake_fixed_ti01"]["primary"]["base"]["WT2_W"]) < 1e-6)
        check(f"K12-{pname}", f"{pname} 封存脚本函数复现封存 base WT2（三轨）", ok,
              f"FLORIS {sf['WT2_W']:.4f}; explicit {se['WT2_W']:.4f}; fixed {sx['WT2_W']:.4f}")
        mf = floris_run(U, TI, al)
        fo = floris_out(mf)
        pf = floris_profile(mf, U)
        mp = py_run(U, TI, kind="explicit")
        pp = py_profile(mp["sim"], U)
        mx = py_run(U, 0.1, kind="fixed")
        check(f"K12c-{pname}", f"{pname} 诊断副本与封存函数 WT2 一致（< 1e-6 W）",
              abs(fo["P2"] - sf["WT2_W"]) < 1e-6 and abs(mp["P2"] - se["WT2_W"]) < 1e-6,
              f"副本 FLORIS {fo['P2']:.6f}, explicit {mp['P2']:.6f}")
        lib[pname] = dict(F=fo, Fprof=pf, Pe=mp, Pprof=pp, Px=mx, U=U, TI=TI, alpha=al, sealed=sb)
        print(f"\n  [{pname}] U={U} m/s TI={TI} α={al} 基准；封存 WT2：FLORIS {sf['WT2_W']:.4f}，explicit {se['WT2_W']:.4f}，fixed {sx['WT2_W']:.4f}")
        hdr = f"  {'量':30s}{'FLORIS':>14s}{'py explicit':>14s}"
        print(hdr)
        rows = [
            ("上游 WT1 有效风速 U1 (m/s)", fo["U1"], U),
            ("WT1 ct", fo["ct1"], mp["ct1"]),
            ("WT1 功率 (W)", fo["P1"], mp["P1"]),
            ("WT2 有效风速 U2 (m/s)", fo["U2"], mp["WS2"]),
            ("WT2 ct", fo["ct2"], mp["ct2"]),
            ("WT2 功率 (W)", fo["P2"], mp["P2"]),
            ("WT2/WT1 功率比 (%)", 100 * fo["P2"] / fo["P1"], 100 * mp["P2"] / mp["P1"]),
            ("WT2 TI 输出（额外湍流）", fo["TI2"], mp["TI2"]),
            ("拟合 σ @5.4 m (m)", pf["sigma"], pp["sigma"]),
            ("拟合中心亏损 A", pf["A"], pp["A"]),
            ("拟合剖面中心 y0 (m)", pf["y0"], pp["y0"]),
        ]
        for lab, a, b in rows:
            print(f"  {lab:30s}{a:14.4f}{b:14.4f}")

    # §3 解析重构端点验证与 Shapley 消融
    print("\n§3 解析重构端点验证与 7 因子 Shapley 消融（WT2 功率差，W；方向：FLORIS − py_wake）")
    attrib = {}
    for pname, L in lib.items():
        U, TI, al = L["U"], L["TI"], L["alpha"]
        vF = recon(U, TI, al, sw_from_set(set(range(7))))
        vP = recon(U, TI, al, sw_from_set(set()))
        resid_F = L["F"]["P2"] - vF["P2"]
        resid_P = L["Pe"]["P2"] - vP["P2"]
        lib_gap = L["F"]["P2"] - L["Pe"]["P2"]
        rec_gap = vF["P2"] - vP["P2"]
        check(f"K11-{pname}", f"{pname} FLORIS 端点重构残差 < {TOL_LIB_W} W",
              abs(resid_F) < TOL_LIB_W, f"库 {L['F']['P2']:.4f} vs 重构 {vF['P2']:.4f}，残差 {resid_F:+.4f} W")
        check(f"K12b-{pname}", f"{pname} py_wake explicit 端点重构残差 < {TOL_LIB_W} W",
              abs(resid_P) < TOL_LIB_W, f"库 {L['Pe']['P2']:.4f} vs 重构 {vP['P2']:.4f}，残差 {resid_P:+.4f} W")
        vfun = lambda S, U=U, TI=TI, al=al: recon(U, TI, al, sw_from_set(S))["P2"]  # noqa: E731
        phi = shapley(vfun, 7)
        sum_ok = abs(phi.sum() - rec_gap) < 1e-9
        check(f"K13-{pname}", f"{pname} Shapley 加和 = 重构差（精确）", sum_ok,
              f"Σφ={phi.sum():+.6f}，重构差={rec_gap:+.6f}")
        tv_off = floris_out(floris_run(U, TI, al, flags={"enable_transverse_velocities": False}))["P2"]
        dW_tv = tv_off - L["F"]["P2"]
        check(f"K27-{pname}", f"{pname} FLORIS 端点残差 = 横向速度项 ΔW（|差| < 1e-3 W）",
              abs(resid_F - (-dW_tv)) < 1e-3,
              f"残差 {resid_F:+.4f} W；关闭横向速度 ΔW {dW_tv:+.4f} W；|差| {abs(resid_F + dW_tv):.2e} W")
        attrib[pname] = dict(phi=phi, vF=vF, vP=vP, lib_gap=lib_gap, rec_gap=rec_gap, resid_F=resid_F, dW_tv=dW_tv)
        print(f"\n  [{pname}] 库差 {lib_gap:+.4f} W = 重构差 {rec_gap:+.4f} W + 库默认项残差 {lib_gap-rec_gap:+.4f} W")
        print(f"  {'因子':34s}{'ΔW':>12s}{'占库差 %':>12s}")
        for name, ph in zip(FACTORS, phi):
            print(f"  {name:34s}{ph:+12.4f}{100*ph/lib_gap:12.2f}")
        print(f"  {'库默认项残差（未建模，见 §4）':34s}{lib_gap-rec_gap:+12.4f}{100*(lib_gap-rec_gap)/lib_gap:12.2f}")
        print(f"  {'合计':34s}{lib_gap:+12.4f}{100.0:12.2f}")
        print(f"  重构中间量（F 端 / P 端）：U1 {vF['U1']:.4f}/{vP['U1']:.4f}；ct1 {vF['ct1']:.4f}/{vP['ct1']:.4f}；"
              f"σ0 {vF['sig0']:.4f}/{vP['sig0']:.4f}；x0−xi {vF['x0_minus_xi']:.3f}/{vP['x0_minus_xi']:.3f}；"
              f"k {vF['k']:.5f}/{vP['k']:.5f}；σ@5.5 {vF['sigma']:.4f}/{vP['sigma']:.4f}；C {vF['C_centre']:.4f}/{vP['C_centre']:.4f}；"
              f"U2 {vF['U2']:.4f}/{vP['U2']:.4f}")

    # §4 库默认项（非 Shapley 因子）独立量化
    print("\n§4 库默认项与敏感性（独立运行，不并入 Shapley）")
    L = lib["29_34"]
    base_F = L["F"]["P2"]
    fo_nt = floris_out(floris_run(5.77, 0.06, 0.14, turb="none"))["P2"]
    fo_sec = floris_out(floris_run(5.77, 0.06, 0.14, flags={"enable_secondary_steering": False}))["P2"]
    fo_tv = floris_out(floris_run(5.77, 0.06, 0.14, flags={"enable_transverse_velocities": False}))["P2"]
    fo_yr = floris_out(floris_run(5.77, 0.06, 0.14, flags={"enable_yaw_added_recovery": False}))["P2"]
    fo_w269 = floris_out(floris_run(5.77, 0.06, 0.14, wd=269.0))["P2"]
    fo_w271 = floris_out(floris_run(5.77, 0.06, 0.14, wd=271.0))["P2"]
    print(f"  FLORIS 默认 WT2 = {base_F:.4f} W")
    print(f"    turbulence_model = none           ΔW = {fo_nt - base_F:+.6f}")
    print(f"    enable_secondary_steering = False ΔW = {fo_sec - base_F:+.6f}")
    print(f"    enable_transverse_velocities=False ΔW = {fo_tv - base_F:+.6f}")
    print(f"    enable_yaw_added_recovery = False  ΔW = {fo_yr - base_F:+.6f}")
    print(f"    风向 269° / 271°                   ΔW = {fo_w269 - base_F:+.4f} / {fo_w271 - base_F:+.4f}")
    pe_base = L["Pe"]["P2"]
    p_nt = py_run(5.77, 0.06, kind="explicit", eff_ti=False)["P2"]
    p_nd = py_run(5.77, 0.06, kind="explicit", defl=False)["P2"]
    p_rc = py_run(5.77, 0.06, kind="explicit", rotor_avg=False)["P2"]
    print(f"  py_wake explicit 默认 WT2 = {pe_base:.4f} W")
    print(f"    use_effective_ti = False（k 取环境 TI）ΔW = {p_nt - pe_base:+.6f}")
    print(f"    Jimenez 偏转 关闭（yaw=0）        ΔW = {p_nd - pe_base:+.6f}")
    print(f"    转子平均 RotorCenter（替代重叠）   ΔW = {p_rc - pe_base:+.4f}")
    check("K14", "附加湍流对两库 WT2 基准功率无影响（FLORIS 关闭 crespo；py 关闭 effective TI）",
          abs(fo_nt - base_F) < 1e-6 and abs(p_nt - pe_base) < 1e-6,
          f"FLORIS ΔW={fo_nt-base_F:+.2e}，py ΔW={p_nt-pe_base:+.2e}")
    check("K15", "次级转向对 WT2 基准功率无影响（FLORIS；仅改剖面中心；容差 1e-4 W 为数值噪声量级）", abs(fo_sec - base_F) < 1e-4,
          f"ΔW={fo_sec-base_F:+.2e}；y0 默认 {L['Fprof']['y0']:+.4f} m")
    check("K26", "库默认 横向速度 + 偏航附加恢复 已被量化（非零、已识别）",
          abs(fo_tv - base_F) > 1e-3 and abs(fo_yr - base_F) > 1e-3,
          f"横向速度 ΔW={fo_tv-base_F:+.4f}；偏航附加恢复 ΔW={fo_yr-base_F:+.4f}")

    # TI 读数一致性（同一模型：采样前后）
    mt = floris_run(5.77, 0.06, 0.14)
    ti_before = np.asarray(mt.get_turbine_TIs()).reshape(-1)[0]
    _ = floris_profile(mt, 5.77)
    ti_after = np.asarray(mt.get_turbine_TIs()).reshape(-1)[0]
    check("K22", "同一模型 WT1 TI 读数在采样前后一致", abs(ti_before - ti_after) < 1e-9,
          f"采样前 {ti_before:.6f}，采样后 {ti_after:.6f}")

    # 偏航情形：Jimenez vs gauss
    print("\n  偏航工况（yaw 30°，U=5.76，TI 0.060，α 0.14）偏转模型对 WT2：")
    yf_g = floris_out(floris_run(5.76, 0.06, 0.14, yaw=30.0))["P2"]
    yf_j = floris_out(floris_run(5.76, 0.06, 0.14, yaw=30.0, defl="jimenez"))["P2"]
    yp_j = py_run(5.76, 0.06, kind="explicit", yaw=30.0)["P2"]
    yp_0 = py_run(5.76, 0.06, kind="explicit", yaw=30.0, defl=False)["P2"]
    print(f"    FLORIS：gauss {yf_g:.4f} W；jimenez {yf_j:.4f} W；差 {yf_j-yf_g:+.4f} W")
    print(f"    py_wake：Jimenez {yp_j:.4f} W；无偏转 {yp_0:.4f} W；差 {yp_0-yp_j:+.4f} W")

    # LUT 斜坡敏感性（5.75–6.00 m/s 之间 ct 陡降）
    ct_lin = float(np.interp(5.77, US, CT))
    print(f"\n  LUT 斜坡：ct(5.77) 线性 {ct_lin:.5f}；5.75 处 {float(np.interp(5.75, US, CT)):.5f}；6.00 处 {float(np.interp(6.0, US, CT)):.5f}")
    print(f"    29/34 WT1 有效 ct（FLORIS 剪切后 U1={attrib['29_34']['vF']['U1']:.4f}）= {attrib['29_34']['vF']['ct1']:.5f}；"
          f"py 无剪切 U=5.77 时 ct = {attrib['29_34']['vP']['ct1']:.5f}")
    check("K18", "LUT 在 5.75–5.77 m/s 处 ct 陡降，剪切可使 WT1 ct 上升（风险已量化）",
          attrib["29_34"]["vF"]["ct1"] > attrib["29_34"]["vP"]["ct1"],
          f"FLORIS ct1 {attrib['29_34']['vF']['ct1']:.5f} > py ct1 {attrib['29_34']['vP']['ct1']:.5f}")

    # §5 Default-FAIL 基础检查（代码级：单位、密度、面积、间距、平移、方向、剪切、σ0）
    print("\n§5 代码级与口径检查")
    m_s0 = floris_run(5.77, 0.06, 0.0)
    p1_f0 = floris_out(m_s0)["P1"]
    lut577 = float(np.interp(5.77, US, PT))
    check("K01", "FLORIS 单位：无剪切 WT1 = LUT(5.77) W（kW 输入、W 输出）",
          abs(p1_f0 - lut577) < 1e-3, f"FLORIS {p1_f0:.4f} vs LUT {lut577:.4f} W")
    p1_py = py_run(5.77, 0.06, kind="explicit")["P1"]
    check("K02", "py_wake WT1 = LUT(5.77) W（无剪切，UniformSite）",
          abs(p1_py - lut577) < 1e-3, f"py {p1_py:.4f} vs LUT {lut577:.4f} W")
    check("K03", "空气密度 1.19 kg/m³ 与 LUT 参考一致", abs(RHO - 1.19) < 1e-12, f"RHO={RHO}")
    A = np.pi * D ** 2 / 4
    cp = 2 * lut577 / (RHO * A * 5.77 ** 3)
    check("K04", "功率—面积—风速一致：Cp=2P/(ρAU³) ∈ (0, 0.593)", 0 < cp < 0.593,
          f"A={A:.4f} m²，Cp(5.77)={cp:.4f}")
    check("K05", "间距 = 5.0 D", abs(DW / D - 5.0) < 1e-9, f"DW/D={DW/D:.6f}")
    p2_shift = floris_out(floris_run(5.77, 0.06, 0.14, x=(-DW, 0.0)))["P2"]
    p2_orig = floris_out(floris_run(5.77, 0.06, 0.14))["P2"]
    check("K06", "坐标平移不变：(−5.5,0) 与 (0,5.5) 的 WT2 相同", abs(p2_shift - p2_orig) < 1e-6,
          f"shift {p2_shift:.6f} vs origin {p2_orig:.6f}")
    mw90 = floris_run(5.77, 0.06, 0.14, wd=90.0)
    p2_w90 = floris_out(mw90)["P2"]
    check("K07", "wd=270：WT2 处于尾流；wd=90：WT2 为上游机无尾流（> 40 W 且远高于尾流值）",
          p2_w90 > 40.0 and p2_orig < 0.3 * p2_w90, f"wd=90 WT2 {p2_w90:.4f} W；wd=270 WT2 {p2_orig:.4f} W")
    z_test = np.array([H - 0.55, H - 0.275, H, H + 0.275, H + 0.55])
    m_prof = floris_run(5.77, 0.06, 0.14)
    u_meas = np.array([m_prof.sample_flow_at_points(np.array([-3.0]), np.array([0.0]), np.array([z]))[0][0] for z in z_test])
    u_exp = 5.77 * (z_test / H) ** 0.14
    check("K08", "剪切幂律 (z/H)^0.14，参考高度 = 轮毂（x=−3 m 自由流）", np.max(np.abs(u_meas - u_exp)) < 1e-6,
          f"max|Δu| = {np.max(np.abs(u_meas-u_exp)):.2e} m/s")
    cts = np.linspace(0.3, 0.9, 13)
    s_ = np.sqrt(1 - cts)
    ident = 0.5 * D * np.sqrt((cts / (2 * (1 - s_))) / (1 + s_))
    check("K09", "FLORIS σ0 恒等式：0.5D·√(uR/(u+u0)) = D/(2√2)，ct∈[0.3,0.9]",
          np.max(np.abs(ident - D / (2 * np.sqrt(2)))) < 1e-12,
          f"max 偏差 = {np.max(np.abs(ident-D/(2*np.sqrt(2)))):.2e}")
    check("K10", "TI 作用：FLORIS 与 py explicit 的 WT2 随环境 TI 变化；py fixed 固定 TI=0.1 不随之变",
          abs(floris_out(floris_run(5.77, 0.10, 0.14))["P2"] - p2_orig) > 0.1
          and abs(py_run(5.77, 0.10, kind="explicit")["P2"] - pe_base) > 0.1
          and abs(py_run(5.77, 0.10, kind="fixed")["P2"] - py_run(5.77, 0.06, kind="fixed")["P2"]) < 1e-9,
          "FLORIS/explicit 变化；fixed 不变")
    src = Path(__file__).read_text(encoding="utf-8")
    import re
    bad_pats = ["DATA_test_" + r"\d", r"\.nc['\"]", "open_" + "dataset", "h5netcdf." + "File"]
    hits = [bp for bp in bad_pats if re.search(bp, src)]
    check("K16", "脚本不打开任何 .nc（静态扫描源码，无 DATA_test_<数字> 路径或 .nc 字符串字面量）",
          not hits, f"命中模式 {hits}" if hits else "仅读取封存 JSON、独立 LUT CSV 与库函数")
    ok_ct_fixed = abs(py_run(5.77, 0.06, kind="fixed")["ct1"] - ct_lin) < 1e-6
    check("K19", "py_wake 两条轨道的 WT1 ct 与 LUT 一致（无剪切）", ok_ct_fixed and abs(lib['29_34']['Pe']['ct1'] - ct_lin) < 1e-6,
          f"py ct1 {lib['29_34']['Pe']['ct1']:.5f} vs LUT {ct_lin:.5f}")
    r06 = 100 * base_F / L["F"]["P1"]
    f10 = floris_out(floris_run(5.77, 0.10, 0.14))
    r10 = 100 * f10["P2"] / f10["P1"]
    check("K20", "22.5% 比值由公式随 TI 变化（非常数配置）：TI 0.06→0.10 时比值变化 > 1 pp",
          abs(r10 - r06) > 1.0, f"TI 0.06：{r06:.2f}%；TI 0.10：{r10:.2f}%；差 {r10-r06:+.2f} pp")
    check("K21", "py_wake 两条轨道的转子平均规则不同（explicit 重叠积分；fixed 点中心）",
          py_bast_rot and "GaussianOverlapAvgModel" in inspect.getsource(Niayifar_PorteAgel_2016.__init__),
          "explicit=GaussianOverlapAvgModel（默认），fixed=rotorAvgModel=None")

    # §6 清单
    print("\n§6 默认失败检查清单（[x]=通过，证据为本次运行输出）")
    n_true = 0
    for cid in sorted(CHECKS):
        c = CHECKS[cid]
        n_true += c["ok"]
        print(f"  [{'x' if c['ok'] else ' '}] {cid:9s} {c['desc']}")
        print(f"            证据：{c['ev']}")
    print(f"  通过 {n_true} / {len(CHECKS)}")

    # §7 判定
    print("\n§7 判定")
    code_pref = ("K00", "K01", "K02", "K03", "K04", "K05", "K06", "K07", "K08", "K09", "K10", "K12-", "K12c-",
                 "K13-", "K14", "K15", "K16", "K17", "K19", "K24", "K25", "K27-")
    code_ids = [c for c in CHECKS if c.startswith(code_pref)]
    code_fail = [c for c in code_ids if not CHECKS[c]["ok"]]
    code_ok = not code_fail
    for pname in PAIRS:
        a = attrib[pname]
        s = a["phi"]
        print(f"  [{pname}] 结构项 F1+F2+F3 占库差 {100*(s[0]+s[1]+s[2])/a['lib_gap']:+.1f}%；"
              f"剪切项 F4+F5 占库差 {100*(s[3]+s[4])/a['lib_gap']:+.1f}%；"
              f"采样/平均项 F6+F7 占库差 {100*(s[5]+s[6])/a['lib_gap']:+.1f}%")
    print(f"  代码级检查（{len(code_ids)} 项）：{'全部通过' if code_ok else '未通过：' + ', '.join(code_fail)}")
    print("  非代码级未通过项（残差/风险，不计入判定）：" + ", ".join(c for c in CHECKS if c not in code_ids and not CHECKS[c]["ok"]))
    if code_ok:
        print("  判定：结构性差异（未发现代码/符号错误）。aux 轨道无剪切（UniformSite），与 floris_r2 的口径不完全相同，属配置差异。")
    else:
        print("  判定：代码 bug（见未通过项，需 sealed_r2_v2 最小复现）。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
