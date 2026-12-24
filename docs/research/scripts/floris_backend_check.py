#!/usr/bin/env python3
"""EVID-2026-014 复算：FLORIS 4.6.6 后端 Plant 的忠实性、双栈注入与 mock 缺口。

检查项：
  1 oracle 回归：三机 3D=378 m、TI 10%、wd 270°、yaw 0 的 5 个风速下，
    ``FlorisQuasiStaticPlant`` 与仓内权威基线 ``floris_baseline_3d_v1.csv``
    逐机功率对照（同 4.6.6，允许误差 = CSV 两位小数舍入 + float32 舍入）；
  2 mock 缺口：同工况 ``MockQuasiStaticPlant``（取其自身最优转速、桨距 0）
    与 FLORIS 场功率对照——量化“只在 mock 上验证”的偏离；
  3 偏航响应：9 m/s 下 T01 −30° 的逐机/场功率变化（yaw 通道语义核验）；
  4 跨栈一致：同一工况走 PPO 栈 ``FlorisQuasiStaticPlant`` 与 MADDPG 栈
    ``PINNAdapter(make_floris_predictor)``，功率与盘面风速必须一致；
  5 PPO 栈冒烟：``quasi_static_v0.yaml`` + FLORIS 单机 plant 跑 10 步
    （对照组：同 yaml 内置 mock plant）；
  6 MADDPG 栈冒烟：``floris_gch_466.yaml`` 注入 ``MADDPGFarmEnv`` 跑 10 步
    （对照组：``default.yaml`` 的 coupled_integration_mock），并镜像
    ``workflow.build_env`` 的 pinn 分支防误配检查。

输出：docs/evidence/EVID-2026-014_FLORIS后端_复算.json + stdout 表格。
用法：python3 docs/research/scripts/floris_backend_check.py
依赖：根 requirements.txt（floris==4.6.6）+ gymnasium/pyyaml（冒烟段）。
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

import floris  # noqa: E402

from optimization_control.environments.floris_quasi_static_plant import (  # noqa: E402
    FlorisCoupledPredictor,
    FlorisQuasiStaticPlant,
    make_floris_predictor,
)
from optimization_control.environments.mock_quasi_static_plant import (  # noqa: E402
    MockQuasiStaticPlant,
)
from optimization_control.environments.pinn_adapter import (  # noqa: E402
    DEFAULT_FEATURES,
    CoupledIntegrationPredictor,
    PINNAdapter,
)
from optimization_control.environments.plant_model import (  # noqa: E402
    AppliedOperatingPoint,
    DisturbanceBatch,
)

PINNED = "4.6.6"
ORACLE_CSV = ROOT / "docs" / "research" / "oracle" / "floris_baseline_3d_v1.csv"
V0_YAML = ROOT / "optimization_control" / "ppo_single_turbine" / "configs" / "quasi_static_v0.yaml"
FLORIS_CFG = ROOT / "optimization_control" / "maddpg_wind_farm" / "configs" / "floris_gch_466.yaml"
DEFAULT_CFG = ROOT / "optimization_control" / "maddpg_wind_farm" / "configs" / "default.yaml"
OUT_JSON = ROOT / "docs" / "evidence" / "EVID-2026-014_FLORIS后端_复算.json"

NREL_IDS = ("T01", "T02", "T03")
# DOE 首行工况（materials/袁夫达/20261217_DOE采样与零泄漏划分/doe_cases.csv 第 1 行）
DOE_ROW0 = dict(
    ws=8.2245, wd_deg=296.4495, ti=0.0704,
    yaw_deg=(-14.2141, -10.7624, 17.6209),
    pitch_rad=(0.0, 0.0, 0.0), speed=(0.977879, 0.977879, 0.977879),
)


def disturbance(ws, wd_deg, ti):
    return DisturbanceBatch(
        ambient_wind_speed_m_s=np.array([[ws]], dtype=np.float32),
        ambient_wind_direction_rad=np.array([[np.deg2rad(wd_deg)]], dtype=np.float32),
        turbulence_intensity=np.array([[ti]], dtype=np.float32),
    )


def operating(yaw_deg, pitch_rad=(0.0, 0.0, 0.0), speed=(0.977879,) * 3, ids=NREL_IDS):
    return AppliedOperatingPoint(
        turbine_ids=ids,
        applied_yaw_misalignment_rad=np.array([np.deg2rad(yaw_deg)], dtype=np.float32),
        applied_collective_pitch_rad=np.array([pitch_rad], dtype=np.float32),
        applied_rotor_speed_operating_point_rad_s=np.array([speed], dtype=np.float32),
    )


def oracle_regression(plant):
    """1) 与权威基线 CSV 逐机对照。"""
    rows = list(csv.DictReader(ORACLE_CSV.open(encoding="utf-8")))
    detail, max_diff = [], 0.0
    for r in rows:
        out = plant.predict_steady(
            disturbance(float(r["wind_speed_m_s"]), float(r["wind_direction_deg"]),
                        float(r["turbulence_intensity"])),
            operating((0.0, 0.0, 0.0)),
        )
        got = out.floris_turbine_power_w[0] / 1e3
        want = np.array([float(r["P1_kW"]), float(r["P2_kW"]), float(r["P3_kW"])])
        diff = np.abs(got - want)
        max_diff = max(max_diff, float(diff.max()))
        detail.append(dict(
            case_id=r["case_id"],
            got_kW=[round(float(v), 4) for v in got],
            want_kW=[round(float(v), 4) for v in want],
            max_abs_diff_kW=round(float(diff.max()), 6),
        ))
    # CSV 只保留 2 位小数 + plant 输出 float32：0.011 kW 足够宽裕又仍然苛刻
    return dict(n=len(rows), max_abs_diff_kW=max_diff, tolerance_kW=0.011,
                pass_=bool(max_diff <= 0.011), detail=detail)


def mock_gap(plant, mock):
    """2) 同工况 mock 与 FLORIS 的场功率缺口（mock 取自身最优转速、桨距 0）。"""
    table = []
    for r in csv.DictReader(ORACLE_CSV.open(encoding="utf-8")):
        ws = float(r["wind_speed_m_s"])
        d = disturbance(ws, float(r["wind_direction_deg"]), float(r["turbulence_intensity"]))
        floris_kw = plant.predict_steady(
            d, operating((0.0,) * 3)
        ).floris_farm_power_sum_w.item() / 1e3
        speed = float(np.clip(1.267 * ws / 11.4, 0.25 * 1.267, 1.267))
        mock_kw = mock.predict_steady(
            d, operating((0.0,) * 3, speed=(speed,) * 3)
        ).floris_farm_power_sum_w.item() / 1e3
        table.append(dict(
            wind_speed_m_s=ws, floris_kW=round(floris_kw, 2), mock_kW=round(mock_kw, 2),
            mock_vs_floris_pct=round(100.0 * (mock_kw / floris_kw - 1.0), 2),
            mock_speed_used_rad_s=round(speed, 6),
        ))
    return dict(
        note="mock 在其自身最优转速、桨距 0、yaw 0 下的读数——对 mock 最有利的口径",
        table=table,
        mean_abs_gap_pct=round(float(np.mean([abs(t["mock_vs_floris_pct"]) for t in table])), 2),
    )


def yaw_response(plant):
    """3) 偏航通道语义：T01 −30° @9 m/s 的逐机与场功率变化。"""
    base = plant.predict_steady(disturbance(9.0, 270.0, 0.10), operating((0.0,) * 3))
    yawed = plant.predict_steady(disturbance(9.0, 270.0, 0.10), operating((-30.0, 0.0, 0.0)))
    p0 = base.floris_turbine_power_w[0] / 1e3
    p1 = yawed.floris_turbine_power_w[0] / 1e3
    return dict(
        yaw_applied_deg=[-30.0, 0.0, 0.0],
        power_kW_yaw0=[round(float(v), 2) for v in p0],
        power_kW_yaw30=[round(float(v), 2) for v in p1],
        delta_kW=[round(float(v), 2) for v in (p1 - p0)],
        farm_delta_kW=round(float(p1.sum() - p0.sum()), 2),
        farm_delta_pct=round(100.0 * float(p1.sum() / p0.sum() - 1.0), 2),
        expect="上游机组让电、下游机组回收：P1 降、P2/P3 升（GCH 偏航增益口径）",
    )


def cross_stack(plant, floris_plant_cfg):
    """4) 同工况两栈注入的一致性（PPO 栈 PlantModel vs MADDPG 栈 PINNAdapter）。"""
    p = floris_plant_cfg
    adapter = PINNAdapter(
        make_floris_predictor(p.get("backend")),
        features=tuple(p["features"]),
        turbine_ids=tuple(p["turbine_ids"]),
        rated_power_w=tuple(p["rated_power_w"]),
        bounds=p["bounds"],
        source=p["source"],
        power_semantics=p["power_semantics"],
    )
    cases = [
        ("9ms_yaw0", disturbance(9.0, 270.0, 0.10), operating((0.0,) * 3)),
        ("9ms_yaw_T01_m30", disturbance(9.0, 270.0, 0.10), operating((-30.0, 0.0, 0.0))),
        ("doe_row0", disturbance(DOE_ROW0["ws"], DOE_ROW0["wd_deg"], DOE_ROW0["ti"]),
         operating(DOE_ROW0["yaw_deg"], DOE_ROW0["pitch_rad"], DOE_ROW0["speed"])),
    ]
    detail, max_dp, max_du = [], 0.0, 0.0
    for name, d, op in cases:
        a = plant.predict_steady(d, op)
        b = adapter.predict_steady(d, op)
        dp = float(np.max(np.abs(a.floris_turbine_power_w - b.floris_turbine_power_w)))
        du = float(np.max(np.abs(a.effective_wind_speed_m_s - b.effective_wind_speed_m_s)))
        max_dp, max_du = max(max_dp, dp), max(max_du, du)
        detail.append(dict(case=name, max_abs_delta_power_W=dp, max_abs_delta_ueff_m_s=du))
    return dict(n=len(cases), max_abs_delta_power_W=max_dp,
                max_abs_delta_ueff_m_s=max_du, detail=detail,
                pass_=bool(max_dp <= 1e-3 and max_du <= 1e-6))


def ppo_env_smoke():
    """5) PPO/准静态栈：FLORIS 单机 vs yaml 内置 mock，各 10 步。"""
    from optimization_control.environments.quasi_static_wind_farm_env import (
        load_quasi_static_env,
    )

    results = {}
    plants = {
        "floris": FlorisQuasiStaticPlant(
            turbine_ids=("T01",), layout_x=(0.0,), layout_y=(0.0,)
        ),
        "mock": None,
    }
    for name, plant in plants.items():
        env = load_quasi_static_env(V0_YAML, plant=plant)
        obs, info = env.reset(seed=0)
        powers, rewards, finite = [], [], True
        action = np.zeros(env.action_space.shape, dtype=np.float64)
        for _ in range(10):
            obs, reward, terminated, truncated, info = env.step(action)
            powers.append(float(info["farm_power_w"]))
            rewards.append(float(reward))
            finite &= bool(np.isfinite(obs).all() and np.isfinite(reward))
        results[name] = dict(
            model_kind=info.get("model_kind"),
            mean_farm_power_kW=round(float(np.mean(powers)) / 1e3, 2),
            min_farm_power_kW=round(float(np.min(powers)) / 1e3, 2),
            mean_reward=float(np.mean(rewards)),
            all_finite=bool(finite),
            steps=len(powers),
        )
    floris_kw = results["floris"]["mean_farm_power_kW"]
    mock_kw = results["mock"]["mean_farm_power_kW"]
    results["mock_vs_floris_mean_pct"] = round(100.0 * (mock_kw / floris_kw - 1.0), 2)
    results["note"] = "v0 单机 yaml、零动作、seed=0；wd=0 对单机功率无影响"
    return results


def workflow_pinn_branch_checks(p, predictor):
    """6a) 镜像 maddpg_wind_farm.workflow.build_env 的 pinn 分支防误配检查。"""
    checks = {}
    checks["schema_ready_model_version"] = bool(p.get("model_version"))
    checks["layout_spacing_positive"] = float(p["layout"]["spacing_m"]) > 0
    if getattr(predictor, "expects_physical_default_inputs", False):
        checks["features_are_default_12"] = tuple(p["features"]) == DEFAULT_FEATURES
        for key, want in (("input_mean", 0), ("input_scale", 1),
                          ("output_mean", 0), ("output_scale", 1)):
            checks[f"{key}_identity"] = bool(
                np.all(np.asarray(p.get(key, want)) == want)
            )
    if hasattr(predictor, "spacing_m"):
        checks["spacing_matches_predictor"] = bool(np.isclose(
            float(p["layout"]["spacing_m"]), predictor.spacing_m
        ))
    return checks


def maddpg_env_smoke():
    """6) MADDPG 栈：FLORIS 后端配置 vs coupled_integration_mock，各 10 步。"""
    from optimization_control.environments.maddpg_farm_env import MADDPGFarmEnv

    floris_doc = yaml.safe_load(FLORIS_CFG.read_text(encoding="utf-8"))
    mock_doc = yaml.safe_load(DEFAULT_CFG.read_text(encoding="utf-8"))
    for doc, path in ((floris_doc, FLORIS_CFG), (mock_doc, DEFAULT_CFG)):
        if doc.get("schema_version") != 1 or doc.get("seed") != 42:
            raise ValueError(f"{path.name}: schema_version=1 与 seed=42 必须保持")

    fp = floris_doc["plant"]
    floris_predictor = make_floris_predictor(fp.get("backend"))
    checks = workflow_pinn_branch_checks(fp, floris_predictor)
    if not all(checks.values()):
        raise RuntimeError(f"workflow pinn 分支检查未通过: {checks}")
    floris_adapter = PINNAdapter(
        floris_predictor,
        features=tuple(fp["features"]),
        turbine_ids=tuple(fp["turbine_ids"]),
        rated_power_w=tuple(fp["rated_power_w"]),
        bounds=fp["bounds"],
        source=fp["source"],
        power_semantics=fp["power_semantics"],
    )

    mp = mock_doc["plant"]
    if tuple(mp["features"]) != DEFAULT_FEATURES:
        raise ValueError("mock features 必须是默认 12 特征")
    mock_adapter = PINNAdapter(
        CoupledIntegrationPredictor(tuple(mp["rated_power_w"])),
        features=tuple(mp["features"]),
        turbine_ids=tuple(mp["turbine_ids"]),
        rated_power_w=tuple(mp["rated_power_w"]),
        bounds=mp["bounds"],
        source=mp["source"],
        power_semantics=mp["power_semantics"],
    )

    results = {"workflow_pinn_branch_checks": checks}
    for name, adapter in (("floris", floris_adapter), ("coupled_integration_mock", mock_adapter)):
        env = MADDPGFarmEnv(adapter, floris_doc["environment"])
        obs, info = env.reset(seed=42)
        powers, rewards, finite = [], [], True
        for _ in range(10):
            obs, reward, done, truncated, info = env.step(np.zeros((3, 3), dtype=np.float64))
            rewards_arr = np.asarray(reward, dtype=float)
            powers.append(float(info["farm_power_w"]))
            rewards.append(float(rewards_arr.mean()))
            finite &= bool(np.isfinite(obs).all() and np.isfinite(rewards_arr).all())
        results[name] = dict(
            source=info.get("source"),
            mean_farm_power_kW=round(float(np.mean(powers)) / 1e3, 2),
            min_farm_power_kW=round(float(np.min(powers)) / 1e3, 2),
            mean_reward=float(np.mean(rewards)),
            all_finite=bool(finite),
            steps=len(powers),
        )
    results["note"] = "default.yaml 的 environment 段（两组同参）、零动作、seed=42、10 步"
    return results


def main() -> int:
    if floris.__version__ != PINNED:
        print(f"ERROR: 需要 floris=={PINNED}，当前 {floris.__version__}", file=sys.stderr)
        return 2

    plant = FlorisQuasiStaticPlant()
    mock = MockQuasiStaticPlant(turbine_ids=NREL_IDS)
    floris_plant_cfg = yaml.safe_load(FLORIS_CFG.read_text(encoding="utf-8"))["plant"]

    results = dict(
        meta=dict(
            title="EVID-2026-014 FLORIS 后端 Plant 复算",
            floris_version=floris.__version__,
            numpy=np.__version__,
            inputs=dict(oracle_csv=str(ORACLE_CSV.relative_to(ROOT)),
                        v0_yaml=str(V0_YAML.relative_to(ROOT)),
                        floris_cfg=str(FLORIS_CFG.relative_to(ROOT)),
                        default_cfg=str(DEFAULT_CFG.relative_to(ROOT))),
            data_label="代理（FLORIS 4.6.6 GCH；无实测风场数据）",
            boundary="yaw_only：pitch/转速通道不进 FLORIS 功率计算；单机与三机均为准静态",
        ),
        oracle_regression=oracle_regression(plant),
        mock_gap=mock_gap(plant, mock),
        yaw_response=yaw_response(plant),
        cross_stack=cross_stack(plant, floris_plant_cfg),
        ppo_env_smoke=ppo_env_smoke(),
        maddpg_env_smoke=maddpg_env_smoke(),
    )

    o, g, y, c = (results[k] for k in
                  ("oracle_regression", "mock_gap", "yaw_response", "cross_stack"))
    print("== 1 oracle 回归（5 风速 × 3 机，对照 floris_baseline_3d_v1.csv）==")
    print(f"   最大绝对差 {o['max_abs_diff_kW']:.6f} kW（容差 {o['tolerance_kW']}）"
          f" → {'PASS' if o['pass_'] else 'FAIL'}")
    for d in o["detail"]:
        print(f"   {d['case_id']}: got={d['got_kW']} want={d['want_kW']}")
    print("== 2 mock 缺口（同工况场功率）==")
    for t in g["table"]:
        print(f"   {t['wind_speed_m_s']} m/s: FLORIS {t['floris_kW']} kW"
              f" vs mock {t['mock_kW']} kW（{t['mock_vs_floris_pct']:+.2f}%）")
    print(f"   平均绝对缺口 {g['mean_abs_gap_pct']}%")
    print("== 3 偏航响应（9 m/s，T01 −30°）==")
    print(f"   ΔP={y['delta_kW']} kW → 场 {y['farm_delta_kW']:+.2f} kW"
          f"（{y['farm_delta_pct']:+.2f}%）")
    print("== 4 跨栈一致（PPO PlantModel vs MADDPG PINNAdapter）==")
    print(f"   最大功率差 {c['max_abs_delta_power_W']:.3e} W"
          f"，盘面风速差 {c['max_abs_delta_ueff_m_s']:.3e} m/s"
          f" → {'PASS' if c['pass_'] else 'FAIL'}")
    print("== 5 PPO 栈冒烟（quasi_static_v0，10 步零动作）==")
    for k in ("floris", "mock"):
        s = results["ppo_env_smoke"][k]
        print(f"   {k}: mean={s['mean_farm_power_kW']} kW reward={s['mean_reward']:.4f}"
              f" finite={s['all_finite']} kind={s['model_kind']}")
    print(f"   mock 相对 FLORIS {results['ppo_env_smoke']['mock_vs_floris_mean_pct']:+.2f}%")
    print("== 6 MADDPG 栈冒烟（floris_gch_466 vs default mock，10 步零动作）==")
    for k in ("floris", "coupled_integration_mock"):
        s = results["maddpg_env_smoke"][k]
        print(f"   {k}: mean={s['mean_farm_power_kW']} kW reward={s['mean_reward']:.4f}"
              f" finite={s['all_finite']} source={s['source']}")
    print(f"   workflow pinn 分支检查: {results['maddpg_env_smoke']['workflow_pinn_branch_checks']}")

    OUT_JSON.write_text(
        json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"written: {OUT_JSON.relative_to(ROOT)}")
    ok = o["pass_"] and c["pass_"] and results["ppo_env_smoke"]["floris"]["all_finite"] \
        and results["maddpg_env_smoke"]["floris"]["all_finite"]
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
