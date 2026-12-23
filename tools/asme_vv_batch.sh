#!/usr/bin/env bash
# ASME V&V 7-case one-click start / checkpoint resume / auto-accept (Linux workstation).
# Zero repository modification. Set FLUENT_EXE and ASME_VV_OUT as needed.
set -euo pipefail
cd "$(dirname "$0")/.."
export ASME_VV_OUT="${ASME_VV_OUT:-$PWD/materials/田铭雨/20261222_VV拆解/run}"
echo "[1/3] Starting or resuming 7-case ASME V&V batch: $ASME_VV_OUT"
python3 tools/asme_vv_batch.py --root "$ASME_VV_OUT" --resume
echo "[2/3] Running independent acceptance"
python3 tools/asme_vv_batch.py --root "$ASME_VV_OUT" --accept
echo "[3/3] DONE. Deliverables: $ASME_VV_OUT/acceptance.json and gci_three_grids.csv"
