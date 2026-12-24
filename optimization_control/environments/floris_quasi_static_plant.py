"""FLORIS 4.6.6 后端 Plant：把控制回路从 ``coupled_integration_mock`` 切到工程尾流模型。

对标 ifpen/wfcrl-env 的设计（Gymnasium/PettingZoo 接口 + FLORIS/FAST.Farm
可切换后端）：本模块给仓库自带的两套控制栈各提供一个 FLORIS 后端，接口
零改动、只换 plant——

- **PPO / 准静态栈**（``QuasiStaticWindFarmEnv``）：:class:`FlorisQuasiStaticPlant`
  实现既有 ``PlantModel`` 协议（``predict_steady`` → ``SteadyPlantOutput``）。
- **MADDPG / PINNAdapter 栈**（``maddpg_wind_farm.workflow.build_env``）：
  :func:`make_floris_predictor` 返回与 ``CoupledIntegrationPredictor`` 同槽位
  的 predictor（物理 12 特征 → ``[B,6]`` = P1,P2,P3,Ueff1,Ueff2,Ueff3），
  以 ``plant.kind: pinn`` + ``factory`` 方式注入，不改 workflow 一行代码。

口径与边界（证据卡 EVID-2026-014 逐条复算）：

- **版本锁死**：构造时断言 ``floris.__version__ == "4.6.6"``（全仓唯一版本，
  见根 ``requirements.txt``）；不一致直接抛错，防止 4.7 第二套数字混入。
- **GCH 口径**：``FlorisModel("defaults")`` = 4.6.6 默认（二级偏转开 = 论文
  口径的 GCH）；布局默认 3D = 378 m 三机一直线（ADR-2026-006）。
- **yaw 通道有效，pitch / 转速通道 FLORIS 不消费**：FLORIS 4.6.6 是稳态
  工程尾流模型，功率只由风速/风向/TI/偏航与功率-推力曲线决定；变桨与转速
  输入原样记录但不进模型（wfcrl-env 的 FLORIS 后端同样只支持有限通道）。
  ``model_kind`` 显式标注 ``yaw_only``，不许把该后端下的变桨/转速结论当真。
- **风向约定**：气象“来向”度数（270° = 自西向东），与
  ``docs/research/oracle/floris_baseline_3d_v1.csv`` 及 DOE 数据一致；
  偏航符号直接传 FLORIS ``yaw_angles``，与 ``mf_campaign.py`` 同一约定。
- **域旗标**：``in_domain`` / ``ood_score`` 沿用
  ``MockPlantParameters`` 的包络阈值（与 mock 同一套有效性语义），但功率
  完全由 FLORIS 计算——两者在同工况下的差距就是“只在 mock 上验证”的缺口。
- **依赖**：本模块 import 时只要 numpy（与 ``plant_model`` 相同）；FLORIS 只
  在构造时才需要。科研环境装根 ``requirements.txt`` 即可；与冻结的
  ``optimization_control/requirements.txt``（torch/gymnasium）是否合并环境
  属待评审决策，本模块不改任何冻结清单。
"""

from __future__ import annotations

import math
from typing import Mapping, Sequence

import numpy as np

from .mock_quasi_static_plant import MockPlantParameters
from .plant_model import (
    AppliedOperatingPoint,
    DisturbanceBatch,
    SteadyPlantOutput,
)

PINNED_FLORIS_VERSION = "4.6.6"
DEFAULT_LAYOUT_X = (0.0, 378.0, 756.0)
DEFAULT_LAYOUT_Y = (0.0, 0.0, 0.0)
MODEL_KIND = "floris_4.6.6_gch_quasi_static_yaw_only"


def _require_floris():
    """Import FLORIS and fail fast on any version but the pinned 4.6.6."""
    import floris

    if floris.__version__ != PINNED_FLORIS_VERSION:
        raise RuntimeError(
            f"本后端只允许 floris=={PINNED_FLORIS_VERSION}（全仓唯一锁定），"
            f"当前 {floris.__version__}。安装：pip install floris=={PINNED_FLORIS_VERSION}"
        )
    return floris


