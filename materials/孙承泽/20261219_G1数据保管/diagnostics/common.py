"""只读诊断公用函数（复用 g1_unblind 的窗口与配对口径，不另立口径）。

本目录所有脚本：
  · 只以 netCDF4 mode="r" 打开 DATA_test_37/42.nc，不写入、不改动 .nc；
  · 不读取、不写入 sealed/；
  · 不生成开盲裁决（裁决只由 g1_unblind.py 按锁定判据给出）。
纯函数（nan_runs / cluster_test / tau_int / three_way_split / reconcile_125）
不依赖任何数据文件，已用合成数据单测（见 test_diagnostics.py）。
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import g1_unblind as g  # noqa: E402  复用窗口/配对/转换口径

FS = g.FS_POWER_HZ                              # 250 Hz（Power/Meas）
DISCARD_S = g.G1_PROTOCOL["steady_discard_s"]   # 5.0 s
FS_REF = 125.0                                  # Power/RefAbs、RefRel 采样率（D01 暗坑②）
PATH37, PATH42 = "DATA_test_37.nc", "DATA_test_42.nc"


# ---------------- 只读 I/O ----------------
def _turbine_group(ds, wt: str):
    if "WTsData" in ds.groups and wt in ds.groups["WTsData"].groups:
        return ds.groups["WTsData"].groups[wt]
    if wt in ds.groups:
        return ds.groups[wt]
    raise KeyError(f"Turbine group not found: {wt}")


def read_power_channel(path: Path, wt: str, channel: str) -> np.ndarray:
    """只读取 <wt>/Power/<channel>（如 Meas、RefAbs）为 float 数组，fill 值转为 NaN。"""
    import netCDF4 as nc
    ds = nc.Dataset(path, mode="r")
    try:
        v = _turbine_group(ds, wt).groups["Power"].variables[channel][:]
        return g.to_float(v)
    finally:
        ds.close()


def window_pair(p1: np.ndarray, p2: np.ndarray):
    """锁定稳态窗：丢弃前 5.0 s（250 Hz 下 1250 样本）。返回 (a, b, s0)。"""
    n = min(len(p1), len(p2))
    s0 = g.discard_samples(DISCARD_S, FS)
    return p1[s0:n], p2[s0:n], s0


# ---------------- 纯函数（可合成单测） ----------------
def nan_runs(mask: np.ndarray) -> list:
    """返回布尔掩码中连续 True 段的长度列表。"""
    m = np.asarray(mask, dtype=bool).astype(np.int8)
    if m.size == 0 or not m.any():
        return []
    d = np.diff(np.concatenate([[0], m, [0]]))
    starts, ends = np.flatnonzero(d == 1), np.flatnonzero(d == -1)
    return (ends - starts).tolist()


def cluster_test(mask: np.ndarray, n_perm: int = 500, seed: int = 20261219) -> dict:
    """NaN 聚集性检验：观测段数 / 最长段 与"同样个数随机放置"的零分布比较（单侧）。

    p_fewer_runs：随机放置的段数 ≤ 观测段数的比例（+1 修正）；
    p_longer_max：随机放置的最长段 ≥ 观测最长段的比例（+1 修正）。
    clustered = min(p) < 0.05。
    """
    mask = np.asarray(mask, dtype=bool)
    n, k = mask.size, int(mask.sum())
    obs_runs = nan_runs(mask)
    if k == 0:
        return dict(n=n, n_nan=0, runs=0, max_run=0, p_fewer_runs=None,
                    p_longer_max=None, clustered=False, n_perm=0)
    rng = np.random.default_rng(seed)
    cnt_runs = cnt_max = 0
    max_obs = max(obs_runs)
    for _ in range(n_perm):
        m = np.zeros(n, dtype=bool)
        m[rng.choice(n, k, replace=False)] = True
        r = nan_runs(m)
        cnt_runs += len(r) <= len(obs_runs)
        cnt_max += max(r) >= max_obs
    p_runs = (cnt_runs + 1) / (n_perm + 1)
    p_max = (cnt_max + 1) / (n_perm + 1)
    return dict(n=n, n_nan=k, runs=len(obs_runs), max_run=int(max_obs),
                p_fewer_runs=p_runs, p_longer_max=p_max,
                clustered=bool(min(p_runs, p_max) < 0.05), n_perm=n_perm)


def tau_int(x: np.ndarray, fs: float, c: float = 5.0) -> dict:
    """积分自相关时间（Sokal 自动窗）：τ = 1/2 + Σ_{k=1}^{M} ρ_k，M ≥ c·τ(M)。

    要求 x 为有限值（NaN 请先用 fill_nan_linear 填补并记录填补数）。
    """
    x = np.asarray(x, dtype=float)
    if not np.isfinite(x).all():
        raise ValueError("tau_int 需要有限值序列（先处理 NaN 并记录）")
    x = x - x.mean()
    n = x.size
    f = np.fft.rfft(x, n=2 * n)
    acf = np.fft.irfft(f * np.conj(f))[:n]
    acf = acf / acf[0]
    tau, M = 0.5, n - 1
    for m in range(1, n):
        tau = 0.5 + acf[1:m + 1].sum()
        if m >= c * tau:
            M = m
            break
    return dict(tau_samples=float(tau), tau_s=float(tau / fs), M=int(M),
                rho1=float(acf[1]), c=c)


def fill_nan_linear(x: np.ndarray):
    """线性插值填补 NaN（仅用于 τ_int 诊断）。返回 (填补后序列, 填补样本数)。"""
    x = np.asarray(x, dtype=float).copy()
    bad = ~np.isfinite(x)
    nbad = int(bad.sum())
    if nbad and (~bad).sum() >= 2:
        idx = np.arange(x.size)
        x[bad] = np.interp(idx[bad], idx[~bad], x[~bad])
    return x, nbad


def three_way_split(p1: np.ndarray, p2: np.ndarray, parts: int = 3) -> dict:
    """把稳态窗按时间等分为 parts 段，逐段计算配对有效总功率均值并比较。"""
    p1, p2 = np.asarray(p1, float), np.asarray(p2, float)
    n = min(p1.size, p2.size)
    L = n // parts
    totals, n_valid = [], []
    for i in range(parts):
        a, b = p1[i * L:(i + 1) * L], p2[i * L:(i + 1) * L]
        v = np.isfinite(a) & np.isfinite(b)
        totals.append(float(a[v].mean() + b[v].mean()))
        n_valid.append(int(v.sum()))
    overall = float(np.mean(totals))
    rel = [100.0 * (t / overall - 1.0) for t in totals]
    return dict(part_len=int(L), part_s=float(L / FS), totals_W=totals, rel_pct=rel,
                range_pct=float(100.0 * (max(totals) - min(totals)) / overall),
                n_valid=n_valid)


def reconcile_125(meas250: np.ndarray, ref125: np.ndarray) -> dict:
    """RefAbs(125 Hz) 与 Meas(250 Hz) 对账：Meas 取相邻两样本均值降到 125 Hz 后比较。

    假设：125 Hz 第 i 个样本对应 250 Hz 的 (2i, 2i+1)。该假设须由保管人核对后写入报告。
    """
    m = np.asarray(meas250, float)
    r = np.asarray(ref125, float)
    n = min(r.size, m.size // 2)
    mp = m[:2 * n].reshape(n, 2).mean(axis=1)
    rp = r[:n]
    v = np.isfinite(mp) & np.isfinite(rp)
    d = rp[v] - mp[v]
    return dict(n_compared=int(v.sum()),
                mean_meas_decimated_W=float(mp[v].mean()),
                mean_refabs_W=float(rp[v].mean()),
                mean_ratio_ref_over_meas=float(rp[v].mean() / mp[v].mean()),
                mean_diff_W=float(d.mean()), rmse_W=float(np.sqrt((d ** 2).mean())),
                max_abs_diff_W=float(np.abs(d).max()))
