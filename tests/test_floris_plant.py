"""FLORIS 后端 Plant（optimization_control/environments/floris_quasi_static_plant.py）。

本文件的测试代码本身只用标准库；被测模块需要 numpy，oracle 回归与冒烟还需要
floris/gymnasium/pyyaml——CI 的裸 Python 环境没有这些依赖，整类跳过（skip），
本地/科研环境（根 requirements.txt + gymnasium）则全部实跑。
"""

import csv
import importlib
import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ORACLE_CSV = ROOT / "docs" / "research" / "oracle" / "floris_baseline_3d_v1.csv"
V0_YAML = ROOT / "optimization_control" / "ppo_single_turbine" / "configs" / "quasi_static_v0.yaml"
FLORIS_CFG = ROOT / "optimization_control" / "maddpg_wind_farm" / "configs" / "floris_gch_466.yaml"

REQUIRED = ("numpy", "floris", "gymnasium", "yaml")
HAS_STACK = all(importlib.util.find_spec(name) for name in REQUIRED)


def disturbance(mod, ws, wd_deg, ti):
    import numpy as np

    return mod.DisturbanceBatch(
        ambient_wind_speed_m_s=np.array([[ws]], dtype=np.float32),
        ambient_wind_direction_rad=np.array([[np.deg2rad(wd_deg)]], dtype=np.float32),
        turbulence_intensity=np.array([[ti]], dtype=np.float32),
    )


def operating(mod, yaw_deg, pitch_rad=(0.0, 0.0, 0.0), speed=(0.977879,) * 3,
              ids=("T01", "T02", "T03")):
    import numpy as np

    return mod.AppliedOperatingPoint(
        turbine_ids=ids,
        applied_yaw_misalignment_rad=np.array([np.deg2rad(yaw_deg)], dtype=np.float32),
        applied_collective_pitch_rad=np.array([pitch_rad], dtype=np.float32),
        applied_rotor_speed_operating_point_rad_s=np.array([speed], dtype=np.float32),
    )


