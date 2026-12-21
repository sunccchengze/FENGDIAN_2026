#!/usr/bin/env python3
"""G1 Round 2 一次性开盲脚本（参数化：--pair 29_34 或 --pair 52_57）· 保管人专用。

复用 g1_unblind.py 中已验证的纯函数（不改动其逻辑）：
  discard_samples / steady_stats / make_blocks / block_bootstrap / decide / read_power_pair。

联锁（全部通过前不读取任何 Power/* 数值）：
  I1 数据门：g1_data_gate.json 的 phase4_unblind 项无 MISSING / RULE_PENDING
  I2 封存件：sealed_r2/g1_round2_prediction_sealed.json 存在、status=SEALED、schema 正确、
             包含本 pair 与 floris_r2 主轨道；其 SHA256 已登记于 sealed_r2/SEAL_MANIFEST_R2.sha256；
             封存件与 manifest 已被 git 跟踪（预测必须严格早于开盲）
  I2b 单次性：访问日志中本 pair 尚无 UNBLIND-END 记录
  I3 协议锁定：丢弃前 5.0 s，最小分块 30.0 s
  I4 系统误差包络：systematics_sensitivity.json 提供数值型 instrument / drift / correlated

判定只用主轨道 floris_r2 的 g_hat_pp 与其动作（+30 → "30"，0 → "0"）；辅助 py_wake 轨道仅作信息列示，不参与判定。
DATA_test_*.nc 只读；仅 Power/Meas（250 Hz）参与 g。
"""
from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import g1_unblind as core  # noqa: E402  已验证的纯函数与常量（不执行其 main）

ROOT = HERE.parents[2]
SEALED_R2 = HERE / "sealed_r2"
SEALED_DEFAULT = SEALED_R2 / "g1_round2_prediction_sealed.json"
MANIFEST = SEALED_R2 / "SEAL_MANIFEST_R2.sha256"
SCHEMA = "g1_round2_prediction_v1"
PRIMARY_TRACK = "floris_r2"
PAIRS = {"29_34": dict(base=29, yaw=34), "52_57": dict(base=52, yaw=57)}
SCRIPT_VERSION = "g1_unblind_r2 v1 (2026-12-20; reuses g1_unblind pure functions)"


def refuse(msg: str) -> int:
    print(f"[INTERLOCK-REFUSE] {msg}", file=sys.stderr)
    return 4


def audit(event: str, detail: str) -> None:
    ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
    safe = detail.replace('"', "'")
    with core.LOG.open("a", newline="", encoding="utf-8") as f:
        f.write(f'{ts},孙承泽,数据保管人,unblind,{event},"{safe}",是,一次性开盲（Round 2）\n')


def already_completed(pair: str) -> bool:
    """I2b：访问日志中该 pair 是否已有 UNBLIND-END。"""
    if not core.LOG.exists():
        return False
    with core.LOG.open(newline="", encoding="utf-8") as f:
        for row in csv.reader(f):
            if len(row) >= 6 and row[4] == "UNBLIND-END" and f"pair={pair} " in row[5] + " ":
                return True
    return False


def git_tracked(paths: list[Path]) -> tuple[bool, str]:
    """I2：封存件与 manifest 须已被 git 跟踪（预测严格早于开盲）。"""
    try:
        for p in paths:
            rel = p.relative_to(ROOT).as_posix()
            out = subprocess.run(["git", "-C", str(ROOT), "ls-files", "--error-unmatch", rel],
                                 capture_output=True, text=True, check=False)
            if out.returncode != 0:
                return False, f"未被 git 跟踪：{rel}"
        return True, "ok"
    except FileNotFoundError:
        return False, "未找到 git 可执行文件，无法核验封存件已入库"


def sealed_rule_choice(sealed: dict, pair: str) -> str:
    action = sealed["pairs"][pair]["tracks"][PRIMARY_TRACK]["primary"]["action"]
    return "30" if action == "+30" else "0"


