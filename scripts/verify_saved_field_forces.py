#!/usr/bin/env python3
"""Verify native force postprocessing on an unchanged copy of annular fields."""
from __future__ import annotations
import argparse
import importlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", type=Path, required=True)
    parser.add_argument("--copy", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--project-directory", type=Path, required=True)
    parser.add_argument("--source-root", type=Path, default=ROOT)
    args = parser.parse_args()
    sys.path[:0] = [str(args.source_root.resolve() / "scripts"), str(args.source_root.resolve() / "src")]
    mrf = importlib.import_module("run_openfoam_mrf_annulus")
    loads = importlib.import_module("qualify_openfoam_forces")
    source, destination = args.case.resolve(), args.copy.resolve()
    manifest = json.loads((source / "case_manifest.json").read_text())
    if manifest.get("model") != "MRF_annular_frame_verification_v1":
        raise ValueError("This qualification uses the exact annular reference only")
    if destination.exists():
        raise ValueError("Use a fresh case copy to retain previous evidence")
    latest = mrf.base.latest_time(source)
    destination.mkdir(parents=True)
    for name in ("0", "constant", "system"):
        shutil.copytree(source / name, destination / name)
    copied_time = destination / latest.name
    copied_time.mkdir()
    fields = ("U", "p", "phi")
    original_hash = {name: loads.sha256(latest / name) for name in fields}
    for name in fields:
        shutil.copyfile(latest / name, copied_time / name)
    before_hash = {name: loads.sha256(copied_time / name) for name in fields}
    if before_hash != original_hash:
        raise RuntimeError("Copied field bytes differ from the original converged solution")
    project = args.project_directory.resolve()
    env = mrf.base.source_openfoam_environment(project / "etc/bashrc")
    executable = Path(shutil.which("simpleFoam", path=env.get("PATH"))).resolve()
    if not executable.is_relative_to(project):
        raise RuntimeError("Postprocessing executable resolves outside the selected runtime")
    library = executable.parent.parent / "lib"
    command = [str(executable), "-postProcess", "-latestTime"]
    log_path = destination / "log.simpleFoam.postProcess"
    with log_path.open("w") as log:
        run = subprocess.run(command, cwd=destination, env=env, stdout=log,
                             stderr=subprocess.STDOUT, timeout=90)
    log_text = log_path.read_text()
    if run.returncode != 0:
        raise RuntimeError("Native saved-field force postprocessing failed; see " + str(log_path))
    if "Solving for" in log_text or "Starting time loop" in log_text:
        raise RuntimeError("Unexpected flow iterations during postprocessing-only verification")
    after_hash = {name: loads.sha256(copied_time / name) for name in fields}
    if after_hash != before_hash:
        raise RuntimeError("Saved U/p/phi bytes changed during force postprocessing")
    reductions = {}
    differences = {}
    for quantity in ("force", "moment"):
        previous = loads.read_force_table(source / "postProcessing/innerForces/0" / (quantity + ".dat"))
        candidates = list((destination / "postProcessing/innerForces").glob("*/" + quantity + ".dat"))
        if len(candidates) != 1:
            raise RuntimeError("Ambiguous or missing native postprocessed load file")
        post = loads.read_force_table(candidates[0])
        if post["last_iteration"] != float(latest.name):
            raise RuntimeError("Native load was not evaluated at the copied final field time")
        scale = max(float(np.linalg.norm(previous["total"])), 1e-30)
        differences[quantity] = {component: float(np.linalg.norm(np.asarray(post[component]) - previous[component]) / scale)
                                 for component in ("total", "pressure", "viscous", "porous")}
        reductions[quantity] = {"original": previous, "postprocessed": post,
                                "postprocessed_file": str(candidates[0].relative_to(destination))}
    passed = max(error for row in differences.values() for error in row.values()) <= 1e-10
    result = {
        "model": "native_saved_field_force_verification_v1",
        "status": "executed_saved_field_postprocessing_pass" if passed else "executed_criteria_not_met",
        "source_case": str(source), "copied_case": str(destination), "field_time": float(latest.name),
        "command": command, "solver_iterations_executed": False,
        "field_sha256_before": before_hash, "field_sha256_after": after_hash,
        "source_fields_sha256": original_hash, "saved_fields_byte_identical": before_hash == after_hash,
        "load_differences_scaled_by_original_total_norm": differences,
        "tolerance": 1e-10, "reductions": reductions,
        "runtime_sha256": {"simpleFoam": loads.sha256(executable),
                           "libOpenFOAM.so": loads.sha256(library / "libOpenFOAM.so"),
                           "libforces.so": loads.sha256(library / "libforces.so")},
        "source_sha256": loads.sha256(Path(__file__)), "log_sha256": loads.sha256(log_path),
        "scope": "Exact annular laminar benchmark; native stress construction and saved-field provenance verified",
        "not_rotor_performance_or_safety_evidence": True,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    print(json.dumps(result, indent=2, allow_nan=False))
    return int(not passed)


if __name__ == "__main__":
    raise SystemExit(main())
