#!/usr/bin/env python3
"""EVID-2026-016：FLORIS 4.6.6 公平重跑管线（版本守卫 + TI−15% DOE 设计 + rliable 统计冒烟）。

三段职责，状态严格分开（不混报）：
1. 版本锁死检查：解析 floris_gch_466.yaml，必须含 4.6.6 且不得出现 4.7.x 版本串；
   尝试 import floris 并断言 __version__=="4.6.6"。本机无 floris 时记 BLOCKED，
   给出科研环境原命令（EVID-2026-014 已验证：floris_backend_check.py）。
   本脚本不训练、不跑 10×120——训练执行状态在本机恒为 BLOCKED/待环境，
   绝不以 mock 数字冒充 FLORIS 结果（红线）。
2. 湍流强度 −15% DOE 设计：以 floris_baseline_3d_v1.csv 的 5 风速为骨架，
   TI=10% 与 TI=8.5%（相对 −15%）两水平 × 偏航策略的完整设计表（只设计、未运行），
   写 EVID-2026-016_doe_ti_minus15.csv，逐行标“设计（未运行）”。
3. rliable 统计冒烟：用仓内存档 oracle（yaw_policies.csv，33 来流 × 4 策略 ×
   GCH/TP 双真值）在 optimization_control/evaluation/rliable_stats.py 上跑通
   IQM / 分层自助 CI / 改进概率 / 性能剖面。口径：单运行 × 多任务的任务自助，
   不是 10 种子口径——只证明管线，10×120 重跑的正式统计须待训练产出逐种子日志后执行。

输出：docs/evidence/EVID-2026-016_FLORIS重跑管线_复算.json + DOE csv + stdout。
用法：python3 docs/research/scripts/floris466_rerun_pipeline.py
依赖：仅标准库。口径标签：代理（FLORIS 4.6.6 存档 oracle；无新跑训练日志）。
"""

from __future__ import annotations

import csv
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from optimization_control.evaluation.rliable_stats import (  # noqa: E402
    aggregate_iqm,
    aggregate_mean,
    performance_profile,
    probability_of_improvement,
    stratified_bootstrap_ci,
)

CONFIG = ROOT / "optimization_control" / "maddpg_wind_farm" / "configs" / "floris_gch_466.yaml"
BASELINE = ROOT / "docs" / "research" / "oracle" / "floris_baseline_3d_v1.csv"
YAW_POLICIES = ROOT / "docs" / "research" / "oracle" / "yaw_policies.csv"
OUT_JSON = ROOT / "docs" / "evidence" / "EVID-2026-016_FLORIS重跑管线_复算.json"
DOE_CSV = ROOT / "docs" / "evidence" / "EVID-2026-016_doe_ti_minus15.csv"
EXPECTED_VERSION = "4.6.6"
SEED = 20261224
N_BOOT = 1000


def version_lock_check() -> dict:
    text = CONFIG.read_text(encoding="utf-8")
    has_466 = EXPECTED_VERSION in text
    # 版本串模式：独立的 4.7.x（避免误伤 wind_direction_rad 的 4.7123… 小数）
    bad = re.findall(r"(?<![\d.])4\.7\.\d+", text)
    lock_ok = has_466 and not bad
    floris_status, floris_version = "BLOCKED", None
    try:
        import floris  # type: ignore

        floris_version = str(getattr(floris, "__version__", "unknown"))
        if floris_version == EXPECTED_VERSION:
            floris_status = "READY_FOR_SIGNOFF"  # 版本就绪；训练执行仍须单独跑训练命令，本脚本不冒充已训练
        else:
            floris_status = "BLOCKED"
    except ImportError:
        pass
    return dict(
        config_path=str(CONFIG.relative_to(ROOT)),
        config_declares_466=has_466,
        config_has_47x_version_string=bool(bad),
        config_lock_ok=lock_ok,
        floris_import_status=floris_status,
        floris_version_detected=floris_version,
        required_version=EXPECTED_VERSION,
        note=("本机无 floris：10×120 公平重跑（PPO/MADDPG vs 调优 PI）执行状态 BLOCKED。"
              "科研环境命令见 EVID-2026-014 §3：python3 docs/research/scripts/floris_backend_check.py "
              "与 tests/test_floris_plant.py；训练日志（逐种子 farm 功率）回填后本管线再跑正式 rliable 口径。"
              if floris_status == "BLOCKED" else
              "floris 版本合规；正式训练须另行执行并留逐种子日志，本脚本仅做守卫与设计，不冒充训练结果。"),
    )


