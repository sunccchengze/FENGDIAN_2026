"""“什么时候信模型、什么时候退回安全动作”的分布无关理论核。"""

from .conformal_fallback import (
    GateDecision,
    SplitConformalInterval,
    TrustFallbackGate,
    binomial_tail_p,
    conformal_min_samples,
    conformal_quantile,
    interval,
    ks_2sample_pvalue,
    ks_2sample_statistic,
    min_conformal_lower_bound,
)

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
