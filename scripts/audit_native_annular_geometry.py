#!/usr/bin/env python3
"""Check native cell/wall centres and volumes on the exact annular benchmark.

The independent reader is deliberately restricted to planar annular faces.
This verifies what the native fields mean before they are used on a helix.
"""
from __future__ import annotations
import argparse
import importlib
import json
import math
from pathlib import Path
import re
import subprocess
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]


def vector_boundary(text: str, patch: str) -> np.ndarray:
    block = re.search(r"\b" + re.escape(patch) + r"\s*\{([^{}]*)\}", text, re.S)
    if block is None:
        raise ValueError("Missing native vector boundary " + patch)
    values = re.search(r"value\s+nonuniform\s+List<vector>\s+(\d+)\s*\((.*?)\)\s*;",
                       block.group(1), re.S)
    if values is None:
        raise ValueError("Missing explicit native wall values " + patch)
    array = np.asarray([[float(x) for x in v.split()]
                        for v in re.findall(r"\(([^()]+)\)", values.group(2))])
    if array.shape != (int(values.group(1)), 3) or not np.all(np.isfinite(array)):
        raise ValueError("Malformed native wall vector values")
    return array


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--source-root", type=Path, default=ROOT)
    parser.add_argument("--project-directory", type=Path)
    parser.add_argument("--execute", action="store_true", help="Run native geometry writers before auditing their output")
    args = parser.parse_args()
    sys.path[:0] = [str(args.source_root.resolve() / "scripts"), str(args.source_root.resolve() / "src")]
    mrf = importlib.import_module("run_openfoam_mrf_annulus")
    foam = importlib.import_module("archimedefan.foam_io")
    loads = importlib.import_module("qualify_openfoam_forces")
    case = args.case.resolve()
    manifest = json.loads((case / "case_manifest.json").read_text())
    if manifest.get("model") != "MRF_annular_frame_verification_v1":
        raise ValueError("This independent planar-face audit is restricted to the annular benchmark")
    if args.execute:
        if args.project_directory is None:
            parser.error("--execute requires an explicit --project-directory")
        env = mrf.base.source_openfoam_environment(args.project_directory.resolve() / "etc/bashrc")
        for function in ("writeCellCentres", "writeCellVolumes"):
            with (case / ("log." + function)).open("w") as log:
                done = subprocess.run(["postProcess", "-func", function, "-latestTime"], cwd=case,
                                      env=env, stdout=log, stderr=subprocess.STDOUT, timeout=60)
            if done.returncode != 0:
                raise RuntimeError("Native geometry writer failed: " + function)
    folder = mrf.base.latest_time(case)
    native_c = mrf.base.read_vector_field(folder / "C")
    native_v = foam.read_internal_scalars(folder / "V", size=len(native_c))
    geometry = foam.read_polymesh_geometry(case)
    c_text, v_text = (folder / "C").read_text(), (folder / "V").read_text()
    dimensions_c = re.search(r"dimensions\s*\[([^]]+)\]", c_text).group(1).split()
    dimensions_v = re.search(r"dimensions\s*\[([^]]+)\]", v_text).group(1).split()
    if dimensions_c != ["0", "1", "0", "0", "0", "0", "0"] or dimensions_v != ["0", "3", "0", "0", "0", "0", "0"]:
        raise ValueError("Native geometry field dimensions are not SI length/volume")
    _, boundary = foam._foam_list(case / "constant/polyMesh/boundary")
    owner = foam._labels(case / "constant/polyMesh/owner")
    config = manifest["physical_config"]
    dtheta = math.radians(manifest["sector_angle_deg"]) / manifest["angular_cells"]
    walls = {}
    for patch, radius in (("inner", config["inner_radius_m"]), ("outer", config["outer_radius_m"])):
        native = vector_boundary(c_text, patch)
        independent = foam.read_patch_geometry(case, patch)
        block = foam._dictionary_block(boundary, patch)
        start = int(re.search(r"\bstartFace\s+(\d+)\s*;", block).group(1))
        size = int(re.search(r"\bnFaces\s+(\d+)\s*;", block).group(1))
        if native.shape != independent["centres"].shape or size != len(native):
            raise ValueError("Native wall values and executed patch addressing disagree")
        adjacent = native_c[owner[start:start + size]]
        expected_radius = radius * math.cos(dtheta / 2)
        walls[patch] = {
            "face_count": size,
            "native_C_vs_independent_Cf_max_distance_m": float(np.max(np.linalg.norm(native - independent["centres"], axis=1))),
            "native_C_vs_owner_cell_centre_min_distance_m": float(np.min(np.linalg.norm(native - adjacent, axis=1))),
            "expected_chord_face_radius_m": expected_radius,
            "native_C_radius_max_error_m": float(np.max(np.abs(np.hypot(native[:, 0], native[:, 1]) - expected_radius))),
            "native_C_z_max_error_m": float(np.max(np.abs(native[:, 2] - independent["centres"][:, 2]))),
        }
    exact_polygon_volume = .5 * manifest["angular_cells"] * math.sin(dtheta) * (
        config["outer_radius_m"]**2 - config["inner_radius_m"]**2) * config["length_m"]
    result = {
        "model": "native_annular_geometry_output_audit_v1", "case": str(case),
        "iteration": float(folder.name), "cell_count": len(native_c),
        "native_cell_centre_max_distance_m": float(np.max(np.linalg.norm(native_c - geometry["centres"], axis=1))),
        "native_cell_volume_max_relative_error": float(np.max(np.abs(native_v / geometry["volumes"] - 1))),
        "native_volume_sum_m3": float(np.sum(native_v)),
        "independent_signed_tetra_volume_sum_m3": float(np.sum(geometry["volumes"])),
        "exact_polygon_volume_m3": exact_polygon_volume,
        "native_total_volume_relative_error": abs(float(np.sum(native_v)) / exact_polygon_volume - 1),
        "walls": walls,
        "native_field_sha256": {name: loads.sha256(folder / name) for name in ("C", "V")},
        "source_sha256": {str(Path(__file__).resolve()): loads.sha256(Path(__file__)),
                          str(Path(foam.__file__).resolve()): loads.sha256(Path(foam.__file__))},
        "log_sha256": {name: loads.sha256(case / name) for name in ("log.writeCellCentres", "log.writeCellVolumes") if (case / name).exists()},
        "scope": "Planar annular benchmark only; native wall values directly distinguished from owner-cell centres",
        "not_rotor_performance_or_safety_evidence": True,
    }
    passed = (result["native_cell_centre_max_distance_m"] <= 1e-10 and
              result["native_cell_volume_max_relative_error"] <= 1e-8 and
              result["native_total_volume_relative_error"] <= 1e-10 and
              all(v["native_C_vs_independent_Cf_max_distance_m"] <= 1e-10 and
                  v["native_C_radius_max_error_m"] <= 1e-10 and
                  v["native_C_z_max_error_m"] <= 1e-10 and
                  v["native_C_vs_owner_cell_centre_min_distance_m"] > 1e-9 for v in walls.values()))
    result["boundary_values_are_face_centres_verified"] = passed
    result["status"] = "executed_native_geometry_audit_pass" if passed else "executed_criteria_not_met"
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    print(json.dumps(result, indent=2, allow_nan=False))
    return int(not passed)


if __name__ == "__main__":
    raise SystemExit(main())
