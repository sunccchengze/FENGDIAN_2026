#!/usr/bin/env python3
"""盘面取样双法复核（EVID-2026-006 的复现脚本，对应任务清单·田铭雨·任务1）。

被核查的数据
------------
1. `materials/田铭雨/20261115_三机串列CFD数据_PINN交接/cases/`（2026-11-15 交接，6 工况）
   - case_09_keps 与 2026-10-24 交付的 k-epsilon_data **逐字节相同**（sha256 2cfad879…）
   - case_09_komega 与 k-omega_data **逐字节相同**（sha256 5654f523…）
   即：新包 = 旧两套 + 新增 4 个 k-ε 风速工况（7 / 8 / 8.5 / 10 m/s）。
2. `materials/田铭雨/20261024_三机串列双模型对比/`（EVID-2026-003 已判否的旧交付）。

本脚本不修改任何交付物，只做四件事
----------------------------------
1. **取样体检**：盘面 648 点里 <0 或 >1.05·U∞ 的越界占比、极值；wake_profiles 的
   越界/负值/相邻探针同值/左右对称率（复算 EVID-2026-003 §4.2 的口径）。
2. **两种独立积分法重算盘面平均风速**：
   - 方法 A（极坐标面积加权，= 交付自述口径）：u_A = Σu·r / Σr；
   - 方法 B（笛卡尔网格重采样积分）：把 648 个极坐标点线性插值到盘面笛卡尔细网格
     （0.5 m），在环带 10≤r≤61 m 内逐格面积平均。
   两种方法互不共享代码路径，误差 = |u_A−u_B|/u_B。
3. **重算功率**：P = T·u（推力取交付 thrust_N），与交付 power_W 对照；
   给出逐台 Ū2/Ū1、Ū3/Ū1（原记 T2/T1、T3/T1，R6 改名；推力单列 F_x 不并入）与单调性，
   检查是否仍与「盘面平均亏损 4.4%」的自述矛盾。
4. **稳健口径（修复建议）**：逐半径中位数 → 再面积加权（median-then-area），
   检验其是否同时满足物理界与 T1>T2>T3 单调性，作为交付侧重提取前的过渡口径。

用法
----
    python3 docs/research/scripts/verify_disk_sampling_2methods.py            # 全部
    python3 docs/research/scripts/verify_disk_sampling_2methods.py --case case_07_keps
    python3 docs/research/scripts/verify_disk_sampling_2methods.py --json out.json

依赖：numpy、scipy（仓库根 `.venv` 已装）；无网络。
结论口径见 docs/evidence/EVID-2026-006_盘面取样双法复核.md。
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np
from scipy.interpolate import griddata

ROOT = Path(__file__).resolve().parents[3]
NEW = ROOT / "materials" / "田铭雨" / "20261115_三机串列CFD数据_PINN交接" / "cases"
OLD = ROOT / "materials" / "田铭雨" / "20261024_三机串列双模型对比"

CASE_UINF = {  # 交接 README §一 自述风速
    "case_07_keps": 7.0,
    "case_08_keps": 8.0,
    "case_085_keps": 8.5,
    "case_09_keps": 9.0,
    "case_10_keps": 10.0,
    "case_09_komega": 9.0,
}
OLD_UINF = {"k-epsilon_data": 9.0, "k-omega_data": 9.0}

R_MIN, R_MAX = 10.0, 61.0   # 交付采样环带（README §五）
GRID_STEP = 0.5             # 方法 B 笛卡尔重采样步长 [m]


def read_csv(path: Path) -> list[dict[str, str]]:
    import csv

    with path.open(encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def plane_points(path: Path) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    rows = read_csv(path)
    r = np.array([float(x["r_m"]) for x in rows])
    th = np.array([float(x["theta_rad"]) for x in rows])
    u = np.array([float(x["U_forward_m_s"]) for x in rows])
    return r, th, u


def method_a(r: np.ndarray, u: np.ndarray) -> float:
    """极坐标面积加权（每点权重 r·dr·dθ → 权重 r），交付自述口径。"""
    return float(np.sum(u * r) / np.sum(r))


def method_b(r: np.ndarray, th: np.ndarray, u: np.ndarray) -> float:
    """笛卡尔网格重采样积分：极坐标点 → 0.5 m 细网格线性插值 → 环带面积平均。"""
    x, y = r * np.cos(th), r * np.sin(th)
    xs = np.arange(-R_MAX, R_MAX + GRID_STEP, GRID_STEP)
    gx, gy = np.meshgrid(xs, xs)
    gr = np.hypot(gx, gy)
    mask = (gr >= R_MIN) & (gr <= R_MAX)
    vals = griddata(np.column_stack([x, y]), u, (gx[mask], gy[mask]), method="linear")
    finite = vals[np.isfinite(vals)]
    if finite.size == 0:
        return float("nan")
    return float(finite.mean())


def method_c(r: np.ndarray, th: np.ndarray, u: np.ndarray) -> float:
    """稳健口径：逐半径取中位数，再对半径做面积加权（修复建议的过渡口径）。"""
    radii = np.unique(np.round(r, 6))
    med, w = [], []
    for rr in radii:
        sel = np.abs(r - rr) < 1e-6
        med.append(float(np.median(u[sel])))
        w.append(rr)
    med, w = np.array(med), np.array(w)
    return float(np.sum(med * w) / np.sum(w))


def plane_stats(r: np.ndarray, u: np.ndarray, u_inf: float) -> dict:
    ceil = 1.05 * u_inf
    below = int((u < 0).sum())
    above = int((u > ceil).sum())
    return {
        "n": int(u.size),
        "min": float(u.min()),
        "max": float(u.max()),
        "n_below_0": below,
        "n_above_1p05Uinf": above,
        "oor_frac": float((below + above) / u.size),
        "median": float(np.median(u)),
    }


def wake_profile_stats(path: Path, u_inf: float) -> dict:
    rows = read_csv(path)
    u = np.array([float(x["U_forward_m_s"]) for x in rows])
    # 相邻探针同值：同一 turbine、同一 dist_D 内按 z 排序后逐对比较
    by_key: dict[tuple[str, str], list[float]] = {}
    for row in rows:
        by_key.setdefault((row["turbine"], row["dist_D"]), []).append(
            float(row["U_forward_m_s"])
        )
    same = total = 0
    for vals in by_key.values():
        for a, b in zip(vals, vals[1:]):
            total += 1
            if a == b:
                same += 1
    # 左右对称：同一 turbine/dist_D 内 dy 与 -dy 两侧 |ΔU|<0.5 的配对率
    sym_pairs = sym_hit = 0
    by_td: dict[tuple[str, str], dict[float, float]] = {}
    for row in rows:
        by_td.setdefault((row["turbine"], row["dist_D"]), {})[
            round(float(row["dy_m"]), 3)
        ] = float(row["U_forward_m_s"])
    for table in by_td.values():
        for dy, u_neg in table.items():
            if dy > 0 and round(-dy, 3) in table:
                sym_pairs += 1
                if abs(table[round(-dy, 3)] - u_neg) < 0.5:
                    sym_hit += 1
    return {
        "n": int(u.size),
        "min": float(u.min()),
        "max": float(u.max()),
        "neg_frac": float((u < 0).mean()),
        "over_1p2Uinf_frac": float((u > 1.2 * u_inf).mean()),
        "adjacent_identical_frac": float(same / total) if total else float("nan"),
        "symmetric_frac": float(sym_hit / sym_pairs) if sym_pairs else float("nan"),
    }


def analyse_case(case_dir: Path, u_inf: float, tag: str) -> dict:
    out: dict = {"case": case_dir.name, "tag": tag, "U_inf": u_inf, "turbines": {}}
    delivered = {
        int(float(row["turbine"])): row
        for row in read_csv(case_dir / "power_thrust.csv")
    }
    for k in (1, 2, 3):
        r, th, u = plane_points(case_dir / f"rotor{k}_plane.csv")
        u_a, u_b, u_c = method_a(r, u), method_b(r, th, u), method_c(r, th, u)
        d = delivered[k]
        u_del = float(d["u_disk_forward_m_s"])
        thrust = float(d["thrust_N"])
        p_del = float(d["power_W"])
        out["turbines"][f"T{k}"] = {
            "plane": plane_stats(r, u, u_inf),
            "u_delivered": u_del,
            "u_A_area_weighted": u_a,
            "u_B_grid_resample": u_b,
            "u_C_median_then_area": u_c,
            "A_vs_B_relerr": abs(u_a - u_b) / abs(u_b) if u_b else float("nan"),
            "A_vs_delivered_relerr": abs(u_a - u_del) / abs(u_del) if u_del else float("nan"),
            "thrust_N": thrust,
            "P_delivered_W": p_del,
            "P_A_W": thrust * u_a,
            "P_B_W": thrust * u_b,
            "P_C_W": thrust * u_c,
        }
    wp = case_dir / "wake_profiles.csv"
    if wp.exists():
        out["wake_profiles"] = wake_profile_stats(wp, u_inf)

    def ratios(key: str) -> dict:
        u1 = out["turbines"]["T1"][key]
        u2 = out["turbines"]["T2"][key]
        u3 = out["turbines"]["T3"][key]
        return {
            "Ū2/Ū1": u2 / u1,   # 原 T2/T1（速度比，非推力）
            "Ū3/Ū1": u3 / u1,
            "monotonic_decreasing": bool(u1 > u2 > u3),
        }

    out["ratios"] = {
        "delivered": ratios("u_delivered"),
        "A": ratios("u_A_area_weighted"),
        "B": ratios("u_B_grid_resample"),
        "C": ratios("u_C_median_then_area"),
    }
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", help="只跑指定新包工况名")
    ap.add_argument("--json", help="把结果写到该 JSON 路径")
    ap.add_argument("--skip-old", action="store_true", help="不跑 20261024 旧交付")
    args = ap.parse_args()

    results: list[dict] = []
    cases = sorted(p for p in NEW.iterdir() if p.is_dir()) if NEW.is_dir() else []
    if args.case:
        cases = [p for p in cases if p.name == args.case]
    for case_dir in cases:
        results.append(analyse_case(case_dir, CASE_UINF[case_dir.name], "20261115"))
    if not args.skip_old and not args.case and OLD.is_dir():
        for name, uinf in OLD_UINF.items():
            results.append(analyse_case(OLD / name, uinf, "20261024"))

    # ---- 报告 ----
    print("# 盘面取样双法复核（verify_disk_sampling_2methods.py）")
    print(f"# 数据：{NEW.relative_to(ROOT)}（6 工况）+ {OLD.relative_to(ROOT)}（2 工况）")
    print(f"# 方法 A = 极坐标面积加权（交付口径）；方法 B = 笛卡尔网格重采样积分（{GRID_STEP} m）；")
    print("# 方法 C = 逐半径中位数再面积加权（修复建议的过渡口径）。\n")

    hdr = (
        "| 工况 | 机 | 越界占比 | min | max | u_deliv | u_A | u_B | |A−B|/B | "
        "u_C | P_deliv (kW) | P_A | P_B | P_C |"
    )
    print(hdr)
    print("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    worst_ab = 0.0
    for res in results:
        for tk, t in res["turbines"].items():
            p = t["plane"]
            worst_ab = max(worst_ab, t["A_vs_B_relerr"])
            print(
                f"| {res['case']} | {tk} | {p['oor_frac']:.1%} | {p['min']:.2f} | "
                f"{p['max']:.2f} | {t['u_delivered']:.3f} | {t['u_A_area_weighted']:.3f} | "
                f"{t['u_B_grid_resample']:.3f} | {t['A_vs_B_relerr']:.2%} | "
                f"{t['u_C_median_then_area']:.3f} | {t['P_delivered_W']/1e3:.1f} | "
                f"{t['P_A_W']/1e3:.1f} | {t['P_B_W']/1e3:.1f} | {t['P_C_W']/1e3:.1f} |"
            )
    print(f"\n**两法最大相对误差（全部工况全部盘面）：{worst_ab:.3%}**"
          f"　验收阈值 2% → {'✅ 通过' if worst_ab < 0.02 else '❌ 未通过'}")

    print("\n## 逐台趋势（Ū2/Ū1、Ū3/Ū1 与单调性；推力另列 thrust_N/F_x）\n")
    print("| 工况 | 口径 | Ū2/Ū1 | Ū3/Ū1 | 单调 Ū1>Ū2>Ū3 |")
    print("|---|---|---:|---:|---|")
    for res in results:
        for key, label in (
            ("delivered", "交付 u_disk"),
            ("A", "方法 A"),
            ("B", "方法 B"),
            ("C", "方法 C（稳健）"),
        ):
            rr = res["ratios"][key]
            print(
                f"| {res['case']} | {label} | {rr['Ū2/Ū1']:.3f} | {rr['Ū3/Ū1']:.3f} | "
                f"{'✅' if rr['monotonic_decreasing'] else '❌'} |"
            )

    print("\n## wake_profiles.csv 剖面体检\n")
    print("| 工况 | min | max | 负值占比 | >1.2U∞ 占比 | 相邻同值 | 左右对称 |")
    print("|---|---:|---:|---:|---:|---:|---:|")
    for res in results:
        if "wake_profiles" not in res:
            continue
        w = res["wake_profiles"]
        print(
            f"| {res['case']} | {w['min']:.2f} | {w['max']:.2f} | {w['neg_frac']:.1%} | "
            f"{w['over_1p2Uinf_frac']:.1%} | {w['adjacent_identical_frac']:.1%} | "
            f"{w['symmetric_frac']:.1%} |"
        )

    # ---- 验收判定 ----
    print("\n## 验收判定（任务清单·田铭雨·任务 1）\n")
    oor_max = max(
        t["plane"]["oor_frac"] for res in results for t in res["turbines"].values()
    )
    wp_ident = [
        res["wake_profiles"]["adjacent_identical_frac"]
        for res in results
        if "wake_profiles" in res
    ]
    wp_range = [
        (res["wake_profiles"]["min"], res["wake_profiles"]["max"])
        for res in results
        if "wake_profiles" in res
    ]
    mono_del = [
        res["ratios"]["delivered"]["monotonic_decreasing"] for res in results
    ]
    print(f"1. 盘面越界点：最大占比 {oor_max:.1%}（判据：交付导出不应再出现极端越界）→ "
          f"{'✅' if oor_max == 0 else '❌ 仍存在，见上表'}")
    print(f"2. wake_profiles 速度区间：{min(a for a, b in wp_range):.2f} … "
          f"{max(b for a, b in wp_range):.2f} m/s（旧交付为 −19.6 … +30.8）→ "
          f"{'✅' if min(a for a, b in wp_range) >= 0 and max(b for a, b in wp_range) <= 12 else '❌ 仍越界'}")
    print(f"3. 相邻探针同值率：最大 {max(wp_ident):.1%}（旧交付 66%）→ "
          f"{'✅' if max(wp_ident) < 0.66 else '❌ 未改善'}")
    print(f"4. 两法积分误差：最大 {worst_ab:.3%} < 2% → "
          f"{'✅' if worst_ab < 0.02 else '❌'}")
    print(f"5. 交付口径 Ū2/Ū1 单调性（原记 T2/T1，R6 改名）：{'全部单调 ✅' if all(mono_del) else f'{mono_del.count(False)}/{len(mono_del)} 个工况非单调 ❌'}"
          "（非单调即「Ū2/Ū1≈1 与自述亏损失配」的矛盾仍在）")

    if args.json:
        Path(args.json).write_text(
            json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"\nJSON 已写入 {args.json}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
