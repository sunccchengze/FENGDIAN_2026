#!/usr/bin/env bash
set -euo pipefail
# 工作站一键断点续跑 ASME V&V 20 协议 v2（7 次 Fluent 算例）
# 用法：bash run_vv_pipeline.sh /path/to/meshes_3d_v2 /path/to/vv_runs_v2 [THREADS] [FLUENT_BIN]
MESH_DIR="${1:-./meshes_3d_v2}"
WORK_DIR="${2:-./vv_runs_v2}"
THREADS="${3:-32}"
FLUENT_BIN="${4:-fluent}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
python3 "${SCRIPT_DIR}/run_vv_pipeline.py" \
  --fluent "${FLUENT_BIN}" \
  --mesh-dir "${MESH_DIR}" \
  --work-dir "${WORK_DIR}" \
  --threads "${THREADS}"
