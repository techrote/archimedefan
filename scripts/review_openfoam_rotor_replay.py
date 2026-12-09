#!/usr/bin/env python3
"""Independently check saved-field rotor force replay and wall-frame accounting.

Read-only: no solver, primary aerodynamic reducer, or helical cell-centroid
approximation is used. Native boundary C is consumed as face-centre evidence;
area vectors are independently reconstructed from actual polygon edges.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import platform
import re

import numpy as np

from audit_openfoam_evidence import block, clean, require, scalar_value, sha256
from audit_openfoam_entry_evidence import read_mesh, vector_value, flux_field
from audit_openfoam_rotor_terminals import dimension_check


THRESHOLDS = {
    "wall_velocity_absolute_floor_m_s": 1e-12,
    "wall_velocity_relative": 1e-10,
    "wall_impermeability_l1_over_sector_flow": 1e-8,
    "component_sum_relative": 1e-11,
    "load_component_z_change_relative": 1e-5,
    "reported_load_relative_difference": 1e-12,
}


def load_table(path):
    """Parse the actual native column header, then flattened numeric records."""
    text = path.read_text()
    require(text.find("total_x") < text.find("pressure_x") < text.find("viscous_x"),
            "Unrecognised native load column order")
    rows = []
    for line in text.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        values = [float(value) for value in line.replace("(", " ").replace(")", " ").split()]
        require(len(values) in (10, 13) and all(math.isfinite(v) for v in values), "Invalid load row")
        vectors = np.array(values[1:]).reshape(-1, 3)
        scale = max(float(np.max(abs(vectors))), 1e-30)
        require(np.max(abs(vectors[0]-vectors[1:].sum(axis=0))) <= THRESHOLDS["component_sum_relative"]*scale,
                "Native total does not equal the component sum")
        require(not rows or values[0] > rows[-1][0], "Nonincreasing load sample times")
        rows.append((values[0], vectors))
    require(bool(rows), "No native load samples")
    return rows


def physical_control(text):
    text = clean(text)
    force = block(text, "rotorForces")
    normalized = re.sub(r"\bwriteControl\s+\w+\s*;|\bwriteInterval\s+[0-9.eE+\-]+\s*;", "", force)
    return re.sub(r"\s+", "", text.replace(force, normalized, 1))


def review(path, qualification_path, replay_verification_path, *, original_case=None, runtime_executable=None):
    receipt = json.loads(path.read_text())
    qualification = json.loads(qualification_path.read_text())
    verification = json.loads(replay_verification_path.read_text())
    require(qualification["status"] == "executed_qualification_pass", "Incomplete force qualification")
    require(receipt["qualification_sha256"] == sha256(qualification_path), "Wrong qualification receipt")
    require(verification["status"] == "executed_saved_field_postprocessing_pass", "Unverified replay method")
    require(verification["saved_fields_byte_identical"] and not verification["solver_iterations_executed"],
            "Reference replay changed fields or solved flow")
    for key, vkey in (("simpleFoam_sha256", "simpleFoam"), ("libforces_sha256", "libforces.so"),
                      ("libOpenFOAM_sha256", "libOpenFOAM.so")):
        require(receipt["runtime"][key] == qualification["runtime"][key] == verification["runtime_sha256"][vkey],
                "Replay/qualification runtime identity mismatch")
    recorded_original = receipt["original_case"]
    original = Path(original_case) if original_case is not None else Path(recorded_original)
    copied = path.parent/"postprocess_case"
    manifest = json.loads((original/"case_manifest.json").read_text())
    omega = manifest["signed_omega_rad_s"]
    multiplier = manifest["full_annulus_multiplier"]
    require(multiplier > 0 and multiplier == int(multiplier), "Passage count is not a positive integer")
    source_hashes = receipt["original_file_sha256"]
    for name, digest in source_hashes.items():
        require(sha256(original/name) == digest, "Immutable original evidence changed: "+name)
        if (copied/name).is_file() and name != "system/controlDict":
            require(sha256(copied/name) == digest, "Copied input/flow field differs: "+name)
    require(physical_control((original/"system/controlDict").read_text()) ==
            physical_control((copied/"system/controlDict").read_text()), "Replay changed physical control entries")
    require(sha256(copied/"system/controlDict") == receipt["force_replay"]["copied_control_dict_sha256"],
            "Replay dictionary hash mismatch")
    log = path.parent/"log.force_replay"
    require(sha256(log) == receipt["force_replay"]["log_sha256"], "Replay log hash mismatch")
    log_text = log.read_text()
    require("-postProcess" in log_text and "Selecting laminar stress model" in log_text and
            not re.search(r"Solving for (Ux|Uy|Uz|p), Initial residual", log_text),
            "Replay did not follow the saved-field laminar-stress path")
    command = receipt["force_replay"]["command"]
    executable = Path(runtime_executable) if runtime_executable is not None else Path(command[0])
    library = executable.parent.parent/"lib"
    for executable_path, key in ((executable, "simpleFoam_sha256"), (library/"libforces.so", "libforces_sha256"),
                                 (library/"libOpenFOAM.so", "libOpenFOAM_sha256")):
        require(sha256(executable_path) == receipt["runtime"][key], "Recorded executable/library changed")
    points, faces, owner, neighbour, patches = read_mesh(copied)
    cells = manifest["mesh_cells"]
    zone_text = clean((copied/"constant/polyMesh/cellZones").read_text())
    match = re.search(r"cellLabels\s+List<label>\s+(\d+)\s*\((.*?)\)\s*;", block(zone_text, "rotorZone"), re.S)
    require(match is not None, "Missing actual zone labels")
    ids = np.array([int(value) for value in match[2].split()])
    require(len(ids) == int(match[1]) and len(set(ids)) == len(ids) and np.all((ids >= 0) & (ids < cells)),
            "Invalid zone addressing")
    zone = np.zeros(cells, dtype=bool); zone[ids] = True
    mrf = block(clean((copied/"constant/MRFProperties").read_text()), "rotorFrame")
    require(re.search(r"\borigin\s*\(0\s+0\s+0\)", mrf) and re.search(r"\baxis\s*\(0\s+0\s+1\)", mrf),
            "This review requires the declared zero-origin z-axis frame")
    require(abs(float(re.search(r"\bomega\s+([^;]+);", mrf)[1])-omega) < 1e-13*max(abs(omega), 1),
            "Actual MRF angular velocity differs from the manifest")
    nonrotating = re.search(r"nonRotatingPatches\s*\(([^)]*)\)", mrf)
    require(nonrotating is not None and "housing" in nonrotating[1].split(), "Housing is not an excluded stationary patch")
    selected = receipt["selected_saved_iterations"]
    require(len(selected) == 2 and selected[1]-selected[0] >= 100, "Need two separated saved load states")
    final = copied/format(selected[-1], "g")
    ctext = clean((final/"C").read_text()); utext = clean((final/"U").read_text())
    dimension_check(ctext, [0, 1, 0, 0, 0, 0, 0], "native C")
    dimension_check(utext, [0, 1, -1, 0, 0, 0, 0], "U")
    cb = block(ctext, "boundaryField"); ub = block(utext, "boundaryField")
    phi = flux_field(final, owner, neighbour, patches)
    qsector = manifest["full_housing_delivered_flow_m3_s"]/multiplier
    require(qsector > 0, "Positive reference delivered flow is required")
    walls = {}
    require(set(manifest["rotor_wall_patches"]) == {name for name in patches if name.startswith("rotor")},
            "Declared moving-wall set does not cover actual rotor patches")
    for name in manifest["rotor_wall_patches"]+["housing"]:
        n, start = patches[name]
        cf = vector_value(block(cb, name), "value", n)
        velocity = vector_value(block(ub, name), "value", n)
        area = np.array([np.cross(points[face], np.roll(points[face], -1, axis=0)).sum(axis=0)/2
                         for face in faces[start:start+n]])
        moving_frame = np.column_stack((-omega*cf[:, 1], omega*cf[:, 0], np.zeros(n)))
        inzone = zone[owner[start:start+n]]
        flux = phi[start:start+n]
        frame_flux = np.sum(moving_frame*area, axis=1)*inzone
        expected_u = np.zeros_like(velocity) if name == "housing" else moving_frame
        if name != "housing":
            require(np.all(inzone), "Moving-wall owner outside the rotating zone")
        mismatch = float(np.max(np.linalg.norm(velocity-expected_u, axis=1)))
        speed = float(np.max(np.linalg.norm(expected_u, axis=1)))
        require(mismatch <= max(THRESHOLDS["wall_velocity_absolute_floor_m_s"], THRESHOLDS["wall_velocity_relative"]*speed),
                "Full wall velocity mismatch")
        impermeable = flux+frame_flux if name == "housing" else flux
        norm = float(np.sum(abs(impermeable))/qsector)
        require(norm <= THRESHOLDS["wall_impermeability_l1_over_sector_flow"], "Physical wall impermeability failure")
        walls[name] = {"native_face_count": n, "zone_owned_face_count": int(inzone.sum()),
                       "velocity_max_error_m_s": mismatch, "relative_phi_l1_over_sector_flow": float(np.sum(abs(flux))/qsector),
                       "frame_phi_l1_over_sector_flow": float(np.sum(abs(frame_flux))/qsector),
                       "impermeability_phi_l1_over_sector_flow": norm,
                       "impermeability_frame": "absolute" if name == "housing" else "relative"}
    files = list((copied/"postProcessing/rotorForces").glob("*/moment.dat"))
    require(len(files) == 1, "Ambiguous newly replayed moment table")
    moment_path = files[0]; force_path = moment_path.with_name("force.dat")
    moment_rows = load_table(moment_path); force_rows = load_table(force_path)
    require([row[0] for row in moment_rows] == selected == [row[0] for row in force_rows],
            "Loads do not sample the declared saved fields")
    mz = moment_rows[-1][1][:, 2]
    change = float(np.max(abs(mz-moment_rows[-2][1][:, 2]))/max(float(np.max(abs(mz))), 1e-30))
    require(change <= THRESHOLDS["load_component_z_change_relative"], "Saved-load change exceeds the declared screen")
    derived = {"full_annulus_torque_z_nm": float(mz[0]*multiplier),
               "full_annulus_pressure_torque_z_nm": float(mz[1]*multiplier),
               "full_annulus_viscous_torque_z_nm": float(mz[2]*multiplier),
               "signed_shaft_input_power_w": float(-omega*mz[0]*multiplier),
               "full_annulus_axial_force_n": float(force_rows[-1][1][0, 2]*multiplier)}
    for key, value in derived.items():
        require(abs(value-receipt["native_loads"][key]) <= THRESHOLDS["reported_load_relative_difference"]*max(abs(value), 1e-30),
                "Independent signed/scaled load disagrees: "+key)
    return {"native_audit": str(path), "native_audit_sha256": sha256(path), "original_case": str(original),
            "recorded_original_case": recorded_original, "recorded_runtime_executable": command[0],
            "audited_runtime_executable": str(executable),
            "relocation_scope": "Optional explicit archive paths only; every recorded original/copied input, field and selected binary/library hash is still required to match. Receipts are never rewritten.",
            "status": "executed_independent_replay_review_pass", "qualification_sha256": sha256(qualification_path),
            "saved_field_verification_sha256": sha256(replay_verification_path),
            "original_and_copied_recorded_inputs_and_fields_unchanged": True,
            "only_force_output_cadence_changed_in_copy": True, "qualified_runtime_hashes_match": True,
            "selected_saved_iterations": selected, "wall_results": walls,
            "independent_signed_loads": derived, "last_component_z_relative_change": change,
            "evidence_sha256": {"moment.dat": sha256(moment_path), "force.dat": sha256(force_path),
                                "log.force_replay": sha256(log), "native_C": sha256(final/"C")},
            "original_flow_criteria_pass": receipt["original_flow_criteria_pass"],
            "original_gap_geometry_gate_pass": receipt["original_gap_geometry_gate_pass"],
            "flow_solved": False, "spatial_accuracy_qualified": False, "complete_energy_ledger": False,
            "efficiency_reported": False, "physical_fan_validated": False, "physical_rotor_qualified": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("native_audits", type=Path, nargs="+")
    parser.add_argument("--qualification", type=Path, required=True)
    parser.add_argument("--saved-field-verification", type=Path, required=True)
    parser.add_argument("--original-cases", type=Path, nargs="+", help="Explicit relocated case roots in native-audit order; all recorded hashes remain mandatory")
    parser.add_argument("--runtime-executable", type=Path, help="Relocated byte-identical simpleFoam; adjacent libforces/libOpenFOAM are also hashed, not executed")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.original_cases is not None and len(args.original_cases) != len(args.native_audits):
        parser.error("--original-cases must contain one path per native audit")
    report = {"model": "independent_saved_field_rotor_replay_review_v1", "thresholds": THRESHOLDS,
              "runtime": {"python": platform.python_version(), "numpy": np.__version__},
              "review_source_sha256": {name: sha256(Path(__file__).with_name(name)) for name in
                                       (Path(__file__).name, "audit_openfoam_evidence.py", "audit_openfoam_entry_evidence.py",
                                        "audit_openfoam_rotor_terminals.py")},
              "method": "Own ASCII parser and raw load columns; full z-axis Omega cross native wall Cf; actual polygon-edge area vectors and zone owners; unchanged original/copied input hashes. No primary aero postprocessor or solver is imported.",
              "cases": [review(path.resolve(), args.qualification.resolve(), args.saved_field_verification.resolve(),
                               original_case=None if args.original_cases is None else args.original_cases[index].resolve(),
                               runtime_executable=args.runtime_executable)
                        for index, path in enumerate(args.native_audits)]}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, allow_nan=False)+"\n")
    print(json.dumps({"reviewed_cases": len(report["cases"]), "all_pass": True,
                      "output": str(args.output), "sha256": sha256(args.output)}))


if __name__ == "__main__":
    main()
