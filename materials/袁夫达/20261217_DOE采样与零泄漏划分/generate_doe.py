#!/usr/bin/env python3
"""DOE 拉丁超立方采样 + 零泄漏数据集划分（任务清单·袁夫达·任务 2）。

设计（对应验收三条）
--------------------
1. **60–120 组输入组合**：流场轴 (U∞, 风向, TI) 用拉丁超立方抽 24 个流场，
   每个流场配 4 组偏航组合（偏航轴同样 LHS）→ **96 个训练/测试候选 case**；
   另出 12 个 **OOD 分布外极端工况**（高/低风速、大风向偏差、极端 TI、大偏航），
   不参与 LHS、独立成集。合计 108 行，在 60–120 区间内。
2. **20% 未见工况测试集，按流场分组**：24 个流场按 seed 随机取 5 个（≈21%）
   作为 test——**同一流场的全部 4 组偏航整体进 test**，杜绝「同一流场打散」泄漏。
   `flow_group_id` 落在 CSV 里，划分结果落在 `split_manifest.json`。
3. **独立 OOD 极端范围**：U ∈ {5, 13} m/s、风向 ±40°、TI ∈ {0.03, 0.20}、
   偏航 ±35°，全部超出训练范围，split = `ood`。

变量与范围
----------
| 变量 | 训练/测试范围 | OOD 极端 |
|---|---|---|
| 风速 U∞ | [6, 12] m/s | 5 / 13 m/s |
| 风向（自西向东为 270°） | [240°, 300°] | 230° / 310° |
| TI | [0.04, 0.16] | 0.03 / 0.20 |
| yaw1/2/3（相对来流失配） | [−30°, +30°] | ±35° |

派生列（给 Fluent 批量直接用）：pitch1..3 = 0（固定桨距）；
rotor_speed = min(λ·U∞/R, 1.267)，λ = 7.55、R = 63.5 m、上限 = 额定 1.267 rad/s
（与 `materials/田铭雨/20261115_三机串列CFD数据_PINN交接/README_交接说明.md` §七 一致）。

用法
----
    python3 generate_doe.py            # 重生成 doe_cases.csv + split_manifest.json（seed 固定，可复现）
    python3 generate_doe.py --check    # 只校验现有两份产物（零泄漏、范围、行数）

依赖：numpy、scipy（仓库根 `.venv`）。数据标签：**本表是采样计划（代理/计划），不含任何结果值。**
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

import numpy as np
from scipy.stats import qmc

HERE = Path(__file__).resolve().parent
CSV_PATH = HERE / "doe_cases.csv"
MANIFEST_PATH = HERE / "split_manifest.json"

SEED = 20261217
N_FLOWS = 24          # 流场轴 LHS 样本数
N_YAW_PER_FLOW = 4    # 每流场的偏航组合数 → 96 个 case
N_OOD = 12
U_RANGE = (6.0, 12.0)
WD_RANGE = (240.0, 300.0)     # 度，270 = 正西来流
TI_RANGE = (0.04, 0.16)
YAW_RANGE = (-30.0, 30.0)     # 度
OOD_PLAN = [                  # (U, wd, TI, yaw1, yaw2, yaw3) 度
    (5.0, 270.0, 0.10, 0.0, 0.0, 0.0),
    (13.0, 270.0, 0.10, 0.0, 0.0, 0.0),
    (6.5, 230.0, 0.10, 0.0, 0.0, 0.0),
    (6.5, 310.0, 0.10, 0.0, 0.0, 0.0),
    (11.5, 230.0, 0.10, 0.0, 0.0, 0.0),
    (11.5, 310.0, 0.10, 0.0, 0.0, 0.0),
    (8.5, 270.0, 0.03, 0.0, 0.0, 0.0),
    (8.5, 270.0, 0.20, 0.0, 0.0, 0.0),
    (9.0, 270.0, 0.10, -35.0, 0.0, 0.0),
    (9.0, 270.0, 0.10, 35.0, 0.0, 0.0),
    (9.0, 270.0, 0.10, 0.0, -35.0, 35.0),
    (9.0, 270.0, 0.10, 35.0, -35.0, 0.0),
]
LAM, R_ROTOR, OMEGA_CAP = 7.55, 63.5, 1.267
COLS = [
    "case_id", "flow_group_id", "split",
    "ambient_wind_speed_m_s", "ambient_wind_direction_deg", "ambient_wind_direction_rad",
    "turbulence_intensity",
    "yaw1_deg", "yaw2_deg", "yaw3_deg", "yaw1_rad", "yaw2_rad", "yaw3_rad",
    "pitch1_rad", "pitch2_rad", "pitch3_rad",
    "rotor_speed1_rad_s", "rotor_speed2_rad_s", "rotor_speed3_rad_s",
    "is_ood",
]


def omega(u: float) -> float:
    return round(min(LAM * u / R_ROTOR, OMEGA_CAP), 6)


def build_rows() -> tuple[list[dict], dict]:
    rng_flows = qmc.LatinHypercube(d=3, seed=SEED).random(N_FLOWS)
    u = U_RANGE[0] + rng_flows[:, 0] * (U_RANGE[1] - U_RANGE[0])
    wd = WD_RANGE[0] + rng_flows[:, 1] * (WD_RANGE[1] - WD_RANGE[0])
    ti = TI_RANGE[0] + rng_flows[:, 2] * (TI_RANGE[1] - TI_RANGE[0])

    # 24 个流场里随机抽 5 个作 test（同流场整组进入，seed 固定可复现）
    flow_ids = np.arange(N_FLOWS)
    rng_split = np.random.default_rng(SEED)
    test_flows = set(int(x) for x in rng_split.choice(flow_ids, size=5, replace=False))

    yaw_lhs = qmc.LatinHypercube(d=3, seed=SEED + 1).random(N_FLOWS * N_YAW_PER_FLOW)

    rows: list[dict] = []
    for f in range(N_FLOWS):
        split = "test" if f in test_flows else "train"
        for j in range(N_YAW_PER_FLOW):
            k = f * N_YAW_PER_FLOW + j
            y1, y2, y3 = (YAW_RANGE[0] + yaw_lhs[k, m] * (YAW_RANGE[1] - YAW_RANGE[0])
                          for m in range(3))
            rows.append(_row(
                case_id=f"doe_f{f:02d}_y{j}",
                flow_group_id=f"flow_{f:02d}",
                split=split, u=float(u[f]), wd=float(wd[f]), ti=float(ti[f]),
                yaws=(float(y1), float(y2), float(y3)), ood=False,
            ))
    for i, (ou, owd, oti, y1, y2, y3) in enumerate(OOD_PLAN):
        rows.append(_row(
            case_id=f"ood_{i:02d}", flow_group_id=f"ood_{i:02d}", split="ood",
            u=ou, wd=owd, ti=oti, yaws=(y1, y2, y3), ood=True,
        ))

    manifest = {
        "seed": SEED,
        "generator": "materials/袁夫达/20261217_DOE采样与零泄漏划分/generate_doe.py",
        "method": "scipy.stats.qmc.LatinHypercube",
        "variables": {
            "flow_axis": ["ambient_wind_speed_m_s", "ambient_wind_direction_deg",
                          "turbulence_intensity"],
            "yaw_axis": ["yaw1_deg", "yaw2_deg", "yaw3_deg"],
        },
        "ranges_train_test": {
            "wind_speed_m_s": list(U_RANGE), "wind_direction_deg": list(WD_RANGE),
            "turbulence_intensity": list(TI_RANGE), "yaw_deg": list(YAW_RANGE),
        },
        "counts": {
            "flows_total": N_FLOWS, "flows_train": N_FLOWS - len(test_flows),
            "flows_test": len(test_flows), "yaw_per_flow": N_YAW_PER_FLOW,
            "cases_train": sum(r["split"] == "train" for r in rows),
            "cases_test": sum(r["split"] == "test" for r in rows),
            "cases_ood": sum(r["split"] == "ood" for r in rows),
            "cases_total": len(rows),
        },
        "split_rule": "按 flow_group_id 整组划分：同一流场（U、风向、TI 相同）的全部偏航组合"
                      "只出现在 train 或 test 之一；OOD 独立成集，不参与训练/测试。",
        "test_flow_ids": sorted(f"flow_{f:02d}" for f in test_flows),
        "leakage_check": "generate_doe.py --check 断言 train/test 的 flow_group_id 交集为空",
        "ood_definition": "超出训练范围的极端风速/风向/TI/偏航，用于分布外泛化曲线",
        "derived_columns": {
            "pitch1..3_rad": "0（固定桨距）",
            "rotor_speed_rad_s": f"min({LAM}·U∞/{R_ROTOR}, {OMEGA_CAP})，MPPT λ=7.55，额定上限 1.267 rad/s",
        },
        "floris_baseline_reference": "docs/research/oracle/floris_baseline_3d_v1.csv（floris==4.6.6，3D=378 m）",
        "label": "采样计划（代理·计划值），不含任何仿真结果",
    }
    return rows, manifest


def _row(*, case_id, flow_group_id, split, u, wd, ti, yaws, ood) -> dict:
    w = omega(u)
    r = {
        "case_id": case_id, "flow_group_id": flow_group_id, "split": split,
        "ambient_wind_speed_m_s": round(u, 4),
        "ambient_wind_direction_deg": round(wd, 4),
        "ambient_wind_direction_rad": round(np.deg2rad(wd), 8),
        "turbulence_intensity": round(ti, 4),
        "pitch1_rad": 0.0, "pitch2_rad": 0.0, "pitch3_rad": 0.0,
        "rotor_speed1_rad_s": w, "rotor_speed2_rad_s": w, "rotor_speed3_rad_s": w,
        "is_ood": int(ood),
    }
    for i, y in enumerate(yaws, 1):
        r[f"yaw{i}_deg"] = round(y, 4)
        r[f"yaw{i}_rad"] = round(np.deg2rad(y), 8)
    return r


def check(rows: list[dict], manifest: dict) -> int:
    fails = []
    train_flows = {r["flow_group_id"] for r in rows if r["split"] == "train"}
    test_flows = {r["flow_group_id"] for r in rows if r["split"] == "test"}
    if train_flows & test_flows:
        fails.append(f"流场泄漏：{train_flows & test_flows}")
    n = len(rows)
    if not (60 <= sum(r["split"] != "ood" for r in rows) <= 120):
        fails.append("候选 case 数不在 60–120")
    for r in rows:
        if r["split"] == "train":
            if not (U_RANGE[0] <= r["ambient_wind_speed_m_s"] <= U_RANGE[1]
                    and WD_RANGE[0] <= r["ambient_wind_direction_deg"] <= WD_RANGE[1]
                    and TI_RANGE[0] <= r["turbulence_intensity"] <= TI_RANGE[1]):
                fails.append(f"{r['case_id']} 超出训练范围")
                break
        if r["split"] == "ood" and r["is_ood"] != 1:
            fails.append(f"{r['case_id']} OOD 标记缺失")
    test_share = len(test_flows) / max(len(train_flows | test_flows), 1)
    if not (0.15 <= test_share <= 0.30):
        fails.append(f"测试流场占比 {test_share:.0%} 不在 15–30%")
    if fails:
        print("CHECK FAIL:")
        for f in fails:
            print(" -", f)
        return 1
    print(f"CHECK PASS: {n} 行（train {manifest['counts']['cases_train']} / "
          f"test {manifest['counts']['cases_test']} / ood {manifest['counts']['cases_ood']}），"
          f"train∩test 流场 = ∅，测试流场占比 {test_share:.0%}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()

    if args.check:
        rows = list(csv.DictReader(CSV_PATH.open(encoding="utf-8")))
        num_cols = ("ambient_wind_speed_m_s", "ambient_wind_direction_deg",
                    "turbulence_intensity", "is_ood")
        for r in rows:
            for k in num_cols:
                r[k] = float(r[k])
        manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        return check(rows, manifest)

    rows, manifest = build_rows()
    with CSV_PATH.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=COLS)
        w.writeheader()
        for r in rows:
            w.writerow({c: r[c] for c in COLS})
    MANIFEST_PATH.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                             encoding="utf-8")
    print(f"写出 {CSV_PATH.name}（{len(rows)} 行）与 {MANIFEST_PATH.name}")
    return check(rows, manifest)


if __name__ == "__main__":
    sys.exit(main())
