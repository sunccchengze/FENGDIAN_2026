#!/usr/bin/env python3
"""py_wake 显式 TI 修复的单测（合成风机与布局，不读取任何数据文件）。

运行：python -m unittest -v test_pywake_explicit_ti.py   （需要 py-wake 与 h5py）
"""
import inspect
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    import pywake_explicit_ti as P
    from py_wake.deflection_models import JimenezWakeDeflection
    from py_wake.literature.gaussian_models import Bastankhah_PorteAgel_2014
    from py_wake.site import UniformSite
    _IMPORT_ERR = None
except Exception as exc:  # pragma: no cover - 环境缺依赖时跳过
    _IMPORT_ERR = exc

X = np.array([0.0, 500.0])   # 两台串列（沿风向 270°，即 x 轴方向）
Y = np.array([0.0, 0.0])
TI_LIST = (0.04, 0.10, 0.20)


@unittest.skipIf(_IMPORT_ERR is not None, f"py_wake 不可用：{_IMPORT_ERR}")
class ExplicitTITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.turb = P.synthetic_turbine()

    def _p(self, ti):
        return P.farm_power_explicit_ti(X, Y, 270.0, 9.0, ti, np.zeros(2), self.turb)

    def test_ti_argument_is_required(self):
        sig = inspect.signature(P.farm_power_explicit_ti)
        self.assertIs(sig.parameters["ti"].default, inspect._empty)

    def test_downstream_power_consumes_ti(self):
        p2 = [self._p(t)[1] for t in TI_LIST]
        self.assertGreater(p2[1] - p2[0], 1.0)  # >1 W 视为消费（与 verify_switches_and_ti.py 一致）
        self.assertGreater(p2[2] - p2[1], 1.0)

    def test_downstream_power_monotone_increasing_in_ti(self):
        # 高 TI → 尾流恢复更快 → 下游功率更高
        p2 = [self._p(t)[1] for t in TI_LIST]
        self.assertLess(p2[0], p2[1])
        self.assertLess(p2[1], p2[2])

    def test_upstream_turbine_unaffected_by_ti(self):
        p1 = [self._p(t)[0] for t in TI_LIST]
        self.assertAlmostEqual(p1[0], p1[1], places=6)
        self.assertAlmostEqual(p1[1], p1[2], places=6)

    def test_per_case_matches_scalar_calls(self):
        ti = np.array(TI_LIST)
        ws = np.full(3, 9.0)
        wd = np.full(3, 270.0)
        yaw = np.zeros((2, 3))
        grid = P.farm_power_per_case(X, Y, wd, ws, ti, yaw, self.turb)
        self.assertEqual(grid.shape, (3, 2))
        for k, t in enumerate(TI_LIST):
            np.testing.assert_allclose(grid[k], self._p(t), rtol=1e-12)

    def test_old_constant_k_path_ignores_ti(self):
        # 根因复现：原 pywake_wf() 的 BP2014 + 常数 k=0.04 路径下 P2 与 TI 无关
        p2 = []
        for t in TI_LIST:
            wf = Bastankhah_PorteAgel_2014(site=UniformSite(p_wd=[1.0], ti=t, ws=[9.0]),
                                           windTurbines=self.turb, k=0.04,
                                           deflectionModel=JimenezWakeDeflection())
            sim = wf(x=X, y=Y, wd=[270.0], ws=[9.0], yaw=np.zeros((2, 1)), tilt=np.zeros((2, 1)))
            p2.append(float(np.asarray(sim.Power.values).reshape(-1)[1]))
        self.assertAlmostEqual(p2[0], p2[1], places=3)
        self.assertAlmostEqual(p2[1], p2[2], places=3)


if __name__ == "__main__":
    unittest.main(verbosity=2)
