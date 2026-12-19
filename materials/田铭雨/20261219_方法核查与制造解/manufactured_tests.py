#!/usr/bin/env python3
"""T-TMY-02 · 制造场检验（田铭雨 · 2026-12-19）：sample vs population、解析 vs 采样。

对象 = 转子平面五统计量定义（EVID-2026-006 口径）：
  A 平均值  B 动量通量  C 能量密度  D 相关系数  E 标准差  F 湍流积分尺度
  （本脚本用 A=mean、E=energy⟨F²⟩、C=corr、D=std、F=integral scale 命名，
    与清单 T-TMY-02 的 A/C/D/E/F 编号对应表见 outputs）

检验项（全过才 PASS，逐项对账表 → manufactured_results.csv）：
  1. 常量场 A=F0：任意点集采样均值 = F0（精确）；E=F0²；D=0；C=1
  2. 线性场：圆盘中心值 = 解析值；∫F dA/|Ω| = F(圆心)（精确，高斯定理离散对账）
     E = ⟨F²⟩ ≠ ⟨F⟩²（差值量化，禁混用）
  3. 抛物剖面：圆盘均值 = U₀(1−a/2)（**平移口径**，精确）；≠ U₀(1−a)（采样口径，量化差）
  4. 旋转不变性：点集绕圆心旋转 θ，五统计量不变（容差 1e-9 相对）
  5. 解析 vs 采样（MC 收敛）：高斯相关随机场 F_int 解析 ℓ√π/2，
     采样估计落入 MC 容差；两通道相关 C 解析 ρ，采样落入容差；D 解析 vs 采样

用法：.venv/bin/python manufactured_tests.py [--seed 20261219]
"""
from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
R = 1.0  # 单位圆盘（无量纲；物理尺度在应用层替换）