@unittest.skipUnless(HAS_STACK, "需要 numpy+floris+gymnasium+pyyaml（CI 裸环境跳过）")
class FlorisPlantBackend(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.env = importlib.import_module("optimization_control.environments")
        cls.plant_mod = importlib.import_module(
            "optimization_control.environments.floris_quasi_static_plant"
        )
        cls.plant = cls.plant_mod.FlorisQuasiStaticPlant()
        cls.mock = cls.env.MockQuasiStaticPlant(turbine_ids=("T01", "T02", "T03"))
        with ORACLE_CSV.open(encoding="utf-8") as fh:
            cls.oracle_rows = list(csv.DictReader(fh))

    def test_floris_version_is_pinned_at_constructor(self):
        import floris

        original = floris.__version__
        try:
            floris.__version__ = "4.7.0"
            with self.assertRaises(RuntimeError):
                self.plant_mod.FlorisQuasiStaticPlant()
        finally:
            floris.__version__ = original

    def test_oracle_regression_five_wind_speeds(self):
        """适配器必须复现仓内权威基线 CSV（4.6.6 GCH，3D=378 m）。"""
        import numpy as np

        max_diff = 0.0
        for row in self.oracle_rows:
            out = self.plant.predict_steady(
                disturbance(self.plant_mod, float(row["wind_speed_m_s"]),
                            float(row["wind_direction_deg"]),
                            float(row["turbulence_intensity"])),
                operating(self.plant_mod, (0.0, 0.0, 0.0)),
            )
            got = out.floris_turbine_power_w[0] / 1e3
            want = np.array([float(row["P1_kW"]), float(row["P2_kW"]), float(row["P3_kW"])])
            max_diff = max(max_diff, float(np.max(np.abs(got - want))))
        self.assertLessEqual(max_diff, 0.011)

    def test_model_kind_announces_yaw_only_boundary(self):
        self.assertIn("yaw_only", self.plant.model_kind)
        self.assertIn("4.6.6", self.plant.model_kind)

    def test_envelope_flags_match_mock_semantics(self):
        """同输入下域旗标必须与 mock 完全一致（同一套有效性语义）。"""
        import numpy as np

        for ws, yaw, pitch, speed in (
            (9.0, (0.0, 0.0, 0.0), (0.0, 0.0, 0.0), (0.977879,) * 3),
            (1.5, (0.0, 0.0, 0.0), (0.0, 0.0, 0.0), (0.977879,) * 3),
            (9.0, (60.0, 0.0, 0.0), (0.0, 0.0, 0.0), (0.977879,) * 3),
            (9.0, (0.0, 0.0, 0.0), (0.6, 0.0, 0.0), (0.977879,) * 3),
            (9.0, (0.0, 0.0, 0.0), (0.0, 0.0, 0.0), (1.5, 1.5, 1.5)),
        ):
            d = disturbance(self.plant_mod, ws, 270.0, 0.08)
            op = operating(self.plant_mod, yaw, pitch, speed)
            floris_out = self.plant.predict_steady(d, op)
            mock_out = self.mock.predict_steady(d, op)
            np.testing.assert_array_equal(floris_out.in_domain, mock_out.in_domain)
            np.testing.assert_allclose(floris_out.ood_score, mock_out.ood_score,
                                       rtol=0, atol=1e-7)

    def test_out_of_domain_condition_is_flagged(self):
        out = self.plant.predict_steady(
            disturbance(self.plant_mod, 1.5, 270.0, 0.08),
            operating(self.plant_mod, (0.0, 0.0, 0.0)),
        )
        self.assertFalse(bool(out.in_domain[0, 0]))
        self.assertGreater(float(out.ood_score[0, 0]), 0.0)

    def test_maddpg_stack_predictor_matches_plant_exactly(self):
        """PINNAdapter(make_floris_predictor) 与 PlantModel 同工况必须同数。"""
        import numpy as np
        import yaml

        cfg = yaml.safe_load(FLORIS_CFG.read_text(encoding="utf-8"))["plant"]
        pinn = importlib.import_module("optimization_control.environments.pinn_adapter")
        predictor = self.plant_mod.make_floris_predictor(cfg.get("backend"))
        wrapped = pinn.PINNAdapter(
            predictor,
            features=tuple(cfg["features"]),
            turbine_ids=tuple(cfg["turbine_ids"]),
            rated_power_w=tuple(cfg["rated_power_w"]),
            bounds=cfg["bounds"],
            source=cfg["source"],
            power_semantics=cfg["power_semantics"],
        )
        self.assertTrue(predictor.expects_physical_default_inputs)
        self.assertAlmostEqual(predictor.spacing_m, 378.0)
        d = disturbance(self.plant_mod, 9.0, 270.0, 0.10)
        op = operating(self.plant_mod, (-30.0, 0.0, 0.0))
        a = self.plant.predict_steady(d, op)
        b = wrapped.predict_steady(d, op)
        np.testing.assert_array_equal(a.floris_turbine_power_w,
                                      b.floris_turbine_power_w)
        np.testing.assert_array_equal(a.effective_wind_speed_m_s,
                                      b.effective_wind_speed_m_s)

    def test_floris_config_yaml_passes_workflow_contract(self):
        """floris_gch_466.yaml 必须满足 workflow.build_env pinn 分支的防误配约束。"""
        import yaml

        doc = yaml.safe_load(FLORIS_CFG.read_text(encoding="utf-8"))
        self.assertEqual(doc["schema_version"], 1)
        self.assertEqual(doc["seed"], 42)
        p = doc["plant"]
        self.assertEqual(p["kind"], "pinn")
        self.assertEqual(
            p["factory"],
            "optimization_control.environments.floris_quasi_static_plant:make_floris_predictor",
        )
        self.assertTrue(p.get("model_version"))
        self.assertGreater(float(p["layout"]["spacing_m"]), 0.0)
        self.assertEqual(
            tuple(p["features"]),
            ("ambient_wind_speed_m_s", "ambient_wind_direction_rad", "turbulence_intensity")
            + tuple(f"{name}_{i}" for name in ("gamma", "beta", "omega") for i in (1, 2, 3)),
        )
        self.assertEqual(p["source"], "floris_4.6.6_gch_defaults")
        self.assertNotEqual(p["source"], "coupled_integration_mock")

    def test_quasi_static_env_runs_ten_steps_on_floris_plant(self):
        """PPO 栈注入冒烟：10 步零动作，观测与奖励全部有限。"""
        import numpy as np

        from optimization_control.environments.quasi_static_wind_farm_env import (
            load_quasi_static_env,
        )

        single = self.plant_mod.FlorisQuasiStaticPlant(
            turbine_ids=("T01",), layout_x=(0.0,), layout_y=(0.0,)
        )
        env = load_quasi_static_env(V0_YAML, plant=single)
        obs, info = env.reset(seed=0)
        action = np.zeros(env.action_space.shape, dtype=np.float64)
        for _ in range(10):
            obs, reward, terminated, truncated, info = env.step(action)
            self.assertTrue(np.isfinite(obs).all())
            self.assertTrue(np.isfinite(reward))
        self.assertIn("yaw_only", info["model_kind"])
        self.assertGreater(float(info["farm_power_w"]), 0.0)


if __name__ == "__main__":
    unittest.main()