class _FlorisRunner:
    """单实例复用的 FLORIS 求解器：布局设一次，风况/偏航逐批 set+run。"""

    def __init__(
        self,
        layout_x: Sequence[float],
        layout_y: Sequence[float],
        floris_config: str = "defaults",
    ) -> None:
        x = tuple(float(v) for v in layout_x)
        y = tuple(float(v) for v in layout_y)
        if not x or len(x) != len(y):
            raise ValueError("layout_x and layout_y must be non-empty and equal length")
        if any(not math.isfinite(v) for v in x + y):
            raise ValueError("layout coordinates must be finite")
        floris = _require_floris()
        self.n_turbines = len(x)
        self._fm = floris.FlorisModel(floris_config)
        self._fm.set(layout_x=list(x), layout_y=list(y))

    def run(
        self,
        wind_speed_m_s: np.ndarray,
        wind_direction_deg: np.ndarray,
        turbulence_intensity: np.ndarray,
        yaw_deg: np.ndarray,
    ) -> tuple[np.ndarray, np.ndarray]:
        """一批准静态工况 → (功率 [B,N] W, 盘面平均风速 [B,N] m/s)。"""
        b = len(wind_speed_m_s)
        yaw = np.asarray(yaw_deg, dtype=float)
        if yaw.shape != (b, self.n_turbines):
            raise ValueError(
                f"yaw_deg must have shape {(b, self.n_turbines)}, got {yaw.shape}"
            )
        self._fm.set(
            wind_speeds=[float(v) for v in wind_speed_m_s],
            wind_directions=[float(v) for v in wind_direction_deg],
            turbulence_intensities=[float(v) for v in turbulence_intensity],
            yaw_angles=yaw,
        )
        self._fm.run()
        powers = np.asarray(self._fm.get_turbine_powers(), dtype=np.float64)
        effective = np.asarray(self._fm.turbine_average_velocities, dtype=np.float64)
        if powers.shape != (b, self.n_turbines) or effective.shape != (
            b,
            self.n_turbines,
        ):
            raise RuntimeError("FLORIS 返回了意外的功率/风速形状")
        if not np.all(np.isfinite(powers)):
            raise RuntimeError("FLORIS 功率含非有限值")
        return powers, effective


def _envelope_flags(
    parameters: MockPlantParameters,
    disturbance: DisturbanceBatch,
    applied: AppliedOperatingPoint,
) -> tuple[np.ndarray, np.ndarray]:
    """与 ``MockQuasiStaticPlant`` 同一套域旗标语义（阈值来自同一参数对象）。"""
    p = parameters
    batch = disturbance.batch_size
    wind = disturbance.ambient_wind_speed_m_s
    turbulence = disturbance.turbulence_intensity
    yaw = applied.applied_yaw_misalignment_rad
    pitch = applied.applied_collective_pitch_rad
    speed = applied.applied_rotor_speed_operating_point_rad_s

    valid_wind = (wind >= p.cut_in_wind_speed_m_s) & (
        wind <= p.cut_out_wind_speed_m_s
    )
    valid_turbulence = (turbulence >= 0.0) & (
        turbulence <= p.valid_turbulence_intensity_max
    )
    valid_yaw = np.all(np.abs(yaw) <= np.deg2rad(45.0), axis=1, keepdims=True)
    valid_pitch = np.all(
        (pitch >= 0.0) & (pitch <= np.deg2rad(30.0)), axis=1, keepdims=True
    )
    valid_speed = np.all((speed >= 0.1) & (speed <= 1.35), axis=1, keepdims=True)
    in_domain = (
        valid_wind & valid_turbulence & valid_yaw & valid_pitch & valid_speed
    ).astype(np.bool_)

    wind_ood = np.maximum(p.cut_in_wind_speed_m_s - wind, 0.0) / max(
        p.cut_in_wind_speed_m_s, 1e-6
    ) + np.maximum(wind - p.cut_out_wind_speed_m_s, 0.0) / max(
        p.cut_out_wind_speed_m_s, 1e-6
    )
    yaw_ood = np.maximum(np.abs(yaw) - np.deg2rad(45.0), 0.0) / np.deg2rad(45.0)
    pitch_ood = np.maximum(pitch - np.deg2rad(30.0), 0.0) / np.deg2rad(30.0)
    speed_ood = np.maximum(0.1 - speed, 0.0) / 0.1 + np.maximum(
        speed - 1.35, 0.0
    ) / 1.35
    ood_score = np.maximum.reduce(
        [
            wind_ood.max(axis=1, keepdims=True),
            yaw_ood.max(axis=1, keepdims=True),
            pitch_ood.max(axis=1, keepdims=True),
            speed_ood.max(axis=1, keepdims=True),
        ]
    ).astype(np.float32)
    if in_domain.shape != (batch, 1) or ood_score.shape != (batch, 1):
        raise RuntimeError("envelope flags must have shape [B,1]")
    return in_domain, ood_score


