#!/usr/bin/env python3
"""T-TMY-01 · 滚动稳态 QC 掩码（田铭雨 · 2026-12-19）。

- 无 .nc：写出 qc_masks_spec.json（开盲前锁定的规格）并以退出码 3 报“待数据”；
- 有 .nc（路径参数）：逐时刻滚动 std/漂移/极差掩码 + 稳态时长校验 →
  qc_masks_{37,42}.npz + qc_report.json。

判据在开盲前锁定；τ 标定只允许用稳态噪声底一次完成，禁止按 g 结果回调。
用法：qc_masks.py [--nc-dir DIR] [--window-s 30]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SPEC = dict(
    window_s=30.0, step_s=1.0,
    stats=["std_rolling", "mean_rolling_drift", "range_rolling"],
    thresholds=dict(
        tau_s="待 .nc 稳态噪声底一次标定后锁定（不得按 g 回调）",
        tau_d="同上", tau_r="同上"),
    duration_check="稳态有效时长 ∈ [300 s, 全长]；37 全长 1150 s，42 全长 3425 s",
    order="先掩码 → 时长校验 → 才入盲测对比",
    variables=["PitotVelocity", "TurntableAngle", "WT1_Power", "WT2_Power",
               "WT1_Yaw", "WT2_Yaw"],
    note="规格开盲前锁定；执行体待 DATA_test_*.nc 到位（不换终点）")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--nc-dir", type=Path, default=None)
    ap.add_argument("--window-s", type=float, default=30.0)
    a = ap.parse_args(argv)

    spec = dict(SPEC, window_s=a.window_s)
    (HERE / "qc_masks_spec.json").write_text(
        json.dumps(spec, indent=1, ensure_ascii=False), encoding="utf-8")
    print("wrote qc_masks_spec.json（规格锁定）")

    if a.nc_dir is None or not a.nc_dir.exists():
        print("待数据：DATA_test_37/42.nc 未到 → 掩码不执行（退出码 3）")
        return 3

    # ---- 数据到位分支（占位：读入后按规格打掩码）----
    import netCDF4 as nc  # 若环境无 netCDF4，安装后执行
    import numpy as np
    rep = {}
    for tid in ("37", "42"):
        f = a.nc_dir / f"DATA_test_{tid}.nc"
        if not f.exists():
            rep[tid] = "MISSING"; continue
        ds = nc.Dataset(f)
        # 具体变量路径按 .nc 层级组装（/WindTunnelData、/WTsData）
        rep[tid] = "TODO: 组装变量路径后按 spec 计算掩码"
        ds.close()
    (HERE / "qc_report.json").write_text(
        json.dumps(rep, indent=1, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
