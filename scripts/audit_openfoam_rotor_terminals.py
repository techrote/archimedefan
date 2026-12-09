#!/usr/bin/env python3
"""Independent planar-terminal reduction of immutable blade-pilot fields.

No flow solve, no helical cell-centroid approximation and no wall-force model.
Only the explicitly recorded zeroGradient scalar inlet pressure may be derived
from its actual owner cell when OpenFOAM omits the optional saved value.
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
from audit_openfoam_entry_evidence import read_mesh, end_polygon_centroid, vector_value, flux_field


def dimension_check(text, expected, label):
    match = re.search(r"\bdimensions\s*\[([^]]*)\]", text)
    require(match is not None and [float(value) for value in match[1].split()] == expected,
            "Unexpected dimensions: "+label)


def terminal_reduction(case, folder, manifest, points, faces, owner, neighbour, patches, zone):
    density = manifest["density_kg_m3"]; multiplier = manifest["full_annulus_multiplier"]
    cells = manifest["mesh_cells"]
    utext = clean((folder/"U").read_text()); ptext = clean((folder/"p").read_text())
    dimension_check(utext, [0, 1, -1, 0, 0, 0, 0], "U")
    dimension_check(ptext, [0, 2, -2, 0, 0, 0, 0], "p before density multiplication")
    velocity = vector_value(utext, "internalField", cells)
    pressure = scalar_value(ptext, "internalField", cells)*density
    ub, pb = block(utext, "boundaryField"), block(ptext, "boundaryField")
    flux = flux_field(folder, owner, neighbour, patches)
    rows = {}
    for name in ("inlet", "outlet"):
        count, first = patches[name]; own = owner[first:first+count]
        require(not np.any(zone[own]), "Terminal owner inside MRF zone; absolute transport contract unavailable")
        face_data = [end_polygon_centroid(points[face]) for face in faces[first:first+count]]
        centres = np.array([item[0] for item in face_data]); signed_area = np.array([item[1] for item in face_data])
        require(np.all(signed_area < 0) if name == "inlet" else np.all(signed_area > 0), "Terminal face sign")
        require(np.ptp(centres[:, 2]) < 1e-12, "Terminal is not one planar z station")
        area = abs(signed_area); uv = vector_value(block(ub, name), "value", count)
        pblock = block(pb, name)
        if re.search(r"\bvalue\s", pblock):
            pp = scalar_value(pblock, "value", count)*density
            p_source = "explicit_saved_patch_value"
        else:
            require(name == "inlet" and re.search(r"\btype\s+zeroGradient\s*;", pblock),
                    "Missing scalar patch value on an unsupported boundary condition")
            pp = pressure[own]
            p_source = "explicit_zeroGradient_inlet_evaluated_as_actual_owner_pressure"
        phi = flux[first:first+count]; total_phi = float(phi.sum())
        require(total_phi != 0, "Zero transport does not define a flux-weighted pressure")
        scale = float(np.sum(abs(phi)))
        r = np.hypot(centres[:, 0], centres[:, 1]); require(np.all(r > 0), "Polar velocity at axis needs a distinct limit")
        swirl = (centres[:, 0]*uv[:, 1]-centres[:, 1]*uv[:, 0])/r
        radial = (centres[:, 0]*uv[:, 0]+centres[:, 1]*uv[:, 1])/r
        normal_from_phi = phi/signed_area
        kinetic_factor = .5*density*multiplier
        kinetic = {"axial": float(kinetic_factor*np.dot(uv[:, 2]**2, phi)),
                   "swirl": float(kinetic_factor*np.dot(swirl**2, phi)),
                   "radial": float(kinetic_factor*np.dot(radial**2, phi))}
        total_kinetic = float(kinetic_factor*np.dot(np.sum(uv*uv, axis=1), phi))
        require(abs(sum(kinetic.values())-total_kinetic) <= max(abs(total_kinetic)*1e-12, 1e-25), "Kinetic decomposition")
        rows[name] = {
            "face_count": count, "plane_z_m": float(centres[0, 2]), "owners_outside_MRF_zone": True,
            "pressure_value_source": p_source, "area_full_annulus_m2": float(area.sum()*multiplier),
            "area_mean_static_pressure_pa": float(np.dot(pp, area)/area.sum()),
            "flux_weighted_static_pressure_pa": float(np.dot(pp, phi)/total_phi),
            "outward_volume_flux_m3_s": total_phi*multiplier,
            "outward_pressure_work_w": float(np.dot(pp, phi)*multiplier),
            "outward_kinetic_power_w": total_kinetic,
            "outward_kinetic_components_w": kinetic,
            "outward_kinetic_power_with_phi_normal_velocity_w": float(kinetic_factor*np.dot(uv[:, 0]**2+uv[:, 1]**2+normal_from_phi**2, phi)),
            "outward_angular_momentum_flux_nm": float(density*multiplier*np.dot(r*swirl, phi)),
            "U_dot_Sf_minus_phi_relative_l1": float(np.sum(abs(signed_area*uv[:, 2]-phi))/scale),
            "reverse_flow_fraction": float(np.sum(np.maximum(phi if name == "inlet" else -phi, 0))/scale),
        }
    balance = np.bincount(owner, weights=flux, minlength=cells)
    balance -= np.bincount(neighbour, weights=flux[:len(neighbour)], minlength=cells)
    q_sector = abs(rows["outlet"]["outward_volume_flux_m3_s"])/multiplier
    all_patch_flux = {name: float(flux[first:first+n].sum()) for name, (n, first) in patches.items()}
    area_rise = rows["outlet"]["area_mean_static_pressure_pa"]-rows["inlet"]["area_mean_static_pressure_pa"]
    return {"iteration": float(folder.name), "patches": rows,
            "area_mean_static_to_static_rise_pa": area_rise,
            "flux_weighted_static_to_static_rise_pa": rows["outlet"]["flux_weighted_static_pressure_pa"]-rows["inlet"]["flux_weighted_static_pressure_pa"],
            "net_outward_pressure_work_w": sum(row["outward_pressure_work_w"] for row in rows.values()),
            "outlet_Q_times_area_mean_static_rise_w": rows["outlet"]["outward_volume_flux_m3_s"]*area_rise,
            "net_outward_kinetic_power_w": sum(row["outward_kinetic_power_w"] for row in rows.values()),
            "cell_flux_l1_over_terminal_sector_flow": float(np.sum(abs(balance))/q_sector),
            "global_boundary_flux_imbalance_over_terminal_sector_flow": float(abs(sum(all_patch_flux.values()))/q_sector),
            "field_sha256": {name: sha256(folder/name) for name in ("U", "p", "phi")}}, velocity, pressure


def audit(case):
    manifest = json.loads((case/"case_manifest.json").read_text())
    for name, digest in manifest["input_sha256"].items():
        require(sha256(case/name) == digest, "Flow input hash mismatch")
    for name, digest in manifest["source_mesh_file_sha256"].items():
        require(sha256(case/"constant/polyMesh"/name) == digest, "Mesh hash mismatch")
    points, faces, owner, neighbour, patches = read_mesh(case)
    cells = manifest["mesh_cells"]
    require(max(owner.max(), neighbour.max())+1 == cells, "Actual cell count disagrees with manifest")
    zone_text = clean((case/"constant/polyMesh/cellZones").read_text())
    labels = re.search(r"cellLabels\s+List<label>\s+(\d+)\s*\((.*?)\)\s*;", block(zone_text, "rotorZone"), re.S)
    require(labels is not None, "Missing actual rotorZone addressing")
    ids = np.array([int(value) for value in labels[2].split()]); require(len(ids) == int(labels[1]), "Zone count")
    zone = np.zeros(cells, dtype=bool); zone[ids] = True
    times = sorted([p for p in case.iterdir() if p.is_dir() and re.fullmatch(r"\d+(\.\d+)?", p.name)], key=lambda p: float(p.name))
    previous, latest = times[-2:]
    require(float(latest.name) == manifest["iterations"] and float(latest.name)-float(previous.name) >= 100,
            "Two complete final states reaching original iteration budget are required")
    old, u0, p0 = terminal_reduction(case, previous, manifest, points, faces, owner, neighbour, patches, zone)
    new, u1, p1 = terminal_reduction(case, latest, manifest, points, faces, owner, neighbour, patches, zone)
    density = manifest["density_kg_m3"]; speed = float(np.max(np.linalg.norm(u1, axis=1)))
    pscale = .5*density*max((abs(manifest["signed_omega_rad_s"])*manifest["blade_tip_radius_m"])**2,
                          (manifest["full_housing_delivered_flow_m3_s"]/(math.pi*manifest["housing_radius_m"]**2))**2, 1e-20)
    metrics = {"velocity_l2_relative_change": float(np.linalg.norm(u1-u0)/np.linalg.norm(u1)),
               "velocity_linf_relative_change": float(np.max(np.linalg.norm(u1-u0, axis=1))/speed),
               "pressure_change_over_dynamic_scale": float(np.max(abs(p1-p0))/pscale),
               "terminal_pressure_rise_change_over_dynamic_scale": abs(new["area_mean_static_to_static_rise_pa"]-old["area_mean_static_to_static_rise_pa"])/pscale,
               "delivered_flow_relative_error": abs(new["patches"]["outlet"]["outward_volume_flux_m3_s"]/manifest["full_housing_delivered_flow_m3_s"]-1),
               "outlet_reverse_flow_fraction": new["patches"]["outlet"]["reverse_flow_fraction"],
               "cellwise_relative_flux_l1": new["cell_flux_l1_over_terminal_sector_flow"]}
    criteria = manifest["criteria"]
    checks = {key: value <= criteria[key+"_max"] for key, value in metrics.items()}
    log = (case/"log.simpleFoam").read_text(); residuals = {}
    for component in ("Ux", "Uy", "Uz", "p"):
        values = re.findall("Solving for "+component+r", Initial residual = ([^,\s]+)", log)
        require(len(values) >= 20, "Missing final residual records")
        residuals[component] = max(float(value) for value in values[-20:])
    active = [name for name, value in zip(("Ux", "Uy", "Uz"), np.max(abs(u1), axis=0)) if value > max(1e-14, 1e-10*speed)]
    checks["pressure_residual"] = residuals["p"] <= criteria["pressure_initial_residual_max"]
    checks["significant_velocity_residuals"] = all(residuals[name] <= criteria["significant_component_initial_residual_max"] for name in active)
    evidence = ["case_manifest.json", "mesh_manifest.json", "rotor_study.json", "log.simpleFoam"]
    evidence += ["constant/polyMesh/"+name for name in manifest["source_mesh_file_sha256"]]
    return {"case": str(case), "mesh_cells": cells, "signed_omega_rad_s": manifest["signed_omega_rad_s"],
            "all_input_and_mesh_hashes_match": True,
            "original_execution_receipt_status": json.loads((case/"rotor_study.json").read_text())["status"],
            "pressure_boundary_evaluation": "Only the declared zeroGradient inlet pressure condition is evaluated as p_face=p_owner using actual addressing. No generic missing-value fallback is used; original files are unchanged.",
            "terminal_states": [old, new], "metrics": metrics, "criteria_from_original_manifest": criteria,
            "independent_iteration_checks": checks, "all_original_iteration_checks_pass": all(checks.values()),
            "maximum_residual_last20": residuals, "significant_components": active,
            "gap_geometry_gate_pass": manifest["gap_geometry_gate_pass"],
            "gap_geometry_relative_bound": manifest["gap_geometry_relative_bound"],
            "source_case_evidence_sha256": {name: sha256(case/name) for name in evidence},
            "pressure_scope": "Declared terminal area-mean static-to-static pressure including duct losses; no standardized fan-static measurement or model-station equivalence is established.",
            "energy_ledger_complete": False, "shaft_power_or_efficiency_inferred": False,
            "spatial_solution_qualified": False, "physical_fan_validated": False,
            "physical_rotor_qualified": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cases", nargs="+", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = {"data_kind": "independent_saved_rotor_terminal_audit",
              "runtime": {"python": platform.python_version(), "numpy": np.__version__},
              "source_sha256": {name: sha256(Path(__file__).with_name(name)) for name in
                                (Path(__file__).name, "audit_openfoam_evidence.py", "audit_openfoam_entry_evidence.py")},
              "mesh_reduction": "Planar terminal polygons only, using independent shoelace centroids/areas. No helical cell-centroid reconstruction.",
              "cases": [audit(path.resolve()) for path in args.cases]}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False)+"\n")
    print(json.dumps([{key: case[key] for key in ("case", "all_original_iteration_checks_pass", "metrics")}
                      | {"final_terminals": case["terminal_states"][-1]} for case in result["cases"]], indent=2))


if __name__ == "__main__":
    main()
