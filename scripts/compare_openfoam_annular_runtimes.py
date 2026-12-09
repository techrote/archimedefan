#!/usr/bin/env python3
"""Compare saved annular fields across the original and maintained runtimes."""
from __future__ import annotations
import argparse
import importlib
import json
from pathlib import Path
import re
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]


def without_functions(text: str) -> str:
    match = re.search(r"\bfunctions\s*\{", text)
    if match is None:
        raise ValueError("Control dictionary has no functions block")
    depth, end = 1, match.end()
    while end < len(text) and depth:
        depth += (text[end] == "{") - (text[end] == "}")
        end += 1
    if depth:
        raise ValueError("Unclosed function-object dictionary")
    return " ".join((text[:match.start()] + "functions {}" + text[end:]).split())


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--original-case", type=Path, required=True)
    parser.add_argument("--maintained-case", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--source-root", type=Path, default=ROOT)
    args = parser.parse_args()
    sys.path[:0] = [str(args.source_root.resolve() / "scripts"), str(args.source_root.resolve() / "src")]
    mrf = importlib.import_module("run_openfoam_mrf_annulus")
    foam = importlib.import_module("archimedefan.foam_io")
    loads = importlib.import_module("qualify_openfoam_forces")
    original, maintained = args.original_case.resolve(), args.maintained_case.resolve()
    manifests = [json.loads((p / "case_manifest.json").read_text()) for p in (original, maintained)]
    for manifest in manifests:
        if manifest.get("model") != "MRF_annular_frame_verification_v1":
            raise ValueError("Runtime regression is restricted to the exact annular benchmark")
    keys = ("physical_config", "frame_rpm", "sector_angle_deg", "angular_cells", "axial_cells")
    same_config = all(manifests[0][key] == manifests[1][key] for key in keys)
    inputs = ("0/U", "0/p", "constant/MRFProperties", "constant/transportProperties",
              "constant/turbulenceProperties", "constant/fvOptions", "system/blockMeshDict",
              "system/fvSolution", "system/fvSchemes")
    same_inputs = {name: loads.sha256(original / name) == loads.sha256(maintained / name) for name in inputs}
    same_control = without_functions((original / "system/controlDict").read_text()) == without_functions((maintained / "system/controlDict").read_text())
    folders = [mrf.base.latest_time(p) for p in (original, maintained)]
    velocities = [mrf.base.read_vector_field(p / "U") for p in folders]
    pressures = [foam.read_internal_scalars(p / "p", size=len(u)) for p, u in zip(folders, velocities)]
    fluxes = [foam.mesh_flux_balance(case, folder)["patches"]["back"]["outward_volume_flux_m3_s"]
              for case, folder in zip((original, maintained), folders)]
    result = {
        "model": "annular_runtime_regression_v1", "original_case": str(original), "maintained_case": str(maintained),
        "same_physical_config": same_config, "input_bytes_equal": same_inputs,
        "same_control_dictionary_except_function_objects": same_control,
        "final_iterations": [float(p.name) for p in folders],
        "velocity_max_absolute_difference_m_s": float(np.max(np.abs(velocities[1] - velocities[0]))),
        "velocity_relative_l2_difference": float(np.linalg.norm(velocities[1] - velocities[0]) / np.linalg.norm(velocities[0])),
        "kinematic_pressure_max_absolute_difference_m2_s2": float(np.max(np.abs(pressures[1] - pressures[0]))),
        "axial_flow_relative_difference": abs(fluxes[1] / fluxes[0] - 1),
        "source_sha256": loads.sha256(Path(__file__)),
        "evidence_sha256": {label: {name: loads.sha256(case / name) for name in ("case_manifest.json", "log.simpleFoam")}
                            for label, case in (("original", original), ("maintained", maintained))},
        "field_sha256": {label: {name: loads.sha256(folder / name) for name in ("U", "p", "phi")}
                         for label, folder in zip(("original", "maintained"), folders)},
        "scope": "One executed exact annular reference case; not general equivalence of all runtime behavior",
        "not_rotor_performance_or_safety_evidence": True,
    }
    passed = same_config and all(same_inputs.values()) and same_control and result["velocity_relative_l2_difference"] <= 1e-12 and result["kinematic_pressure_max_absolute_difference_m2_s2"] <= 1e-12 and result["axial_flow_relative_difference"] <= 1e-12
    result["status"] = "executed_runtime_regression_pass" if passed else "executed_criteria_not_met"
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    print(json.dumps(result, indent=2, allow_nan=False))
    return int(not passed)


if __name__ == "__main__":
    raise SystemExit(main())
