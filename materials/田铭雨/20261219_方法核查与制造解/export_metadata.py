#!/usr/bin/env python3
"""T-TMY-03 · 导出元数据（田铭雨 · 2026-12-19）：单位、采样、相关长度、掩码版本。

任何对外导出的 CSV/JSON 必须带 sidecar 元数据（或内嵌 `_meta` 字段）：
  units        各列单位
  sampling     采样方式/网格/点数（点采样、面积权重、圆盘中点法…）
  corr_length  相关系数/积分尺度估计所用长度与方法
  mask_version QC 掩码规格版本（qc_masks_spec.json 的哈希）
  provenance   生成脚本 + git commit + 时间戳 + 输入哈希

先在测试用例上跑通：用制造场（manufactured_tests 的线性场）导出 CSV+sidecar，
验证元数据齐全 → export_demo_meta.json = PASS。

用法：.venv/bin/python export_metadata.py
"""
from __future__ import annotations

import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SPEC = HERE / "qc_masks_spec.json"


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def git(*args) -> str:
    try:
        return subprocess.run(["git", "-C", str(ROOT), *args],
                             capture_output=True, text=True,
                             check=True).stdout.strip()
    except Exception:
        return "n/a"


def stamp(path: Path, units: dict, sampling: dict, corr_length: dict,
          inputs: list[Path], cfd_export: dict | None = None) -> dict:
    """cfd_export（CFD 导出必填，T-TMY-03）：
    coordinate_frame 坐标系 / face_distance 面距 / normal 法向 /
    velocity_kind 绝对|相对 / cell_ids 单元编号 / region 区域 /
    area 面积 / missing_count 缺测数 /
    no_renormalize 「禁止删异常点再归一化冒充全盘」声明 /
    zones 叶片固体|轮毂|MRF 分区与诱导速度定义
    """
    meta = dict(
        units=units, sampling=sampling, corr_length=corr_length,
        cfd_export=cfd_export,
        mask_version=dict(file="qc_masks_spec.json",
                          sha256=sha256(SPEC) if SPEC.exists() else None),
        provenance=dict(
            generator=str(Path(__file__).name),
            git_commit=git("rev-parse", "HEAD"),
            timestamp_utc=datetime.now(timezone.utc).isoformat(timespec="seconds"),
            inputs={str(p): sha256(p) for p in inputs if p.exists()}),
    )
    sidecar = path.with_suffix(path.suffix + ".meta.json")
    sidecar.write_text(json.dumps(meta, indent=1, ensure_ascii=False),
                       encoding="utf-8")
    return meta


def main() -> int:
    # ---- 测试用例：制造线性场导出 ----
    a0, b1, c1 = 2.0, 3.5, -1.5
    rr = np.linspace(0, 1, 65)[:-1] + 1 / 128
    th = np.linspace(0, 2 * np.pi, 360, endpoint=False)
    RR, TT = np.meshgrid(rr, th, indexing="ij")
    x, y = RR.ravel() * np.cos(TT.ravel()), RR.ravel() * np.sin(TT.ravel())
    f = a0 + b1 * x + c1 * y
    csv_path = HERE / "export_demo.csv"
    with open(csv_path, "w") as fh:
        fh.write("x_m,y_m,F_mps\n")
        for xi, yi, fi in zip(x, y, f):
            fh.write(f"{xi:.6f},{yi:.6f},{fi:.6f}\n")

    meta = stamp(
        csv_path,
        units=dict(x_m="m", y_m="m", F_mps="m/s"),
        sampling=dict(method="polar midpoint grid (disk)",
                      n_points=int(len(f)), radius_m=1.0,
                      area_weight="r·dr·dθ（中点法）"),
        corr_length=dict(estimate=None,
                         method="N/A for deterministic manufactured field",
                         note="随机场导出时填 实测 F_int 与估计方法"),
        cfd_export=dict(
            coordinate_frame="笛卡尔，原点=风场中心，z 向上（制造场测试用例）",
            face_distance="n/a（测试用例无面距）",
            normal="+x（流向）",
            velocity_kind="绝对速度",
            cell_ids="测试用例无单元编号（真实导出必须携带）",
            region="fluid（测试用例）",
            area="π·1² = 3.14159 m²（解析）",
            missing_count=0,
            no_renormalize="已声明：不删除任何点、不做归一化冒充全盘",
            zones="叶片固体/轮毂/MRF 三分区 + 诱导速度定义：真实导出必须"
                  "单列（u_ind = u_绝对 − u_来流，分区边界随 zone 列）"),
        inputs=[SPEC, HERE / "manufactured_results.csv"])
    required = ["units", "sampling", "corr_length", "mask_version", "provenance",
                "cfd_export"]
    cfd_required = ["coordinate_frame", "face_distance", "normal", "velocity_kind",
                    "cell_ids", "region", "area", "missing_count",
                    "no_renormalize", "zones"]
    cfd_missing = [k for k in cfd_required
                   if not meta.get("cfd_export") or k not in meta["cfd_export"]]
    missing = [k for k in required if k not in meta or meta[k] is None]
    checks = dict(
        required_fields_present=not missing,
        mask_version_hashed=bool(meta["mask_version"]["sha256"]),
        git_commit=bool(meta["provenance"]["git_commit"]),
        inputs_hashed=bool(meta["provenance"]["inputs"]),
        timestamped=bool(meta["provenance"]["timestamp_utc"]),
    )
    checks["cfd_export_fields_present"] = not cfd_missing
    out = dict(PASS=all(checks.values()), checks=checks, missing=missing,
               cfd_missing=cfd_missing,
               sidecar=str(csv_path.name) + ".meta.json")
    (HERE / "export_demo_meta.json").write_text(
        json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(out, indent=1, ensure_ascii=False))
    return 0 if out["PASS"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