class FlorisQuasiStaticPlant:
    """PPO/准静态栈的 FLORIS 后端：实现与 mock 完全相同的 ``PlantModel`` 协议。

    与 :class:`MockQuasiStaticPlant` 可互换注入 ``QuasiStaticWindFarmEnv``
    （``load_quasi_static_env(..., plant=...)``），唯一代价是构造时需要安装
    floris==4.6.6。pitch / 转速通道透传进域旗标但不进 FLORIS 功率计算。
    """

    model_kind = MODEL_KIND

    def __init__(
        self,
        turbine_ids: tuple[str, ...] = ("T01", "T02", "T03"),
        layout_x: Sequence[float] = DEFAULT_LAYOUT_X,
        layout_y: Sequence[float] = DEFAULT_LAYOUT_Y,
        floris_config: str = "defaults",
        rated_power_w: float | Sequence[float] = 5_000_000.0,
        envelope: MockPlantParameters | None = None,
    ) -> None:
        ids = tuple(str(item) for item in turbine_ids)
        if not ids or len(set(ids)) != len(ids):
            raise ValueError("turbine_ids must be non-empty, unique and ordered")
        if len(layout_x) != len(ids):
            raise ValueError("layout length must match turbine_ids")
        rated = np.asarray(rated_power_w, dtype=np.float32)
        if rated.ndim == 0:
            rated = np.full(len(ids), float(rated), dtype=np.float32)
        if rated.shape != (len(ids),) or np.any(rated <= 0.0):
            raise ValueError("rated_power_w must be positive with shape [N]")
        self._turbine_ids = ids
        self._rated_power_w = rated.copy()
        self.envelope = envelope or MockPlantParameters()
        self._runner = _FlorisRunner(layout_x, layout_y, floris_config)

    @property
    def turbine_ids(self) -> tuple[str, ...]:
        return self._turbine_ids

    @property
    def rated_power_w(self) -> np.ndarray:
        return self._rated_power_w.copy()

    def predict_steady(
        self,
        disturbance: DisturbanceBatch,
        applied_operating_point: AppliedOperatingPoint,
    ) -> SteadyPlantOutput:
        if applied_operating_point.turbine_ids != self.turbine_ids:
            raise ValueError(
                "applied_operating_point.turbine_ids must exactly match plant order"
            )
        if disturbance.batch_size != applied_operating_point.batch_size:
            raise ValueError("disturbance and operating point batch sizes differ")

        ws = disturbance.ambient_wind_speed_m_s[:, 0].astype(np.float64)
        wd_deg = np.degrees(
            disturbance.ambient_wind_direction_rad[:, 0].astype(np.float64)
        )
        ti = disturbance.turbulence_intensity[:, 0].astype(np.float64)
        yaw_deg = np.degrees(
            applied_operating_point.applied_yaw_misalignment_rad.astype(np.float64)
        )

        powers_w, effective_ms = self._runner.run(ws, wd_deg, ti, yaw_deg)
        turbine_power = powers_w.astype(np.float32)
        farm_power = turbine_power.sum(axis=1, keepdims=True, dtype=np.float32)
        in_domain, ood_score = _envelope_flags(
            self.envelope, disturbance, applied_operating_point
        )
        return SteadyPlantOutput(
            turbine_ids=self.turbine_ids,
            floris_turbine_power_w=turbine_power,
            floris_farm_power_sum_w=farm_power,
            effective_wind_speed_m_s=effective_ms.astype(np.float32),
            in_domain=in_domain,
            ood_score=ood_score,
            model_kind=self.model_kind,
        )


