#!/usr/bin/env python3
"""D1 · WT1/WT2 绝对功率差拆解（只读，需本地 .nc）。

输出：
  · 0°（DATA_test_37）与 +30°（DATA_test_42）两工况在锁定稳态窗内的 P1、P2（W）；
  · 0° 基准的 WT1 − WT2 绝对差（W）与比值；
  · 农场净增益 g 按机组拆分：g = c1 + c2，其中 c_i = 100·(P_i,42 − P_i,37)/(P1+P2)_37（pp）。
    这是恒等式，脚本会校验 |g − (c1+c2)| < 1e-9。

用法（保管人本地）：
  python diagnostics\\d1_power_split_0deg.py --nc-dir "C:\\Users\\45120\\g1_blind_custodian" --out diagnostics_out
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from common import FS, DISCARD_S, PATH37, PATH42, g, window_pair


def pair_means(nc_dir: Path, name: str):
    p1, p2 = g.read_power_pair(nc_dir / name)
    a, b, s0 = window_pair(p1, p2)
    v = np.isfinite(a) & np.isfinite(b)  # 成对有效：任一台 NaN 则整对剔除
    av, bv = a[v], b[v]
    return dict(P1_W=float(av.mean()), P2_W=float(bv.mean()), total_W=float(av.mean() + bv.mean()),
                window_start=int(s0), n_window=int(a.size), n_valid=int(v.sum()),
                nan_wt1=int(np.isnan(a).sum()), nan_wt2=int(np.isnan(b).sum()))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--nc-dir", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    t0 = pair_means(a.nc_dir, PATH37)   # 0°
    t30 = pair_means(a.nc_dir, PATH42)  # +30°
    g_pp = 100.0 * (t30["total_W"] / t0["total_W"] - 1.0)
    c1 = 100.0 * (t30["P1_W"] - t0["P1_W"]) / t0["total_W"]
    c2 = 100.0 * (t30["P2_W"] - t0["P2_W"]) / t0["total_W"]
    assert abs(g_pp - (c1 + c2)) < 1e-9, "拆分恒等式不成立"
    out = dict(
        description="WT1/WT2 绝对功率差拆解（锁定稳态窗，成对有效样本）",
        protocol=dict(discard_s=DISCARD_S, fs_hz=FS),
        test37_0deg=t0, test42_30deg=t30,
        zero_deg_abs_difference=dict(WT1_minus_WT2_W=t0["P1_W"] - t0["P2_W"],
                                     WT2_over_WT1=t0["P2_W"] / t0["P1_W"]),
        g_pp=g_pp,
        decomposition_pp=dict(WT1=c1, WT2=c2, sum=c1 + c2),
        note="g = c1 + c2 为恒等式；不构成裁决，裁决只由 g1_unblind.py 按锁定判据给出。",
    )
    a.out.mkdir(parents=True, exist_ok=True)
    p = a.out / "d1_power_split_0deg.json"
    p.write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(out, indent=1, ensure_ascii=False))
    print(f"→ {p}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
