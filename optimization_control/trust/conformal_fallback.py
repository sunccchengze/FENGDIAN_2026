"""共形预测回退核：分布无关的“信模型 / 退回安全动作”判定（纯标准库）。

主创新“什么时候信模型、什么时候退回安全动作”的理论升级实现。只用
``math`` / ``statistics``，不依赖 numpy、scipy、sklearn 或 MAPIE——因此
``tests/`` 与 CI 的裸 Python 环境可以独立复算；与 MAPIE 1.6.0 的数值交叉
核对在 ``docs/research/scripts/conformal_fallback_demo.py`` 完成。

理论口径（split conformal；Vovk et al. 2005；Angelopoulos & Bates 2021；
MAPIE 文档同款构造）：

- 校准集非一致性分数 s_i = |y_i − ŷ_i|（n 个，有限实数），取
  k = ⌈(n+1)(1−α)⌉ 阶顺序统计量 q。在校准集与测试点**可交换**的假设下
  P(y ∈ [ŷ−q, ŷ+q]) ≥ 1−α，有限样本、分布无关。
- **样本量硬约束**：k ≤ n ⟺ α ≥ 1/(n+1)。校准样本不足时 q = +inf，
  保证退化为空——这正是“3 对盲测样本太薄”的理论表述：
  n=3 最高只能做 75% 区间（α ≥ 0.25），90% 区间至少要 9 对。
- **可交换性破坏（分布漂移）检测**：校准分数与近期分数的两样本 KS 检验
  （Marsaglia–Stephens 渐近 p 值）+ 覆盖率二项检验。p < shift_alpha ⇒
  区间保证失效 ⇒ 无论点估计多好看一律回退安全动作。
- **回退判定**：锁定规则“都说赚过死区才偏 (min ĝ > δ)”的共形升级版——
  点估计 ĝ 换成共形下界 L = ĝ − q，L > δ 才信模型；否则回退（对风/保守
  动作）。δ 默认 1.0 pp，与 EVID-2026-008 锁定规则、decision_eval 的
  DELTA_PP 同源（开盲前预设，未按结果调参）。

适用边界：全部输入是代理层（FLORIS/风洞代理）数字；区间保证只在
可交换假设下成立，不构成物理验证（见对应证据卡）。
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Iterable, Sequence

__all__ = [
    "GateDecision",
    "SplitConformalInterval",
    "TrustFallbackGate",
    "binomial_tail_p",
    "conformal_min_samples",
    "conformal_quantile",
    "interval",
    "ks_2sample_pvalue",
    "ks_2sample_statistic",
    "min_conformal_lower_bound",
]

_TRUST = "trust_model"
_FALLBACK = "fallback_safe"


def _as_scores(scores: Iterable[float], *, name: str = "scores") -> tuple[float, ...]:
    values = tuple(float(s) for s in scores)
    if not values:
        raise ValueError(f"{name} must be non-empty")
    if any(not math.isfinite(s) for s in values):
        raise ValueError(f"{name} must be finite real numbers")
    return values


def conformal_quantile(scores: Iterable[float], alpha: float) -> float:
    """Split conformal 分位数 q = 第 ⌈(n+1)(1−α)⌉ 阶顺序统计量。

    当 α < 1/(n+1)（即 k > n）时返回 ``+inf``：有限样本保证此时不可用，
    调用方必须按“保证退化”处理（回退安全动作），不许静默截断。
    """
    if not 0.0 < alpha < 1.0:
        raise ValueError("alpha must be in (0, 1)")
    values = sorted(_as_scores(scores))
    n = len(values)
    k = math.ceil((n + 1) * (1.0 - alpha))
    if k > n:
        return math.inf
    return values[k - 1]


def conformal_min_samples(alpha: float) -> int:
    """使 ⌈(n+1)(1−α)⌉ ≤ n 的最小校准样本量 n（即 α ≥ 1/(n+1)）。"""
    if not 0.0 < alpha < 1.0:
        raise ValueError("alpha must be in (0, 1)")
    n = 1
    while math.ceil((n + 1) * (1.0 - alpha)) > n:
        n += 1
        if n > 10**9:
            raise RuntimeError("no feasible sample size for this alpha")
    return n


def interval(point: float, q: float) -> tuple[float, float]:
    """点估计 ± 共形半宽。"""
    point = float(point)
    q = float(q)
    if not math.isfinite(point):
        raise ValueError("point must be finite")
    if q < 0.0 or math.isnan(q):
        raise ValueError("q must be non-negative (inf allowed)")
    return point - q, point + q


def min_conformal_lower_bound(
    points: Sequence[float], quantiles: Sequence[float]
) -> float:
    """多模型锁定规则的共形下界：min_i (ĝ_i − q_i)（对齐 EVID-008 “min ĝ”）。"""
    if len(points) != len(quantiles) or not points:
        raise ValueError("points and quantiles must be non-empty and equally sized")
    return min(float(p) - float(q) for p, q in zip(points, quantiles))


def ks_2sample_statistic(sample_a: Iterable[float], sample_b: Iterable[float]) -> float:
    """两样本 Kolmogorov–Smirnov 统计量 D（经验 CDF 的最大绝对差）。"""
    a = sorted(_as_scores(sample_a, name="sample_a"))
    b = sorted(_as_scores(sample_b, name="sample_b"))
    values = sorted(set(a) | set(b))
    i = j = 0
    best = 0.0
    for v in values:
        while i < len(a) and a[i] <= v:
            i += 1
        while j < len(b) and b[j] <= v:
            j += 1
        best = max(best, abs(i / len(a) - j / len(b)))
    return best


def ks_2sample_pvalue(n1: int, n2: int, d: float) -> float:
    """KS 两样本 p 值（Marsaglia–Stephens 渐近式；scipy 同款近似）。

    仅用指数级数，纯标准库。小样本的精确分布未实现——演示脚本里与
    ``scipy.stats.ks_2samp`` 对拍并记录最大偏差。
    """
    if n1 < 1 or n2 < 1:
        raise ValueError("sample sizes must be >= 1")
    if not 0.0 <= d <= 1.0:
        raise ValueError("KS statistic d must be in [0, 1]")
    if d == 0.0:
        return 1.0
    en = math.sqrt(n1 * n2 / (n1 + n2))
    lam = (en + 0.12 + 0.11 / en) * d
    total = 0.0
    k = 1
    while True:
        term = math.exp(-2.0 * k * k * lam * lam)
        total += term if k % 2 == 1 else -term
        if abs(term) < 1e-14 or k > 200:
            break
        k += 1
    p = 2.0 * total
    return min(1.0, max(0.0, p))


def binomial_tail_p(k: int, n: int, p0: float) -> float:
    """P(X ≤ k)，X ~ Binomial(n, p0)（精确累加，stdlib ``math.comb``）。"""
    if n < 1:
        raise ValueError("n must be >= 1")
    if not 0 <= k <= n:
        raise ValueError("k must be in [0, n]")
    if not 0.0 <= p0 <= 1.0:
        raise ValueError("p0 must be in [0, 1]")
    total = 0.0
    for i in range(k + 1):
        total += (
            math.comb(n, i)
            * (p0**i)
            * ((1.0 - p0) ** (n - i))
        )
    return min(1.0, max(0.0, total))


class SplitConformalInterval:
    """校准一次、反复给区间的 split conformal 包装。"""

    def __init__(self, alpha: float = 0.1) -> None:
        if not 0.0 < alpha < 1.0:
            raise ValueError("alpha must be in (0, 1)")
        self.alpha = float(alpha)
        self._calibration: tuple[float, ...] | None = None
        self.q: float | None = None

    @property
    def calibrated(self) -> bool:
        return self._calibration is not None

    @property
    def n_calibration(self) -> int:
        return 0 if self._calibration is None else len(self._calibration)

    @property
    def coverage_target(self) -> float:
        return 1.0 - self.alpha

    def calibrate(self, scores: Iterable[float]) -> float:
        values = _as_scores(scores)
        self._calibration = values
        self.q = conformal_quantile(values, self.alpha)
        return self.q

    def band(self, point: float) -> tuple[float, float]:
        if self.q is None:
            raise RuntimeError("call calibrate() before band()")
        return interval(point, self.q)

    def covers(self, point: float, y: float) -> bool:
        lo, hi = self.band(point)
        return lo <= float(y) <= hi

    def empirical_coverage(
        self, points: Sequence[float], truths: Sequence[float]
    ) -> float:
        if len(points) != len(truths) or not points:
            raise ValueError("points and truths must be non-empty and equally sized")
        hits = sum(self.covers(p, y) for p, y in zip(points, truths))
        return hits / len(points)


@dataclass(frozen=True)
class GateDecision:
    """一次“信模型 / 回退安全动作”判定的完整理由记录。"""

    action: str
    reason: str
    lower_bound: float
    upper_bound: float
    interval_width: float
    shift_pvalue: float | None = None

    @property
    def trusted(self) -> bool:
        return self.action == _TRUST


class TrustFallbackGate:
    """共形回退门：锁定规则 min ĝ > δ 的分布无关升级版。

    判定顺序（任何一步不过即回退，理由入 ``GateDecision.reason``）：

    1. 校准样本不足（q = +inf）→ ``calibration_too_small``；
    2. 近期分数与校准分数可交换性被拒（KS p < shift_alpha）→
       ``distribution_shift``（区间保证已失效）；
    3. 区间宽度超过 ``max_interval_width`` → ``interval_too_wide``；
    4. 共形下界 L = ĝ − q ≤ δ → ``lower_bound_below_deadzone``；
    5. 全部通过 → 信模型（``lower_bound_above_deadzone``）。

    ``deadzone`` 默认 1.0 pp，与 EVID-2026-008 锁定规则同源；对“只预测
    功率、没有死区”的场景传 ``deadzone=-inf``，只用漂移/宽度两道闸。
    """

    def __init__(
        self,
        *,
        alpha: float = 0.1,
        deadzone: float = 1.0,
        max_interval_width: float = math.inf,
        shift_alpha: float = 0.05,
        min_recent_scores: int = 8,
    ) -> None:
        if not 0.0 < alpha < 1.0:
            raise ValueError("alpha must be in (0, 1)")
        if not 0.0 < shift_alpha < 1.0:
            raise ValueError("shift_alpha must be in (0, 1)")
        if min_recent_scores < 1:
            raise ValueError("min_recent_scores must be >= 1")
        if max_interval_width <= 0.0:
            raise ValueError("max_interval_width must be positive")
        self.alpha = float(alpha)
        self.deadzone = float(deadzone)
        self.max_interval_width = float(max_interval_width)
        self.shift_alpha = float(shift_alpha)
        self.min_recent_scores = int(min_recent_scores)
        self.interval_model = SplitConformalInterval(alpha)
        self._calibration: tuple[float, ...] | None = None

    @property
    def q(self) -> float | None:
        return self.interval_model.q

    @property
    def n_calibration(self) -> int:
        return self.interval_model.n_calibration

    def calibrate(self, scores: Iterable[float]) -> float:
        values = _as_scores(scores)
        self._calibration = values
        return self.interval_model.calibrate(values)

    def assess(
        self, point: float, recent_scores: Sequence[float] | None = None
    ) -> GateDecision:
        if self.q is None or self._calibration is None:
            raise RuntimeError("call calibrate() before assess()")

        q = self.q
        if math.isinf(q):
            lo, hi = -math.inf, math.inf
            return GateDecision(
                action=_FALLBACK,
                reason="calibration_too_small",
                lower_bound=lo,
                upper_bound=hi,
                interval_width=math.inf,
            )

        lo, hi = interval(point, q)
        width = hi - lo

        shift_p: float | None = None
        if recent_scores is not None and len(recent_scores) >= self.min_recent_scores:
            recent = _as_scores(recent_scores, name="recent_scores")
            d = ks_2sample_statistic(self._calibration, recent)
            shift_p = ks_2sample_pvalue(len(self._calibration), len(recent), d)
            if shift_p < self.shift_alpha:
                return GateDecision(
                    action=_FALLBACK,
                    reason="distribution_shift",
                    lower_bound=lo,
                    upper_bound=hi,
                    interval_width=width,
                    shift_pvalue=shift_p,
                )

        if width > self.max_interval_width:
            return GateDecision(
                action=_FALLBACK,
                reason="interval_too_wide",
                lower_bound=lo,
                upper_bound=hi,
                interval_width=width,
                shift_pvalue=shift_p,
            )

        if lo <= self.deadzone:
            return GateDecision(
                action=_FALLBACK,
                reason="lower_bound_below_deadzone",
                lower_bound=lo,
                upper_bound=hi,
                interval_width=width,
                shift_pvalue=shift_p,
            )

        return GateDecision(
            action=_TRUST,
            reason="lower_bound_above_deadzone",
            lower_bound=lo,
            upper_bound=hi,
            interval_width=width,
            shift_pvalue=shift_p,
        )
