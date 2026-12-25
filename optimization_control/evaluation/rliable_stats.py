"""rliable 同口径 RL 评估统计（纯标准库镜像）。

口径来源：Agarwal et al. (2021) 《Deep RL at the Edge of the Statistical Precipice》
与 google-research/rliable 的聚合定义。本模块不 import rliable 本体（CI 裸环境
须可复算），但统计定义逐项对齐，便于在装有 rliable 的科研环境中交叉核对：

- ``iqm`` / ``aggregate_iqm``：四分位均值（排序后取中间 50% 的均值），
  每任务先在 runs 上算 IQM、再跨任务取均值——对离群 run 稳健，
  这是回应“单种子翻转”（如 seed 1003 反向胜 PI）的标准聚合。
- ``stratified_bootstrap_ci``：分层自助——对 runs（行）整体有放回重采样
  （同一组行索引同步用于所有任务，即分层），重算聚合量，报告百分位 95% CI。
- ``probability_of_improvement``：PoI = P(X̃>Ỹ)+½P(X̃=Ỹ)，X̃/Ỹ 为分层自助
  重采样后的聚合均值；同种子时 PoI(X,Y)+PoI(Y,X)=1（对称性自检）。
- ``performance_profile``：性能剖面 P(τ)=各任务中“该算法中位表现 ≥ 最佳算法/τ”
  的任务占比（越大 τ 越宽松，剖面单调不减）。

约定 scores 矩阵为 ``list[list[float]]``：行 = run（一次独立训练/评估），
列 = task（一个工况/种子组合按任务组织）。所有随机过程接受显式 seed，
同种子结果逐位可复现。
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable, Iterable, Sequence

__all__ = [
    "iqm",
    "aggregate_iqm",
    "aggregate_mean",
    "aggregate_median",
    "stratified_bootstrap_ci",
    "probability_of_improvement",
    "performance_profile",
]


def _matrix(scores: Iterable[Iterable[float]], *, name: str = "scores") -> list[list[float]]:
    rows = [[float(v) for v in row] for row in scores]
    if not rows or not rows[0]:
        raise ValueError(f"{name} must be a non-empty matrix")
    width = len(rows[0])
    if any(len(r) != width for r in rows):
        raise ValueError(f"{name} rows must all have the same length (runs x tasks)")
    if any(not math.isfinite(v) for r in rows for v in r):
        raise ValueError(f"{name} must contain only finite values")
    return rows


def iqm(values: Iterable[float]) -> float:
    """四分位均值：排序后取中间 50%（两端各去 25%）的均值。

    n 小于 4 时退化为普通均值（中间区间为空时无修剪意义，rliable 同口径）。
    """
    vals = sorted(float(v) for v in values)
    n = len(vals)
    if n == 0:
        raise ValueError("iqm needs at least one value")
    if n < 4:
        return sum(vals) / n
    lo = n // 4
    hi = n - lo
    mid = vals[lo:hi]
    return sum(mid) / len(mid)


def _colwise(rows: list[list[float]], fn: Callable[[list[float]], float]) -> float:
    """每列（任务）聚合后跨任务取均值——rliable 的 aggregate_* 家族口径。"""
    n_tasks = len(rows[0])
    per_task = [fn([row[t] for row in rows]) for t in range(n_tasks)]
    return sum(per_task) / len(per_task)


def aggregate_iqm(scores: Iterable[Iterable[float]]) -> float:
    """跨任务平均的 IQM（rliable aggregate_iqm）。"""
    return _colwise(_matrix(scores), iqm)


def aggregate_mean(scores: Iterable[Iterable[float]]) -> float:
    """跨任务平均的普通均值（对照项，展示 IQM 的稳健性差异时用）。"""
    rows = _matrix(scores)
    return _colwise(rows, lambda col: sum(col) / len(col))


def aggregate_median(scores: Iterable[Iterable[float]]) -> float:
    """跨任务平均的中位数。"""
    def median(col):
        s = sorted(col)
        m = len(s)
        return s[m // 2] if m % 2 else 0.5 * (s[m // 2 - 1] + s[m // 2])
    return _colwise(_matrix(scores), median)


def _percentile(sorted_vals: Sequence[float], q: float) -> float:
    if not sorted_vals:
        raise ValueError("percentile of empty sequence")
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    pos = q * (len(sorted_vals) - 1)
    lo = int(math.floor(pos))
    hi = min(lo + 1, len(sorted_vals) - 1)
    frac = pos - lo
    return sorted_vals[lo]*(1.0 - frac) + sorted_vals[hi]*frac


def stratified_bootstrap_ci(
    scores: Iterable[Iterable[float]],
    aggregate: Callable[[list[list[float]]], float] = aggregate_iqm,
    n_boot: int = 2000,
    seed: int = 0,
    alpha: float = 0.05,
) -> dict:
    """分层自助 CI：以 runs 为单位整行重采样（同步打乱所有任务，保持任务内结构）。

    返回点估计、CI 下/上界、自助均值与标准误。CI 按百分位法（2.5%/97.5%）。
    """
    rows = _matrix(scores)
    if n_boot < 20:
        raise ValueError("n_boot should be >= 20 for a meaningful CI")
    if not 0.0 < alpha < 1.0:
        raise ValueError("alpha must be in (0, 1)")
    point = aggregate(rows)
    rng = random.Random(seed)
    n_runs = len(rows)
    boot = []
    for _ in range(n_boot):
        idx = [rng.randrange(n_runs) for _ in range(n_runs)]
        boot.append(aggregate([rows[i] for i in idx]))
    boot_sorted = sorted(boot)
    mean_b = sum(boot) / len(boot)
    var_b = sum((v - mean_b) ** 2 for v in boot) / max(len(boot) - 1, 1)
    return dict(
        point_estimate=point,
        ci_low=_percentile(boot_sorted, alpha / 2),
        ci_high=_percentile(boot_sorted, 1 - alpha / 2),
        bootstrap_mean=mean_b,
        bootstrap_se=math.sqrt(var_b),
        n_boot=n_boot,
        seed=seed,
        alpha=alpha,
    )


def probability_of_improvement(
    scores_x: Iterable[Iterable[float]],
    scores_y: Iterable[Iterable[float]],
    n_boot: int = 2000,
    seed: int = 0,
) -> dict:
    """改进概率 PoI(X,Y)=P(X̃>Ỹ)+½P(X̃=Ỹ)（分层自助聚合均值之差）。

    X、Y 须有相同任务数（列对齐）。两侧用同种子但相互独立的重采样流
    （rliable 口径）；PoI>0.5 表示 X 更可能优于 Y。返回差值的自助分布摘要。
    """
    x = _matrix(scores_x, name="scores_x")
    y = _matrix(scores_y, name="scores_y")
    if len(x[0]) != len(y[0]):
        raise ValueError("scores_x and scores_y must have the same number of tasks (columns)")
    if n_boot < 20:
        raise ValueError("n_boot should be >= 20")
    rng_x = random.Random(seed)
    rng_y = random.Random(seed + 1)  # 独立流；与 PoI(Y,X) 对拍时镜像对称（见测试）
    diffs = []
    nx, ny = len(x), len(y)
    for _ in range(n_boot):
        bx = [x[rng_x.randrange(nx)] for _ in range(nx)]
        by = [y[rng_y.randrange(ny)] for _ in range(ny)]
        diffs.append(aggregate_mean(bx) - aggregate_mean(by))
    greater = sum(1 for d in diffs if d > 0)
    equal = sum(1 for d in diffs if d == 0)
    poi = (greater + 0.5 * equal) / n_boot
    srt = sorted(diffs)
    return dict(
        probability_of_improvement=poi,
        mean_diff=sum(diffs) / len(diffs),
        ci_low=_percentile(srt, 0.025),
        ci_high=_percentile(srt, 0.975),
        n_boot=n_boot,
        seed=seed,
    )


def performance_profile(
    scores_by_algorithm: dict[str, Iterable[Iterable[float]]],
    taus: Iterable[float] = (1.0, 1.05, 1.1, 1.25, 1.5, 2.0),
) -> dict[str, dict[float, float]]:
    """性能剖面：每个算法在 τ 下“达标任务占比”。

    每任务取各算法的 runs 中位数；最佳值 b_t=max_algo；算法 a 在 τ 达标若
    median_a(t) ≥ b_t/τ。分数须为正（功率类指标满足）；τ 越大越宽松。
    """
    algos = {}
    for name, scores in scores_by_algorithm.items():
        rows = _matrix(scores, name=f"scores[{name}]")
        if any(v <= 0 for r in rows for v in r):
            raise ValueError("performance_profile needs strictly positive scores (e.g. power in kW)")
        algos[name] = rows
    if not algos:
        raise ValueError("at least one algorithm is required")
    widths = {len(r[0]) for r in algos.values()}
    if len(widths) != 1:
        raise ValueError("all algorithms must share the same task count")
    n_tasks = widths.pop()

    def median(col):
        s = sorted(col)
        m = len(s)
        return s[m // 2] if m % 2 else 0.5 * (s[m // 2 - 1] + s[m // 2])

    medians = {
        name: [median([row[t] for row in rows]) for t in range(n_tasks)]
        for name, rows in algos.items()
    }
    best = [max(medians[name][t] for name in algos) for t in range(n_tasks)]
    out: dict[str, dict[float, float]] = {}
    for name in algos:
        prof = {}
        for tau in taus:
            tau = float(tau)
            if tau < 1.0:
                raise ValueError("taus must be >= 1")
            hits = sum(1 for t in range(n_tasks) if medians[name][t] >= best[t] / tau)
            prof[tau] = hits / n_tasks
        out[name] = prof
    return out
