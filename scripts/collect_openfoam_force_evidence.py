#!/usr/bin/env python3
"""Preserve auditable native-force evidence from an executed qualification run."""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import re
import shutil
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from qualify_openfoam_forces import read_force_table, sha256
from fetch_openfoam_maintenance import PACKAGES


def read_json(path: Path):
    return json.loads(path.read_text(), parse_constant=lambda value: (_ for _ in ()).throw(
        ValueError("Non-finite JSON token: " + value)))


def collect(input_dir: Path, output: Path, *, source_commit: str, run_id: int | None = None,
            artifact_id: int | None = None, allow_partial: bool = False,
            interrupted_exit_code: int | None = None, include_solver_logs: bool = False) -> dict:
    input_dir, output = input_dir.resolve(), output.resolve()
    if output.exists():
        raise ValueError("Use a fresh evidence directory")
    if re.fullmatch(r"[0-9a-f]{40}", source_commit) is None:
        raise ValueError("A full source commit SHA is required")
    summary_file = input_dir / "force_qualification.json"
    summary = read_json(summary_file)
    complete = summary["status"] == "executed_qualification_pass"
    if not complete and not allow_partial:
        raise ValueError("Incomplete or failed evidence requires explicit --allow-partial")
    if complete and interrupted_exit_code is not None:
        raise ValueError("Do not label a completed campaign as interrupted")
    runtime_receipt = input_dir.parent / "openfoam-maintenance/download_receipt.json"
    if not runtime_receipt.exists():
        # Local campaign may be nested below the runtime directory.
        runtime_receipt = input_dir.parent / "download_receipt.json"
    receipt = read_json(runtime_receipt)
    expected = {p["package"]: p for p in PACKAGES}
    if len(receipt["packages"]) != len(expected):
        raise ValueError("Runtime package receipt is incomplete")
    for p in receipt["packages"]:
        ref = expected[p["package"]]
        if p["version"] != ref["version"] or p["bytes"] != ref["bytes"] or p["verified_sha256"] != ref["sha256"]:
            raise ValueError("Runtime receipt differs from the pinned official package")
    output.mkdir(parents=True)
    shutil.copyfile(summary_file, output / "force_qualification.json")
    shutil.copyfile(runtime_receipt, output / "runtime_receipt.json")
    proof = {"model": "native_force_execution_witness_v1",
             "source_commit": source_commit, "source_summary_sha256": sha256(summary_file),
             "source_status": summary["status"],
             "campaign_complete": complete, "interrupted_process_exit_code": interrupted_exit_code,
             "github_run_id": run_id, "github_artifact_id": artifact_id,
             "collected_at_utc": datetime.now(timezone.utc).isoformat(),
             "collector_sha256": sha256(Path(__file__)),
             "runtime_receipt_sha256": sha256(runtime_receipt),
             "rows": [], "files": {}, "not_rotor_performance_or_safety_evidence": True}
    if run_id is not None:
        proof["github_run_url"] = f"https://github.com/techrote/archimedefan/actions/runs/{run_id}"
    if run_id is not None and artifact_id is not None:
        proof["github_artifact_url"] = f"https://github.com/techrote/archimedefan/actions/runs/{run_id}/artifacts/{artifact_id}"
    for row in summary["rows"]:
        name = row["case"]
        if re.fullmatch(r"[A-Za-z0-9_]+", name) is None:
            raise ValueError("Unexpected case name")
        case = (input_dir / name).resolve()
        if not case.is_relative_to(input_dir):
            raise ValueError("Case resolves outside input evidence")
        if row.get("status") != "executed_exact_reference_comparison":
            proof["rows"].append({"case": name, "status": row.get("status"), "error": row.get("error")})
            continue
        manifest_path = case / "case_manifest.json"
        manifest = read_json(manifest_path)
        if sha256(manifest_path) != row["input_manifest_sha256"]:
            raise ValueError("Case manifest hash differs from numerical result")
        for name0, digest in manifest["input_sha256"].items():
            if sha256(case / name0) != digest:
                raise ValueError(f"Case input changed: {name}/{name0}")
        for name0, digest in manifest["mesh_sha256"].items():
            if sha256(case / "constant/polyMesh" / name0) != digest:
                raise ValueError(f"Executed mesh changed: {name}/{name0}")
        check = (case / "log.checkMesh").read_text()
        solver = (case / "log.simpleFoam").read_text()
        if "Mesh OK." not in check:
            raise ValueError("Actual checkMesh did not pass")
        converged = re.search(r"SIMPLE solution converged in (\d+) iterations", solver)
        if not converged or float(converged.group(1)) != row["last_iteration"]:
            raise ValueError("Actual solver convergence and saved field time disagree")
        build = re.search(r"Build\s*:\s*([^\n]+)", solver)
        if not build or "patch=260127" not in build.group(1):
            raise ValueError("Executed solver is not the selected maintenance build")
        forces = {}
        for quantity, field in (("force", "native_force"), ("moment", "native_moment")):
            path = case / "postProcessing/innerForces/0" / (quantity + ".dat")
            reduced = read_force_table(path)
            recorded = row["force_verification"][field]
            if any(reduced[k] != recorded[k] for k in ("sample_count", "last_iteration", "total", "pressure", "viscous", "porous", "sha256")):
                raise ValueError(f"Saved native {quantity} data do not reproduce the recorded reduction")
            if reduced["last_relative_change"] is not None and not math.isclose(reduced["last_relative_change"], recorded["last_relative_change"], rel_tol=1e-12, abs_tol=1e-18):
                raise ValueError("Native final load change does not reproduce")
            if reduced["last_iteration"] != row["last_iteration"]:
                raise ValueError("Native load does not reach the final solution iteration")
            forces[field] = reduced
        ref = row["force_verification"]["exact_reference"]
        torque_error = abs(forces["native_moment"]["viscous"][2] / ref["inner_viscous_torque_z_nm"] - 1)
        axial_error = abs(forces["native_force"]["viscous"][2] / ref["inner_viscous_axial_force_n"] - 1)
        if abs(torque_error - row["force_verification"]["viscous_torque_relative_error"]) > 1e-15:
            raise ValueError("Torque error does not reproduce from native output")
        if abs(axial_error - row["force_verification"]["viscous_axial_force_relative_error"]) > 1e-15:
            raise ValueError("Axial force error does not reproduce from native output")
        retain = ["case_manifest.json", "system/controlDict", "log.checkMesh",
                  "postProcessing/innerForces/0/force.dat",
                  "postProcessing/innerForces/0/moment.dat"]
        if include_solver_logs:
            retain.append("log.simpleFoam")
        for relative in retain:
            target = output / "cases" / name / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(case / relative, target)
            proof["files"][str(target.relative_to(output))] = sha256(target)
        proof["rows"].append({"case": name, "status": "native_output_and_input_hashes_reproduced",
                              "build": build.group(1).strip(), "mesh_cells": row["mesh_cells"],
                              "last_iteration": row["last_iteration"],
                              "solver_log_sha256": sha256(case / "log.simpleFoam"),
                              "viscous_torque_relative_error": torque_error,
                              "viscous_axial_force_relative_error": axial_error,
                              "native_force_sha256": forces["native_force"]["sha256"],
                              "native_moment_sha256": forces["native_moment"]["sha256"]})
    valid = [r for r in proof["rows"] if r["status"] == "native_output_and_input_hashes_reproduced"]
    if complete:
        if len(valid) != 8 or not all(summary.get(k) is True for k in
            ("finest_flow_gate_pass", "finest_force_gate_pass", "finest_frame_gate_pass")):
            raise ValueError("Complete qualification requires all eight cases and declared gates")
    proof["completed_case_count"] = len(valid)
    proof["status"] = "complete_execution_witness" if complete else "explicit_partial_execution_witness"
    proof["files"]["force_qualification.json"] = sha256(output / "force_qualification.json")
    proof["files"]["runtime_receipt.json"] = sha256(output / "runtime_receipt.json")
    (output / "execution_witness.json").write_text(json.dumps(proof, indent=2, allow_nan=False) + "\n")
    return proof


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--run-id", type=int)
    parser.add_argument("--artifact-id", type=int)
    parser.add_argument("--allow-partial", action="store_true")
    parser.add_argument("--interrupted-exit-code", type=int)
    parser.add_argument("--include-solver-logs", action="store_true")
    args = parser.parse_args()
    result = collect(args.input, args.output, source_commit=args.source_commit,
                     run_id=args.run_id, artifact_id=args.artifact_id,
                     allow_partial=args.allow_partial, interrupted_exit_code=args.interrupted_exit_code,
                     include_solver_logs=args.include_solver_logs)
    print(json.dumps({k: result[k] for k in ("status", "completed_case_count", "campaign_complete")}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

