"""RL 评估统计（rliable 同口径纯标准库实现）：IQM、分层自助 CI、改进概率、性能剖面。"""

from .rliable_stats import (
    aggregate_iqm,
    aggregate_mean,
    aggregate_median,
    iqm,
    performance_profile,
    probability_of_improvement,
    stratified_bootstrap_ci,
)

__all__ = [
    "aggregate_iqm",
    "aggregate_mean",
    "aggregate_median",
    "iqm",
    "performance_profile",
    "probability_of_improvement",
    "stratified_bootstrap_ci",
]
