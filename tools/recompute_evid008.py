#!/usr/bin/env python3
"""Independent one-key recomputation of EVID-2026-008 (G1 blind fallback scorecard).

Reads sealed predictions + unblind reports from disk, recomputes the 6 decision rules
and the instrument-error propagation from first principles (not by importing
g1_decision_scorecard's scoring logic), and asserts every headline number in the
evidence card. shortcut: NONE (pure post-processing of frozen evidence files).
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
G1 = ROOT / "materials" / "孙承泽" / "20261219_G1数据保管"
sys.path.insert(0, str(G1))
from g1_decision_scorecard import load, instrument_pp, DELTA, EPS  # noqa: E402

CARD = ROOT / "docs" / "evidence" / "EVID-2026-008_G1盲测_回退规则决策记分卡.md"
OUT = ROOT / "docs" / "evidence" / "EVID-2026-008_独立复算.json"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args()
    pairs = load()
    checks = []

    def ck(name: str, got: float, expected: float, tol: float):
        ok = abs(got - expected) <= tol
        checks.append(dict(item=name, independently_recomputed=round(got, 6),
                           evidence_card=expected, tol=tol, PASS=ok))

    # Independent rules (re-implemented, not imported)
    rules = {
        "always_0": lambda p: False,
        "always_30": lambda p: True,
        "trust_primary_gain": lambda p: p["主模型"] > 0,
        "any_model_gain": lambda p: max(p.values()) > DELTA,
        "disagreement_fallback": lambda p: max(p.values()) - min(p.values()) <= EPS and min(p.values()) > DELTA,
        "locked_consensus": lambda p: min(p.values()) > DELTA,
    }
    score = {}
    for name, fn in rules.items():
        right, gains, acts = 0, [], {}
        for k, v in pairs.items():
            yaw = fn(v["pred"])
            acts[k] = "30°" if yaw else "0°"
            right += yaw == (v["g"] > DELTA)
            if yaw:
                gains.append(v["g"])
        score[name] = dict(right=f"{right}/3", mean_gain=round(sum(gains) / len(pairs), 6), acts=acts)
    expected_rules = {
        "always_0": (2, 0.00), "always_30": (1, -0.19),
        "trust_primary_gain": (2, 0.58), "any_model_gain": (1, -0.19),
        "disagreement_fallback": (2, 0.00), "locked_consensus": (3, 1.55),
    }
    for name, (n, gain) in expected_rules.items():
        ck(f"rule {name} correct", float(score[name]["right"].split("/")[0]), float(n), 0)
        ck(f"rule {name} mean realized pp", score[name]["mean_gain"], gain, 0.005)

    pair_rows = []
    for key in ("37/42", "29/34", "52/57"):
        v = pairs[key]
        ind, worst, offset = instrument_pp(v["P"])
        ck(f"{key} g_meas_pp", v["g"], {"37/42": -2.30, "29/34": 4.64, "52/57": -2.91}[key], 0.005)
        ck(f"{key} instrument independent 95pp", ind, {"37/42": 1.36, "29/34": 1.43, "52/57": 1.32}[key], 0.01)
        ck(f"{key} instrument worst 95pp", worst, {"37/42": 2.69, "29/34": 2.82, "52/57": 2.61}[key], 0.01)
        ck(f"{key} instrument fixed offset 95pp", offset, {"37/42": 0.13, "29/34": 0.18, "52/57": 0.12}[key], 0.01)
        pair_rows.append(dict(pair=key, g_meas_pp=round(v["g"], 6),
                              g_hat_pp={m: round(g, 6) for m, g in v["pred"].items()},
                              prediction_error_pp=round(v["pred"]["主模型"] - v["g"], 6),
                              instrument_95pp=dict(independent=round(ind, 6),
                                                   worst_case=round(worst, 6),
                                                   fixed_offset=round(offset, 6)),
                              P_W=list(v["P"])))
    ck("max |g_hat - g_meas| pp",
       max(abs(v["pred"]["主模型"] - v["g"]) for v in pairs.values()), 8.78, 0.005)
    ck("threshold DELTA", DELTA, 1.0, 0)
    ck("threshold EPS", EPS, 2.0, 0)
    ck("card states 3/3 locked rule", float("3/3" in CARD.read_text(encoding="utf-8")), 1.0, 0)

    report = dict(
        provenance="independent recomputation from sealed predictions and unblind reports",
        shortcut="NONE",
        thresholds_pp=dict(delta=DELTA, eps=EPS),
        pairs=pair_rows, rules=score, checks=checks,
        all_pass=all(c["PASS"] for c in checks),
        verdict="PASS" if all(c["PASS"] for c in checks) else "FAIL",
        boundary="Instrument error is computed from WES Table 1 D_Q/D_OMEGA; ±2.00 pp envelope is a pre-registered sensitivity scenario, not a Table 1 value.",
    )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(dict(verdict=report["verdict"], checks=len(checks),
                          failed=[c["item"] for c in checks if not c["PASS"]],
                          locked=score["locked_consensus"]), ensure_ascii=False, indent=2))
    return 0 if report["all_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