def doe_design() -> dict:
    rows = list(csv.DictReader(BASELINE.open(encoding="utf-8")))
    wind_speeds = sorted({float(r["wind_speed_m_s"]) for r in rows})
    policies = ["greedy_T01_0_T02_0_T03_0", "yaw_T01_m20", "yaw_T01_p20", "yaw_T01_m30_T02_m15"]
    design = []
    case_id = 0
    for ws in wind_speeds:
        for ti, ti_name in ((0.10, "TI10"), (0.085, "TI085_minus15pct")):
            for pol in policies:
                case_id += 1
                design.append(dict(
                    case_id=f"doe{case_id:03d}", wind_speed_m_s=ws,
                    turbulence_intensity=ti, ti_level=ti_name,
                    wind_direction_deg=270.0, spacing_m=378.0, spacing_D=3.0,
                    policy=pol, floris_version=EXPECTED_VERSION,
                    口径="设计（未运行）",
                ))
    with DOE_CSV.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(design[0].keys()), lineterminator="\n")
        w.writeheader()
        w.writerows(design)
    return dict(
        n_design_cases=len(design),
        wind_speeds_m_s=wind_speeds,
        ti_levels=[0.10, 0.085],
        ti_relative_change=-0.15,
        policies=policies,
        csv_path=str(DOE_CSV.relative_to(ROOT)),
        status="READY_FOR_SIGNOFF",
        note="完整设计（5 风速 × 2 TI × 4 策略 = 40 例）；执行需 FLORIS 4.6.6 环境，须预注册后运行（见 Round 3 预注册清单）。",
    )


def rliable_smoke() -> dict:
    rows = list(csv.DictReader(YAW_POLICIES.open(encoding="utf-8")))
    P = {}
    flows = sorted({int(r["flow"]) for r in rows})
    for r in rows:
        P[(int(r["flow"]), r["policy"], r["truth"])] = float(r["pfarm"]) / 1000.0  # kW
    policies = ["greedy", "table_GCH", "table_TP", "surrogate"]

    out = {"scope": "存档 oracle 管线冒烟：行=33 来流（任务自助），列=1", "per_policy": {}}
    matrices = {}
    for truth in ("TP", "GCH"):
        matrices[truth] = {p: [[P[(f, p, truth)]] for f in flows] for p in policies}
    for p in policies:
        m = matrices["TP"][p]
        ci = stratified_bootstrap_ci(m, n_boot=N_BOOT, seed=SEED)
        out["per_policy"][p] = dict(
            mean_iqm_kw=aggregate_iqm(m),
            mean_kw=aggregate_mean(m),
            ci95_iqm_kw=[ci["ci_low"], ci["ci_high"]],
        )
    out["poi_tableTP_vs_greedy_TPtruth"] = probability_of_improvement(
        matrices["TP"]["table_TP"], matrices["TP"]["greedy"], n_boot=N_BOOT, seed=SEED)
    out["poi_surrogate_vs_greedy_TPtruth"] = probability_of_improvement(
        matrices["TP"]["surrogate"], matrices["TP"]["greedy"], n_boot=N_BOOT, seed=SEED)
    out["performance_profile_TPtruth"] = performance_profile(
        {p: matrices["TP"][p] for p in policies}, taus=(1.0, 1.02, 1.05, 1.1))
    out["status"] = "PASS"
    out["note"] = ("单运行口径冒烟通过；正式 10 种子口径须待 FLORIS 4.6.6 重跑产出逐种子日志"
                   "（EVID-2026-010 的 mock 口径数字 515.14 vs 686.09 禁止直接迁入 FLORIS 结论）。")
    return out


def main() -> int:
    lock = version_lock_check()
    doe = doe_design()
    stats = rliable_smoke()
    results = dict(
        meta=dict(title="EVID-2026-016 FLORIS 4.6.6 重跑管线：版本守卫 + TI−15% DOE + rliable 冒烟",
                  seed=SEED, n_boot=N_BOOT, python=sys.version.split()[0],
                  data_label="代理（FLORIS 4.6.6 存档 oracle 与配置；无本机新训练日志）"),
        version_lock=lock,
        doe_ti_minus15=doe,
        rliable_smoke=stats,
        three_state=dict(
            floris_training_rerun_10x120="BLOCKED" if lock["floris_import_status"] == "BLOCKED" else "READY_FOR_SIGNOFF",
            doe_design="READY_FOR_SIGNOFF",
            rliable_pipeline_smoke="PASS",
        ),
    )
    OUT_JSON.write_text(json.dumps(results, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
                        encoding="utf-8")
    print("== 版本守卫 ==")
    print(f"   配置含 4.6.6={lock['config_declares_466']} 含 4.7.x 串={lock['config_has_47x_version_string']} "
          f"锁={lock['config_lock_ok']} | floris 导入状态={lock['floris_import_status']}"
          + (f" 版本={lock['floris_version_detected']}" if lock["floris_version_detected"] else ""))
    print("== TI−15% DOE 设计 ==")
    print(f"   {doe['n_design_cases']} 例（5 风速 × TI 10%/8.5% × 4 策略）→ {doe['csv_path']}（设计，未运行）")
    print("== rliable 管线冒烟（存档 oracle，TP 真值口径）==")
    for p, v in stats["per_policy"].items():
        print(f"   [{p}] IQM 均值 {v['mean_iqm_kw']:.0f} kW 95%CI [{v['ci95_iqm_kw'][0]:.0f}, {v['ci95_iqm_kw'][1]:.0f}]")
    print(f"   PoI(table_TP>greedy)={stats['poi_tableTP_vs_greedy_TPtruth']['probability_of_improvement']:.3f} | "
          f"PoI(surrogate>greedy)={stats['poi_surrogate_vs_greedy_TPtruth']['probability_of_improvement']:.3f}")
    print(f"   三态：{results['three_state']}")
    print(f"written: {OUT_JSON.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
