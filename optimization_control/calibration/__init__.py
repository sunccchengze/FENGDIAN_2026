"""参数与模型形式误差分离的贝叶斯标定骨架（偏航损失指数 p）。"""

from .yaw_p_bayes import (
    fit_yaw_p,
    log_posterior,
    posterior_predictive_pvalue,
    predict_ratio,
    simulate_synthetic,
)

__all__ = [
    "fit_yaw_p",
    "log_posterior",
    "posterior_predictive_pvalue",
    "predict_ratio",
    "simulate_synthetic",
]
