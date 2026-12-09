"""Read archived OpenFOAM results without rerunning or replacing solver fields."""
from __future__ import annotations

from dataclasses import replace
import csv
import hashlib
import io
import math
from pathlib import Path
from pathlib import PurePosixPath
import zipfile

import numpy as np

from . import annular_gap
from .annular_gap import AnnularGapConfig, exact_gap
from .io import configure, loads, read_json, sha256_file, source_root



PILOT_INDEX_PATH = "results/openfoam_rotor/pilot_5291/evidence_index.json"
PILOT_INDEX_SHA256 = "526e4564002bafb4342e16d19092a35bdf473294a516e5da373d155f61b68f81"


def _pilot_require(condition, message):
    if not condition:
        raise ValueError("Archived blade-pilot evidence: " + message)


def _pilot_number(value, label):
    _pilot_require(type(value) in (int, float) and math.isfinite(value), "invalid numeric " + label)
    return value


def _pilot_document(root, descriptor):
    """Read only a bounded, indexed source-checkout JSON file."""
    _pilot_require(isinstance(descriptor, dict) and set(descriptor) == {"path", "bytes", "sha256"},
                   "invalid file descriptor schema")
    relative = PurePosixPath(descriptor["path"])
    _pilot_require(not relative.is_absolute() and ".." not in relative.parts and
                   relative.parts[0] == "results" and relative.suffix == ".json", "invalid indexed path")
    path = root.joinpath(*relative.parts).resolve()
    _pilot_require(path.is_relative_to(root.resolve()), "indexed path leaves the source checkout")
    _pilot_require(type(descriptor["bytes"]) is int and 0 < descriptor["bytes"] <= 2_000_000,
                   "invalid indexed file size")
    _pilot_require(path.is_file(), "an indexed evidence file is missing")
    _pilot_require(path.stat().st_size == descriptor["bytes"], "indexed evidence size differs")
    data = path.read_bytes()
    _pilot_require(hashlib.sha256(data).hexdigest() == descriptor["sha256"], "indexed evidence hash differs")
    value = loads(data)
    _pilot_require(isinstance(value, dict), "indexed JSON must be an object")
    return value