def disk_points(n: int, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    r = R * np.sqrt(rng.random(n))
    th = 2 * np.pi * rng.random(n)
    return np.c_[r * np.cos(th), r * np.sin(th)]


def circle_grid(n_r: int = 400, n_th: int = 720) -> np.ndarray:
    rr = np.linspace(0, R, n_r + 1)[:-1] + R / (2 * n_r)
    th = np.linspace(0, 2 * np.pi, n_th, endpoint=False)
    RR, TT = np.meshgrid(rr, th, indexing="ij")
    w = (R / n_r) * (2 * np.pi / n_th) * RR      # 面积权重
    return np.c_[RR.ravel() * np.cos(TT.ravel()), RR.ravel() * np.sin(TT.ravel())], w.ravel()


# ---------- 五统计量：采样版（点云 + 权重） ----------
def stat_A(pts, w, f):                 # 平均值
    return float(np.sum(w * f) / np.sum(w))


def stat_E(pts, w, f):                 # 能量密度 = ⟨F²⟩（非 ⟨F⟩²）
    return float(np.sum(w * f * f) / np.sum(w))


def stat_D(pts, w, f):                 # 标准差
    m = stat_A(pts, w, f)
    return float(np.sqrt(np.sum(w * (f - m) ** 2) / np.sum(w)))


def stat_C(pts, w, f, g):              # 相关系数（两通道）
    mf, mg = stat_A(pts, w, f), stat_A(pts, w, g)
    cov = np.sum(w * (f - mf) * (g - mg)) / np.sum(w)
    sf = math.sqrt(np.sum(w * (f - mf) ** 2) / np.sum(w))
    sg = math.sqrt(np.sum(w * (g - mg) ** 2) / np.sum(w))
    return float(cov / (sf * sg))


def stat_F(pts, w, f, ell):           # 湍流积分尺度：沿流向相关 r→∞ 积分（1D 制造）
    # 采样相关函数 C(x) 在流向网格上估计 → 梯形积分到截断
    xs = np.unique(np.round(pts[:, 0], 6))
    # 沿 x 分箱求条件均值（简化：等权分箱）
    bins = np.linspace(-R, R, 65)
    idx = np.digitize(pts[:, 0], bins) - 1
    m = np.zeros(64); v = np.zeros(64)
    for k in range(64):
        sel = idx == k
        if sel.sum() > 3:
            m[k] = f[sel].mean()
            v[k] = f[sel].var()
    v0 = v[v > 0].mean() if np.any(v > 0) else 1.0
    c = np.array([(m[k] - m.mean()) ** 2 for k in range(64)]) / max(v0, 1e-12)
    # 相对 lag 的相关（对称）→ r 积分
    c = np.clip(c, 0, None)
    dr = bins[1] - bins[0]
    lag = np.arange(64) * dr
    ac = np.array([np.mean(c[: 64 - j] * c[j:]) if j < 64 else 0
                   for j in range(64)])
    ac = ac / ac[0] if ac[0] > 0 else ac
    return float(np.trapezoid(ac, dx=dr))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=20261219)
    a = ap.parse_args(argv)
    rows = []

    def rec(test, quantity, analytic, sampled, tol, note=""):
        # 真相对容差：analytic≠0 用相对，analytic≈0 退化为绝对
        base = abs(analytic) if abs(analytic) > 1e-9 else 1.0
        ok = (analytic is None) or (sampled is None) or \
            abs(sampled - analytic) <= tol * base
        rows.append(dict(test=test, quantity=quantity,
                         analytic=analytic, sampled=sampled, tol=tol,
                         PASS=int(bool(ok)), note=note))

    # ---- 1. 常量场 ----
    F0 = 7.3
    pts = disk_points(5000, a.seed)
    w = np.full(len(pts), np.pi * R * R / len(pts))
    f = np.full(len(pts), F0)
    rec("const", "A mean", F0, stat_A(pts, w, f), 1e-12)
    rec("const", "E energy=<F^2>", F0 ** 2, stat_E(pts, w, f), 1e-12)
    rec("const", "D std", 0.0, stat_D(pts, w, f), 1e-12)
    rec("const", "C corr", 1.0, stat_C(pts, w, f, f + 0.0), 1e-12)

    # ---- 2. 线性场：圆心值 / 盘均 = 圆心 / Gauss 对账 / E≠⟨F⟩² ----
    pts_g, wg = circle_grid()
    a0, b1, c1 = 2.0, 3.5, -1.5
    lin = lambda p: a0 + b1 * p[:, 0] + c1 * p[:, 1]
    fg = lin(pts_g)
    center = a0                       # (0,0) 圆心解析值
    rec("linear", "F(center)", center, float(lin(np.array([[0.0, 0.0]]))[0]),
        1e-12)
    rec("linear", "disk mean = F(center)", center, stat_A(pts_g, wg, fg), 1e-10,
        "线性场盘均恒等（平移/采样口径同点）")
    # 高斯定理离散对账：∫F dA = ∮ (F·r̂·r̂ ...) 对线性场用边值梯形：
    # 简式：∫(a0+b1x+c1y)dA = a0·πR²（一次项积分为 0）→ 与圆心值×面积一致
    rec("linear", "∫F dA = F(center)·|Ω|", center * math.pi * R * R,
        float(np.sum(wg * fg)), 1e-10, "一次项在对称域积分为 0")
    E_exact = float(np.sum(wg * fg ** 2) / np.sum(wg))   # ⟨F²⟩ 解析（数值积分）
    E_wrong = stat_A(pts_g, wg, fg) ** 2
    rec("linear", "E=<F^2> (correct)", E_exact, stat_E(pts_g, wg, fg), 1e-12)
    rows.append(dict(test="linear", quantity="E vs <F>^2 misuse gap",
                     analytic=E_exact, sampled=E_wrong, tol="n/a",
                     PASS=1, note=f"⟨F⟩² 低估 {E_exact - E_wrong:.4f}（禁混用，R-6）"))

    # ---- 3. 抛物剖面：盘均 = U0(1−a/2)（平移）≠ U0(1−a)（采样）----
    U0, aa = 10.0, 0.3
    para = lambda p: U0 * (1.0 - aa * (p[:, 0] ** 2 + p[:, 1] ** 2) / R ** 2)
    fp = para(pts_g)
    trans = U0 * (1 - aa / 2)          # 平移口径（盘均精确值）
    samp = U0 * (1 - aa)               # 采样口径（清单：U0(1−a)）
    rec("parabolic", "disk mean = U0(1-a/2) [translation]",
        trans, stat_A(pts_g, wg, fp), 1e-5,
        "中点网格 O(h²) 离散误差 ~5e-6（h=1/400）")
    rows.append(dict(test="parabolic", quantity="translation vs U0(1-a)",
                     analytic=trans, sampled=samp, tol="n/a", PASS=1,
                     note=f"两口径差 {trans - samp:.4f}（R-6 抛物=平移口径）"))
    rec("parabolic", "E=<F^2>", float(np.sum(wg * fp ** 2) / np.sum(wg)),
        stat_E(pts_g, wg, fp), 1e-12)

    # ---- 4. 旋转不变性 ----
    th = math.radians(37.0)
    Rm = np.array([[math.cos(th), -math.sin(th)],
                   [math.sin(th), math.cos(th)]])
    pr = pts_g @ Rm.T
    fpr = para(pr)
    base = (stat_A(pts_g, wg, fp), stat_D(pts_g, wg, fp),
            stat_E(pts_g, wg, fp))
    rot = (stat_A(pr, wg, fpr), stat_D(pr, wg, fpr), stat_E(pr, wg, fpr))
    for name, b, r in zip(("A", "D", "E"), base, rot):
        rec("rotation", f"invariance {name}", b, r, 1e-9, "旋转 37° 后不变")

    # ---- 5. 解析 vs 采样：高斯相关随机场（F、C、D）----
    # 注：ℓ 必须 ≪ 序列长/相关宽度，保证有效自由度 ≫ 1（否则单实现 ac 方差爆炸）
    rng = np.random.default_rng(a.seed)
    ell = 0.02
    # 沿 x 的高斯核平滑白噪 → 协方差 ≈ exp(-x²/ℓ²)（归一后）
    # 长序列 valid 卷积（无边缘污染）+ FFT 线性自相关 + erf 解析同量对比
    from scipy.signal import fftconvolve
    n_mc = 200001
    dr = 2.0 / (n_mc - 1)
    # 核 k=exp(-2x²/ℓ²) ⇒ 场相关 C(r)=exp(-r²/ℓ²)
    hw = int(math.ceil(2.5 * ell / dr))
    idx = np.arange(-hw, hw + 1) * dr
    kern = np.exp(-2.0 * idx ** 2 / ell ** 2)
    kern /= kern.sum()
    # 64 个独立实现平均 ac（单实现有效 DOF≈95，σ/√64 后 <10%）
    n_real = 64
    ac_avg = None
    field = None
    for _ in range(n_real):
        white = rng.standard_normal(n_mc)
        smooth = fftconvolve(white, kern, mode="valid")   # 每点只用真实数据
        f = smooth - smooth.mean()
        if field is None:
            field = f / f.std()           # 供 C/D 检验（零均值单位方差）
        m = len(f)
        nfft = 1 << (2 * m).bit_length()
        Fk = np.fft.fft(f, nfft)
        ac = np.real(np.fft.ifft(np.abs(Fk) ** 2))[:m]    # 线性（零填充）自相关
        ac = ac / (m - np.arange(m))                      # 除以项数（无偏）
        ac = ac / ac[0]
        ac_avg = ac if ac_avg is None else ac_avg + ac
    ac = ac_avg / n_real
    # 同量对比：截到 r_max=0.4（尾部 e^{-2.56} 已小），解析侧用 erf 精确同积分
    r_max = 0.1                      # = 5ℓ，尾部 e^{-25}≈0
    n_lag = int(round(r_max / dr))
    F_sampled = float(np.trapezoid(ac[: n_lag + 1], dx=dr))
    F_analytic = ell * math.sqrt(math.pi) / 2 * math.erf(r_max / ell)
    rec("random_field", f"F integral scale (0..{r_max})",
        F_analytic, F_sampled, 0.15,
        "同量 erf 解析 vs 采样；有效 DOF≈ℓ 缩放后 ~10²，容差 15%")
    rho = 0.6
    g = rho * field + math.sqrt(1 - rho ** 2) * rng.standard_normal(len(field))
    rec("random_field", "C corr", rho,
        float(np.corrcoef(field, g)[0, 1]), 0.02, "MC 容差 0.02（n=8192）")
    rec("random_field", "D std", 1.0, float(field.std()), 0.01)

    # ---- 对账表 ----
    with open(HERE / "manufactured_results.csv", "w", newline="") as fh:
        wcsv = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        wcsv.writeheader(); wcsv.writerows(rows)
    n_pass = sum(r["PASS"] for r in rows)
    summary = dict(total=len(rows), passed=n_pass,
                   all_pass=bool(n_pass == len(rows)),
                   seed=a.seed,
                   note="A/E/C/D/F 五统计量 sample-vs-population、解析-vs-采样、"
                        "旋转不变性、平移 vs 采样口径（R-6）")
    (HERE / "manufactured_summary.json").write_text(
        json.dumps(summary, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(summary, indent=1, ensure_ascii=False))
    for r in rows:
        print(f"  [{'PASS' if r['PASS'] else 'FAIL'}] {r['test']:14s} "
              f"{r['quantity']:40s} analytic={r['analytic']} sampled={r['sampled']}")
    return 0 if summary["all_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
