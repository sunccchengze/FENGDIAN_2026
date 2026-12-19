#!/usr/bin/env python3
"""D2 · 综合只读诊断（需本地 .nc）：

  (a) test_42 稳态窗三等分（每段 1,140 s）平稳性；
  (b) test_37 WT2 的 NaN（应为 1,373 个）聚集性检验（与同样个数随机放置比较）；
  (c) 125 Hz RefAbs 与 250 Hz Meas 对账（假设：125 Hz 第 i 样本 ↔ 250 Hz 的 (2i, 2i+1)）；
  (d) 250 Hz 总功率序列的积分时间尺度 τ_int（Sokal 自动窗，c=5），并给出 max(2τ, 30 s) 的隐含块长。

所有检查只读；不改 .nc、不写 sealed/。纯函数已在 test_diagnostics.py 中用合成数据单测。
用法：
  python diagnostics\\d2_checks.py --nc-dir "C:\\Users\\45120\\g1_blind_custodian" --out diagnostics_out
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from common import (FS, FS_REF, DISCARD_S, PATH37, PATH42, g, window_pair, read_power_channel,
                    cluster_test, tau_int, fill_nan_linear, three_way_split, reconcile_125)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--nc-dir", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--n-perm", type=int, default=500)
    a = ap.parse_args()
    res: dict = {"protocol": dict(discard_s=DISCARD_S, fs_hz=FS, fs_ref_hz=FS_REF)}

    # 读取两工况（Meas，250 Hz）并按锁定窗口截取
    p1_37, p2_37 = g.read_power_pair(a.nc_dir / PATH37)
    p1_42, p2_42 = g.read_power_pair(a.nc_dir / PATH42)
    w1_37, w2_37, s0_37 = window_pair(p1_37, p2_37)
    w1_42, w2_42, s0_42 = window_pair(p1_42, p2_42)

    # (a) test_42 三等分平稳性（855,000 样本 → 3 × 285,000 = 3 × 1,140 s）
    res["a_stationarity_test42"] = three_way_split(w1_42, w2_42, parts=3)

    # (b) test_37 WT2 NaN 聚集性（窗口内）
    res["b_nan_clustering_test37_WT2"] = cluster_test(np.isnan(w2_37), n_perm=a.n_perm)
    res["b_nan_clustering_test37_WT1"] = cluster_test(np.isnan(w1_37), n_perm=a.n_perm)
    res["b_nan_clustering_test42_WT2"] = cluster_test(np.isnan(w2_42), n_perm=a.n_perm)

    # (c) RefAbs(125 Hz) 对账：窗口起点 s0 在 250 Hz 下，对应 125 Hz 的 s0/2
    recon = {}
    for name, p1, p2, s0 in ((PATH37, w1_37, w2_37, s0_37), (PATH42, w1_42, w2_42, s0_42)):
        for wt, meas in (("WT1", p1), ("WT2", p2)):
            ref_full = read_power_channel(a.nc_dir / name, wt, "RefAbs")
            ref = ref_full[s0 // 2:]
            meas_full = read_power_channel(a.nc_dir / name, wt, "Meas")
            meas_win = meas_full[s0:s0 + 2 * ref.size]
            recon[f"{name}:{wt}"] = dict(ref_len=int(ref.size), meas_len=int(meas_win.size),
                                         **reconcile_125(meas_win, ref))
    res["c_refabs_125Hz_reconciliation"] = recon

    # (d) τ_int：总功率序列（窗口内，NaN 线性填补并记录数量）
    tau = {}
    for name, a1, a2 in ((PATH37, w1_37, w2_37), (PATH42, w1_42, w2_42)):
        tot = a1 + a2
        filled, nfill = fill_nan_linear(tot)
        r = tau_int(filled, fs=FS, c=5.0)
        r["n_filled_nan"] = nfill
        r["implied_block_s_max_2tau_30s"] = float(max(2.0 * r["tau_s"], 30.0))
        r["note"] = "τ 按 250 Hz 样本计；若 2τ > 30 s，锁定规则要求块长随之增大，须保管人决定。"
        tau[name] = r
    res["d_tau_int_total_power"] = tau

    a.out.mkdir(parents=True, exist_ok=True)
    p = a.out / "d2_checks.json"
    p.write_text(json.dumps(res, indent=1, ensure_ascii=False, default=float), encoding="utf-8")
    print(json.dumps(res, indent=1, ensure_ascii=False, default=float))
    print(f"→ {p}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