def archived_blade_pilot_evidence(root=None) -> dict:
    """Return the fixed accepted coarse pair, never editable-model predictions.

    The index itself is source-pinned. Replacing an index together with altered
    values cannot silently refresh this record; a reviewed code/data revision
    must explicitly select a new index. Hashes are consistency checks, not a
    cryptographic signature or a physical qualification.
    """
    root = Path(root) if root is not None else source_root()
    index_path = root/PILOT_INDEX_PATH
    if not index_path.is_file():
        return {"status": "archived_evidence_unavailable", "cases": [],
                "notice": "The fixed blade-pilot evidence index is not installed here. No pilot values have been synthesized."}
    _pilot_require(index_path.stat().st_size <= 100_000, "index exceeds the read bound")
    _pilot_require(sha256_file(index_path) == PILOT_INDEX_SHA256, "index hash differs from the source-pinned record")
    try:
        index = read_json(index_path)
        _pilot_require(index["schema_version"] == 1 and index["dataset_id"] == "pilot_5291" and
                       index["data_kind"] == "fixed_executed_blade_sector_pilot", "unsupported index schema")
        _pilot_require([case["id"] for case in index["cases"]] == ["banded", "same_blade_free_tip"],
                       "fixed comparison must contain the two declared geometries")
        qualification = _pilot_document(root, index["qualification"])
        _pilot_require(qualification["status"] == "executed_qualification_pass", "native-force runtime is not qualified")
        cases = []
        for entry in index["cases"]:
            descriptors = entry["files"]
            _pilot_require(set(descriptors) == {"input_manifest", "flow_reduction", "reduction_receipt", "native_audit"},
                           "unsupported case-file schema")
            docs = {key: _pilot_document(root, value) for key, value in descriptors.items()}
            manifest, flow, receipt, audit = (docs[key] for key in
                                             ("input_manifest", "flow_reduction", "reduction_receipt", "native_audit"))
            _pilot_require(manifest["model"] == "steady_laminar_helical_sector_MRF_v1", "unexpected pilot model")
            _pilot_require(set(flow["checks"]) == {"velocity_l2_relative_change", "velocity_linf_relative_change",
                           "pressure_change_over_dynamic_scale", "terminal_pressure_rise_change_over_dynamic_scale",
                           "delivered_flow_relative_error", "outlet_reverse_flow_fraction", "cellwise_relative_flux_l1",
                           "pressure_residual", "significant_velocity_residuals"}, "incomplete original flow-gate schema")
            _pilot_require(flow["status"] == receipt["status"] == "executed_iterative_criteria_pass" and
                           flow["criteria_pass"] is True and all(value is True for value in flow["checks"].values()),
                           "original iterative criteria did not all pass")
            _pilot_require(receipt["original_inputs_unchanged"] is True and receipt["flow_solver_rerun"] is False,
                           "reduction changed the original inputs or reran flow")
            _pilot_require(audit["model"] == "native_warped_rotor_wall_audit_v1" and
                           audit["status"] == "executed_native_wall_audit_pass" and
                           audit["original_flow_criteria_pass"] is True and audit["original_files_unchanged"] is True,
                           "native wall/replay audit did not pass")
            _pilot_require(audit["qualification_sha256"] == index["qualification"]["sha256"], "force qualification link differs")
            for key in ("simpleFoam_sha256", "libOpenFOAM_sha256", "libforces_sha256"):
                _pilot_require(audit["runtime"][key] == qualification["runtime"][key], "qualified replay runtime differs")
            reduction_hash = descriptors["flow_reduction"]["sha256"]
            _pilot_require(receipt["reduction_sha256"] == audit["separate_flow_reduction_sha256"] == reduction_hash,
                           "native audit/reduction link differs")
            manifest_hash = descriptors["input_manifest"]["sha256"]
            _pilot_require(flow["case_manifest_sha256"] == audit["original_file_sha256"]["case_manifest.json"] ==
                           receipt["original_input_sha256"]["case_manifest.json"] == manifest_hash,
                           "fixed input manifest link differs")
            _pilot_require(flow["mesh_manifest_sha256"] == audit["original_file_sha256"]["mesh_manifest.json"],
                           "flow/native mesh link differs")
            _pilot_require(len(flow["snapshot_iterations"]) == 2 and
                           flow["snapshot_iterations"][1]-flow["snapshot_iterations"][0] >=
                           manifest["criteria"]["minimum_snapshot_iteration_separation"] and
                           flow["snapshot_iterations"] == audit["selected_saved_iterations"] and
                           flow["snapshot_iterations"][-1] == manifest["iterations"] == audit["original_final_iteration"],
                           "flow and load snapshots differ")
            _pilot_require(len(flow["field_sha256"]) == 6 and
                           set(flow["field_sha256"]) == set(audit["copied_flow_fields_unchanged"]) and
                           all(value is True for value in audit["copied_flow_fields_unchanged"].values()),
                           "saved-field replay identity is incomplete")
            for name, digest in flow["field_sha256"].items():
                _pilot_require(digest == audit["original_file_sha256"][name], "flow/native saved field differs")
            for doc in (manifest, flow, audit):
                _pilot_require(doc["physical_fan_validated"] is False and doc["physical_rotor_qualified"] is False,
                               "fixed pilot qualification scope changed")
            _pilot_require(manifest["spatial_solution_qualified"] is False and flow["spatial_solution_qualified"] is False and
                           flow["gap_geometry_gate_pass"] is False and audit["original_gap_geometry_gate_pass"] is False,
                           "fixed coarse-pilot spatial scope changed")
            native = audit["native_loads"]
            _pilot_require(native["qualified_runtime_replay"] is True and native["load_change_screen_pass"] is True and
                           native["efficiency_reported"] is False and native["spatial_accuracy_qualified"] is False,
                           "native-load interpretation is unsupported")
            _pilot_require(audit["force_replay"]["flow_equations_solved"] is False and
                           audit["force_replay"]["runtime_matches_exact_qualification"] is True,
                           "native loads do not come from qualified saved-field replay")
            terminal = flow["terminal_fluxes"]
            _pilot_require(terminal["energy_ledger_complete"] is False and terminal["efficiency_reported"] is False,
                           "fixed terminal energy scope changed")
            rpm = _pilot_number(manifest["rpm_magnitude"], "speed magnitude")
            omega = _pilot_number(manifest["signed_omega_rad_s"], "signed angular velocity")
            requested_q = _pilot_number(manifest["full_housing_delivered_flow_m3_s"], "specified housing flow")
            pressure = _pilot_number(terminal["static_to_static_pressure_rise_pa"], "terminal pressure rise")
            power = _pilot_number(native["signed_shaft_input_power_w"], "signed shaft input")
            torque = _pilot_number(native["full_annulus_torque_z_nm"], "signed fluid torque")
            outlet = terminal["patches"]["outlet"]; inlet = terminal["patches"]["inlet"]
            actual_q = _pilot_number(outlet["outward_volume_flux_m3_s"], "actual outlet flow")
            _pilot_require(rpm > 0 and requested_q > 0 and actual_q > 0 and
                           math.isclose(abs(omega)*60/math.tau, rpm, rel_tol=1e-12), "invalid recorded operating condition")
            _pilot_require(math.isclose(pressure, outlet["area_mean_static_pressure_pa"]-inlet["area_mean_static_pressure_pa"],
                                       rel_tol=1e-12, abs_tol=1e-15), "terminal pressure summary differs")
            _pilot_require(math.isclose(power, -omega*torque, rel_tol=1e-12, abs_tol=1e-20), "signed shaft-work relation differs")
            _pilot_require(abs(actual_q/requested_q-1) <= manifest["criteria"]["delivered_flow_relative_error_max"],
                           "delivered flow fails its original condition")
            cases.append({"id": entry["id"], "label": entry["label"],
                          "conditions": {key: manifest[key] for key in ("rpm_magnitude", "signed_omega_rad_s",
                              "full_housing_delivered_flow_m3_s", "density_kg_m3", "dynamic_viscosity_pa_s",
                              "sector_angle_deg", "full_annulus_multiplier", "mesh_cells")},
                          "observables": {"terminal_static_to_static_pressure_rise_pa": pressure,
                                          "signed_shaft_input_power_w": power, "actual_outlet_flow_m3_s": actual_q},
                          "qualification": {"iterative_criteria_pass": True, "native_audit_status": audit["status"],
                              "native_audit_pass": True, "spatial_solution_qualified": False,
                              "physical_fan_validated": False, "physical_rotor_qualified": False,
                              "energy_ledger_complete": False, "efficiency_reported": False},
                          "pressure_definition": terminal["pressure_definition"],
                          "shaft_power_sign_convention": native["sign_convention"],
                          "gap_geometry_relative_bound": manifest["gap_geometry_relative_bound"],
                          "source_files": descriptors, "records": docs})
        for key in ("rpm_magnitude", "signed_omega_rad_s", "full_housing_delivered_flow_m3_s"):
            _pilot_require(cases[0]["conditions"][key] == cases[1]["conditions"][key], "pair operating conditions differ")
        return {"status": "archived_executed_blade_pilot", "dataset_id": index["dataset_id"], "cases": cases,
                "fixed_inputs": True, "editable_geometry_applied": False, "efficiency_reported": False,
                "notice": index["notice"],
                "pressure_scope": "Terminal area-mean static-to-static pressure includes duct losses. It is not standardized outlet-static minus inlet-total fan pressure or the reduced model's ideal blade-passage pressure.",
                "interpretation": "Both initial cases have terminal pressure drops. Signed rotor work is a qualified saved-field replay diagnostic; no fan efficiency or physical geometry ranking is inferred.",
                "geometry_scope": "A fixed same-blade/housing pair with different outer gaps. Geometry-tab edits do not change these archived records. One 60-degree passage excludes modes breaking the imposed sixfold symmetry.",
                "source_files": {"index": {"path": PILOT_INDEX_PATH, "sha256": PILOT_INDEX_SHA256},
                                 "qualification": index["qualification"]},
                "qualification_record": qualification,
                "integrity_scope": "The source-pinned index and every indexed file hash are checked, along with manifest, saved-field, reduction and qualified-runtime cross-links. These are internal consistency checks, not an authenticated signature or physical validation."}
    except (KeyError, TypeError, IndexError) as error:
        raise ValueError("Archived blade-pilot evidence has an invalid schema") from error


