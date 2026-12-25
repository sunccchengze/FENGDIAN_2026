"""偏航损失指数 p 与 model-form 偏差 δ(x) 分离的贝叶斯标定（纯标准库骨架）。

模型（按 wes-2025-196 / arXiv:2302.07334 的参数-结构误差拆分范式）：
    R(γ) = cos^p(γ) + δ(γ) + ε,   ε ~ N(0, σ²)
    δ(γ) = a0 + a1·sin(2γ) + a2·sin(4γ)   （结构性偏差项，独立先验幅值 τ）
参数不确定性只住在 p 里，结构性误差只住在 δ 里——两者先验独立，才能谈
“p 的后验”而不是把模型形式误差吞进 p 的估计。τ 即先验敏感性旋钮：
τ→0 时 δ 被压死、p 独吞全部失配（旧标定法）；τ 大时 δ 吸收失配、p 更接近
真物理指数。标定必须同时报三档 τ 的结果（先验敏感性检查）。

采样器：随机游走 Metropolis-Hastings（自适应步长烧入），纯标准库。
装有 PyMC 的科研环境可用同模型式跑 MCMC 交叉核对（runner 脚本留守卫入口；
本机无 PyMC 时以本采样器为准并明确标注）。

先验（可注入）：
    p      ~ N(μp, σp) 截断于 [p_lo, p_hi]，默认 N(2, 0.5) 截断 [0.5, 4]
           （文献常见 cos²/cos³，截断防跑到无物理意义区域）
    a_j    ~ N(0, τ²)，默认 τ=0.05（δ 幅值百分之几的功率比）
    log σ  ~ N(log 0.02, 1²)（弱信息）
本模块的合成恢复测试（simulate_synthetic + fit_yaw_p）是“先在已知真值上
验证能恢复 p”的门禁：恢复不过关，后验数字禁止进入论文。
"""

from __future__ import annotations

import math
import random
from collections.abc import Iterable, Sequence

__all__ = [
    "predict_ratio",
    "log_posterior",
    "fit_yaw_p",
    "posterior_predictive_pvalue",
    "simulate_synthetic",
    "summarize",
]


def _check_data(gammas_deg: Iterable[float], ratios: Iterable[float]) -> tuple[tuple[float, ...], tuple[float, ...]]:
    g = tuple(float(v) for v in gammas_deg)
    r = tuple(float(v) for v in ratios)
    if len(g) != len(r) or len(g) < 5:
        raise ValueError("need >= 5 paired (gamma, ratio) observations")
    if any(not math.isfinite(v) for v in g + r):
        raise ValueError("observations must be finite")
    if any(abs(v) >= 90.0 for v in g):
        raise ValueError("yaw angles must be within (-90, 90) degrees")
    return g, r


def delta_basis(gamma_rad: float) -> tuple[float, float, float]:
    return (1.0, math.sin(2.0 * gamma_rad), math.sin(4.0 * gamma_rad))


def predict_ratio(gamma_deg: float, p: float, delta_coef: Sequence[float]) -> float:
    """R(γ)=cos^p(γ)+δ(γ)。δ 系数不足 3 个按 0 补齐（便于纯 cos^p 对照）。"""
    gr = math.radians(float(gamma_deg))
    c = max(math.cos(gr), 0.0) ** float(p)
    coef = (list(delta_coef) + [0.0, 0.0, 0.0])[:3]
    basis = delta_basis(gr)
    return c + sum(a * b for a, b in zip(coef, basis))


def _logpdf_normal(x: float, mu: float, sd: float) -> float:
    return -math.log(sd) - 0.5 * math.log(2.0 * math.pi) - 0.5 * ((x - mu) / sd) ** 2


def log_posterior(
    theta: Sequence[float],
    gammas_deg: tuple[float, ...],
    ratios: tuple[float, ...],
    *,
    tau_delta: float = 0.05,
    prior_p_mean: float = 2.0,
    prior_p_sd: float = 0.5,
    p_bounds: tuple[float, float] = (0.5, 4.0),
) -> float:
    """θ=(p, a0, a1, a2, logσ) 的对数后验（截断先验在界外返回 -inf）。"""
    p, a0, a1, a2, log_sigma = (float(v) for v in theta)
    if not (p_bounds[0] <= p <= p_bounds[1]):
        return -math.inf
    if tau_delta <= 0 or prior_p_sd <= 0:
        raise ValueError("prior scales must be positive")
    sigma = math.exp(log_sigma)
    if sigma <= 0 or not math.isfinite(sigma):
        return -math.inf
    lp = _logpdf_normal(p, prior_p_mean, prior_p_sd)
    lp += sum(_logpdf_normal(a, 0.0, tau_delta) for a in (a0, a1, a2))
    lp += _logpdf_normal(log_sigma, math.log(0.02), 1.0)
    ll = 0.0
    for g, r in zip(gammas_deg, ratios):
        resid = r - predict_ratio(g, p, (a0, a1, a2))
        ll += -math.log(sigma) - 0.5 * math.log(2.0 * math.pi) - 0.5 * (resid / sigma) ** 2
    return lp + ll