class FlorisCoupledPredictor:
    """MADDPG/PINNAdapter 栈的 FLORIS predictor（与 mock predictor 同槽位）。

    输入：物理 12 特征 ``[ws, wd_rad, ti, γ1..3, β1..3, ω1..3]``（要求
    identity 归一化，由 ``PINNAdapter`` 侧保证）；输出 ``[B,6]`` =
    ``[P1, P2, P3, Ueff1, Ueff2, Ueff3]``，功率单位 W、盘面风速 m/s——
    与 ``CoupledIntegrationPredictor`` 的输出契约一致，因此
    ``maddpg_wind_farm.workflow.build_env`` 的 ``plant.kind: pinn`` 分支可
    直接注入（见 ``configs/floris_gch_466.yaml`` 草案）。

    FLORIS 只消费 ws / wd / ti / 偏航 γ；变桨 β 与转速 ω 原样接收但不进
    功率计算（``model_kind`` 已标注 yaw_only）。``expects_physical_default_inputs``
    与 ``spacing_m`` 属性供 workflow 的防误配检查使用。
    """

    expects_physical_default_inputs = True
    spacing_m = 378.0
    model_kind = MODEL_KIND

    def __init__(self, backend: Mapping | None = None) -> None:
        cfg = dict(backend or {})
        layout_x = tuple(cfg.get("layout_x", DEFAULT_LAYOUT_X))
        layout_y = tuple(cfg.get("layout_y", DEFAULT_LAYOUT_Y))
        floris_config = str(cfg.get("floris_config", "defaults"))
        if len(layout_x) == 3:
            # workflow 用 spacing_m 校验布局；一直线等距时取相邻间距。
            if abs((layout_x[1] - layout_x[0]) - (layout_x[2] - layout_x[1])) > 1e-6:
                raise ValueError("workflow spacing_m check requires equal spacing")
            self.spacing_m = float(layout_x[1] - layout_x[0])
        self._runner = _FlorisRunner(layout_x, layout_y, floris_config)
        self.backend_config = cfg

    def __call__(self, x: np.ndarray) -> np.ndarray:
        x = np.asarray(x, dtype=np.float64)
        if x.ndim != 2 or x.shape[1] != 12:
            raise ValueError("FLORIS predictor expects physical [B,12] features")
        if not np.all(np.isfinite(x)):
            raise ValueError("FLORIS predictor inputs must be finite")
        ws = x[:, 0]
        wd_rad = x[:, 1]
        ti = x[:, 2]
        yaw_deg = np.degrees(x[:, 3:6])
        # x[:, 6:9] 变桨、x[:, 9:12] 转速：FLORIS 4.6.6 不消费，见模块 docstring。
        powers_w, effective_ms = self._runner.run(
            ws, np.degrees(wd_rad), ti, yaw_deg
        )
        return np.concatenate([powers_w, effective_ms], axis=1)


def make_floris_predictor(backend: Mapping | None = None) -> FlorisCoupledPredictor:
    """``workflow.build_env`` 的 ``plant.factory`` 入口（module:factory 约定）。"""
    return FlorisCoupledPredictor(backend)
