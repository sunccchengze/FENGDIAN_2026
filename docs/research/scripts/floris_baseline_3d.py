#!/usr/bin/env python3
"""FLORIS 唯一权威基线（EVID / ADR-2026-006 §2 的落地脚本，任务清单·袁夫达·任务 1）。

锁死事项
--------
- **FLORIS 版本 = 4.6.6（全仓唯一）**，见仓库根 `requirements.txt`；本脚本 import 后
  断言版本，不一致直接退出，防止 4.7 与 4.6.6 两套数字再次混入文档。
- **唯一基准间距 = 3D = 378 m**（ADR-2026-006 §2，2026-12-17 用户拍板）。
- 尾流模型：`FlorisModel("defaults")` → GCH（4.6.6 默认），机组 NREL 5MW（D=126 m）。

输出
----
1. `docs/research/oracle/floris_baseline_3d_v1.csv`：3D 基线逐工况 P1/P2/P3、Ct、
   场总功率、P2/P1、P3/P1（对齐 CFD 交接包的 7/8/8.5/9/10 m/s、TI 10%、无偏航）。
2. `docs/research/oracle/floris_baseline_3d_v1.json`：同内容 + 元数据（版本、尾流模型、
   参数、坐标约定、复现命令）+ 两组回归锚点：
   - `regression_632m`：5.02D/TI6%/8 m/s，对照存档口径 P2/P1 = 0.249（4.6.6）；
   - `regression_single_9ms_TI10`：单机 9 m/s/TI10%，对照 EVID-003 的 2496.4 kW（4.7）。

用法
----
    python3 docs/research/scripts/floris_baseline_3d.py            # 写出两份基线文件
    python3 docs/research/scripts/floris_baseline_3d.py --check    # 只复算比对，不写文件

依赖：`pip install floris==4.6.6`（仓库根 `.venv` 已装）。无网络。
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

import floris
from floris import FlorisModel

ROOT = Path(__file__).resolve().parents[3]
OUT_JSON = ROOT / "docs" / "research" / "oracle" / "floris_baseline_3d_v1.json"
OUT_CSV = ROOT / "docs" / "research" / "oracle" / "floris_baseline_3d_v1.csv"

PINNED = "4.6.6"
SPACING = 378.0            # ADR-2026-006 §2：3D = 378 m（D = 126 m）
SPEEDS = [7.0, 8.0, 8.5, 9.0, 10.0]   # CFD 交接包 5 个 k-ε 风速
TI = 0.10                  # CFD 交接包入口 TI 10%
WD = 270.0                 # 风从西来、流向 +x（与 oracle/CFD 坐标约定一致）
RHO = 1.225
D_ROTOR = 126.0


def build_model(layout_x, wind_speed, ti, wd=WD) -> FlorisModel:
    fm = FlorisModel("defaults")
    fm.set(
        layout_x=layout_x,
        layout_y=[0.0] * len(layout_x),
        wind_speeds=[wind_speed],
        wind_directions=[wd],
        turbulence_intensities=[ti],
    )
    return fm


def run_case(fm: FlorisModel) -> dict:
    fm.reset_operation()
    fm.run()
    powers = fm.get_turbine_powers()[0] / 1e3          # kW
    cts = fm.get_turbine_thrust_coefficients()[0]
    u_disk = fm.turbine_average_velocities[0]          # 盘面平均风速 m/s（可与 CFD u_disk 对照）
    p1, p2, p3 = (float(x) for x in powers)
    return {
        "P1_kW": round(p1, 2),
        "P2_kW": round(p2, 2),
        "P3_kW": round(p3, 2),
        "farm_kW": round(p1 + p2 + p3, 2),
        "Ct1": round(float(cts[0]), 4),
        "Ct2": round(float(cts[1]), 4),
        "Ct3": round(float(cts[2]), 4),
        "u_disk1_m_s": round(float(u_disk[0]), 3),
        "u_disk2_m_s": round(float(u_disk[1]), 3),
        "u_disk3_m_s": round(float(u_disk[2]), 3),
        "P2_over_P1": round(p2 / p1, 4),
        "P3_over_P1": round(p3 / p1, 4),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="只比对不写文件")
    args = ap.parse_args()

    if floris.__version__ != PINNED:
        print(f"ERROR: 需要 floris=={PINNED}（全仓唯一锁定），当前 {floris.__version__}。"
              f"安装：pip install floris=={PINNED}", file=sys.stderr)
        return 2

    layout_3d = [0.0, SPACING, 2 * SPACING]
    rows = []
    for v in SPEEDS:
        fm = build_model(layout_3d, v, TI)
        res = run_case(fm)
        res.update({
            "case_id": f"floris3d_{v:g}ms_TI10",
            "wind_speed_m_s": v,
            "turbulence_intensity": TI,
            "wind_direction_deg": WD,
            "spacing_m": SPACING,
            "spacing_D": SPACING / D_ROTOR,
            "yaw_deg": 0.0,
        })
        rows.append(res)
        print(f"{res['case_id']}: P=({res['P1_kW']}, {res['P2_kW']}, {res['P3_kW']}) kW "
              f"总 {res['farm_kW']}  P2/P1={res['P2_over_P1']}")

    # ---- 回归锚点 1：5.02D / TI6% / 8 m/s（展示口径；与存档内存表对拍）----
    fm632 = build_model([0.0, 632.0, 1264.0], 8.0, 0.06)
    r632 = run_case(fm632)
    stored_p2 = 436.44   # 存档内存表 florisData.ts FLORIS_PAIR_8MS yaw=0（= HANDOFF 所引 0.249 的出处）
    print(f"回归 632m/TI6%/8m/s: 4.6.6 实跑 P2={r632['P2_kW']} → P2/P1={r632['P2_over_P1']}；"
          f"存表 P2={stored_p2} → {stored_p2 / r632['P1_kW']:.4f}（下游差 "
          f"{abs(r632['P2_kW'] - stored_p2) / stored_p2:.2%}，上游 0.00%）")

    # ---- 回归锚点 2：单机 9 m/s / TI 10%（EVID-003 表：4.7 给 2496.4 kW）----
    fm1 = FlorisModel("defaults")
    fm1.set(layout_x=[0.0], layout_y=[0.0], wind_speeds=[9.0],
            wind_directions=[WD], turbulence_intensities=[TI])
    fm1.run()
    p1_single = float(fm1.get_turbine_powers()[0][0] / 1e3)
    print(f"回归 单机 9m/s/TI10%: {p1_single:.1f} kW（EVID-003 @4.7 = 2496.4 kW）")

    payload = {
        "meta": {
            "title": "FLORIS 唯一权威基线 · 3D=378 m",
            "floris_version": floris.__version__,
            "wake_model": "GCH（FlorisModel('defaults')，4.6.6 默认）",
            "turbine": "NREL 5MW（floris defaults，D=126 m）",
            "spacing_m": SPACING,
            "spacing_D": 3.0,
            "wind_direction_deg": WD,
            "wind_direction_note": "wd=270 即风自西向东、流向 +x；与 CFD 交接包 ambient_wind_direction_rad=0（流向沿转轴）为同一物理状态",
            "turbulence_intensity": TI,
            "air_density_kg_m3": RHO,
            "baseline_decisions": "ADR-2026-006 §2（2026-12-17 用户拍板：唯一基准间距 3D=378 m）",
            "reproduce": "python3 docs/research/scripts/floris_baseline_3d.py",
            "generated_by": "docs/research/scripts/floris_baseline_3d.py",
        },
        "baseline_3d": rows,
        "regression_632m_TI6_8ms": {
            "note": "5.02D 展示/背景口径（非科研基准）。存档内存表 florisData.ts "
                    "FLORIS_PAIR_8MS yaw=0：P1=1753.95、P2=436.44 → P2/P1=0.2488"
                    "（HANDOFF/EVID 所引 0.249 即此存表值）；4.6.6 实跑 P2=439.01 → "
                    "0.2503，下游差 0.59%、上游 0.00%（floris_probe.py 同口径实测）。",
            "stored_table_P2_kW": stored_p2,
            "stored_table_P2_over_P1": round(stored_p2 / r632["P1_kW"], 4),
            **r632,
        },
        "regression_single_9ms_TI10": {
            "note": "EVID-2026-003 表内 2496.4 kW 为 floris 4.7 结果；本行是 4.6.6 同工况值",
            "P1_kW": round(p1_single, 2),
        },
    }

    if args.check:
        print("--check：未写文件")
        return 0

    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8")
    fields = ["case_id", "wind_speed_m_s", "turbulence_intensity", "wind_direction_deg",
              "spacing_m", "spacing_D", "yaw_deg",
              "P1_kW", "P2_kW", "P3_kW", "farm_kW",
              "Ct1", "Ct2", "Ct3",
              "u_disk1_m_s", "u_disk2_m_s", "u_disk3_m_s",
              "P2_over_P1", "P3_over_P1"]
    with OUT_CSV.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        for r in rows:
            w.writerow({k: r[k] for k in fields})
    print(f"已写出 {OUT_JSON.relative_to(ROOT)} 与 {OUT_CSV.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
