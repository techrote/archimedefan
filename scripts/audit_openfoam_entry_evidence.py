#!/usr/bin/env python3
"""Read-only independent audit of finite-entry annular OpenFOAM evidence.

No OpenFOAM solver or aerodynamic postprocessor is imported. Geometry uses
closed-form extruded-prism volumes and planar polygon centroids. Field parsers
are shared only with this reviewer's earlier independent baseline audit.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
import math
from pathlib import Path
import platform
import re

import numpy as np

from audit_openfoam_evidence import block, clean, list_body, require, scalar_value, sha256


THRESHOLDS = {
    "cell_centroid_max_absolute_difference_m": 1e-12,
    "cell_volume_max_relative_difference": 1e-9,
    "profile_velocity_max_relative_difference": 1e-9,
    "profile_pressure_max_relative_difference": 1e-9,
    "cell_area_vector_closure_relative": 1e-12,
    "cell_flux_l1_over_axial_wedge_flow": 1e-6,
    "global_flux_imbalance_over_axial_wedge_flow": 1e-8,
}


def vector_value(text, key, count):
    prefix = r"(?<!\w)" + re.escape(key)
    match = re.search(prefix+r"\s+nonuniform\s+List<vector>\s+(\d+)\s*\((.*?)\)\s*;", text, re.S)
    if match:
        triples = re.findall(r"\(([^()]*)\)", match[2])
        values = np.array([[float(x) for x in value.split()] for value in triples])
        require(values.shape == (count, 3) and int(match[1]) == count and np.all(np.isfinite(values)),
                "Vector field count or finite-value failure")
        return values
    match = re.search(prefix+r"\s+uniform\s+\(([^()]*)\)\s*;", text)
    require(match is not None, "Expected uniform or nonuniform vector field")
    value = np.array([float(x) for x in match[1].split()])
    require(value.shape == (3,) and np.all(np.isfinite(value)), "Invalid uniform vector")
    return np.tile(value, (count, 1))


def read_mesh(case):
    root = case/"constant/polyMesh"
    npoints, body = list_body(root/"points")
    points = np.array([[float(x) for x in triple.split()] for triple in re.findall(r"\(([^()]*)\)", body)])
    require(points.shape == (npoints, 3) and np.all(np.isfinite(points)), "Invalid points")
    nfaces, body = list_body(root/"faces")
    faces = []
    for n, content in re.findall(r"(\d+)\s*\(([^()]*)\)", body):
        ids = [int(x) for x in content.split()]
        require(len(ids) == int(n) and len(set(ids)) == len(ids), "Invalid face")
        faces.append(ids)
    require(len(faces) == nfaces, "Face count mismatch")
    no, body = list_body(root/"owner"); owner = np.array([int(x) for x in body.split()])
    nn, body = list_body(root/"neighbour"); neighbour = np.array([int(x) for x in body.split()])
    require(len(owner) == no == nfaces and len(neighbour) == nn, "Ownership count mismatch")
    _, body = list_body(root/"boundary")
    patches = {name: (int(re.search(r"nFaces\s+(\d+)", content)[1]),
                      int(re.search(r"startFace\s+(\d+)", content)[1]))
               for name, content in re.findall(r"(\w+)\s*\{([^{}]*)\}", body)}
    require(sum(n for n, _ in patches.values())+nn == nfaces, "Patch partition mismatch")
    return points, faces, owner, neighbour, patches


def independent_cells(points, faces, owner, neighbour):
    nc = int(max(owner.max(), neighbour.max())+1)
    vertices = [set() for _ in range(nc)]
    edges = [Counter() for _ in range(nc)]
    closure = np.zeros((nc, 3)); area_sum = np.zeros(nc)
    face_vectors = []
    for i, ids in enumerate(faces):
        polygon = points[ids]
        area = np.cross(polygon, np.roll(polygon, -1, axis=0)).sum(axis=0)/2
        face_vectors.append(area)
        for cell, sign in [(owner[i], 1)] + ([(neighbour[i], -1)] if i < len(neighbour) else []):
            vertices[cell].update(ids)
            closure[cell] += sign*area; area_sum[cell] += np.linalg.norm(area)
            for a, b in zip(ids, ids[1:]+ids[:1]):
                edges[cell][tuple(sorted((a, b)))] += 1
    require(all(all(n == 2 for n in counts.values()) for counts in edges),
            "Open/nonmanifold cell in independent edge audit")
    centres = np.zeros((nc, 3)); volumes = np.zeros(nc)
    for i, ids in enumerate(vertices):
        v = points[sorted(ids)]
        require(len(v) == 8, "Independent formula supports eight-vertex annular prisms")
        radius = np.hypot(v[:, 0], v[:, 1]); a, b = radius.min(), radius.max()
        half = np.max(np.abs(np.arctan2(v[:, 1], v[:, 0])))
        low, high = v[:, 2].min(), v[:, 2].max()
        require(0 < a < b and 0 < half < .1 and low < high, "Invalid prism extent")
        require(np.max(np.minimum(abs(radius-a), abs(radius-b))) < 1e-12,
                "Not a two-radius prism")
        require(np.max(np.minimum(abs(v[:, 2]-low), abs(v[:, 2]-high))) < 1e-12,
                "Not a two-plane prism")
        centres[i] = ((2/3)*math.cos(half)*(b*b+a*b+a*a)/(a+b), 0, (low+high)/2)
        volumes[i] = .5*math.sin(2*half)*(b-a)*(b+a)*(high-low)
    for i, ids in enumerate(faces):
        midpoint = points[ids].mean(axis=0)
        for cell, sign in [(owner[i], 1)] + ([(neighbour[i], -1)] if i < len(neighbour) else []):
            require(sign*np.dot(face_vectors[i], midpoint-centres[cell]) > 0,
                    "Face normal does not point outward from owning cell")
    return centres, volumes, np.array(face_vectors), float(np.max(np.linalg.norm(closure, axis=1)/area_sum))


def end_polygon_centroid(vertices):
    """Independent signed shoelace centroid for an actual planar axial face."""
    require(np.ptp(vertices[:, 2]) < 1e-12, "Expected a constant-z end face")
    xy = vertices[:, :2]; nxt = np.roll(xy, -1, axis=0)
    cross = xy[:, 0]*nxt[:, 1]-nxt[:, 0]*xy[:, 1]
    area = cross.sum()/2
    require(abs(area) > 0, "Zero end-face area")
    centre = np.sum((xy+nxt)*cross[:, None], axis=0)/(6*area)
    return np.array([*centre, vertices[0, 2]]), area


def flux_field(folder, owner, neighbour, patches):
    text = clean((folder/"phi").read_text())
    require(re.search(r"dimensions\s*\[\s*0\s+3\s+-1\s+0\s+0\s+0\s+0\s*\]", text),
            "phi is not volume flux")
    values = np.zeros(len(owner))
    values[:len(neighbour)] = scalar_value(text, "internalField", len(neighbour))
    boundary = block(text, "boundaryField")
    for name, (count, first) in patches.items():
        values[first:first+count] = scalar_value(block(boundary, name), "value", count)
    return values


def audit(case):
    manifest_path = case/"case_manifest.json"
    manifest = json.loads(manifest_path.read_text())
    cfg = manifest["config"]; rho = cfg["density_kg_m3"]
    angle = math.radians(manifest["wedge_angle_deg"]); scale = math.tau/angle
    for name, expected in manifest["inputs_sha256"].items():
        require(sha256(case/name) == expected, "Input hash mismatch: "+name)
    for name, expected in manifest.get("executed_mesh_sha256", {}).items():
        require(sha256(case/"constant/polyMesh"/name) == expected, "Mesh hash mismatch: "+name)
    points, faces, owner, neighbour, patches = read_mesh(case)
    centres, volumes, area_vectors, area_closure = independent_cells(points, faces, owner, neighbour)
    nc = len(centres)
    saved = np.loadtxt(case/"cell_profiles.csv", delimiter=",", skiprows=1)
    index = np.lexsort((centres[:, 0], np.round(centres[:, 2], 12)))
    saved = saved[np.lexsort((saved[:, 1], np.round(saved[:, 0], 12)))]
    require(saved.shape == (nc, 7), "Saved cell profile shape")
    centroid_error = max(float(np.max(abs(centres[index, 0]-saved[:, 1]))),
                         float(np.max(abs(centres[index, 2]-saved[:, 0]))))
    volume_error = float(np.max(abs(volumes[index]-saved[:, 6])/volumes[index]))
    times = sorted([p for p in case.iterdir() if p.is_dir() and re.fullmatch(r"\d+(\.\d+)?", p.name)],
                   key=lambda p: float(p.name))
    latest = times[-1]
    criteria = manifest["convergence_criteria"]
    separation = criteria["minimum_snapshot_iteration_separation"]
    earlier = [p for p in times[:-1] if float(latest.name)-float(p.name) >= separation-1e-9][-1]
    utext, ptext = (clean((latest/name).read_text()) for name in ("U", "p"))
    require(re.search(r"dimensions\s*\[\s*0\s+2\s+-2\s+0\s+0\s+0\s+0\s*\]", ptext),
            "p must be kinematic pressure before multiplying by density")
    velocity = vector_value(utext, "internalField", nc)
    pressure = scalar_value(ptext, "internalField", nc)*rho
    speed_scale = float(np.max(np.linalg.norm(velocity, axis=1)))
    # The symmetric one-cell wedge centres lie on positive x, so U_y is swirl.
    saved_vel = np.column_stack((saved[:, 4], saved[:, 3], saved[:, 2]))
    profile_velocity_error = float(np.max(abs(velocity[index]-saved_vel))/speed_scale)
    profile_pressure_error = float(np.max(abs(pressure[index]-saved[:, 5]))/cfg["delta_pressure_pa"])
    flux = flux_field(latest, owner, neighbour, patches)
    balance = np.bincount(owner, weights=flux, minlength=nc)
    balance -= np.bincount(neighbour, weights=flux[:len(neighbour)], minlength=nc)
    patch_flux = {name: float(flux[first:first+n].sum()) for name, (n, first) in patches.items()}
    axial = abs(patch_flux["back"])
    require(axial > 0, "Need a nonzero axial transport scale")
    local_flux_error = float(np.sum(abs(balance))/axial)
    global_flux_error = abs(sum(patch_flux.values()))/axial
    end_rows = {}; boundary_velocity_flux_diagnostics = {}
    ubound, pbound = block(utext, "boundaryField"), block(ptext, "boundaryField")
    for name in ("front", "back"):
        n, first = patches[name]
        uv = vector_value(block(ubound, name), "value", n)
        pp = scalar_value(block(pbound, name), "value", n)*rho
        phi = flux[first:first+n]
        centroids, signed_areas = zip(*(end_polygon_centroid(points[ids]) for ids in faces[first:first+n]))
        fc = np.array(centroids); signed_areas = np.array(signed_areas)
        require(np.all(signed_areas < 0) if name == "front" else np.all(signed_areas > 0),
                "Unexpected outward end-face orientation")
        independent_phi = signed_areas*uv[:, 2]
        rel = float(np.sum(abs(independent_phi-phi))/axial)
        boundary_velocity_flux_diagnostics[name] = {
            "relative_l1_difference": rel,
            "signed_net_difference_over_axial_flow": float(np.sum(independent_phi-phi)/axial),
        }
        r = np.hypot(fc[:, 0], fc[:, 1])
        angular_velocity_moment = fc[:, 0]*uv[:, 1]-fc[:, 1]*uv[:, 0]
        swirl = angular_velocity_moment/r
        radial = (fc[:, 0]*uv[:, 0]+fc[:, 1]*uv[:, 1])/r
        factor = .5*rho*scale
        flux_normal_velocity = phi/signed_areas
        reconstructed_speed_squared = uv[:, 0]**2+uv[:, 1]**2+flux_normal_velocity**2
        end_rows[name] = {
            "outward_volume_flux_m3_s": float(phi.sum()*scale),
            "outward_pressure_work_w": float(np.dot(pp, phi)*scale),
            "outward_kinetic_flux_w": float(factor*np.dot(np.sum(uv*uv, axis=1), phi)),
            "outward_axial_kinetic_flux_w": float(factor*np.dot(uv[:, 2]**2, phi)),
            "outward_swirl_kinetic_flux_w": float(factor*np.dot(swirl**2, phi)),
            "outward_radial_kinetic_flux_w": float(factor*np.dot(radial**2, phi)),
            "outward_kinetic_flux_using_phi_normal_velocity_w": float(factor*np.dot(reconstructed_speed_squared, phi)),
            "outward_axial_kinetic_flux_using_phi_normal_velocity_w": float(factor*np.dot(flux_normal_velocity**2, phi)),
            "outward_angular_momentum_flux_nm": float(rho*scale*np.dot(angular_velocity_moment, phi)),
            "full_annulus_planar_face_area_m2": float(abs(signed_areas).sum()*scale),
        }
    u0 = vector_value(clean((earlier/"U").read_text()), "internalField", nc)
    p0 = scalar_value(clean((earlier/"p").read_text()), "internalField", nc)*rho
    phi0 = flux_field(earlier, owner, neighbour, patches)
    n, first = patches["back"]; q0 = phi0[first:first+n].sum()
    stability = {
        "snapshot_iterations": [float(earlier.name), float(latest.name)],
        "velocity_relative_l2_change": float(np.linalg.norm(velocity-u0)/np.linalg.norm(velocity)),
        "velocity_relative_max_change": float(np.max(np.linalg.norm(velocity-u0, axis=1))/speed_scale),
        "pressure_change_over_imposed_pressure": float(np.max(abs(pressure-p0))/cfg["delta_pressure_pa"]),
        "axial_flux_relative_change": float(abs(patch_flux["back"]-q0)/axial),
    }
    log = (case/"log.simpleFoam").read_text()
    residuals = {}
    for component in ("Ux", "Uy", "Uz", "p"):
        matches = re.findall("Solving for "+component+r", Initial residual = ([^,\s]+)", log)
        require(len(matches) >= 20, "Missing residual history")
        residuals[component] = max(float(value) for value in matches[-20:])
    component_max = np.max(abs(velocity), axis=0)
    threshold = max(criteria["roundoff_component_absolute_speed_threshold_m_s"],
                    criteria["roundoff_component_relative_speed_threshold"]*speed_scale)
    active = [name for name, maximum in zip(("Ux", "Uy", "Uz"), component_max) if maximum >= threshold]
    iteration_tests = {
        "velocity_l2_change": stability["velocity_relative_l2_change"] <= criteria["velocity_l2_relative_change_max"],
        "velocity_max_change": stability["velocity_relative_max_change"] <= criteria["velocity_max_relative_change_max"],
        "pressure_change": stability["pressure_change_over_imposed_pressure"] <= criteria["pressure_change_over_imposed_pressure_max"],
        "axial_flux_change": stability["axial_flux_relative_change"] <= criteria["axial_flux_relative_change_max"],
        "significant_velocity_component_residuals": all(residuals[name] <= criteria["significant_component_initial_residual_max"] for name in active),
        "pressure_residual": residuals["p"] <= criteria["pressure_initial_residual_max"],
        "local_flux_closure": local_flux_error <= criteria["cellwise_flux_l1_relative_max"],
    }
    values = {
        "cell_centroid_max_absolute_difference_m": centroid_error,
        "cell_volume_max_relative_difference": volume_error,
        "profile_velocity_max_relative_difference": profile_velocity_error,
        "profile_pressure_max_relative_difference": profile_pressure_error,
        "cell_area_vector_closure_relative": area_closure,
        "cell_flux_l1_over_axial_wedge_flow": local_flux_error,
        "global_flux_imbalance_over_axial_wedge_flow": global_flux_error,
    }
    gates = {key: value <= THRESHOLDS[key] for key, value in values.items()}
    require(all(gates.values()), "Independent evidence gate failed: "+str(values))
    a = cfg["inner_radius_m"]; b = manifest["upstream_chamber"]["outer_radius_m"]
    omega = cfg["rpm"]*math.tau/60; outer_omega = cfg["outer_rpm"]*math.tau/60
    coef_a = (outer_omega*b*b-omega*a*a)/((b-a)*(b+a))
    coef_b = (omega-outer_omega)*a*a*b*b/((b-a)*(b+a))
    gx, gw = np.polynomial.legendre.leggauss(64)
    radius = (a+b)/2+(b-a)*gx/2
    radial_head = float((b-a)/2*np.dot(gw, rho*(coef_a*radius+coef_b/radius)**2/radius))
    evidence = ["case_manifest.json", "cell_profiles.csv", "convergence_audit.json", "log.simpleFoam", "log.checkMesh"]
    evidence += ["constant/polyMesh/"+name for name in ("points", "faces", "owner", "neighbour", "boundary")]
    evidence += [folder.name+"/"+name for folder in (earlier, latest) for name in ("U", "p", "phi")]
    return {
        "case": str(case), "cells": nc, "config": cfg, "wedge_angle_deg": manifest["wedge_angle_deg"],
        "all_manifest_input_and_mesh_hashes_match": True, "all_cell_edges_used_twice": True,
        "independent_geometry_and_field_gates": gates, "metrics": values,
        "iteration_stability": stability, "patch_volume_fluxes_unscaled_wedge_m3_s": patch_flux,
        "independent_iteration_audit": {
            "criteria_from_case_manifest": criteria, "tests": iteration_tests,
            "pass": all(iteration_tests.values()), "maximum_residual_over_last20_solves": residuals,
            "significant_velocity_components": active, "roundoff_component_absolute_threshold_m_s": threshold,
            "scope": "Convergence to a steady discrete solution, not spatial convergence or physical stability."
        },
        "boundary_velocity_flux_diagnostics": boundary_velocity_flux_diagnostics,
        "boundary_velocity_flux_scope": "Saved patch U dot face-area vector need not exactly equal the pressure-corrected solver phi for this collocated finite-volume boundary treatment. This is a discretization diagnostic, not a conservation failure or an identity gate. Q and pressure work use actual solver phi; both saved-U and phi-normal reconstructions are reported for kinetic flux.",
        "end_fluxes_scaled_to_full_annulus": end_rows,
        "inlet_couette_radial_equilibrium_pressure_difference_pa": radial_head,
        "radial_equilibrium_pressure_difference_over_imposed_axial_pressure": radial_head/cfg["delta_pressure_pa"],
        "inlet_boundary_interpretation": "Uniform imposed static pressure with Couette swirl is not a fully developed radial-equilibrium inlet. Changing RPM changes both wall rotation and imposed incoming angular momentum/kinetic flux.",
        "energy_balance_complete": False, "wall_torque_inferred": False,
        "scope": "Read-only evidence reduction. No spatial-convergence conclusion follows from one case; no physical leakage validation or rotor qualification.",
        "evidence_sha256": {name: sha256(case/name) for name in evidence},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cases", nargs="+", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    report = {
        "data_kind": "executed_independent_finite_entry_evidence_audit",
        "runtime": {"python": platform.python_version(), "numpy": np.__version__},
        "auditor_sha256": sha256(Path(__file__)),
        "independent_parser_sha256": sha256(Path(__file__).with_name("audit_openfoam_evidence.py")),
        "thresholds": THRESHOLDS,
        "cases": [audit(path.resolve()) for path in args.cases],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, allow_nan=False)+"\n")
    print(json.dumps({"cases": len(report["cases"]), "all_evidence_gates_pass": True,
                      "all_iteration_audits_pass": all(row["independent_iteration_audit"]["pass"] for row in report["cases"]),
                      "output": str(args.output), "sha256": sha256(args.output)}, indent=2))


if __name__ == "__main__":
    main()
