"""py_wake 显式 TI 版本（针对 T-YFD-01 §2 的 ti_consumed=false 修复）。

问题（已核实，见 T-YFD-01 报告 §2 与 verify_switches_and_ti.py）：
  原 pywake_wf() 使用 Bastankhah_PorteAgel_2014 + 常数 k=0.04，站点 TI 没有进入尾流膨胀，
  因此 ti=0.04/0.10/0.20 的下游功率完全相同（本地复现：P2 = 213732.601 W 三档不变）。

修复思路：
  · 改用 Niayifar & Porté-Agel (2016) 的 TI 依赖尾流膨胀（站点 TI 进入模型，use_effective_ti=True）；
  · 数组形式的逐例 ti 传参被 py_wake 拒绝 → 对每个工况显式新建 UniformSite(ti=…)，逐例调用；
  · TI 必须显式传入（函数签名无默认值），不再依赖 UniformSite(TI=0.1) 默认。

注意：
  · 本文件是新函数，**不改动** mf_campaign.py 中的原 pywake_wf()（其输出 model_form_doe.csv 为钉死文件）；
    切换到本函数会改变 pf_pywake 列数值，须由袁夫达/负责人决定并重新出表。
  · 风机曲线此处为合成曲线（仅用于验证 TI 是否被消费），不代表 NREL-5MW 或任何实机。
  · Niayifar 2016 的系数取自 py_wake 实现；引用前须对照原文核对（台账待办）。
"""
from __future__ import annotations

import numpy as np

from py_wake.deflection_models import JimenezWakeDeflection
from py_wake.literature.gaussian_models import Niayifar_PorteAgel_2016
from py_wake.site import UniformSite
from py_wake.wind_turbines import WindTurbine
from py_wake.wind_turbines.power_ct_functions import PowerCtTabular


def synthetic_turbine(diameter: float = 80.0, hub_height: float = 70.0) -> WindTurbine:
    """合成 2 MW 类风机表（仅用于 TI 消费验证）。"""
    ws = np.arange(3.0, 26.0, 1.0)
    power = np.clip(1.0e6 * (ws / 12.0) ** 3, 0, 2.0e6)
    power[ws >= 25] = 0.0
    ct = np.clip(0.8 - 0.02 * (ws - 4.0), 0.05, 0.8)
    return WindTurbine(name="synthetic_2MW", diameter=diameter, hub_height=hub_height,
                       powerCtFunction=PowerCtTabular(ws=ws, power=power, power_unit="W", ct=ct))


def farm_model_explicit_ti(ti: float, ws: float, turbine: WindTurbine):
    """ti 为必填参数（无默认值）：站点 TI 进入 TI 依赖尾流膨胀。"""
    site = UniformSite(p_wd=[1.0], ti=float(ti), ws=[float(ws)])
    return Niayifar_PorteAgel_2016(site=site, windTurbines=turbine,
                                   deflectionModel=JimenezWakeDeflection())


def farm_power_explicit_ti(x, y, wd: float, ws: float, ti: float, yaw, turbine: WindTurbine) -> np.ndarray:
    """单工况：返回各机组功率（W，形状 (n_turbines,)）。"""
    x = np.asarray(x, float)
    y = np.asarray(y, float)
    yaw = np.asarray(yaw, float).reshape(x.size, 1)
    wf = farm_model_explicit_ti(ti, ws, turbine)
    sim = wf(x=x, y=y, wd=[float(wd)], ws=[float(ws)], yaw=yaw, tilt=np.zeros_like(yaw))
    return np.asarray(sim.Power.values, dtype=float).reshape(-1)


def farm_power_per_case(x, y, wd, ws, ti, yaw, turbine: WindTurbine) -> np.ndarray:
    """逐例 TI/风速/偏航（数组长度相同）：返回形状 (n_cases, n_turbines)，逐例显式建站。"""
    ws = np.asarray(ws, float)
    ti = np.asarray(ti, float)
    yaw = np.asarray(yaw, float)
    out = []
    for k in range(ws.size):
        out.append(farm_power_explicit_ti(x, y, float(wd[k]), float(ws[k]), float(ti[k]),
                                          yaw[:, k], turbine))
    return np.vstack(out)
