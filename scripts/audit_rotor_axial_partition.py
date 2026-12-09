#!/usr/bin/env python3
"""Independently audit an actual mesh-aligned rotor axial-phi partition.

Uses this reviewer's ASCII readers and a planar shoelace area/centroid,
not the primary aerodynamic postprocessor or warped-polygon helper. Reads
saved evidence only; pressure-side leakage and reingestion are not inferred.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path
import platform
import re

import numpy as np

from audit_openfoam_evidence import block, clean, require, sha256
from audit_openfoam_entry_evidence import read_mesh, end_polygon_centroid, flux_field


THRESHOLDS = {"plane_vertex_z_tolerance_m": 1e-11, "radial_vertex_tolerance_m": 1e-10,
              "face_centroid_difference_m": 1e-12, "face_area_relative_difference": 1e-10,
              "face_flux_absolute_difference_m3_s": 1e-19, "bin_flux_absolute_difference_m3_s": 1e-18,
              "total_flow_relative_difference": 1e-6}


def minimum_polygon_radius(xy):
    """Exact minimum radius on this convex planar polygon, including its edges."""
    following = np.roll(xy, -1, axis=0)
    angle = np.arctan2(xy[:, 0]*following[:, 1]-xy[:, 1]*following[:, 0],
                       np.sum(xy*following, axis=1)).sum()
    if abs(angle) > math.pi:
        return 0.
    direction = following-xy
    length2 = np.sum(direction*direction, axis=1)
    require(np.all(length2 > 0), "Degenerate polygon edge")
    fraction = np.clip(-np.sum(xy*direction, axis=1)/length2, 0., 1.)
    return float(np.min(np.linalg.norm(xy+fraction[:, None]*direction, axis=1)))


def audit(path):
    primary = json.loads(path.read_text())
    case = Path(primary["original_case"])
    manifest = json.loads((case/"case_manifest.json").read_text())
    folder = case/format(primary["iteration"], "g")
    for name, digest in manifest["input_sha256"].items():
        require(sha256(case/name) == digest, "Original input differs from its recorded hash")
    for name, digest in manifest["source_mesh_file_sha256"].items():
        require(sha256(case/"constant/polyMesh"/name) == digest, "Original mesh hash differs")
    for name, digest in primary["original_file_sha256"].items():
        require(sha256(case/name) == digest, "Partition refers to different source evidence")
    mrf = block(clean((case/"constant/MRFProperties").read_text()), "rotorFrame")
    require(re.search(r"\baxis\s*\(0\s+0\s+1\)", mrf) and re.search(r"\borigin\s*\(0\s+0\s+0\)", mrf),
            "The axial frame proof requires the actual zero-origin z-axis rotation")
    omega = float(re.search(r"\bomega\s+([^;]+);", mrf)[1])
    require(math.isclose(omega, manifest["signed_omega_rad_s"], rel_tol=1e-12), "Actual frame speed differs")
    points, faces, owner, neighbour, patches = read_mesh(case)
    phi = flux_field(folder, owner, neighbour, patches)  # independently checks volume-flux dimensions
    nc = int(max(owner.max(), neighbour.max())+1)
    zlo = np.array([points[ids, 2].min() for ids in faces]); zhi = np.array([points[ids, 2].max() for ids in faces])
    cell_lo = np.full(nc, np.inf); cell_hi = np.full(nc, -np.inf)
    np.minimum.at(cell_lo, owner, zlo); np.maximum.at(cell_hi, owner, zhi)
    np.minimum.at(cell_lo, neighbour, zlo[:len(neighbour)])
    np.maximum.at(cell_hi, neighbour, zhi[:len(neighbour)])
    plane = primary["plane_z_m"]; tolerance = THRESHOLDS["plane_vertex_z_tolerance_m"]
    selected = np.flatnonzero((abs(zlo[:len(neighbour)]-plane) <= tolerance) &
                              (abs(zhi[:len(neighbour)]-plane) <= tolerance))
    require(len(selected) > 0, "No internal faces on the requested plane")
    geometry = manifest["effective_cfd_geometry"]
    hub = geometry["hub_diameter_mm"]/2000; outer = geometry["outer_diameter_mm"]/2000
    tip = outer-geometry["band_thickness_mm"]/1000; housing = manifest["housing_radius_m"]
    bins = {"blade_passage": (hub, tip), "tip_to_ring_outer": (tip, outer),
            "ring_outer_to_housing": (outer, housing)}
    csv_path = path.with_name("actual_plane_faces.csv")
    with csv_path.open(newline="") as stream:
        listed = list(csv.DictReader(stream))
    csv_rows = {int(row["face_index"]): row for row in listed}
    require(len(csv_rows) == len(listed) and set(csv_rows) == set(selected), "Saved plane-face inventory differs")
    values = {name: [] for name in bins}
    areas = {name: [] for name in bins}
    dips = {name: [] for name in bins}
    errors = {"face_centroid_max_difference_m": 0., "face_area_max_relative_difference": 0.,
              "face_flux_max_absolute_difference_m3_s": 0.}
    owner_sides = {"below_plane": 0, "above_plane": 0}
    frame_l1 = 0.
    for face_index in selected:
        vertices = points[faces[face_index]]
        centre, signed_area = end_polygon_centroid(vertices)
        sign = math.copysign(1, signed_area)
        own, nei = owner[face_index], neighbour[face_index]
        below = abs(cell_hi[own]-plane) <= tolerance and cell_lo[own] < plane-tolerance
        above = abs(cell_lo[own]-plane) <= tolerance and cell_hi[own] > plane+tolerance
        require((below and sign > 0 and abs(cell_lo[nei]-plane) <= tolerance and cell_hi[nei] > plane+tolerance) or
                (above and sign < 0 and abs(cell_hi[nei]-plane) <= tolerance and cell_lo[nei] < plane-tolerance),
                "Owner-neighbour axial sides disagree with the saved face orientation")
        owner_sides["below_plane" if below else "above_plane"] += 1
        radii = np.linalg.norm(vertices[:, :2], axis=1)
        matches = [name for name, (low, high) in bins.items()
                   if radii.min() >= low-THRESHOLDS["radial_vertex_tolerance_m"] and
                      radii.max() <= high+THRESHOLDS["radial_vertex_tolerance_m"]]
        require(len(matches) == 1, "A crossing/unclassified face cannot be silently assigned")
        region = matches[0]
        q = float(phi[face_index]*sign)
        values[region].append(q); areas[region].append(abs(signed_area))
        dips[region].append(max(0., bins[region][0]-minimum_polygon_radius(vertices[:, :2])))
        frame_velocity = np.cross([0., 0., omega], centre)
        frame_l1 += abs(float(np.dot(frame_velocity, [0., 0., signed_area])))
        row = csv_rows[int(face_index)]
        require(row["region"] == region and int(row["owner_cell"]) == own and int(row["neighbour_cell"]) == nei,
                "Primary face classification/addressing differs")
        target_centre = np.array([float(row[key]) for key in ("centroid_x_m", "centroid_y_m", "centroid_z_m")])
        errors["face_centroid_max_difference_m"] = max(errors["face_centroid_max_difference_m"], float(np.linalg.norm(centre-target_centre)))
        errors["face_area_max_relative_difference"] = max(errors["face_area_max_relative_difference"], abs(abs(signed_area)/float(row["oriented_axial_area_m2"])-1))
        errors["face_flux_max_absolute_difference_m3_s"] = max(errors["face_flux_max_absolute_difference_m3_s"], abs(q-float(row["saved_relative_volume_flux_toward_positive_z_m3_s"])))
    require(errors["face_centroid_max_difference_m"] <= THRESHOLDS["face_centroid_difference_m"] and
            errors["face_area_max_relative_difference"] <= THRESHOLDS["face_area_relative_difference"] and
            errors["face_flux_max_absolute_difference_m3_s"] <= THRESHOLDS["face_flux_absolute_difference_m3_s"],
            "Independent face reduction differs beyond the declared comparison tolerance")
    factor = manifest["full_annulus_multiplier"]
    require(factor > 0 and math.isclose(factor*manifest["sector_angle_deg"], 360., rel_tol=1e-12), "Invalid annulus scaling")
    delivered = manifest["full_housing_delivered_flow_m3_s"]
    regions = {}
    for name, bounds in bins.items():
        flux = np.array(values[name])*factor
        area = float(sum(areas[name])*factor)
        net = float(flux.sum()); forward = float(np.maximum(flux, 0).sum()); reverse = float(np.maximum(-flux, 0).sum())
        expected = primary["radial_bins"][name]
        for key, value in (("net_axial_volume_flux_m3_s", net), ("forward_axial_volume_flux_m3_s", forward),
                           ("reverse_axial_volume_flux_m3_s", reverse)):
            require(abs(expected[key]-value) <= THRESHOLDS["bin_flux_absolute_difference_m3_s"], "Radial-bin flux differs")
        require(expected["face_count"] == len(flux), "Radial-bin face count differs")
        require(abs(area-expected["actual_axial_area_m2"]) <= 1e-12*max(area, 1e-20), "Radial-bin polygon area differs")
        regions[name] = {"nominal_vertex_ring_edges_m": list(bounds), "actual_face_count": len(flux),
                         "actual_polygon_area_full_annulus_m2": area, "net_axial_flow_m3_s": net,
                         "positive_axial_flow_m3_s": forward, "reverse_axial_flow_m3_s": reverse,
                         "faces_with_reverse_axial_flux": int(np.sum(flux < 0)), "net_fraction_of_delivery": net/delivered,
                         "maximum_polygon_undershoot_of_nominal_inner_circle_m": max(dips[name], default=0.),
                         "faces_whose_polygon_enters_inside_nominal_inner_circle": sum(d > 1e-10 for d in dips[name])}
    total = sum(row["net_axial_flow_m3_s"] for row in regions.values())
    n, first = patches["outlet"]; outlet = float(phi[first:first+n].sum()*factor)
    require(abs(total/delivered-1) <= THRESHOLDS["total_flow_relative_difference"], "Cut does not reproduce declared delivery")
    require(abs(total/outlet-1) <= THRESHOLDS["total_flow_relative_difference"], "Cut does not close to actual outlet flux")
    require(frame_l1 == 0., "Nonzero frame-normal correction needs a different absolute-flux reduction")
    require(not geometry["banded"] or not values["tip_to_ring_outer"], "Banded solid interval has fluid faces")
    outside = regions["tip_to_ring_outer"]["net_axial_flow_m3_s"]+regions["ring_outer_to_housing"]["net_axial_flow_m3_s"]
    return {"case": str(case), "primary_partition_sha256": sha256(path), "primary_face_csv_sha256": sha256(csv_path),
            "original_file_sha256": primary["original_file_sha256"], "original_MRFProperties_sha256": sha256(case/"constant/MRFProperties"),
            "all_original_input_and_mesh_hashes_match": True, "plane_z_m": plane, "selected_internal_faces": len(selected),
            "owner_neighbour_orientation_checks": owner_sides, "comparison_errors": errors, "radial_bins": regions,
            "independent_total_axial_flow_m3_s": total, "declared_delivered_flow_m3_s": delivered,
            "cut_over_declared_delivery_minus_one": total/delivered-1, "cut_over_actual_outlet_minus_one": total/outlet-1,
            "absolute_frame_normal_correction_m3_s": frame_l1, "outside_blade_tip_net_fraction_of_delivery": outside/delivered,
            "status": "executed_independent_axial_partition_audit_pass",
            "bin_scope": "Actual polygonal vertex-ring topology. Curved circular boundaries are not reconstructed; the chordal inner-edge undershoot is quantified separately and is not a flow error estimate.",
            "observable_scope": "Signed axial throughflow/reversal on one saved plane. No pressure-side tip leakage, trajectory reingestion, energy budget or physical benefit is identified.",
            "flow_solver_executed": False, "spatial_solution_qualified": False, "physical_fan_validated": False,
            "physical_rotor_qualified": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("partitions", type=Path, nargs="+")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = {"data_kind": "executed_independent_rotor_axial_partition_audit", "thresholds": THRESHOLDS,
              "runtime": {"python": platform.python_version(), "numpy": np.__version__},
              "source_sha256": {name: sha256(Path(__file__).with_name(name)) for name in
                                (Path(__file__).name, "audit_openfoam_evidence.py", "audit_openfoam_entry_evidence.py")},
              "cases": [audit(path.resolve()) for path in args.partitions]}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, allow_nan=False)+"\n")
    print(json.dumps({"independently_audited_cases": len(report["cases"]), "all_checks_pass": True,
                      "output": str(args.output), "sha256": sha256(args.output)}))


if __name__ == "__main__":
    main()
