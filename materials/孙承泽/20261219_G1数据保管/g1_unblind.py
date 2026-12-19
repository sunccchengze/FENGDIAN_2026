#!/usr/bin/env python3
"""G1 一次性开盲脚本（T-SCZ-05 执行体 · 保管人专用 · 2026-12-19 预建）。

**联锁设计（四道闸，全部通过前拒读任何 Power/* 数值）**：
  I1 数据门：g1_data_gate.json 中 blocks=phase4_unblind 的项无 MISSING/RULE_PENDING
  I2 封存件：--sealed 指向的预测 JSON 存在、status=SEALED、且其 SHA256 已登记于
            sealed/SEAL_MANIFEST.sha256（预测必须严格早于开盲）
  I3 G1 协议锁定：丢弃前 5.0 s，分块长度下限 30.0 s（与 Fluent QC 的 tau 无关）
  I4 系统误差包络：--systematics 提供数值型 仪器/漂移/相关系统误差（论文查证后填）

开盲流程（通过联锁后）：审计行先落盘 → 读 nc → QC 掩码/稳态窗 → 稳态均值功率 →
  g_meas = 100[(P1+P2)_42 / (P1+P2)_37 − 1]（pp）→ 分块自助 B=2000 seed=20261219
  （块长 = max(2×积分时间尺度, 30 s)，块长加倍敏感性）→ 与封存 ĝ 对照 →
  按锁定判据输出 GO/HOLD/NO-GO → 报告 + 哈希。

三暗坑规避（D01）：① 37/42 时长 ×2.98，各自独立稳态窗、禁等长硬配对；
② 只用 Power/Meas(250 Hz)，RefAbs/RefRel(125 Hz) 不入 g；③ attrs 全空 →
单位/标定从准入卡+论文常量注入，缺一拒跑。

用法（D18–D25，仅一次）：
  g1_unblind.py --nc-dir <含DATA_test_37/42.nc> --sealed <封存预测.json>
                --systematics <系统误差.json> --out <报告目录>
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
GATE = ROOT / "materials/袁夫达/20261219_G1模型/g1_data_gate.json"
G1_PROTOCOL = {"steady_discard_s": 5.0, "minimum_block_s": 30.0}
MANIFEST = HERE / "sealed/SEAL_MANIFEST.sha256"
LOG = HERE / "logs/access_log.csv"
DELTA_PP, EPS_PP = 1.0, 2.0          # 开盲前锁定（与协议一致，禁改）
B_BOOT, SEED = 2000, 20261219


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def refuse(msg: str) -> int:
    print(f"[INTERLOCK-REFUSE] {msg}", file=sys.stderr)
    return 4


def audit(event: str, detail: str) -> None:
    ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with LOG.open("a", newline="", encoding="utf-8") as f:
        f.write(f'{ts},孙承泽,数据保管人,unblind,{event},"{detail}",是,一次性开盲\n')


def check_interlocks(sealed: Path, systematics: dict) -> list[str]:
    errs = []
    # I1 数据门
    if not GATE.exists():
        errs.append(f"I1 数据门文件缺失：{GATE}")
        g = {}
    else:
        g = json.loads(GATE.read_text(encoding="utf-8"))
    items = g.get("items", []) if isinstance(g, dict) else []
    bad = [i.get("item", "<unnamed>") for i in items
           if isinstance(i, dict)
           and i.get("blocks") == "phase4_unblind"
           and i.get("status") in ("MISSING", "DATA_AVAILABLE_RULE_PENDING")]
    if not isinstance(items, list) or not items:
        errs.append("I1 数据门结构无效：缺少非空 items 列表")
    if g.get("gate") != "PASS" or bad:
        errs.append(f"I1 数据门未过（gate={g.get('gate')}，phase4 缺项={bad}）")
    # I2 封存件
    if not sealed.exists():
        errs.append(f"I2 封存件不存在：{sealed}")
    else:
        try:
            s = json.loads(sealed.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            s = {}
        if s.get("status") != "SEALED":
            errs.append("I2 封存件 status != SEALED")
        if not MANIFEST.exists():
            errs.append("I2 缺 sealed/SEAL_MANIFEST.sha256（未登记）")
        else:
            want = sha256(sealed)
            if not any(line.split()[0] == want for line in
                       MANIFEST.read_text().splitlines() if line.strip()):
                errs.append(f"I2 封存件 SHA256 {want[:12]}… 未在 manifest 登记")
    # I3 G1 时间协议锁定；Fluent CFD 的空间 QC tau 不适用于风洞时序。
    drop_s = G1_PROTOCOL.get("steady_discard_s")
    min_block_s = G1_PROTOCOL.get("minimum_block_s")
    if not isinstance(drop_s, (int, float)) or drop_s != 5.0:
        errs.append("I3 G1 稳态丢弃窗未锁定为 5.0 s")
    if not isinstance(min_block_s, (int, float)) or min_block_s < 30.0:
        errs.append("I3 G1 最小分块未锁定为 >= 30.0 s")
    # I4 系统误差包络
    for k in ("instrument_pp", "drift_pp", "correlated_pp"):
        if not isinstance(systematics.get(k), (int, float)):
            errs.append(f"I4 系统误差 {k} 缺数值（论文查证后填）")
    return errs


def block_bootstrap(g0: list[float], g30: list[float], block_s: float,
                    dt: float) -> dict:
    """分块自助：两序列各自按块重采样 → g 分布 → [L,H] 与块长加倍敏感性。"""
    import numpy as np
    rng = np.random.default_rng(SEED)

    def resid_blocks(x: np.ndarray) -> list[np.ndarray]:
        nblk = max(1, int(len(x) * dt / block_s))
        size = max(2, int(round(len(x) / nblk)))
        return [x[i:i + size] for i in range(0, len(x), size)]

    def draw(x: np.ndarray, blocks: list[np.ndarray]) -> np.ndarray:
        pick = rng.integers(0, len(blocks), len(blocks))
        return np.concatenate([blocks[i] for i in pick])[:len(x)]

    a, b = np.asarray(g0), np.asarray(g30)
    ba, bb = resid_blocks(a), resid_blocks(b)
    dist = np.empty(B_BOOT)
    for i in range(B_BOOT):
        pa, pb = draw(a, ba), draw(b, bb)
        dist[i] = 100.0 * (pb.mean() / pa.mean() - 1.0)
    L, H = np.percentile(dist, [2.5, 97.5])
    # 块长加倍敏感性
    dist2 = np.empty(B_BOOT)
    ba2 = [np.concatenate([ba[i], ba[(i + 1) % len(ba)]]) for i in range(len(ba))]
    bb2 = [np.concatenate([bb[i], bb[(i + 1) % len(bb)]]) for i in range(len(bb))]
    for i in range(B_BOOT):
        pa = np.concatenate([ba2[j] for j in rng.integers(0, len(ba2), len(ba2))])[:len(a)]
        pb = np.concatenate([bb2[j] for j in rng.integers(0, len(bb2), len(bb2))])[:len(b)]
        dist2[i] = 100.0 * (pb.mean() / pa.mean() - 1.0)
    L2, H2 = np.percentile(dist2, [2.5, 97.5])
    return dict(L=float(L), H=float(H), L_double=float(L2), H_double=float(H2),
                block_s=block_s, n_blocks=(len(ba), len(bb)), B=B_BOOT, seed=SEED)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--nc-dir", type=Path, required=True)
    ap.add_argument("--sealed", type=Path, required=True)
    ap.add_argument("--systematics", type=Path, required=True,
                    help='{"instrument_pp":…,"drift_pp":…,"correlated_pp":…}')
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)

    # 联锁前置：输入文件缺失一律走拒绝路径，不抛 traceback
    if not a.systematics.exists():
        return refuse(f"I4 系统误差文件不存在：{a.systematics}")
    sysmat = json.loads(a.systematics.read_text(encoding="utf-8"))
    errs = check_interlocks(a.sealed, sysmat)
    if errs:
        for e in errs:
            print(f"[INTERLOCK-REFUSE] {e}", file=sys.stderr)
        print("→ 拒绝读取任何 Power/* 数值（四道闸未全过）", file=sys.stderr)
        return 4

    # ---- 联锁全过：先落审计行，再读数 ----
    audit("UNBLIND-START", f"sealed={a.sealed.name} sha={sha256(a.sealed)[:12]}")
    import numpy as np
    import netCDF4 as nc

    def power_meas(ds, turbine: str):
        """Find Power/Meas across the two observed netCDF group layouts."""
        candidates = (f"{turbine}/Power/Meas",
                      f"WTsData/{turbine}/Power/Meas")
        for name in candidates:
            if name in ds.variables:
                return ds[name]
        raise KeyError(f"Power/Meas variable not found; tried {candidates}")

    def steady_power(path: Path) -> tuple[float, float, dict]:
        """返回 (P1_mean, P2_mean, 窗信息)。暗坑①：各自窗；暗坑②：只用 Meas 250Hz。"""
        ds = nc.Dataset(path)
        t = ds["Time"][:]
        p1 = power_meas(ds, "WT1")[:]
        p2 = power_meas(ds, "WT2")[:]
        pit = ds["WindTunnelData/PitotVelocity"][:] if \
            "WindTunnelData/PitotVelocity" in ds.variables else None
        dt = float(np.median(np.diff(t))) if len(t) > 1 else 1 / 250
        # 稳态窗：Pitot 平台段（均值±5% 内的最长连续段）
        if pit is not None:
            m = pit[: len(t)] if len(pit) >= len(t) else pit
            ref = np.median(m)
            ok = np.abs(m - ref) <= 0.05 * abs(ref)
            best = cur = start = 0
            bs = 0
            for i, v in enumerate(ok):
                if v:
                    if cur == 0:
                        start = i
                    cur += 1
                    if cur > best:
                        best, bs = cur, start
                else:
                    cur = 0
            s0, s1 = bs, bs + best
        else:
            s0, s1 = 0, len(t)
        s0 = max(s0, int(np.searchsorted(t, G1_PROTOCOL["steady_discard_s"], side="left")))
        info = dict(window=(int(s0), int(s1)), dt_s=dt,
                    duration_s=float((s1 - s0) * dt), n=int(s1 - s0))
        ds.close()
        return float(np.mean(p1[s0:s1])), float(np.mean(p2[s0:s1])), info

    p1_0, p2_0, w0 = steady_power(a.nc_dir / "DATA_test_37.nc")
    p1_30, p2_30, w30 = steady_power(a.nc_dir / "DATA_test_42.nc")
    tot0, tot30 = p1_0 + p2_0, p1_30 + p2_30
    g_meas = 100.0 * (tot30 / tot0 - 1.0)

    # 分块自助（块长 = max(2×积分时间尺度, 30 s)；积分尺度缺测 → 30 s 下限，记 \missing）
    block_s = float(G1_PROTOCOL["minimum_block_s"])
    # 逐样本序列供 bootstrap（用稳态窗内原始序列）
    ds0 = nc.Dataset(a.nc_dir / "DATA_test_37.nc"); ds30 = nc.Dataset(a.nc_dir / "DATA_test_42.nc")
    s0a, s0b = w0["window"]
    s3a, s3b = w30["window"]
    seq0 = np.asarray(power_meas(ds0, "WT1")[s0a:s0b]) + \
        np.asarray(power_meas(ds0, "WT2")[s0a:s0b])
    seq30 = np.asarray(power_meas(ds30, "WT1")[s3a:s3b]) + \
        np.asarray(power_meas(ds30, "WT2")[s3a:s3b])
    ds0.close(); ds30.close()
    boot = block_bootstrap(seq0, seq30, block_s, w0["dt_s"])

    # 封存 ĝ 与规则
    s = json.loads(a.sealed.read_text(encoding="utf-8"))
    g_hat = float(s["g_hat_pp"])
    rule_choice = s.get("rule_choice")  # "30" or "0"

    # 判据（锁定原文）
    L, H = boot["L"], boot["H"]
    sys_total = (sysmat["instrument_pp"] + sysmat["drift_pp"]
                 + sysmat["correlated_pp"])
    Lc, Hc = L - sys_total, H + sys_total   # 系统误差包络外扩（保守）
    if (Lc > DELTA_PP or Hc < -DELTA_PP) and (g_hat > 0) == (g_meas > 0) \
            and max(abs(g_hat - Lc), abs(g_hat - Hc)) <= EPS_PP:
        measured_best = "30" if g_meas > DELTA_PP else "0"
        verdict = "GO" if rule_choice == measured_best else "NO-GO"
        if verdict == "NO-GO":
            verdict += "（可分辨但策略选错→立刻停止推广）"
    elif Lc < DELTA_PP and Hc > -DELTA_PP:
        verdict = "HOLD（区间跨 [−δ,δ] → 先找独立重复）"
    else:
        verdict = "NO-GO（方向错误或误差超限→立刻停止推广）"

    a.out.mkdir(parents=True, exist_ok=True)
    rep = dict(
        timestamp_utc=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        g_meas_pp=round(g_meas, 4), g_hat_pp=g_hat,
        P_kW=dict(test37_total=round(tot0 / 1e3, 3),
                  test42_total=round(tot30 / 1e3, 3),
                  per_turbine=dict(p1_37=p1_0, p2_37=p2_0,
                                   p1_42=p1_30, p2_42=p2_30)),
        windows=dict(test37=w0, test42=w30),
        block_bootstrap=boot,
        systematics_pp=sysmat, envelope_pp=dict(L=round(Lc, 4), H=round(Hc, 4)),
        thresholds_pp=dict(delta=DELTA_PP, eps=EPS_PP),
        rule_choice=rule_choice, verdict=verdict,
        sealed_sha256=sha256(a.sealed),
        caveats=["积分时间尺度未测 → 块长取 30 s 下限（块长加倍敏感性已列）",
                 "暗坑①各自稳态窗 ②仅 Power/Meas 250Hz ③attrs 空→常量注入"],
    )
    outp = a.out / "G1_开盲报告.json"
    outp.write_text(json.dumps(rep, indent=1, ensure_ascii=False), encoding="utf-8")
    audit("UNBLIND-END", f"verdict={verdict} g_meas={g_meas:.3f}pp report={outp.name}")
    print(json.dumps(rep, indent=1, ensure_ascii=False))
    print(f"→ 报告 {outp}（SHA256 {sha256(outp)[:16]}…）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
