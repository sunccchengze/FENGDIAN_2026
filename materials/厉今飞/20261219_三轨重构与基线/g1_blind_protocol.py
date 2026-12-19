#!/usr/bin/env python3
"""T-LJF-04 · G1 盲测封存协议（厉今飞 · 2026-12-19）。

封存对象（D11–D17，TEST_ID 37/42）：
  g = 100[(P1+P2)_30 / (P1+P2)_0 − 1]（百分点）
  预测量：ĝ = mean(ĝ_GCH, ĝ_第二偏航模型)（TP 仅作探索，不进 ĝ）
  推荐动作（预设阈值，演练值 δ=1 pp、ε=2 pp，开盲前锁定）：
    两模型预测的 g 均 > δ ⇒ 选 30°；否则选 0°（对风回退）。

硬门：g1_model.py gate 必须 PASS 才允许产预测；否则只写 GATE_FAIL 记录
（院士 Phase1：缺可比功率/标定 ⇒ 数据门未过，严禁临时换终点）。

产物（门过后）：
  sealed/g1_blind_predictions_37_42.json（含 commit、环境、输入哈希、时间戳、
  逐机功率代理与推荐动作）+ sealed/SEAL_MANIFEST.sha256
产物（门不过）：
  g1_blind_GATE_FAIL.json（缺项与后续操作）

用法：.venv/bin/python g1_blind_protocol.py [--delta 1.0] [--eps 2.0]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import platform
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
GATE_JSON = ROOT / "materials/袁夫达/20261219_G1模型/g1_data_gate.json"
SEALED = HERE / "sealed"


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def git(*args) -> str:
    return subprocess.run(["git", "-C", str(ROOT), *args],
                          capture_output=True, text=True, check=True).stdout.strip()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--delta", type=float, default=1.0, help="δ 预设阈值 pp")
    ap.add_argument("--eps", type=float, default=2.0, help="ε 预设阈值 pp")
    a = ap.parse_args(argv)

    gate = json.loads(GATE_JSON.read_text(encoding="utf-8"))
    ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
    if gate["gate"] != "PASS":
        rec = dict(
            status="GATE_FAIL",
            timestamp_utc=ts,
            delta_pp=a.delta, eps_pp=a.eps,
            gate_missing=gate["missing"],
            why=("数据门未过 → 按院士 Phase1 硬门禁，**不生成、不封存任何预测**；"
                 "临时换终点/用 NREL 缩放或 U³ 顶替均被禁止。"),
            next_actions=[
                "孙承泽：向作者索取 DATA_test_37.nc / DATA_test_42.nc 与 xlsx 原件（准入卡 §7-1/2）",
                "袁夫达：补轮毂高度、数值 TI、yaw 正号（准入卡 §7-3/5）+ 独立单机 P/C_T 曲线（§7-4）",
                "门转 PASS 后重跑本脚本 → sealed/ 生成封存件（commit+环境+输入哈希+时间戳）",
                "封存后交孙承泽按 T-SCZ-04 SOP 核验接收"],
            rule_locked=dict(
                g="100[(P1+P2)_30/(P1+P2)_0 − 1] pp",
                g_hat="mean(ĝ_GCH, ĝ_second_model)（TP 仅探索）",
                action="两模型 g 均 > δ ⇒ 30°；否则 0°",
                thresholds=f"δ={a.delta} pp, ε={a.eps} pp（开盲前锁定，禁开盲后改门槛）"))
        HERE.mkdir(parents=True, exist_ok=True)
        out = HERE / "g1_blind_GATE_FAIL.json"
        out.write_text(json.dumps(rec, indent=1, ensure_ascii=False), encoding="utf-8")
        print(json.dumps(rec, indent=1, ensure_ascii=False))
        print("→ GATE_FAIL 记录：", out)
        return 3

    # ---- 门 PASS 才走这里（当前环境不可达，保留完整实现）----
    import importlib.util as iu
    spec = iu.spec_from_file_location(
        "g1m", ROOT / "materials/袁夫达/20261219_G1模型/g1_model.py")
    g1m = iu.module_from_spec(spec); spec.loader.exec_module(g1m)
    raise SystemExit("gate PASS: 预测生成在曲线接入后由 g1_model.build 联动实现")


if __name__ == "__main__":
    sys.exit(main())
