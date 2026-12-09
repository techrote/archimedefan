#!/usr/bin/env python3
"""Reduce already-executed independent entry audits without repeating CFD.

Absolute-flow and paired-contrast mesh changes are separate diagnostics.
No spatial uncertainty bound or physical validation is inferred.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import platform


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def convergence(values, resolutions):
    differences = [values[i-1]-values[i] for i in range(1, len(values))]
    apparent = None
    if len(values) == 3:
        r1, r2 = resolutions[1]/resolutions[0], resolutions[2]/resolutions[1]
        if r1 > 1 and abs(r1-r2) < 1e-12 and differences[0]*differences[1] > 0:
            apparent = math.log(abs(differences[0]/differences[1]))/math.log(r1)
    return {"successive_coarse_minus_fine": differences,
            "successive_changes_over_abs_fine": [value/abs(values[i+1]) if values[i+1] else None
                                                  for i, value in enumerate(differences)],
            "monotone_three_level_sequence": bool(len(differences) == 2 and differences[0]*differences[1] > 0),
            "descriptive_three_level_order": apparent,
            "asymptotic_error_bound_established": False}


def verify_restart(case, manifest):
    record = manifest.get("restart_provenance")
    if record is None:
        return None
    source = Path(record["source_case"])
    time = f'{record["source_iteration"]:g}'
    evidence = {"case_manifest.json": record["source_manifest_sha256"],
                "system/controlDict": record["source_control_dict_sha256"],
                "log.simpleFoam": record["source_interrupted_log_sha256"],
                **{time+"/"+name: digest for name, digest in record["source_field_sha256"].items()}}
    checks = {name: sha(source/name) == digest for name, digest in evidence.items()}
    copies = {name: sha(case/time/name) == digest for name, digest in record["source_field_sha256"].items()}
    if not all(checks.values()) or not all(copies.values()):
        raise ValueError("Interrupted source or copied restart state differs from its recorded hash")
    return {"source_case": str(source), "source_iteration": record["source_iteration"],
            "completed_case": str(case), "target_iteration": record["total_target_iteration"],
            "source_hash_checks": checks, "copied_state_hash_checks": copies,
            "source_evidence_sha256": evidence, "restart_study_sha256": sha(case/"restart_study.json"),
            "interrupted_case_counted_as_completed": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("audits", nargs="+", type=Path)
    parser.add_argument("--combined-output", required=True, type=Path)
    parser.add_argument("--summary-output", required=True, type=Path)
    args = parser.parse_args()
    reports = [json.loads(path.read_text()) for path in args.audits]
    base, cases, seen = reports[0], [], set()
    for report in reports:
        for key in ("data_kind", "auditor_sha256", "independent_parser_sha256", "thresholds"):
            if report[key] != base[key]:
                raise ValueError("Audit source/criteria changed: "+key)
        for case in report["cases"]:
            key = (case["config"]["cells"], case["config"]["rpm"])
            if key in seen:
                raise ValueError("Duplicate resolution/RPM evidence")
            if not all(case["independent_geometry_and_field_gates"].values()) or not case["independent_iteration_audit"]["pass"]:
                raise ValueError("An independent evidence/iteration gate failed")
            seen.add(key); cases.append(case)
    cases.sort(key=lambda item: (item["config"]["cells"], item["config"]["rpm"]))
    physical = {k: v for k, v in cases[0]["config"].items() if k not in ("cells", "rpm")}
    options = ["system/fvSchemes", "system/fvSolution", "constant/fvOptions",
               "constant/transportProperties", "constant/turbulenceProperties"]
    manifests, restarts = [], []
    for case in cases:
        if {k: v for k, v in case["config"].items() if k not in ("cells", "rpm")} != physical:
            raise ValueError("Physical configuration changed beyond declared rotation")
        root = Path(case["case"]); path = root/"case_manifest.json"
        if sha(path) != case["evidence_sha256"]["case_manifest.json"]:
            raise ValueError("Manifest changed since independent audit")
        manifest = json.loads(path.read_text())
        manifests.append({"case": case["case"], "manifest_sha256": sha(path),
                          "radial_cells": manifest["radial_cells"], "axial_cells": manifest["axial_cells"],
                          "wedge_angle_deg": manifest["wedge_angle_deg"],
                          "boundary_conditions": manifest["boundary_conditions"],
                          "upstream_chamber": manifest.get("upstream_chamber"),
                          "downstream_chamber": manifest.get("downstream_chamber"),
                          "initial_guess": manifest.get("initial_guess"),
                          "numerical_and_material_sha256": {k: manifest["inputs_sha256"][k] for k in options}})
        restart = verify_restart(root, manifest)
        if restart is not None:
            restarts.append(restart)
    identical = {key: len({item["numerical_and_material_sha256"][key] for item in manifests}) == 1 for key in options}
    if not all(identical.values()):
        raise ValueError("Numerical/material options changed between compared cases")
    for key in ("wedge_angle_deg", "upstream_chamber", "downstream_chamber"):
        if any(item[key] != manifests[0][key] for item in manifests):
            raise ValueError("Wedge/domain convention changed: "+key)
    resolutions = sorted({case["config"]["cells"] for case in cases}); rows = []
    for n in resolutions:
        paired = {case["config"]["rpm"]: case for case in cases if case["config"]["cells"] == n}
        if set(paired) != {0, 10}:
            raise ValueError("This declared comparison needs zero and 10 numerical RPM at each mesh")
        q0, q1 = [paired[rpm]["end_fluxes_scaled_to_full_annulus"]["back"]["outward_volume_flux_m3_s"] for rpm in (0, 10)]
        rows.append({"radial_cells": n, "q_zero_m3_s": q0, "q_rotating_m3_s": q1,
                     "q_rotating_minus_zero_m3_s": q1-q0,
                     "paired_relative_contrast": (q1-q0)/q0,
                     "paired_percent_contrast": 100*(q1-q0)/q0})
    inputs = [{"path": str(path), "sha256": sha(path)} for path in args.audits]
    combined = {**base, "cases": cases, "aggregation": {"reducer_sha256": sha(__file__), "input_audits": inputs,
                                                          "prior_completed_cases_reaudited": False}}
    summary = {"data_kind": "independent_finite_entry_mesh_and_pair_comparison",
               "runtime": {"python": platform.python_version()}, "reducer_sha256": sha(__file__),
               "input_audits": inputs, "rows": rows, "physical_config_excluding_mesh_and_rpm": physical,
               "matching": "Same chamber geometry and terminal static-to-static pressure difference; assigned rotation also changes imposed incoming swirl.",
               "zero_flow_convergence": convergence([row["q_zero_m3_s"] for row in rows], resolutions),
               "rotating_flow_convergence": convergence([row["q_rotating_m3_s"] for row in rows], resolutions),
               "paired_contrast_convergence": convergence([row["paired_relative_contrast"] for row in rows], resolutions),
               "identical_numerical_and_material_options": identical, "manifest_evidence": manifests,
               "restart_evidence": restarts,
               "maximum_independent_check_values": {key: max(case["metrics"][key] for case in cases) for key in cases[0]["metrics"]},
               "scope": ["Absolute-flow shifts are not error bars for the paired contrast; both are shown.",
                         "A non-monotone contrast does not receive an order computed from absolute difference ratios.",
                         "Three levels alone do not establish an asymptotic regime, spatial error bound, boundary-condition robustness or physical validation.",
                         "Terminal static-to-static pressure is not standardized fan-static pressure; the complete mechanical-energy ledger remains unavailable.",
                         "No isolated windage, leakage benefit, rotor qualification or operating limit is inferred."],
               "physical_validation": False, "rotor_qualification": False}
    for path, value in ((args.combined_output, combined), (args.summary_output, summary)):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value, indent=2, allow_nan=False)+"\n")
    print(json.dumps({k: summary[k] for k in ("rows", "zero_flow_convergence", "rotating_flow_convergence", "paired_contrast_convergence")}, indent=2))


if __name__ == "__main__":
    main()
