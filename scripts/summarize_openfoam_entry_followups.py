#!/usr/bin/env python3
"""Summarize independently audited new cases and declared reference comparisons.

The four new states are independently reduced. Coarser long-domain and
original high-pressure values are read from the primary evidence collection;
this helper neither reruns those cases nor claims a new independent reduction
of every collection row.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import platform

from audit_openfoam_evidence import require, sha256


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audit", type=Path, required=True)
    parser.add_argument("--collection", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    audit = json.loads(args.audit.read_text())
    collection = json.loads(args.collection.read_text())
    rows = {row["id"]: row for row in collection["rows"]}
    identifiers = (
        "long_n32_L60_G10_rpm10_n32",
        "high_long_downstream20_L60_G100_rpm10_n16",
        "angle_half_L5_G10_rpm10_n16",
        "downstream20_L5_G100_rpm10_n16",
    )
    independent = []
    for identifier in identifiers:
        primary = rows[identifier]
        candidates = [row for row in audit["cases"] if row["config"] == primary["config"] and
                      row["wedge_angle_deg"] == primary["wedge_angle_deg"]]
        require(len(candidates) == 1, "Ambiguous independently audited followup")
        row = candidates[0]
        require(all(row["independent_geometry_and_field_gates"].values()) and
                row["independent_iteration_audit"]["pass"], "Failed independent followup")
        q = row["end_fluxes_scaled_to_full_annulus"]["back"]["outward_volume_flux_m3_s"]
        require(abs(q/primary["outlet_flow_m3_s"]-1) <= 1e-12, "Primary/independent flow mismatch")
        require(row["evidence_sha256"]["case_manifest.json"] == primary["input_manifest_sha256"],
                "Independent and collected results refer to different cases")
        independent.append({"collection_id": identifier, "case": row["case"], "outlet_flow_m3_s": q,
                            "all_geometry_field_and_iteration_checks_pass": True,
                            "manifest_sha256": row["evidence_sha256"]["case_manifest.json"],
                            "metrics": row["metrics"]})
    flows = [rows[key]["outlet_flow_m3_s"] for key in
             ("long_n8_L60_G10_rpm10_n8", "canonical_L60_G10_rpm10_n16", "long_n32_L60_G10_rpm10_n32")]
    require((flows[0]-flows[1])*(flows[1]-flows[2]) > 0, "Nonmonotone long-flow sequence has no monotone order")
    angle_ref = rows["canonical_L5_G10_rpm10_n16"]["outlet_flow_m3_s"]
    angle_new = rows["angle_half_L5_G10_rpm10_n16"]["outlet_flow_m3_s"]
    domain_ref = rows["canonical_L5_G100_rpm10_n16"]["outlet_flow_m3_s"]
    domain_new = rows["downstream20_L5_G100_rpm10_n16"]["outlet_flow_m3_s"]
    rejected = [row["id"] for row in collection["rows"] if row["status"] == "execution_failed"]
    report = {
        "data_kind": "executed_independent_finite_entry_followup_summary",
        "source_sha256": sha256(Path(__file__)), "python_version": platform.python_version(),
        "input_sha256": {"independent_audit": sha256(args.audit), "primary_collection": sha256(args.collection)},
        "independently_reduced_new_cases": independent,
        "reference_scope": "Coarser long-flow and high-pressure baseline values below come from the cited primary collection. Only the four new case states were newly independently reconstructed in this followup.",
        "long_low_pressure_refinement": {
            "radial_counts": [8, 16, 32], "outlet_flows_m3_s": flows,
            "last_change_over_fine_flow": (flows[1]-flows[2])/flows[2],
            "descriptive_observed_order": math.log((flows[0]-flows[1])/(flows[1]-flows[2]), 2),
            "interpretation": "Joint radial/axial refinement at fixed angle. Three values do not establish an asymptotic error law or rigorous spatial-error bound.",
        },
        "short_low_pressure_angle_check": {
            "angles_deg": [0.125, 0.0625], "outlet_flows_m3_s": [angle_ref, angle_new],
            "new_minus_original_over_original": angle_new/angle_ref-1,
            "interpretation": "One halving shows small absolute-Q angular sensitivity. There is no corresponding half-angle zero-RPM case, so this does not independently verify angular sensitivity of the small paired RPM contrast.",
        },
        "short_high_pressure_downstream_extension": {
            "lengths_over_gap": [10, 20], "outlet_flows_m3_s": [domain_ref, domain_new],
            "new_minus_original_over_original": domain_new/domain_ref-1,
            "interpretation": "Changes chamber resistance and boundary position, with the same total cell count and changed axial cell spacing. This is a conditional domain/discretization sensitivity, not an isolated boundary-error estimate.",
        },
        "high_pressure_long_extended_case": {
            "outlet_flow_m3_s": rows["high_long_downstream20_L60_G100_rpm10_n16"]["outlet_flow_m3_s"],
            "original_10gap_case_status": rows["canonical_L60_G100_rpm10_n16"]["status"],
            "interpretation": "The accepted changed domain does not replace or retroactively qualify the rejected original domain.",
        },
        "rejected_original_cases_retained": rejected,
        "collection_counts": collection["counts"], "flow_solved": False,
        "physical_fan_validated": False, "physical_rotor_qualified": False,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, allow_nan=False)+"\n")
    print(json.dumps({"new_independent_cases": len(independent), "long_last_shift": report["long_low_pressure_refinement"]["last_change_over_fine_flow"],
                      "angle_change": angle_new/angle_ref-1, "domain_change": domain_new/domain_ref-1,
                      "output": str(args.output), "sha256": sha256(args.output)}))


if __name__ == "__main__":
    main()
