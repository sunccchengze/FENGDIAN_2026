"""共形回退 v2：局部自适应区间（压带宽）+ 在线漂移鞅闸门（纯标准库）。

算法口径（与上游开源实现同族、逐式复刻；本文件不依赖 numpy/puncc 本体，
理由：CI 门禁必须在裸 Python 下复算，见 tests/test_conformal_fallback.py）：

- ``LocalAdaptiveConformal`` —— LACP（Lei et al., JASA 2018；Romano et al. 2019）：
  用难度估计 σ(x) 归一化分数 s_i=|y_i−ŷ_i|/σ(x_i)，q 为归一化分数的共形分位，
  区间 ŷ(x) ± q·σ(x)。σ 大的区域自动放宽、σ 小的区域自动收窄。
- ``ConformalizedQuantileRegression`` —— CQR（Romano, Patterson & Candès, NeurIPS 2019）：
  分数 E_i=max(q̂_lo(x_i)−y_i, y_i−q̂_hi(x_i))，区间 [q̂_lo−Q, q̂_hi+Q]。
- ``LocallyWeightedConformal`` —— LWCP（Lei & Wasserman, 2014）：按核权重加权分位，
  test 点自身权重计入分母 â = Σw_i·1{s_i≤s}/(Σw_i+w_test)。
- ``EnbPI`` / ``aEnbPI`` —— EnbPI（Xu & Xie, 2021）：bagging 集成 + leave-one-out
  残差（只用未含该点的袋子预测）+ jackknife 式共形带；aEnbPI 变体按到 test 点的
  距离对残差做核加权分位（局部自适应）。
- ``SplitCAD`` —— puncc 的 split 共形异常检测：校准分数经验分布给 p 值。
- ``PluginMartingale`` + ``VilleWrapper`` —— online-cp 同型实现（Vovk, Gammerman &
  Shafer, ALRW2 §8/§11）：鞅财富 M_t=Π b_s(p_s)，b_s 为只用过去 p 值得到的预测密度
  （先赌后学）；Ville 不等式 P(∃t: M_t≥c) ≤ 1/c，c=20 时任意时刻误报概率 ≤5%。

在线闸门把 v1 的静态 KS（EVID-2026-013 聚类后 p=0.319 不显著）升级为流式证据：
每个新分数先换算对校准集的共形 p 值，再喂鞅；财富越过阈值即告警“分布已漂移、
应退回安全动作”。p 值流在可交换零假设下均匀，鞅是真鞅（财富期望不增）。
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable, Iterable, Sequence

from .conformal_fallback import conformal_quantile

__all__ = [
    "LocalAdaptiveConformal",
    "KNNResidualScale",
    "ConformalizedQuantileRegression",
    "LocallyWeightedConformal",
    "weighted_conformal_quantile",
    "EnbPI",
    "aEnbPI",
    "SplitCAD",
    "FixedBetting",
    "LinearBetting",
    "GaussianKDEBetting",
    "PluginMartingale",
    "VilleWrapper",
    "OnlineDriftGate",
    "conformal_pvalue",
    "evaluate_bands",
    "first_alarm_index",
]


def _finite_vector(values: Iterable[float], *, name: str) -> tuple[float, ...]:
    out = tuple(float(v) for v in values)
    if not out:
        raise ValueError(f"{name} must be non-empty")
    if any(not math.isfinite(v) for v in out):
        raise ValueError(f"{name} must contain only finite values")
    return out


def _check_alpha(alpha: float) -> float:
    alpha = float(alpha)
    if not 0.0 < alpha < 1.0:
        raise ValueError(f"alpha must be in (0, 1), got {alpha}")
    return alpha


def _dist(a: Sequence[float], b: Sequence[float]) -> float:
    if len(a) != len(b):
        raise ValueError(f"feature dimension mismatch: {len(a)} vs {len(b)}")
    return math.sqrt(sum((float(x) - float(y)) ** 2 for x, y in zip(a, b)))


# ---------------------------------------------------------------------------
# LWCP 加权分位核
# ---------------------------------------------------------------------------

def weighted_conformal_quantile(
    scores: Iterable[float],
    weights: Iterable[float],
    alpha: float,
    test_weight: float = 0.0,
) -> float:
    """核加权共形分位（LWCP 口径）：升序累加 w_i，超过 (1−α)·(Σw+w_test) 的第一个分数。

    test_weight 为 test 点自身的核权重（LWCP 标准式把 test 点也计入归一化），
    保证小样本/远端 test 点自动放宽而不是给出虚假的窄区间。
    """
    alpha = _check_alpha(alpha)
    s = _finite_vector(scores, name="scores")
    w = _finite_vector(weights, name="weights")
    if len(s) != len(w):
        raise ValueError("scores and weights must have the same length")
    if any(v < 0 for v in w) or test_weight < 0 or not math.isfinite(test_weight):
        raise ValueError("weights must be finite and non-negative")
    total = sum(w) + float(test_weight)
    if total <= 0:
        raise ValueError("total weight must be positive")
    pairs = sorted(zip(s, w))
    acc = 0.0
    threshold = (1.0 - alpha) * total
    for score, wt in pairs:
        acc += wt
        if acc >= threshold:
            return score
    return math.inf  # 权重集中在尾部、阈值未达：与 v1 一致，返回无穷宽


# ---------------------------------------------------------------------------
# LACP
# ---------------------------------------------------------------------------

class KNNResidualScale:
    """难度估计 σ(x)：k 近邻校准绝对残差的均值（局部残差尺度）。

    这是 LACP 的一种标准难度估计器（也可换成任意外部 σ̂，本类只负责
    “同区域残差大→σ 大”的局部尺度）。带地板 eps 防止 σ=0 时归一化爆炸。
    """

    def __init__(self, k: int = 5, floor: float = 1e-9) -> None:
        if k < 1:
            raise ValueError("k must be >= 1")
        self.k = int(k)
        self.floor = float(floor)
        self._x: tuple[tuple[float, ...], ...] = ()
        self._resid: tuple[float, ...] = ()

    def fit(self, features: Iterable[Iterable[float]], abs_residuals: Iterable[float]) -> "KNNResidualScale":
        xs = tuple(tuple(float(v) for v in row) for row in features)
        rs = _finite_vector(abs_residuals, name="abs_residuals")
        if len(xs) != len(rs):
            raise ValueError("features and abs_residuals must have the same length")
        if any(len(r) != len(xs[0]) for r in xs):
            raise ValueError("inconsistent feature dimensions")
        self._x, self._resid = xs, rs
        return self

    def sigma(self, x: Iterable[float]) -> float:
        if not self._x:
            raise RuntimeError("KNNResidualScale is not fitted")
        x = tuple(float(v) for v in x)
        nearest = sorted((_dist(x, xi), r) for xi, r in zip(self._x, self._resid))[: self.k]
        return max(sum(r for _, r in nearest) / len(nearest), self.floor)


class LocalAdaptiveConformal:
    """LACP：归一化分数共形。band(point, sigma) = point ± q·sigma。"""

    def __init__(self, alpha: float = 0.1) -> None:
        self.alpha = _check_alpha(alpha)
        self._q: float | None = None

    @property
    def q_normalized(self) -> float | None:
        return self._q

    def calibrate(
        self,
        points: Iterable[float],
        truths: Iterable[float],
        sigmas: Iterable[float],
    ) -> float:
        pts = _finite_vector(points, name="points")
        ys = _finite_vector(truths, name="truths")
        ss = _finite_vector(sigmas, name="sigmas")
        if not (len(pts) == len(ys) == len(ss)):
            raise ValueError("points, truths and sigmas must have the same length")
        if any(s <= 0 for s in ss):
            raise ValueError("sigmas must be strictly positive")
        scores = [abs(y - p) / s for p, y, s in zip(pts, ys, ss)]
        self._q = conformal_quantile(scores, self.alpha)
        return self._q

    def band(self, point: float, sigma: float) -> tuple[float, float]:
        if self._q is None:
            raise RuntimeError("LocalAdaptiveConformal is not calibrated")
        point, sigma = float(point), float(sigma)
        if not math.isfinite(point) or not math.isfinite(sigma) or sigma <= 0:
            raise ValueError("point must be finite and sigma strictly positive")
        half = self._q * sigma
        return (point - half, point + half)


# ---------------------------------------------------------------------------
# CQR
# ---------------------------------------------------------------------------

class ConformalizedQuantileRegression:
    """CQR：band(lo, hi) = [lo − Q, hi + Q]，Q 为 E_i 的共形分位。"""

    def __init__(self, alpha: float = 0.1) -> None:
        self.alpha = _check_alpha(alpha)
        self._q: float | None = None

    @property
    def correction(self) -> float | None:
        return self._q

    def calibrate(
        self,
        lower: Iterable[float],
        upper: Iterable[float],
        truths: Iterable[float],
    ) -> float:
        lo = _finite_vector(lower, name="lower")
        hi = _finite_vector(upper, name="upper")
        ys = _finite_vector(truths, name="truths")
        if not (len(lo) == len(hi) == len(ys)):
            raise ValueError("lower, upper and truths must have the same length")
        if any(l > u for l, u in zip(lo, hi)):
            raise ValueError("lower must be <= upper elementwise")
        scores = [max(l - y, y - u) for l, u, y in zip(lo, hi, ys)]
        self._q = conformal_quantile(scores, self.alpha)
        return self._q

    def band(self, lower: float, upper: float) -> tuple[float, float]:
        if self._q is None:
            raise RuntimeError("ConformalizedQuantileRegression is not calibrated")
        lower, upper = float(lower), float(upper)
        if not (math.isfinite(lower) and math.isfinite(upper)) or lower > upper:
            raise ValueError("need finite lower <= upper")
        return (lower - self._q, upper + self._q)


# ---------------------------------------------------------------------------
# LWCP
# ---------------------------------------------------------------------------

class LocallyWeightedConformal:
    """LWCP：核权重随 test 点位置变化，每点一个局部 q。

    核：w_i = exp(−d(x,x_i)²/(2h²))，h 取 test 点到其第 k 近邻校准点的距离
    （局部缩放，远端/稀疏区域自动放宽）。test 自身权重 w_test=1 计入分母。
    """

    def __init__(self, alpha: float = 0.1, k_neighbors: int = 5) -> None:
        self.alpha = _check_alpha(alpha)
        if k_neighbors < 1:
            raise ValueError("k_neighbors must be >= 1")
        self.k_neighbors = int(k_neighbors)
        self._x: tuple[tuple[float, ...], ...] = ()
        self._scores: tuple[float, ...] = ()

    def calibrate(
        self,
        features: Iterable[Iterable[float]],
        scores: Iterable[float],
    ) -> "LocallyWeightedConformal":
        xs = tuple(tuple(float(v) for v in row) for row in features)
        ss = _finite_vector(scores, name="scores")
        if len(xs) != len(ss):
            raise ValueError("features and scores must have the same length")
        self._x, self._scores = xs, ss
        return self

    def half_width(self, x: Iterable[float]) -> float:
        if not self._x:
            raise RuntimeError("LocallyWeightedConformal is not calibrated")
        x = tuple(float(v) for v in x)
        dists = sorted(_dist(x, xi) for xi in self._x)
        h = dists[min(self.k_neighbors, len(dists)) - 1]
        if h <= 0:
            h = dists[-1] if dists[-1] > 0 else 1.0
        weights = [math.exp(-(d * d) / (2.0 * h * h)) for d in dists]
        # dists 已排序会打乱与 scores 的对应——重新按原序算权重。
        weights = [math.exp(-(_dist(x, xi) ** 2) / (2.0 * h * h)) for xi in self._x]
        return weighted_conformal_quantile(self._scores, weights, self.alpha, test_weight=1.0)

    def band(self, point: float, x: Iterable[float]) -> tuple[float, float]:
        point = float(point)
        if not math.isfinite(point):
            raise ValueError("point must be finite")
        hw = self.half_width(x)
        return (point - hw, point + hw)


# ---------------------------------------------------------------------------
# EnbPI / aEnbPI
# ---------------------------------------------------------------------------

class EnbPI:
    """EnbPI（Xu & Xie 2021）：bagging 集成 + LOO 残差共形带。

    base_factory() 返回一个有 fit(X, y) / predict(x) 的预测器（纯标准库即可，
    如基准脚本里的岭回归）。每个校准点的残差只用“未抽到该点”的袋子计算
    （out-of-bag），避免乐观偏差；band 中心为全体集成预测的中位数。
    adaptive=True 时为 aEnbPI：按 test 点到校准点的核距离加权残差分位。
    """

    def __init__(
        self,
        base_factory: Callable[[], object],
        n_bags: int = 30,
        sampling_fraction: float = 0.8,
        seed: int = 0,
        adaptive: bool = False,
        k_neighbors: int = 5,
    ) -> None:
        if n_bags < 2:
            raise ValueError("n_bags must be >= 2")
        if not 0.0 < sampling_fraction <= 1.0:
            raise ValueError("sampling_fraction must be in (0, 1]")
        self.base_factory = base_factory
        self.n_bags = int(n_bags)
        self.sampling_fraction = float(sampling_fraction)
        self.seed = int(seed)
        self.adaptive = bool(adaptive)
        self.k_neighbors = int(k_neighbors)
        self._models: list = []
        self._in_bag: list[set[int]] = []
        self._x: list[tuple[float, ...]] = []
        self._loo_resid: list[float] = []
        self._n = 0

    def fit(self, features: Iterable[Iterable[float]], truths: Iterable[float]) -> "EnbPI":
        xs = [tuple(float(v) for v in row) for row in features]
        ys = list(_finite_vector(truths, name="truths"))
        if len(xs) != len(ys):
            raise ValueError("features and truths must have the same length")
        n = len(ys)
        if n < 3:
            raise ValueError("EnbPI needs at least 3 calibration points")
        self._x, self._n = xs, n
        rng = random.Random(self.seed)
        m = max(1, int(round(self.sampling_fraction * n)))
        self._models, self._in_bag = [], []
        for _ in range(self.n_bags):
            idx = [rng.randrange(n) for _ in range(m)]  # bootstrap（有放回）
            model = self.base_factory()
            model.fit([xs[i] for i in idx], [ys[i] for i in idx])
            self._models.append(model)
            self._in_bag.append(set(idx))
        resid: list[float] = []
        for i in range(n):
            oob = [model.predict(xs[i]) for model, bag in zip(self._models, self._in_bag) if i not in bag]
            if not oob:
                raise RuntimeError(f"point {i} is in-bag for every ensemble member; increase n_bags")
            centre = sorted(oob)[len(oob) // 2] if len(oob) % 2 else 0.5 * (sorted(oob)[len(oob) // 2 - 1] + sorted(oob)[len(oob) // 2])
            resid.append(abs(ys[i] - centre))
        self._loo_resid = resid
        return self

    def _centre(self, x: tuple[float, ...]) -> float:
        preds = sorted(float(model.predict(x)) for model in self._models)
        mid = len(preds) // 2
        return preds[mid] if len(preds) % 2 else 0.5 * (preds[mid - 1] + preds[mid])

    def half_width(self, x: Iterable[float], alpha: float = 0.1) -> float:
        if not self._models:
            raise RuntimeError("EnbPI is not fitted")
        alpha = _check_alpha(alpha)
        if not self.adaptive:
            return conformal_quantile(self._loo_resid, alpha)
        x = tuple(float(v) for v in x)
        dists = sorted(_dist(x, xi) for xi in self._x)
        h = dists[min(self.k_neighbors, len(dists)) - 1] or (dists[-1] or 1.0)
        weights = [math.exp(-(_dist(x, xi) ** 2) / (2.0 * h * h)) for xi in self._x]
        return weighted_conformal_quantile(self._loo_resid, weights, alpha, test_weight=1.0)

    def band(self, x: Iterable[float], alpha: float = 0.1) -> tuple[float, float]:
        x = tuple(float(v) for v in x)
        centre = self._centre(x)
        hw = self.half_width(x, alpha)
        return (centre - hw, centre + hw)


def aEnbPI(*args, **kwargs) -> EnbPI:
    """aEnbPI = EnbPI 的局部自适应变体（核加权 LOO 残差分位）。"""
    kwargs["adaptive"] = True
    return EnbPI(*args, **kwargs)


# ---------------------------------------------------------------------------
# SplitCAD（puncc 异常检测）
# ---------------------------------------------------------------------------

def conformal_pvalue(score: float, calibration_scores: Iterable[float]) -> float:
    """p = (1 + #{s_i ≥ s}) / (n+1)：大分数 → 小 p 值（越异常 p 越小）。"""
    score = float(score)
    if not math.isfinite(score):
        raise ValueError("score must be finite")
    cal = _finite_vector(calibration_scores, name="calibration_scores")
    return (1 + sum(1 for s in cal if s >= score)) / (len(cal) + 1)


class SplitCAD:
    """Split 共形异常检测：校准非符合度分数的经验尾部即 p 值。"""

    def __init__(self, alpha: float = 0.05) -> None:
        self.alpha = _check_alpha(alpha)
        self._cal: tuple[float, ...] = ()

    def calibrate(self, scores: Iterable[float]) -> "SplitCAD":
        self._cal = _finite_vector(scores, name="scores")
        return self

    def p_value(self, score: float) -> float:
        if not self._cal:
            raise RuntimeError("SplitCAD is not calibrated")
        return conformal_pvalue(score, self._cal)

    def is_anomaly(self, score: float) -> bool:
        return self.p_value(score) <= self.alpha


# ---------------------------------------------------------------------------
# 在线漂移闸门：PluginMartingale + VilleWrapper（online-cp 同型）
# ---------------------------------------------------------------------------

class FixedBetting:
    """固定赌博函数 b(p)：任意在 [0,1] 上积分为 1 的预测密度。"""

    def __init__(self, pdf: Callable[[float], float]) -> None:
        self._pdf = pdf

    def bet(self, p: float) -> float:
        return float(self._pdf(float(p)))

    def update(self, p: float) -> None:
        return None


class LinearBetting:
    """线性赌博 b(p)=1+eps·(0.5−p)，eps>0 时押 p 偏小（漂移方向）。

    ∫₀¹b(p)dp=1 且 |eps|≤1 时 b≥0.5>0，恒为合法密度，无须裁剪。
    """

    def __init__(self, eps: float = 0.5) -> None:
        if not -1.0 <= eps <= 1.0:
            raise ValueError("eps must be in [-1, 1]")
        self.eps = float(eps)

    def bet(self, p: float) -> float:
        p = float(p)
        if not 0.0 <= p <= 1.0:
            raise ValueError("p must be in [0, 1]")
        return 1.0 + self.eps * (0.5 - p)

    def update(self, p: float) -> None:
        return None


_SQRT_2PI = math.sqrt(2.0 * math.pi)


def _phi(z: float) -> float:
    return math.exp(-0.5 * z * z) / _SQRT_2PI


class GaussianKDEBetting:
    """反射高斯核 KDE 赌博策略（online-cp GaussianKDE 的标准库镜像）。

    bet(p) = (1/n)·Σ_i [φ((p−p_i)/h)+φ((p+p_i)/h)+φ((p−(2−p_i))/h)]/h，
    三项反射保证 [0,1] 边界处积分为 1。无历史时 bet(p)=1（均匀）。
    bandwidth='silverman' 时按 Silverman 规则随样本量更新（下限 0.02）。
    """

    def __init__(
        self,
        bandwidth: float | str = "silverman",
        window_size: int | None = None,
    ) -> None:
        if bandwidth != "silverman" and not (isinstance(bandwidth, (int, float)) and bandwidth > 0):
            raise ValueError("bandwidth must be 'silverman' or a positive float")
        self.bandwidth = bandwidth
        self.window_size = window_size
        self._data: list[float] = []

    def _h(self) -> float:
        if self.bandwidth != "silverman":
            return float(self.bandwidth)
        n = len(self._data)
        if n < 2:
            return 0.15
        mean = sum(self._data) / n
        var = sum((v - mean) ** 2 for v in self._data) / n
        sd = math.sqrt(var)
        # Silverman: h = 0.9·min(sd, IQR/1.34)·n^{-1/5}；IQR 用分位近似。
        srt = sorted(self._data)
        q1 = srt[n // 4]
        q3 = srt[(3 * n) // 4]
        sigma = min(sd, (q3 - q1) / 1.34) if q3 > q1 else sd
        if sigma <= 0:
            sigma = sd if sd > 0 else 0.1
        return max(0.9 * sigma * n ** (-0.2), 0.02)

    def bet(self, p: float) -> float:
        p = float(p)
        if not 0.0 <= p <= 1.0:
            raise ValueError("p must be in [0, 1]")
        if not self._data:
            return 1.0
        h = self._h()
        total = 0.0
        for pi in self._data:
            total += _phi((p - pi) / h) + _phi((p + pi) / h) + _phi((p - (2.0 - pi)) / h)
        return max(total / (len(self._data) * h), 1e-12)

    def update(self, p: float) -> None:
        p = float(p)
        if not 0.0 <= p <= 1.0:
            raise ValueError("p must be in [0, 1]")
        self._data.append(p)
        if self.window_size is not None and len(self._data) > self.window_size:
            self._data = self._data[-self.window_size:]


class PluginMartingale:
    """插件鞅：M_t = Π_{s≤t} b_s(p_s)，每步先用历史密度下注、再学当前 p（先赌后学）。

    财富用 log 空间累加防溢出；under 零假设 E[M_t]=1（真鞅），
    因此 M_t 越大、越反对“可交换/无漂移”。
    """

    def __init__(self, strategy=None) -> None:
        self.strategy = strategy if strategy is not None else GaussianKDEBetting()
        self.log_wealth = 0.0
        self.n = 0

    @property
    def wealth(self) -> float:
        return math.exp(self.log_wealth) if self.log_wealth < 700 else math.inf

    def update(self, p: float) -> float:
        p = float(p)
        if not 0.0 <= p <= 1.0:
            raise ValueError("p must be in [0, 1]")
        b = float(self.strategy.bet(p))
        if not math.isfinite(b) or b <= 0:
            b = 1.0  # 与上游一致的兜底：无效密度按均匀赌注（财富不变）
        self.log_wealth += math.log(b)
        self.n += 1
        self.strategy.update(p)
        return self.log_wealth


class VilleWrapper:
    """Ville 程序：运行最大值首次 ≥ threshold 即告警，P(误报) ≤ 1/threshold（任意时刻有效）。"""

    def __init__(self, martingale: PluginMartingale, threshold: float = 20.0) -> None:
        if threshold <= 1.0:
            raise ValueError("threshold must be > 1 (threshold=1/c, c 为误报上界)")
        self.martingale = martingale
        self.threshold = float(threshold)
        self._log_max = 0.0
        self._rejection_time: int | None = None

    @property
    def log_max(self) -> float:
        return self._log_max

    @property
    def max_wealth(self) -> float:
        return math.exp(self._log_max) if self._log_max < 700 else math.inf

    @property
    def rejected(self) -> bool:
        return self._log_max >= math.log(self.threshold)

    @property
    def rejection_time(self) -> int | None:
        return self._rejection_time

    @property
    def false_alarm_bound(self) -> float:
        return 1.0 / self.threshold

    def update(self, p: float) -> bool:
        """喂入一个共形 p 值；返回当前是否已告警。"""
        self.martingale.update(p)
        if self.martingale.log_wealth > self._log_max:
            self._log_max = self.martingale.log_wealth
        if self._rejection_time is None and self.rejected:
            self._rejection_time = self.martingale.n
        return self.rejected

    def alarm(self, threshold: float | None = None) -> bool:
        t = self.threshold if threshold is None else float(threshold)
        return self._log_max >= math.log(t)


class OnlineDriftGate:
    """把分数流接上 Ville 鞅：分数 → 对校准集的共形 p 值 → 鞅财富 → 告警。

    与 v1 静态 KS 的关系：KS 是一次性看全样本的秩检验（聚类后功效不足）；
    鞅是逐点累积证据，漂移持续时财富指数增长，告警延迟可直接度量；
    未漂移时 Ville 界给出任意时刻误报概率上界 1/threshold。
    """

    def __init__(
        self,
        calibration_scores: Iterable[float],
        threshold: float = 20.0,
        strategy=None,
    ) -> None:
        self._cal = _finite_vector(calibration_scores, name="calibration_scores")
        self.wrapper = VilleWrapper(PluginMartingale(strategy), threshold=threshold)

    @property
    def n_observed(self) -> int:
        return self.wrapper.martingale.n

    @property
    def alarm_time(self) -> int | None:
        return self.wrapper.rejection_time

    def observe(self, score: float) -> bool:
        p = conformal_pvalue(score, self._cal)
        return self.wrapper.update(p)


def first_alarm_index(
    scores_stream: Iterable[float],
    calibration_scores: Iterable[float],
    threshold: float = 20.0,
    strategy=None,
) -> int | None:
    """对整条分数流回放，返回首次告警的 1 基下标（无告警返回 None）。"""
    gate = OnlineDriftGate(calibration_scores, threshold=threshold, strategy=strategy)
    for i, s in enumerate(scores_stream, start=1):
        if gate.observe(float(s)):
            return i
    return None


# ---------------------------------------------------------------------------
# 评估辅助（基准脚本与测试共用）
# ---------------------------------------------------------------------------

def evaluate_bands(
    bands: Iterable[tuple[float, float]],
    truths: Iterable[float],
    *,
    deadzone: float | None = None,
) -> dict:
    """覆盖率 / 平均宽 / 假信计数。

    假信按 v1 口径：下界 > deadzone（被信任）但真值 ≤ deadzone。
    宽为无穷时 mean_width_kw 返回 None 并置 width_infinite=True（JSON 安全）。
    """
    bs = [(float(lo), float(hi)) for lo, hi in bands]
    ys = [float(y) for y in truths]
    if len(bs) != len(ys) or not bs:
        raise ValueError("bands and truths must be non-empty and equal length")
    covered = sum(1 for (lo, hi), y in zip(bs, ys) if lo <= y <= hi)
    widths = [hi - lo for lo, hi in bs]
    infinite = any(math.isinf(w) for w in widths)
    false_trust = None
    if deadzone is not None:
        false_trust = sum(
            1 for (lo, _hi), y in zip(bs, ys) if lo > deadzone and y <= deadzone
        )
    return dict(
        n=len(ys),
        covered=covered,
        coverage=covered / len(ys),
        mean_width_kw=None if infinite else sum(widths) / len(widths),
        width_infinite=infinite,
        false_trust=false_trust,
    )
