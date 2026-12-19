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


# ---------- T-TMY-01：三个独立 QC 掩码（互不混用，分别输出计数） ----------
def mask_coord_domain(r: np.ndarray, th: np.ndarray) -> np.ndarray:
    """掩码① 坐标域：盘面采样点落在 annulus [R_MIN, R_MAX] 内（几何合法性）。"""
    return (r >= R_MIN) & (r <= R_MAX)


def mask_fluid_region(r: np.ndarray, u: np.ndarray, ti: np.ndarray | None = None
                      ) -> tuple[np.ndarray, str]:
    """掩码② 流体区：坐标域内且 U/TI 有限（非 NaN/Inf）= 流体点。

    叶片固体/轮毂/MRF 属 zone 概念：交付表**无 zone/cell_id 列**，无法逐点归区
    → 显式记 GAP（见 C12），不以坐标域冒充流体区。
    """
    m = mask_coord_domain(r, np.zeros_like(r)) & np.isfinite(u)
    if ti is not None:
        m &= np.isfinite(ti)
    note = ("zone 列缺失：叶片固体/轮毂/MRF 无法逐点归区（C12 GAP），"
            "本掩码只保证「有限流体值」")
    return m, note


def mask_velocity_qc(u: np.ndarray, u_inf: float) -> np.ndarray:
    """掩码③ 速度 QC：0 ≤ U_forward ≤ 1.05·U∞（物理界）。"""
    return (u >= 0) & (u <= 1.05 * u_inf)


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
        self.gaps: list[str] = []          # 交付缺列类缺口（不冒充 PASS）
        self.masks: list[dict] = []        # 三掩码逐盘计数（T-TMY-01 输出）

    def add(self, cid: str, name: str, ok: bool, detail: str) -> None:
        self.checks.append((cid, name, bool(ok), detail))

    def dump(self) -> int:
        fails = 0
        for cid, name, ok, detail in self.checks:
            mark = "PASS" if ok else "FAIL"
            fails += 0 if ok else 1
            print(f"[{mark}] {cid} {name}: {detail}")
        for g in self.gaps:
            print(f"[GAP] 交付缺列：{g}")
        if fails == 0:
            verdict = ("PASS" if not self.gaps
                       else f"PASS（附 {len(self.gaps)} 项 GAP：缺列待交付补，"
                            f"不以值判重/坐标域冒充）")
        else:
            verdict = f"FAIL ({fails} 项未过)"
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
        ti = np.array([float(x["TI"]) for x in prows_p]) \
            if "TI" in ph else None
        # 三独立掩码（T-TMY-01）：分别计数，不互相替代
        m_coord = mask_coord_domain(r, th)
        m_fluid, fluid_note = mask_fluid_region(r, u, ti)
        m_vel = mask_velocity_qc(u, u_inf)
        rep.masks.append(dict(
            case=name, rotor=k, n_points=int(len(r)),
            coord_domain=dict(passed=int(m_coord.sum()),
                              frac=float(m_coord.mean())),
            fluid_region=dict(passed=int(m_fluid.sum()),
                              frac=float(m_fluid.mean()), note=fluid_note),
            velocity_qc=dict(passed=int(m_vel.sum()),
                             frac=float(m_vel.mean()),
                             rule="0 <= U <= 1.05*U_inf")))
        oor = float((~m_vel).mean())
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
        rep.add("C6a", f"{name} 相邻探针【值相同】率 <30%（值判重，非 ID 判重）",
                frac < 0.30,
                f"{frac:.1%}（{same}/{tot} 对数值完全相同；数值相同≠cell ID 相同）")
        # C11：cell ID 判重（与值判重严格区分——两 cell 数值可偶然相同，ID 相同才是重复导出）
        has_cid = "cell_id" in (header_of(wf) if wf.exists() else [])
        if has_cid:
            crows = rows(wf)
            by_id: dict[tuple, list[float]] = {}
            for row in crows:
                by_id.setdefault((row["turbine"], row["dist_D"], row["cell_id"]),
                                 []).append(float(row["U_forward_m_s"]))
            dup_id = sum(1 for v in by_id.values() if len(v) > 1)
            rep.add("C11", f"{name} 相邻探针【cell ID 相同】判重", dup_id == 0,
                    f"重复 ID 组 {dup_id}（ID 相同=重复导出；与 C6a 值判重分列）")
        else:
            rep.gaps.append(f"{name}: wake_profiles 缺 cell_id 列 → ID 判重不可做"
                        f"（C6a 值判重仅是下限，不等价于 ID 判重）")

    # C12：zone 列（叶片固体/轮毂/MRF 逐点归区）——T-TMY-01/03 要求的显式区分
    ph_hdr = header_of(case_dir / "rotor1_plane.csv") \
        if (case_dir / "rotor1_plane.csv").exists() else []
    if not any(k in ph_hdr for k in ("zone", "cell_id", "cell_zone")):
        rep.gaps.append(f"{name}: rotor 平面表缺 zone/cell_id 列 → "
                    f"叶片固体/轮毂/MRF 区不可逐点区分（需交付方补列）")

    rep.add("C7", f"{name} P = T·u_disk 自洽 <1e-6",
            all(x < 1e-6 for x in rel_p),
            "最大相对误差 " + (f"{max(rel_p):.2e}" if rel_p else "n/a"))
    rep.add("C9", f"{name} 两法积分误差 <2%",
            all(x < 0.02 for x in rel_int),
            "最大 " + (f"{max(rel_int):.2%}" if rel_int else "n/a"))
    if len(u_vals) == 3:
        # 严格单调（不放容差）：3D 串列下 Ū2 必须明显低于 Ū1，「差在 1% 内」本身就是
        # EVID-2026-003 §4.1.1 判否的 Ū2/Ū1≈0.998 矛盾（原记 T2/T1，R6 改名），容差会把它掩盖掉。
        mono_ok = u_vals[0] > u_vals[1] > u_vals[2]
        ratio21 = u_vals[1] / u_vals[0] if u_vals[0] else float("nan")
        ratio31 = u_vals[2] / u_vals[0] if u_vals[0] else float("nan")
        rep.add("C10", f"{name} 盘面均速严格单调 Ū1>Ū2>Ū3", mono_ok,
                f"Ū1/Ū2/Ū3 = " + " / ".join(f"{u:.3f}" for u in u_vals)
                + f"；Ū2/Ū1={ratio21:.4f} Ū3/Ū1={ratio31:.4f}"
                + "（推力另记 thrust_N/F_x，不并入速度比）"
                + ("" if mono_ok else "（出现 Ū2≥Ū1，即「串列尾流未体现在盘面」）"))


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
    ap.add_argument("--qc-out", type=Path, default=None,
                    help="三掩码逐盘计数 JSON 输出路径（T-TMY-01）")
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
    if args.qc_out:
        args.qc_out.parent.mkdir(parents=True, exist_ok=True)
        args.qc_out.write_text(json.dumps(
            dict(masks=rep.masks, gaps=rep.gaps,
                 definitions=dict(
                     coord_domain="r in [10, 61] m（几何合法域）",
                     fluid_region="坐标域 ∧ 有限 U/TI；zone 列缺失不冒充归区",
                     velocity_qc="0 <= U_forward <= 1.05*U_inf",
                     value_vs_id="数值相同（C6a）≠ cell ID 相同（C11）")),
            indent=1, ensure_ascii=False), encoding="utf-8")
        print(f"qc masks → {args.qc_out}")
    return rep.dump()


if __name__ == "__main__":
    sys.exit(main())
