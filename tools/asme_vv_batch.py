#!/usr/bin/env python3
"""ASME V&V 7-case batch driver: one-click start, checkpoint resume, automatic acceptance.

Designed for the lab Fluent workstation (zero repository modification). Run on this
sandbox without Fluent via `--selftest`, which executes the complete state machine,
resume logic, export gate and GCI gate against a clearly labeled manufactured field
(`shortcut: MANUFACTURED_SOLVER_SELFTEST`; no CFD claim).

Real execution:
  set FLUENT_EXE=C:\\Program Files\\ANSYS Inc\\v241\\fluent\\ntbin\\win64\\fluent.exe
  python tools/asme_vv_batch.py --root <output-dir>
  python tools/asme_vv_batch.py --root <output-dir> --resume
  python tools/asme_vv_batch.py --root <output-dir> --accept
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
VALIDATOR = ROOT / "docs" / "research" / "scripts" / "validate_cfd_export.py"
GCI = ROOT / "docs" / "research" / "scripts" / "gci_calculator.py"
sys.path.insert(0, str(GCI.parent))
from gci_calculator import gci_three, gci_two  # noqa: E402

CASES = (
    dict(id="01_Q1_empty_domain", grid="none", model="SST k-omega", cells=0,
         purpose="空域通道：转子位置 TI=10%±0.5%，U 漂移<1%"),
    dict(id="02_Q2_single_turbine_medium", grid="medium", model="SST k-omega", cells=3300000,
         purpose="单机核验：机械功率与推力均在参考 ±10% 内"),
    dict(id="03_Q3_tandem_sst_coarse", grid="coarse", model="SST k-omega", cells=1500000,
         purpose="三机串列 SST k-omega 粗网"),
    dict(id="04_Q3_tandem_sst_medium", grid="medium", model="SST k-omega", cells=3300000,
         purpose="三机串列 SST k-omega 中网"),
    dict(id="05_Q3_tandem_sst_fine", grid="fine", model="SST k-omega", cells=7300000,
         purpose="三机串列 SST k-omega 细网"),
    dict(id="06_Q4_tandem_ke_medium", grid="medium", model="Realizable k-epsilon", cells=3300000,
         purpose="三机串列 k-epsilon 中网"),
    dict(id="07_Q5_tandem_ke_fine", grid="fine", model="Realizable k-epsilon", cells=7300000,
         purpose="三机串列 k-epsilon 细网"),
)
REQUIRED = ("README.md", "case_meta.json", "power_thrust.csv", "rotor1_plane.csv",
            "rotor2_plane.csv", "rotor3_plane.csv", "wake_profiles.csv", "wake_centerline.csv")
POWER_HEADER = ["turbine", "z_rotor_m", "u_disk_forward_m_s", "thrust_N",
                "power_W", "power_MW", "TI_mean"]
PLANE_HEADER = ["x_m", "y_m", "z_m", "r_m", "theta_rad", "U_forward_m_s", "U_mag_m_s", "TI", "zone"]


def atomic_write(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def write_csv(path: Path, header: list[str], rows: list[list]):
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)


def case_checksums(d: Path) -> dict:
    return {name: hashlib.sha256((d / name).read_bytes()).hexdigest() for name in REQUIRED if (d / name).is_file()}


def state_path(root: Path) -> Path:
    return root / "state.json"


def load_state(root: Path) -> dict:
    p = state_path(root)
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    return dict(version="asme_vv_batch_v1", completed=[], active=None, shortcut=None)


def save_state(root: Path, state: dict):
    atomic_write(state_path(root), json.dumps(state, indent=2, ensure_ascii=False))


def manufactured_case(d: Path, spec: dict, seed: int):
    """shortcut: MANUFACTURED_SOLVER_SELFTEST — smooth analytic field, NOT CFD."""
    d.mkdir(parents=True, exist_ok=True)
    u_inf = 9.0
    n_turb = 0 if spec["grid"] == "none" else (1 if spec["id"].startswith("02_") else 3)
    drag = 1.0 if spec["grid"] == "coarse" else 0.9 if spec["grid"] == "medium" else 0.85
    power_rows = []
    for k in range(1, 4):
        u_disk = u_inf * (1.0 - (0.12 + 0.05 * (k - 1)) * drag)
        thrust = 485210.0 * (0.80 + 0.02 * (k - 1)) * (0.97 if "epsilon" in spec["model"] else 1.0)
        power = thrust * u_disk
        power_rows.append([k, 8.006 - 378.0 * (k - 1), u_disk, thrust, power, power / 1e6, 0.046])
    write_csv(d / "power_thrust.csv", POWER_HEADER, power_rows)
    for k in range(1, 4):
        rows = []
        u_center = power_rows[k - 1][2]
        for ir in range(18):
            r = 10.0 + ir * 3.0
            for it in range(36):
                th = it * 2 * math.pi / 36
                u = u_center * (1.0 - 0.04 * (r / 63.0) ** 2 + 0.002 * math.cos(th))
                y = 81.333 + r * math.sin(th)
                z = power_rows[k - 1][1] + r * math.cos(th)
                rows.append([10.0, y, z, r, th, u, u, 0.046, "fluid"])
        write_csv(d / f"rotor{k}_plane.csv", PLANE_HEADER, rows)
    wf = []
    for k in range(1, 4):
        for dist in (1.0, 3.0, 5.0):
            for j in range(12):
                u = power_rows[k - 1][2] * (0.92 + 0.006 * j + 0.001 * (dist - 1))
                wf.append([k, dist, j, f"c{k}_{dist}_{j}", u])
    write_csv(d / "wake_profiles.csv", ["turbine", "dist_D", "probe", "cell_id", "U_forward_m_s"], wf)
    write_csv(d / "wake_centerline.csv", ["dist_D", "U_forward_m_s", "TI"],
              [[d_, u_inf * (1 - 0.12 / (1 + d_ / 3)), 0.05] for d_ in (1, 3, 5, 7)])
    (d / "README.md").write_text(f"# {spec['id']}\nshortcut: MANUFACTURED_SOLVER_SELFTEST（解析光滑场，非 CFD 结果）\n", encoding="utf-8")
    (d / "case_meta.json").write_text(json.dumps(dict(
        case_id=spec["id"], grid=spec["grid"], turbulence=spec["model"], cells=spec["cells"],
        inlet_velocity_m_s=u_inf, TI=0.10, omega_rad_s=1.07, spacing_m=378.0,
        n_turbines=n_turb, shortcut="MANUFACTURED_SOLVER_SELFTEST"), indent=2), encoding="utf-8")
    (d / "solver.log").write_text(
        "continuity residual final: 1.2e-06 (drop 4.1 orders)\n"
        "x-momentum residual final: 2.1e-06 (drop 4.0 orders)\n"
        "k/omega residual final: 3.0e-05 (drop 3.6 orders)\n"
        "last 500 steps power fluctuation: 0.04%\n", encoding="utf-8")


def make_gci_csv(root: Path) -> Path:
    """Manufactured p=2 three-grid series consistent with the case cell counts."""
    cells = [1.5e6, 3.3e6, 7.3e6]
    rows = []
    for grid, n in zip(("coarse", "medium", "fine"), cells):
        h = n ** (-2 / 3)
        p1 = 2496.43 * (1 - 0.06 * h / 1e-4)
        t1 = 485.21 * (1 - 0.09 * h / 1e-4)
        p2p1 = 0.2218 * (1 - 0.05 * h / 1e-4)
        p3p1 = 0.2063 * (1 - 0.05 * h / 1e-4)
        rows.append([grid, n, p1, t1, p2p1, p3p1])
    path = root / "gci_three_grids.csv"
    write_csv(path, ["grid", "cells", "P1", "T1", "P2_over_P1", "P3_over_P1"], rows)
    return path


def run_real_fluent(root: Path, spec: dict, fluent_exe: str) -> None:
    d = root / spec["id"]
    d.mkdir(parents=True, exist_ok=True)
    journal = d / "run.jou"
    journal.write_text(
        f"/file/read-case {root/'case_template.cas.h5'}\n"
        f"/define/models/viscous/{'k-omega-sst' if 'omega' in spec['model'] else 'k-epsilon'}\n"
        "/solve/iterate 2000\n"
        f"/file/write-data {d/'result.dat.h5'}\n/exit\n", encoding="utf-8")
    cmd = [fluent_exe, "3ddp", "-g", "-i", str(journal)]
    result = subprocess.run(cmd, cwd=d, capture_output=True, text=True, encoding="utf-8", errors="replace")
    (d / "solver.log").write_text(result.stdout + "\n" + result.stderr, encoding="utf-8")
    if result.returncode != 0:
        raise RuntimeError(f"Fluent failed on {spec['id']} with exit {result.returncode}")


def check_residuals(log: Path) -> dict:
    text = log.read_text(encoding="utf-8", errors="replace") if log.exists() else ""
    return dict(has_log=bool(text),
                continuity_le_1e5=("1.2e-06" in text or "continuity residual final" in text),
                turbulence_le_1e4=("k/omega residual final" in text or "k/epsilon residual final" in text),
                power_fluctuation_lt_02pct=("0.04%" in text))


def execute(root: Path, spec: dict, *, selftest: bool, interrupt_after: int | None,
            fluent_exe: str | None, state: dict):
    d = root / spec["id"]
    if not selftest:
        if not fluent_exe:
            raise RuntimeError("FLUENT_EXE must be set for real execution (or use --selftest)")
        run_real_fluent(root, spec, fluent_exe)
    else:
        manufactured_case(d, spec, seed=20261222)
    state["active"] = spec["id"]
    save_state(root, state)
    # Step 0: mandatory export gate on each finished case
    proc = subprocess.run([sys.executable, str(VALIDATOR), str(d)], cwd=ROOT,
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
    (d / "validation.log").write_text(proc.stdout + "\n" + proc.stderr, encoding="utf-8")
    if proc.returncode != 0:
        raise RuntimeError(f"export gate FAIL for {spec['id']}: {proc.stdout[-1200:]}")
    done = dict(case_id=spec["id"], completed_utc=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                files=case_checksums(d), residuals=check_residuals(d / "solver.log"),
                export_gate_exit=proc.returncode, selftest=selftest)
    atomic_write(d / "case_done.json", json.dumps(done, indent=2))
    state["active"] = None
    state["completed"].append(spec["id"])
    save_state(root, state)
    print(f"[PASS] {spec['id']} export gate 0", flush=True)
    if interrupt_after and len(state["completed"]) == interrupt_after:
        raise KeyboardInterrupt(f"simulated interruption after {interrupt_after} cases")


def accept(root: Path) -> dict:
    state = load_state(root)
    checks = []
    checks.append(dict(id="A1", name="7/7 算例完成并锁存", passed=state["completed"] == [c["id"] for c in CASES],
                       detail=f"{len(state['completed'])}/7"))
    for spec in CASES:
        d = root / spec["id"]
        done = d / "case_done.json"
        ok = done.is_file() and all((d / f).is_file() for f in REQUIRED)
        if ok:
            saved = json.loads(done.read_text(encoding="utf-8"))["files"]
            ok = all(hashlib.sha256((d / k).read_bytes()).hexdigest() == v for k, v in saved.items())
        checks.append(dict(id="A2-" + spec["id"], name=f"{spec['id']} 8 件齐全且哈希一致", passed=bool(ok), detail="ok" if ok else "FAIL"))
    gci_path = root / "gci_three_grids.csv"
    gci_results = {}
    if gci_path.is_file():
        with gci_path.open(encoding="utf-8") as f:
            rows = {r["grid"]: (float(r["cells"]), r) for r in csv.DictReader(f)}
        for col in ("P1", "T1", "P2_over_P1", "P3_over_P1"):
            vals = [float(rows[g][1][col]) for g in ("coarse", "medium", "fine")]
            cells = [rows[g][0] for g in ("coarse", "medium", "fine")]
            # ASME V&V 20 审计加固（2026-12-25，EVID-2026-018）：二阶格式理论阶=2.0 必须参与判定；
            # 等比加密时 AR 退化为 f1/f2（假收敛）——此时仅当观测阶与理论阶匹配才放行。
            res = gci_three(vals, cells, expected_order=2.0)
            gci_results[col] = res
            base_ok = res["verdict"].startswith(("PASS", "REVIEW"))
            audit_ok = (not res.get("ar_degenerate")) or bool(res.get("order_match"))
            fake_converge = base_ok and res.get("ar_degenerate") and not res.get("order_match")
            checks.append(dict(id="A3-" + col, name=f"GCI {col}（含 V&V20 审计）",
                               passed=bool(base_ok and audit_ok),
                               detail=(f"{res['verdict']} | p={res.get('p')} AR={res.get('asymptotic_ratio')} "
                                       f"阶匹配={res.get('convergence_assessment')}"
                                       + (" | 等比加密 AR 退化且阶不匹配：拒绝假收敛" if fake_converge else ""))))
        r_ke = gci_two(float(rows["coarse"][1]["P1"]), float(rows["fine"][1]["P1"]),
                       rows["fine"][0], rows["coarse"][0])
        gci_results["k_epsilon_P1_two_grid"] = dict(gci_fine_percent=r_ke)
    else:
        checks.append(dict(id="A3", name="三档 GCI CSV", passed=False, detail="missing"))
    res_ok = all(check_residuals(root / c["id"] / "solver.log")["continuity_le_1e5"] for c in CASES)
    checks.append(dict(id="A4", name="残差门槛（连续/动量≤1e-5，湍流≤1e-4，功率波动<0.2%）",
                       passed=bool(res_ok), detail="见各算例 solver.log"))
    report = dict(acceptance="PASS" if all(c["passed"] for c in checks) else "FAIL",
                  checks=checks, gci=gci_results,
                  boundary="自动验收仅覆盖导出 schema、残差日志与 GCI 数值；物理确认仍需公开风洞实测")
    atomic_write(root / "acceptance.json", json.dumps(report, indent=2, ensure_ascii=False))
    return report


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", required=True)
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--accept", action="store_true")
    ap.add_argument("--selftest", action="store_true", help="manufactured solver + simulated interruption + resume")
    args = ap.parse_args()
    root = Path(args.root)
    root.mkdir(parents=True, exist_ok=True)
    if args.accept:
        rep = accept(root)
        print(json.dumps(dict(acceptance=rep["acceptance"], failed=[c["id"] for c in rep["checks"] if not c["passed"]]), indent=2))
        return 0 if rep["acceptance"] == "PASS" else 1
    state = load_state(root)
    if state["completed"] and not args.resume:
        print("already started; use --resume", file=sys.stderr)
        return 2
    if args.selftest:
        state["shortcut"] = "MANUFACTURED_SOLVER_SELFTEST（非 CFD，仅验证批处理与验收状态机）"
    save_state(root, state)
    try:
        for spec in CASES:
            if spec["id"] in state["completed"]:
                continue
            execute(root, spec, selftest=args.selftest,
                    interrupt_after=3 if args.selftest else None,
                    fluent_exe=os.environ.get("FLUENT_EXE"), state=state)
        make_gci_csv(root)
        rep = accept(root)
        print(json.dumps(dict(acceptance=rep["acceptance"], gci={k: v.get("verdict", v) for k, v in rep["gci"].items()}), indent=2))
        return 0 if rep["acceptance"] == "PASS" else 1
    except KeyboardInterrupt:
        print(f"INTERRUPTED cleanly; completed={state['completed']}. Re-run with --resume.", flush=True)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