def archived_solver_evidence(root=None) -> dict:
    """Preserve the annular record and append a separately scoped rotor pilot."""
    result = archived_annular_evidence(root)
    result["blade_pilot"] = archived_blade_pilot_evidence(root)
    return result



def archived_annular_evidence(root=None) -> dict:
    root = Path(root) if root is not None else source_root()
    directory = root / "results/openfoam"
    archive = directory / "annular_base_flow_evidence.zip"
    receipt_path = directory / "execution_receipt.json"
    if not archive.is_file() or not receipt_path.is_file():
        return {"status": "archived_evidence_unavailable", "cases": [],
                "notice": "The source checkout's committed OpenFOAM archive and receipt are not installed here. No solver result has been synthesized."}
    receipt = read_json(receipt_path)
    archive_hash = sha256_file(archive)
    if archive_hash != receipt["raw_archive_sha256"] or archive.stat().st_size != receipt["raw_archive_bytes"]:
        raise ValueError("Archived OpenFOAM bytes do not match the execution receipt")
    equation_hash = sha256_file(annular_gap.__file__)
    if equation_hash != receipt["source_sha256"]["src/archimedefan/annular_gap.py"]:
        raise ValueError("Analytic equation source differs from the archived verification; refresh the evidence before overlaying equations")
    cases = []
    with zipfile.ZipFile(archive) as z:
        summary_member = "passed_smaller_angle/openfoam_verification.json"
        summary_bytes = z.read(summary_member)
        summary = loads(summary_bytes)
        descriptors = []
        for name, group in summary["cases"].items():
            for row in group["rows"]:
                descriptors.append((f"{name}_n{row['cells']}", name, group["config"], row,
                                    f"passed_smaller_angle/{name}/n{row['cells']}/radial_profile.csv"))
        for row in summary.get("angle_refinement", {}).get("rows", []):
            if row["wedge_angle_deg"] == .125:
                continue  # Reused fine narrow case; not a ninth solver execution.
            angle = row["wedge_angle_deg"]
            descriptors.append((f"narrow_angle_{angle:g}", "narrow", summary["cases"]["narrow"]["config"], row,
                                f"passed_smaller_angle/angle_refinement/degrees_{angle:g}/radial_profile.csv"))
        for key, name, settings, verification, member in descriptors:
            info = z.getinfo(member)
            if info.file_size > 1_000_000:
                raise ValueError("Archived radial profile exceeds the declared read bound")
            data = z.read(member)
            reader = csv.DictReader(io.StringIO(data.decode("utf-8")))
            expected = ["radius_m", "axial_m_s", "azimuthal_m_s", "radial_m_s"]
            if reader.fieldnames != expected:
                raise ValueError("Unexpected archived radial profile columns")
            rows = list(reader)
            values = np.asarray([[float(row[k]) for k in expected] for row in rows])
            if values.shape != (verification["cells"], 4) or not np.isfinite(values).all():
                raise ValueError("Archived profile dimensions or finite-value checks failed")
            if not np.all(np.diff(values[:, 0]) > 0):
                raise ValueError("Archived radial levels are not strictly increasing")
            config = replace(configure(AnnularGapConfig, settings), cells=verification["cells"])
            reference = exact_gap(config, values[:, 0])
            cases.append({"id": key, "annulus": name, "config": config,
                          "verification": verification,
                          "profiles": {"radius_m": values[:, 0], "openfoam_axial_m_s": values[:, 1],
                                       "openfoam_azimuthal_m_s": values[:, 2], "openfoam_radial_m_s": values[:, 3],
                                       "analytic_axial_m_s": reference["axial_velocity_m_s"],
                                       "analytic_azimuthal_m_s": reference["azimuthal_velocity_m_s"]},
                          "archive_member": member, "member_sha256": hashlib.sha256(data).hexdigest()})
    audit_path = root / "results/independent_review/openfoam_audit.json"
    audit = read_json(audit_path) if audit_path.is_file() else None
    if audit is not None and audit.get("primary_summary_sha256") != hashlib.sha256(summary_bytes).hexdigest():
        raise ValueError("Independent audit refers to a different archived primary summary")
    return {"status": "archived_executed_verification", "cases": cases, "receipt": receipt,
            "solver": summary["solver"], "openfoam_version": summary.get("openfoam_version"),
            "independent_audit": audit, "source_files": {
                "archive": {"path": "results/openfoam/annular_base_flow_evidence.zip", "sha256": archive_hash},
                "archive_summary": {"member": summary_member, "sha256": hashlib.sha256(summary_bytes).hexdigest()},
                "receipt": {"path": "results/openfoam/execution_receipt.json", "sha256": sha256_file(receipt_path)},
                "independent_audit_sha256": sha256_file(audit_path) if audit is not None else None,
                "analytic_equations_sha256": equation_hash},
            "profile_definition": "Saved actual OpenFOAM velocities averaged over cells at each common radial level. The archived verification L2 norms use every cell, not these averages; flow is from actual phi, not profile quadrature.",
            "analytic_overlay": "Closed-form equations evaluated now at saved mesh-derived radii; equation source hash matches the execution receipt. Solver fields are read unchanged from the archive.",
            "notice": "Archived low-Reynolds-number annular base-flow executions. Loading this record does not run a new CFD simulation, and Geometry-tab edits do not alter these fixed cases. No blade-resolved performance, physical flow validation or structural qualification.",
            "integrity_scope": "Hash checks establish consistency with the supplied receipt, not an authenticated signature or physical validation.",
            "physical_rotor_validation": False}