def check_interlocks(sealed: Path, pair: str, systematics: dict) -> list[str]:
    errs: list[str] = []
    # I1 数据门
    if not core.GATE.exists():
        errs.append(f"I1 数据门文件缺失：{core.GATE}")
        g = {}
    else:
        g = json.loads(core.GATE.read_text(encoding="utf-8"))
    items = g.get("items", []) if isinstance(g, dict) else []
    bad = [i.get("item", "<unnamed>") for i in items
           if isinstance(i, dict) and i.get("blocks") == "phase4_unblind"
           and i.get("status") in ("MISSING", "DATA_AVAILABLE_RULE_PENDING")]
    if not isinstance(items, list) or not items:
        errs.append("I1 数据门结构无效：缺少非空 items 列表")
    if g.get("gate") != "PASS" or bad:
        errs.append(f"I1 数据门未过（gate={g.get('gate')}，phase4 缺项={bad}）")
    # I2 封存件
    if pair not in PAIRS:
        errs.append(f"未知 pair：{pair}")
    if not sealed.exists():
        errs.append(f"I2 封存件不存在：{sealed}")
    else:
        try:
            s = json.loads(sealed.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            s = {}
        if s.get("status") != "SEALED":
            errs.append("I2 封存件 status != SEALED")
        if s.get("schema") != SCHEMA:
            errs.append(f"I2 封存件 schema != {SCHEMA}")
        pairs = s.get("pairs", {}) if isinstance(s, dict) else {}
        if pair not in pairs:
            errs.append(f"I2 封存件不含 pair={pair}")
        else:
            prim = pairs[pair].get("tracks", {}).get(PRIMARY_TRACK, {}).get("primary", {})
            if not isinstance(prim.get("g_hat_pp"), (int, float)) or prim.get("action") not in ("+30", "0"):
                errs.append(f"I2 封存件 {pair} 缺主轨道 g_hat_pp 或 action")
        if not MANIFEST.exists():
            errs.append("I2 缺 sealed_r2/SEAL_MANIFEST_R2.sha256（未登记）")
        else:
            want = core.sha256(sealed)
            hashes = [ln.split()[0] for ln in MANIFEST.read_text(encoding="utf-8").splitlines()
                      if ln.strip() and not ln.lstrip().startswith("#")]
            if want not in hashes:
                errs.append(f"I2 封存件 SHA256 {want[:12]}… 未在 SEAL_MANIFEST_R2 登记")
            ok, msg = git_tracked([sealed, MANIFEST])
            if not ok:
                errs.append(f"I2 {msg}")
    # I2b 单次性
    if pair in PAIRS and already_completed(pair):
        errs.append(f"I2b pair={pair} 已有 UNBLIND-END 记录，单次开盲不得重复")
    # I3 协议锁定
    if core.G1_PROTOCOL.get("steady_discard_s") != 5.0:
        errs.append("I3 稳态丢弃窗未锁定为 5.0 s")
    if not isinstance(core.G1_PROTOCOL.get("minimum_block_s"), (int, float)) \
            or core.G1_PROTOCOL["minimum_block_s"] < 30.0:
        errs.append("I3 最小分块未锁定为 >= 30.0 s")
    # I4 系统误差包络
    for k in ("instrument_pp", "drift_pp", "correlated_pp"):
        if not isinstance(systematics.get(k), (int, float)):
            errs.append(f"I4 系统误差 {k} 缺数值")
    return errs


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="G1 Round 2 一次性开盲（每个 pair 只能执行一次）")
    ap.add_argument("--pair", required=True, choices=sorted(PAIRS))
    ap.add_argument("--nc-dir", type=Path, required=True, help="含 DATA_test_*.nc 的本地只读隔离目录")
    ap.add_argument("--sealed", type=Path, default=SEALED_DEFAULT)
    ap.add_argument("--systematics", type=Path, default=HERE / "systematics_sensitivity.json")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)

    if not a.systematics.exists():
        return refuse(f"I4 系统误差文件不存在：{a.systematics}")
    sysmat = json.loads(a.systematics.read_text(encoding="utf-8"))
    errs = check_interlocks(a.sealed, a.pair, sysmat)
    if errs:
        for e in errs:
            print(f"[INTERLOCK-REFUSE] {e}", file=sys.stderr)
        print("→ 拒绝读取任何 Power/* 数值（联锁未全过）", file=sys.stderr)
        return 4

    base_id, yaw_id = PAIRS[a.pair]["base"], PAIRS[a.pair]["yaw"]
    f_base = a.nc_dir / f"DATA_test_{base_id}.nc"
    f_yaw = a.nc_dir / f"DATA_test_{yaw_id}.nc"
    missing = [str(p) for p in (f_base, f_yaw) if not p.exists()]
    if missing:
        return refuse(f"数据文件缺失：{missing}")

    sealed = json.loads(a.sealed.read_text(encoding="utf-8"))
    prim = sealed["pairs"][a.pair]["tracks"][PRIMARY_TRACK]["primary"]
    g_hat = float(prim["g_hat_pp"])
    rule_choice = sealed_rule_choice(sealed, a.pair)

    # ---- 联锁全过：先落审计行，再读数 ----
    audit("UNBLIND-START", f"pair={a.pair} sealed={a.sealed.name} sha={core.sha256(a.sealed)[:12]}")
    try:
        p1_b, p2_b = core.read_power_pair(f_base)
        p1_y, p2_y = core.read_power_pair(f_yaw)
        st_b = core.steady_stats(p1_b, p2_b, core.FS_POWER_HZ, core.G1_PROTOCOL["steady_discard_s"])
        st_y = core.steady_stats(p1_y, p2_y, core.FS_POWER_HZ, core.G1_PROTOCOL["steady_discard_s"])
    except Exception as exc:  # 读数/窗口失败：记录后中止，不产出裁决
        audit("UNBLIND-ABORT", f"pair={a.pair} {type(exc).__name__}: {exc}"[:200])
        print(f"[ABORT] {type(exc).__name__}: {exc}", file=sys.stderr)
        return 5

    tot_b, tot_y = st_b["total"], st_y["total"]
    g_meas = 100.0 * (tot_y / tot_b - 1.0)
    block_s = float(core.G1_PROTOCOL["minimum_block_s"])
    boot = core.block_bootstrap(st_b["seq"], st_y["seq"], block_s, 1.0 / core.FS_POWER_HZ)
    verdict, Lc, Hc = core.decide(g_meas, g_hat, boot["L"], boot["H"], sysmat, rule_choice)

    aux = {}
    for tname, tr in sealed["pairs"][a.pair]["tracks"].items():
        if tname == PRIMARY_TRACK:
            continue
        aux[tname] = dict(g_hat_pp=tr["primary"]["g_hat_pp"], g_hat_minus_g_meas_pp=round(tr["primary"]["g_hat_pp"] - g_meas, 6),
                          note="辅助对照，信息列示，不参与判定")

    a.out.mkdir(parents=True, exist_ok=True)
    rep = dict(
        script_version=SCRIPT_VERSION,
        timestamp_utc=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        pair=a.pair, base_test=base_id, yaw_test=yaw_id,
        g_meas_pp=round(g_meas, 4), g_hat_pp=g_hat, rule_choice=rule_choice,
        P_W=dict(base_total=tot_b, yaw_total=tot_y,
                 per_turbine=dict(WT1_base=st_b["P1"], WT2_base=st_b["P2"],
                                  WT1_yaw=st_y["P1"], WT2_yaw=st_y["P2"])),
        windows=dict(base={k: v for k, v in st_b.items() if k != "seq"},
                     yaw={k: v for k, v in st_y.items() if k != "seq"}),
        block_bootstrap=boot,
        systematics_pp=sysmat, envelope_pp=dict(L=round(Lc, 4), H=round(Hc, 4)),
        thresholds_pp=dict(delta=core.DELTA_PP, eps=core.EPS_PP),
        verdict=verdict,
        primary_track=PRIMARY_TRACK,
        auxiliary_tracks_info=aux,
        sealed_sha256=core.sha256(a.sealed),
        caveats=[
            "L1 [29/34] 文献暴露风险：TestMatrix 关联 WES 2020 (5/647)；判读须带此标记",
            "L2 [52/57] 同 5.0D 间距，尾流测线 7.5D；非间距外推",
            "L3 起始时间为占位符 01-Jan-2016，无法辨识日际漂移",
            "Pitot 风速未做归一化：29→34 为 5.77→5.76，52→57 为 5.74→5.76；其模型效应见封存件的等风速反事实",
            "积分时间尺度未测 → 块长取 30 s 下限（块长加倍敏感性见 block_bootstrap）",
            "配对剔除：任一台 NaN 的样本两台同时剔除（nan_wt1/nan_wt2 已分列）",
        ],
    )
    outp = a.out / f"G1_R2_开盲报告_{a.pair}.json"
    outp.write_text(json.dumps(rep, indent=1, ensure_ascii=False), encoding="utf-8")
    audit("UNBLIND-END", f"pair={a.pair} verdict={verdict} g_meas={g_meas:.4f}pp report={outp.name}")
    print(json.dumps(rep, indent=1, ensure_ascii=False))
    print(f"→ 报告 {outp}（SHA256 {core.sha256(outp)[:16]}…）")
    return 5 if verdict.startswith("INVALID") else 0


if __name__ == "__main__":
    sys.exit(main())