def fit_yaw_p(
    gammas_deg: Iterable[float],
    ratios: Iterable[float],
    *,
    tau_delta: float = 0.05,
    prior_p_mean: float = 2.0,
    prior_p_sd: float = 0.5,
    p_bounds: tuple[float, float] = (0.5, 4.0),
    n_iter: int = 12000,
    burn_in: int = 4000,
    seed: int = 0,
    init: Sequence[float] | None = None,
) -> dict:
    """随机游走 MH 抽样。返回后验样本、摘要与采样诊断（接受率）。"""
    g, r = _check_data(gammas_deg, ratios)
    if not (0 < burn_in < n_iter):
        raise ValueError("need 0 < burn_in < n_iter")
    rng = random.Random(seed)
    theta = list(init) if init is not None else [prior_p_mean, 0.0, 0.0, 0.0, math.log(0.02)]
    cur = log_posterior(theta, g, r, tau_delta=tau_delta,
                        prior_p_mean=prior_p_mean, prior_p_sd=prior_p_sd, p_bounds=p_bounds)
    step = [0.15, 0.02, 0.02, 0.02, 0.15]
    samples: list[tuple[float, ...]] = []
    accepted = 0
    for it in range(n_iter):
        prop = [theta[j] + rng.gauss(0.0, step[j]) for j in range(5)]
        val = log_posterior(prop, g, r, tau_delta=tau_delta,
                            prior_p_mean=prior_p_mean, prior_p_sd=prior_p_sd, p_bounds=p_bounds)
        if math.log(rng.random() + 1e-300) < val - cur:
            theta, cur = prop, val
            accepted += 1
        # 烧入期自适应：每 500 步把接受率往 0.23~0.3 区间推（RD 经验带宽）
        if it < burn_in and (it + 1) % 500 == 0:
            rate = accepted / (it + 1)
            factor = 1.3 if rate > 0.35 else (0.75 if rate < 0.15 else 1.0)
            step = [s * factor for s in step]
        if it >= burn_in:
            samples.append(tuple(theta))
    if len(samples) < 100:
        raise RuntimeError("too few retained samples; increase n_iter/burn_in")
    return dict(
        samples=samples,
        summary=summarize(samples),
        acceptance_rate=accepted / n_iter,
        n_iter=n_iter,
        burn_in=burn_in,
        tau_delta=tau_delta,
        prior=dict(p_mean=prior_p_mean, p_sd=prior_p_sd, p_bounds=list(p_bounds)),
        seed=seed,
    )


def summarize(samples: Sequence[Sequence[float]]) -> dict:
    """p 与 δ 系数的后验均值、标准差与 90% 可信区间。"""
    names = ("p", "a0", "a1", "a2", "log_sigma")
    out = {}
    for j, name in enumerate(names):
        col = sorted(float(s[j]) for s in samples)
        n = len(col)
        mean = sum(col) / n
        sd = math.sqrt(sum((v - mean) ** 2 for v in col) / max(n - 1, 1))
        out[name] = dict(
            mean=mean, sd=sd,
            ci90=[col[int(0.05 * (n - 1))], col[int(0.95 * (n - 1))]],
            ci95=[col[int(0.025 * (n - 1))], col[int(0.975 * (n - 1))]],
        )
    out["sigma_mean"] = math.exp(out["log_sigma"]["mean"])
    return out


def posterior_predictive_pvalue(
    fit: dict,
    gammas_deg: Iterable[float],
    ratios: Iterable[float],
    *,
    seed: int = 1,
    max_replicates: int = 400,
) -> dict:
    """后验预测检验（PPC）：逐后验样本生成复制数据，比较二乘残差差异量 T。

    标准口径：同一 θ 下 T_obs=Σ(y_obs−μ)²、T_rep=Σ(y_rep−μ)²（y_rep=μ+ε'），
    ppc_p=P(T_rep≥T_obs)。模型与噪声设定正确时 ppc_p 应在中部（判读带
    0.05~0.95）；贴边说明结构或噪声设定有问题。
    """
    g, r = _check_data(gammas_deg, ratios)
    samples = fit["samples"]
    rng = random.Random(seed)
    idx = list(range(len(samples)))
    rng.shuffle(idx)
    idx = idx[:max_replicates]
    t_obs_list, t_rep_list = [], []
    for i in idx:
        p, a0, a1, a2, log_sigma = samples[i]
        sigma = math.exp(log_sigma)
        t_obs = 0.0
        t_rep = 0.0
        for gj, rj in zip(g, r):
            mu = predict_ratio(gj, p, (a0, a1, a2))
            t_obs += (rj - mu) ** 2
            t_rep += rng.gauss(0.0, sigma) ** 2  # (y_rep−μ)²
        t_obs_list.append(t_obs)
        t_rep_list.append(t_rep)
    pge = sum(1 for a, b in zip(t_rep_list, t_obs_list) if a >= b) / len(t_rep_list)
    return dict(
        ppc_p_value=pge,
        n_replicates=len(t_rep_list),
        mean_T_obs=sum(t_obs_list) / len(t_obs_list),
        mean_T_rep=sum(t_rep_list) / len(t_rep_list),
        note="差异量 T=Σ(y−ŷ)²；ppc_p 贴边（<0.05 或 >0.95）提示模型形式或噪声设定需修正。",
    )


def simulate_synthetic(
    p_true: float = 2.7,
    delta_true: tuple[float, float, float] = (0.0, 0.03, -0.015),
    sigma_true: float = 0.01,
    seed: int = 20261225,
    gammas_deg: Iterable[float] | None = None,
) -> dict:
    """合成恢复测试数据：γ∈[0°,40°] 网格、已知真值生成（种子固定）。"""
    if gammas_deg is None:
        gammas_deg = [float(v) for v in range(0, 41, 2)]  # 21 点
    rng = random.Random(seed)
    gammas = [float(v) for v in gammas_deg]
    ratios = []
    for g in gammas:
        mu = predict_ratio(g, p_true, delta_true)
        ratios.append(mu + rng.gauss(0.0, sigma_true))
    return dict(gammas_deg=gammas, ratios=ratios,
                truth=dict(p=p_true, delta_coef=list(delta_true), sigma=sigma_true))
