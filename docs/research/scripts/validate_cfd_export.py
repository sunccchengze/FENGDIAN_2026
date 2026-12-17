#!/usr/bin/env python3
"""CFD 批量导出校验门（任务清单·田铭雨·任务 3 的统一校验脚本）。

任何交付给 PINN / 优化侧的批量 CFD 算例目录（结构见
`materials/田铭雨/20261115_三机串列CFD数据_PINN交接/README_交接说明.md` §二–五）
在入库前必须通过本脚本。它回答一个问题：**这批导出能不能直接进训练集？**

检查项（全过 = PASS，任一失败 = FAIL，退出码 1）
------------------------------------------------
Schema
  C1 每算例 7 件齐全：README.md / case_meta.json / power_thrust.csv /
     rotor{1,2,3}_plane.csv / wake_profiles.csv / wake_centerline.csv
  C2 power_thrust.csv 表头与行数（3 台）
  C3 rotor 平面表头、每盘 648 点（18 半径 × 36 方位）
物理界
  C4 盘面点 U_forward ∈ [0, 1.05·U∞]（越界占比 = 0 才算干净取样）
  C5 wake_profiles U_forward ∈ [0, 1.2·U∞]
  C6 wake_profiles 相邻探针同值率 < 30%（剖面必须被网格解析）
自洽
  C7 逐台 P = T·u_disk 自洽（相对误差 < 1e-6）
  C8 同一湍流模型组内：推力随 V²、功率随 V³ 偏差 < 5%（README §六 自述 <1.5%）
  C9 交付 u_disk 与两种独立积分法（极坐标面积加权 / 笛卡尔网格重采样）误差 < 2%
  C10 逐台盘面平均随下游单调不增（T1 ≥ T2 ≥ T3，容差 1%）

用法
----
    python3 docs/research/scripts/validate_cfd_export.py <cases目录> [--uinf-map JSON]
    python3 docs/research/scripts/validate_cfd_export.py \\
        materials/田铭雨/20261115_三机串列CFD数据_PINN交接/cases

依赖：numpy、scipy（仓库根 `.venv` 已装）。校验只读，不修改任何交付物。
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from pathlib import Path

import numpy as np
from scipy.interpolate import griddata

R_MIN, R_MAX = 10.0, 61.0
GRID_STEP = 0.5
PLANE_FILES = ("README.md", "case_meta.json", "power_thrust.csv",
               "rotor1_plane.csv", "rotor2_plane.csv", "rotor3_plane.csv",
               "wake_profiles.csv", "wake_centerline.csv")
POWER_HEADER = ["turbine", "z_rotor_m", "u_disk_forward_m_s", "thrust_N",
                "power_W", "power_MW", "TI_mean"]
PLANE_HEADER = ["x_m", "y_m", "z_m", "r_m", "theta_rad",
                "U_forward_m_s", "U_mag_m_s", "TI"]

DEFAULT_UINF = {  # 与 2026-11-15 交接包一致；换批次用 --uinf-map 覆盖
    "case_07_keps": 7.0, "case_08_keps": 8.0, "case_085_keps": 8.5,
    "case_09_keps": 9.0, "case_10_keps": 10.0, "case_09_komega": 9.0,
}


def rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def header_of(path: Path) -> list[str]:
    with path.open(encoding="utf-8-sig", newline="") as fh:
        return next(csv.reader(fh))


def integrate(r, th, u):
    u_a = float(np.sum(u * r) / np.sum(r))
    x, y = r * np.cos(th), r * np.sin(th)
    xs = np.arange(-R_MAX, R_MAX + GRID_STEP, GRID_STEP)
    gx, gy = np.meshgrid(xs, xs)
    gr = np.hypot(gx, gy)
    mask = (gr >= R_MIN) & (gr <= R_MAX)
    vals = griddata(np.column_stack([x, y]), u, (gx[mask], gy[mask]), method="linear")
    fin = vals[np.isfinite(vals)]
    u_b = float(fin.mean()) if fin.size else float("nan")
    return u_a, u_b


class Report:
    def __init__(self) -> None:
        self.checks: list[tuple[str, str, bool, str]] = []

    def add(self, cid: str, name: str, ok: bool, detail: str) -> None:
        self.checks.append((cid, name, bool(ok), detail))

    def dump(self) -> int:
        fails = 0
        for cid, name, ok, detail in self.checks:
            mark = "PASS" if ok else "FAIL"
            fails += 0 if ok else 1
            print(f"[{mark}] {cid} {name}: {detail}")
        verdict = "PASS" if fails == 0 else f"FAIL ({fails} 项未过)"
        print(f"\nvalidate_cfd_export: {verdict}")
        return 0 if fails == 0 else 1


def validate(case_dir: Path, u_inf: float, rep: Report) -> None:
    name = case_dir.name
    missing = [f for f in PLANE_FILES if not (case_dir / f).exists()]
    rep.add("C1", f"{name} 文件齐全", not missing,
            "8 件齐全" if not missing else f"缺 {missing}")

    pt = case_dir / "power_thrust.csv"
    if not pt.exists():
        return
    hdr = header_of(pt)
    prows = rows(pt)
    rep.add("C2", f"{name} power_thrust 表头/行数",
            hdr == POWER_HEADER and len(prows) == 3,
            f"header={'ok' if hdr == POWER_HEADER else hdr}, rows={len(prows)}")

    delivered = {int(float(r["turbine"])): r for r in prows}
    u_vals, mono_ok = [], True
    rel_p, rel_int, oor_plane, ident_adj = [], [], [], []
    for k in (1, 2, 3):
        pf = case_dir / f"rotor{k}_plane.csv"
        if not pf.exists():
            continue
        ph = header_of(pf)
        prows_p = rows(pf)
        if ph != PLANE_HEADER or len(prows_p) != 648:
            rep.add("C3", f"{name} rotor{k} 表头/点数", False,
                    f"header={'ok' if ph == PLANE_HEADER else ph}, n={len(prows_p)}")
        r = np.array([float(x["r_m"]) for x in prows_p])
        th = np.array([float(x["theta_rad"]) for x in prows_p])
        u = np.array([float(x["U_forward_m_s"]) for x in prows_p])
        oor = float(((u < 0) | (u > 1.05 * u_inf)).mean())
        oor_plane.append(oor)
        u_a, u_b = integrate(r, th, u)
        rel_int.append(abs(u_a - u_b) / abs(u_b) if u_b else math.inf)
        d = delivered.get(k)
        if d:
            u_d = float(d["u_disk_forward_m_s"])
            T = float(d["thrust_N"])
            P = float(d["power_W"])
            rel_p.append(abs(P - T * u_d) / max(abs(P), 1e-9))
            u_vals.append(u_d)
        else:
            u_vals.append(u_a)

    rep.add("C4", f"{name} 盘面点物理界 [0,1.05U∞]",
            all(x == 0 for x in oor_plane),
            "越界占比 " + "/".join(f"{x:.1%}" for x in oor_plane))

    wf = case_dir / "wake_profiles.csv"
    if wf.exists():
        wrows = rows(wf)
        wu = np.array([float(x["U_forward_m_s"]) for x in wrows])
        bad = float(((wu < 0) | (wu > 1.2 * u_inf)).mean())
        rep.add("C5", f"{name} wake_profiles 物理界 [0,1.2U∞]", bad == 0,
                f"越界占比 {bad:.1%}，区间 [{wu.min():.2f}, {wu.max():.2f}]")
        by_key: dict[tuple, list[float]] = {}
        for row in wrows:
            by_key.setdefault((row["turbine"], row["dist_D"]), []).append(
                float(row["U_forward_m_s"]))
        same = tot = 0
        for vals in by_key.values():
            for a, b in zip(vals, vals[1:]):
                tot += 1
                same += a == b
        frac = same / tot if tot else math.inf
        ident_adj.append(frac)
        rep.add("C6", f"{name} 相邻探针同值率 <30%", frac < 0.30,
                f"{frac:.1%}（{same}/{tot} 对完全相同）")

    rep.add("C7", f"{name} P = T·u_disk 自洽 <1e-6",
            all(x < 1e-6 for x in rel_p),
            "最大相对误差 " + (f"{max(rel_p):.2e}" if rel_p else "n/a"))
    rep.add("C9", f"{name} 两法积分误差 <2%",
            all(x < 0.02 for x in rel_int),
            "最大 " + (f"{max(rel_int):.2%}" if rel_int else "n/a"))
    if len(u_vals) == 3:
        # 严格单调（不放容差）：3D 串列下 T2 必须明显低于 T1，「差在 1% 内」本身就是
        # EVID-2026-003 §4.1.1 判否的 T2/T1≈0.998 矛盾，容差会把它掩盖掉。
        mono_ok = u_vals[0] > u_vals[1] > u_vals[2]
        rep.add("C10", f"{name} 盘面均速严格单调 T1>T2>T3", mono_ok,
                " / ".join(f"{u:.3f}" for u in u_vals)
                + ("" if mono_ok else "（出现 T2≥T1，即「串列尾流未体现在盘面」）"))


def check_scaling(cases: dict[str, Path], uinfs: dict[str, float], rep: Report) -> None:
    """C8：同一模型组内 T²/V³ 标度律（README §六 自述偏差 <1.5%，这里放宽到 5%）。"""
    groups: dict[str, list[tuple[float, float, float]]] = {}
    for name, path in cases.items():
        if name not in uinfs or "komega" in name:
            continue
        pt = path / "power_thrust.csv"
        if not pt.exists():
            continue
        rows_ = rows(pt)
        t1 = next(r for r in rows_ if int(float(r["turbine"])) == 1)
        groups.setdefault("keps", []).append(
            (uinfs[name], float(t1["thrust_N"]), float(t1["power_W"])))
    for gname, pts in groups.items():
        if len(pts) < 3:
            continue
        pts.sort()
        v0, t0, p0 = pts[0]
        t_err = [abs(t / t0 - (v / v0) ** 2) for v, t, _p in pts]
        p_err = [abs(p / p0 - (v / v0) ** 3) for v, _t, p in pts]
        worst = max(max(t_err), max(p_err))
        rep.add("C8", f"{gname} 组 V²/V³ 标度律 <5%", worst < 0.05,
                f"{len(pts)} 个风速，最大偏差 {worst:.2%}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cases_dir", type=Path)
    ap.add_argument("--uinf-map", type=Path,
                    help="JSON {case_name: U_inf} 覆盖默认风速表")
    args = ap.parse_args()
    cases_dir: Path = args.cases_dir
    if not cases_dir.is_dir():
        print(f"目录不存在：{cases_dir}", file=sys.stderr)
        return 2
    uinfs = dict(DEFAULT_UINF)
    if args.uinf_map:
        uinfs.update(json.loads(args.uinf_map.read_text(encoding="utf-8")))

    rep = Report()
    cases: dict[str, Path] = {}
    for sub in sorted(p for p in cases_dir.iterdir() if p.is_dir()):
        cases[sub.name] = sub
        u = uinfs.get(sub.name)
        if u is None:
            # 从 README_交接说明 抓不到时，用 case_meta / power_thrust 推断
            meta = sub / "case_meta.json"
            u = None
            if meta.exists():
                try:
                    m = json.loads(meta.read_text(encoding="utf-8"))
                    for key in ("wind_speed_m_s", "U_inf_m_s", "ambient_wind_speed_m_s"):
                        if key in m:
                            u = float(m[key])
                            break
                except json.JSONDecodeError:
                    pass
            if u is None:
                rep.add("C0", f"{sub.name} 来流风速可判定", False,
                        "不在 --uinf-map 且 case_meta 无风速字段")
                continue
        validate(sub, u, rep)
    check_scaling(cases, uinfs, rep)
    return rep.dump()


if __name__ == "__main__":
    sys.exit(main())
