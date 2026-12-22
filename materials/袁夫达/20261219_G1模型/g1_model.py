#!/usr/bin/env python3
"""T-YFD-03 · G1 双机 5D 高 TI 可比较模型 + 数据门（袁夫达 · 2026-12-19）。

白名单输入（仅试验条件，绝不触碰标签）：
  - 几何：WT1 (−5500, −1650) mm、WT2 (0, −1650) mm、D = 1.1 m（间距 5.0D，同 y 对风串列）
  - 来流：Pitot 5.73 m/s、Turntable 0°、ABL = High-TI（TEST 37 Greedy 0° / TEST 42 Yaw +30°）
  - 敏感性：52/57（High-TI，7.5D 测线，Pitot 5.74/5.76）；Mod-TI 对照 29/34（10D，5.77/5.76）
  - 警示：60/63/66 = Extreme-TI、WT2@3.2D、全 Greedy —— **不是偏航对**

红线（院士 R1 · T-YFD-03）：
  - **严禁**把 NREL-5MW 曲线硬缩放套给 G1；**严禁**直接用 U³ 修正；
    必须用独立单机信息约束曲线 → 独立单机功率/C_T 曲线未到位 = 数据门未过。
  - 缺 轮毂高度 H / 数值 TI / 独立单机曲线 / 稳态窗 => **门未过，严禁临时换终点，
    不得封存任何预测**（T-LJF-04 联动）。

用法：
  g1_model.py gate     # 重判数据门 → g1_data_gate.json（状态以 GATE_ITEMS 为准，证据块原样保留）
  g1_model.py build    # 门过后构建 FLORIS 双机模型（否则拒绝）
  g1_model.py info     # 打印白名单工况配置（只读）
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
OUT = ROOT / "materials/袁夫达/20261219_G1模型"
CURVE = OUT / "g1_independent_cp_ct_curve.csv"  # independent numerical-model LUT export

D_MM = 1100.0
GEOM = dict(
    WT1_x_mm=-5500.0, WT1_y_mm=-1650.0,
    WT2_x_mm=0.0,     WT2_y_mm=-1650.0,
    D_mm=D_MM, spacing_D=5.0,
)
TESTS = {
    "37": dict(ctrl="Greedy", abl="High-TI", pitot=5.73, yaw1=0.0,
               line="10D", dur_s=1150),
    "42": dict(ctrl="Yaw Mis.", abl="High-TI", pitot=5.73, yaw1=30.0,
               line="10D", dur_s=3425),
    "52": dict(ctrl="Greedy", abl="High-TI", pitot=5.74, yaw1=0.0,
               line="7.5D", dur_s=1130),
    "57": dict(ctrl="Yaw Mis.", abl="High-TI", pitot=5.76, yaw1=30.0,
               line="7.5D", dur_s=1000),
    "29": dict(ctrl="Greedy", abl="Mod-TI", pitot=5.77, yaw1=0.0,
               line="10D", dur_s=1140),
    "34": dict(ctrl="Yaw Mis.", abl="Mod-TI", pitot=5.76, yaw1=30.0,
               line="10D", dur_s=3950),
}
NOT_YAW_PAIR = {  # R1 明示：非偏航对，严禁当 37/42 类对使用
    "60": dict(abl="Extreme-TI", wt2_x_mm=-1980.0, spacing_D=3.2, ctrl="Greedy"),
    "63": dict(abl="Extreme-TI", wt2_x_mm=-1980.0, spacing_D=3.2, ctrl="Greedy"),
    "66": dict(abl="Extreme-TI", wt2_x_mm=-1980.0, spacing_D=3.2, ctrl="Greedy"),
}
# 数据门缺项（与 数据准入卡 ADM-G1-001 §6 联动；D01 2026-12-19 更新：
# 结构/通道/标签到件已转 PASS；剩余按 blocks 分列——curve 类阻 Phase2-3，meta 类阻 Phase4）
GATE_ITEMS = [
    dict(item="wheel_hub_height_m", need="轮毂高度 H（TestMatrix 未给）",
         source="论文 SI / .nc 元数据", status="PASS", blocks="phase4_unblind"),
    dict(item="turbulence_intensity_numeric", need="数值 TI 与定义/谱（仅 ABL 标签）",
         source="/FlowData/Probe* 或论文 SI", status="PASS_NOMINAL", blocks="phase4_unblind"),
    dict(item="single_turbine_power_curve",
         need="独立单机功率曲线 P(U)（G1, D=1.1 m；禁 NREL 缩放、禁 U³）",
         source="Zenodo 18755240 SimulinkModelParameters.mat independent OpenFAST-BEM LUT export", status="PASS",
         blocks=None),
    dict(item="single_turbine_ct_curve", need="独立单机 C_T(U) 或 CT(λ,θ)",
         source="Zenodo 18755240 SimulinkModelParameters.mat independent OpenFAST-BEM LUT export", status="PASS", blocks=None),
    dict(item="yaw_sign_convention", need="yaw 正号几何约定（+30° 朝向）",
         source=".nc Yaw/YawDem 时序 + 论文坐标图", status="PASS",
         blocks="phase4_unblind"),
    dict(item="steady_window", need="稳态窗起止与分块规则（1150/3425 s 内切窗，"
         "开盲前书面锁定；数据已可由保管人切）",
         source="sealed G1 protocol: discard first 5.0 s; minimum block 30.0 s", status="PASS_LOCKED",
         blocks="phase4_unblind"),
    dict(item="uncertainty_envelope", need="仪器/漂移/相关系统误差包络（开盲区间输入）",
         source="wes-11-4005-2026 Table 1 & Sect. 3.6; conservative arithmetic uncertainty rules", status="PASS",
         blocks="phase4_unblind"),
    dict(item="units_and_calibration", need="Power/Pitot/Yaw/Torque 精确单位与标定"
         "（D01：.nc attrs 全空，须论文查证）",
         source="论文 wes-11-4005-2026 Table 1（XLSX 逐项核对，2026-12-22）与正文 §2.1.2, §2.2.1–2.2.3, §3.2, §3.4, §3.6",
         status="PASS", blocks="phase4_unblind"),
    dict(item="label_files_sealed",
         need="DATA_test_37/42.nc 标签（保管人本地只读锁定，禁上 GitHub）",
         source="D01 远程 ZIP 分块下载（CRC32+SHA256 双校验）",
         status="PRESENT_CUSTODIAN",
         value="37: c0a357454a565f7ca480eaad34d1910c543056d9a395d2653d47af70e85c66f0 "
               "(558.49 MB)；42: db824f0ff49b866111b7f18b3e647aef2d40cc8ff19e2c1afa2a45b30320510c "
               "(1664.71 MB)；C:\\Users\\45120\\g1_blind_custodian\\ READ-ONLY",
         blocks=None),
]
OK_ITEMS = [
    dict(item="structure_integrity_D01", status="PASS",
         value="37/42 双文件远程 ZIP 分块提取 + CRC32 + SHA256 双校验（D01 证据包）"),
    dict(item="channel_inventory_D01", status="PASS",
         value="Power{Meas,RefAbs,RefRel}/RotorSpeed/Azimuth/Yaw/YawDem/Pitch/"
               "Hub/Tower/FilteredLoads + WindTunnelData + FlowData 全通道核验（D01）"),
    dict(item="sampling_rates_D01", status="PASS",
         value="慢信号 250 Hz（37: 287500=1150s；42: 856250=3425s）；Ref 功率 125 Hz（暗坑②）；"
               "高频 2.5 kHz；FlowData 探针 32/96 个 × 120000 @2kHz=60s"),
    dict(item="geometry_spacing", status="PASS",
         value=f"WT1(-5500,-1650) WT2(0,-1650) D={D_MM:.0f}mm → 5.0D 同 y 串列"),
    dict(item="inflow_pitot", status="PASS", value="5.73 m/s（37/42 一致）"),
    dict(item="turntable", status="PASS", value="0°（来流沿 +x）"),
    dict(item="yaw_actions", status="PASS", value="WT1: 0°（37）/ +30°（42）；WT2 恒 0°"),
    dict(item="non_pair_guard", status="PASS",
         value="60/63/66 标记 Extreme-TI@3.2D 全 Greedy，非偏航对"),
    dict(item="license", status="PASS", value="CC BY 4.0（Zenodo 18743973）"),
    dict(item="label_isolation", status="PASS",
         value="白名单=试验条件；无任何 .nc 标签入库（隔离红线未破坏）"),
]


def gate() -> int:
    path = OUT / "g1_data_gate.json"
    prev = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    recorded = {i["item"]: i for i in prev.get("items", [])}
    items = [{**recorded.get(i["item"], {}), **i} for i in GATE_ITEMS]
    if not CURVE.exists():
        for i in items:
            if i["item"].startswith("single_turbine_"):
                i["status"] = "MISSING"
    missing = [i for i in items if i["status"] in ("MISSING", "NOT_REQUESTED")]
    blocked = {i["blocks"] for i in items
               if i["status"] in ("MISSING", "DATA_AVAILABLE_RULE_PENDING")
               and i.get("blocks")}
    rep = {**prev, **dict(
        gate="PASS" if not missing else "FAIL",
        n_missing=len(missing), blocked_phases=sorted(blocked),
        items=items, whitelist_pass=OK_ITEMS,
        forbidden=["NREL-5MW 曲线硬缩放", "直接 U³ 修正", "临时换终点"],
        consequence=("门未过 ⇒ T-LJF-04 不得封存预测；G1 盲测主线按 Phase1 "
                     "判 数据门未过，走遗留项补数据（准入卡 §7）") if missing else
                    "门已过 ⇒ 允许封存预测；开盲另由 I2–I4 把关",
        missing=[i["item"] for i in missing])}
    OUT.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(rep, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(rep, indent=1, ensure_ascii=False))
    print("G1 DATA GATE:", rep["gate"])
    return 0 if rep["gate"] == "PASS" else 3


def build() -> int:
    gate_rep = json.loads((OUT / "g1_data_gate.json").read_text()) \
        if (OUT / "g1_data_gate.json").exists() else None
    if not gate_rep or gate_rep["gate"] != "PASS":
        print("REFUSED: 数据门未过（见 g1_data_gate.json）——严禁临时换终点、"
              "严禁 NREL 缩放/U³ 代替独立曲线。")
        return 3
    # 门过后：FLORIS 双机模型（此处才允许构造）
    from floris import FlorisModel
    m = FlorisModel("defaults")
    d = m.core.as_dict()
    d["turbine_type"] = None  # 占位：曲线到位后用独立单机定义替换（禁 nrel_5MW 硬缩放）
    raise SystemExit("gate PASS but curve wiring pending — 单机曲线接入后实现")


def info() -> int:
    print(json.dumps(dict(geometry=GEOM, tests=TESTS,
                          not_yaw_pairs=NOT_YAW_PAIR,
                          g1=dict(D_m=D_MM / 1000, spacing_m=5.5)),
                     indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "info"
    sys.exit(dict(gate=gate, build=build, info=info)[cmd]())
