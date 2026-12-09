#!/usr/bin/env python3
"""Qualify native wall forces against exact laminar annular flow integrals.

Uses the independently qualified annular MRF case generator.  This is a
numerical toolchain check, not a rotor, stability, or physical safety test.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import importlib
import json
import math
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

import numpy as np

ROOT = Path(__file__).resolve().parents[1]


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def exact_inner_wall_loads(config, sector_angle_deg: float = 60.0) -> dict:
    """Force exerted by fluid on the inner cylinder, in physical SI units."""
    a, b, length = config.inner_radius_m, config.outer_radius_m, config.length_m
    mu = config.dynamic_viscosity_pa_s
    angle = math.radians(sector_angle_deg)
    omega_i, omega_o = config.rpm * math.tau / 60, config.outer_rpm * math.tau / 60
    delta = (b - a) * (b + a)
    # u_theta = A*r + B/r, hence tau_rtheta = -2*mu*B/r**2.
    coefficient_b = (omega_i - omega_o) * a * a * b * b / delta
    torque = -2 * mu * coefficient_b * length * angle
    # u_z = G/(4*mu) * [b**2-r**2-delta*ln(b/r)/ln(b/a)].
    # The fluid pulls the inner wall in the positive axial-flow direction.
    axial_force = angle * a * config.delta_pressure_pa / 4 * (
        -2 * a + delta / (a * math.log1p((b - a) / a)))
    return {
        "sector_angle_deg": sector_angle_deg,
        "inner_viscous_torque_z_nm": torque,
        "inner_viscous_axial_force_n": axial_force,
        "inner_pressure_torque_z_nm": 0.0,
        "inner_pressure_axial_force_n": 0.0,
        "sign_convention": "Fluid force on solid; positive inner-wall rotation gives negative resisting torque",
        "reference_surface": "Exact circular cylinder, before numerical polygonal wall approximation",
    }


def read_force_table(path: Path) -> dict:
    lines = [line.strip() for line in path.read_text().splitlines()
             if line.strip() and not line.lstrip().startswith("#")]
    if not lines:
        raise ValueError(f"Native force file contains no samples: {path}")
    rows = []
    for line in lines:
        stamp = float(line.split()[0])
        vectors = np.asarray([[float(v) for v in values.split()]
                              for values in re.findall(r"\(([^()]+)\)", line)])
        if vectors.shape not in ((3, 3), (4, 3)) or not np.all(np.isfinite(vectors)) or not math.isfinite(stamp):
            raise ValueError(f"Malformed native force sample: {path}")
        scale = max(float(np.max(np.abs(vectors))), 1e-30)
        if np.max(np.abs(vectors[0] - np.sum(vectors[1:], axis=0))) > scale * 1e-11:
            raise ValueError(f"Native total does not equal its force components: {path}")
        rows.append((stamp, vectors))
    if any(rows[i][0] <= rows[i-1][0] for i in range(1, len(rows))):
        raise ValueError(f"Non-increasing native force sample times: {path}")
    last = rows[-1]
    return {"sample_count": len(rows), "last_iteration": last[0],
            "total": last[1][0].tolist(), "pressure": last[1][1].tolist(),
            "viscous": last[1][2].tolist(),
            "porous": last[1][3].tolist() if len(last[1]) == 4 else [0.0, 0.0, 0.0],
            "last_relative_change": float(np.linalg.norm(rows[-1][1][0] - rows[-2][1][0]) /
                                          max(np.linalg.norm(rows[-1][1][0]), 1e-30)) if len(rows) > 1 else None,
            "sha256": sha256(path)}


def inspect_forces(case: Path, config, final_iteration: float) -> dict:
    directory = case / "postProcessing/innerForces/0"
    force = read_force_table(directory / "force.dat")
    moment = read_force_table(directory / "moment.dat")
    if force["last_iteration"] != final_iteration or moment["last_iteration"] != final_iteration:
        raise ValueError("Native force output does not reach the converged solution iteration")
    reference = exact_inner_wall_loads(config)
    torque = reference["inner_viscous_torque_z_nm"]
    axial = reference["inner_viscous_axial_force_n"]
    return {"native_force": force, "native_moment": moment, "exact_reference": reference,
            "viscous_torque_relative_error": abs(moment["viscous"][2] / torque - 1),
            "viscous_axial_force_relative_error": abs(force["viscous"][2] / axial - 1),
            "pressure_torque_over_viscous_reference": abs(moment["pressure"][2] / torque),
            "pressure_axial_force_over_viscous_reference": abs(force["pressure"][2] / axial)}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-directory", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--source-root", type=Path, default=ROOT,
                        help="Repository containing the annular MRF runner; defaults to this repository")
    parser.add_argument("--levels", nargs="+", default=["8:64", "16:128", "32:256"])
    parser.add_argument("--include-reverse", action="store_true",
                        help="Also verify the final grid at negative physical/frame rotation")
    args = parser.parse_args()
    try:
        levels = [tuple(map(int, item.split(":"))) for item in args.levels]
        if not levels or len(levels) > 3 or any(len(v) != 2 or not 8 <= v[0] <= 32 or not 64 <= v[1] <= 256 for v in levels):
            raise ValueError()
    except ValueError:
        parser.error("Use one to three radial:angular levels, each within the declared 8..32 and 64..256 benchmark ranges")
    if args.output.exists():
        parser.error("Use a fresh output directory to retain prior evidence")
    source_root = args.source_root.resolve()
    sys.path[:0] = [str(source_root / "scripts"), str(source_root / "src")]
    mrf = importlib.import_module("run_openfoam_mrf_annulus")
    project = args.project_directory.resolve()
    env = mrf.base.source_openfoam_environment(project / "etc/bashrc")
    if not env or not mrf.base.openfoam_environment_ready(env):
        raise RuntimeError("The isolated official runtime environment is unavailable")
    args.output.mkdir(parents=True)
    executable = Path(shutil.which("simpleFoam", path=env["PATH"])).resolve()
    if not executable.is_relative_to(project):
        raise RuntimeError("simpleFoam resolves outside the explicitly selected project")
    library = executable.parent.parent / "lib/libforces.so"
    sources = [Path(__file__).resolve(), source_root / "scripts/run_openfoam_mrf_annulus.py",
               source_root / "scripts/run_openfoam_annulus.py", source_root / "src/archimedefan/foam_io.py",
               source_root / "src/archimedefan/annular_gap.py"]
    summary = {"model": "native_force_toolchain_qualification_v1", "status": "executing",
               "started_at_utc": datetime.now(timezone.utc).isoformat(),
               "runtime": {"project_directory": str(project), "version_environment": env.get("WM_PROJECT_VERSION"),
                           "simpleFoam_sha256": sha256(executable), "libforces_sha256": sha256(library),
                           "libOpenFOAM_sha256": sha256(library.parent / "libOpenFOAM.so")},
               "source_sha256": {str(p): sha256(p) for p in sources},
               "criteria": {"finest_velocity_flow_relative_error_max": .002,
                            "finest_pressure_shape_relative_error_max": .01,
                            "finest_force_torque_relative_error_max": .002,
                            "frame_force_and_velocity_relative_difference_max": .002,
                            "pressure_zero_load_scaled_max": 1e-8,
                            "cellwise_relative_flux_l1_max": 1e-8},
               "rows": [], "frame_comparisons": [],
               "not_a_rotor_performance_or_safety_result": True}
    output = args.output / "force_qualification.json"
    start = time.monotonic()
    failed = False
    work = [(radial, angular, 10.0) for radial, angular in levels]
    if args.include_reverse:
        work.append((*levels[-1], -10.0))
    for radial, angular, physical_rpm in work:
        completed = {}
        for frame in (0.0, physical_rpm):
            name = f"n{radial}_a{angular}_physical{physical_rpm:g}_frame{frame:g}".replace("-", "minus")
            case = (args.output / name).resolve()
            config = mrf.AnnularGapConfig(inner_radius_m=.08, outer_radius_m=.081, length_m=.006,
                                          rpm=physical_rpm, delta_pressure_pa=.01, cells=radial)
            try:
                row = mrf.execute_case(case, config, angular, frame, iterations=4000, timeout=240,
                                       forces=True, env=env)
                row["force_verification"] = inspect_forces(case, config, row["last_iteration"])
                completed[frame] = (case, row)
            except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as error:
                failed = True
                row = {"status": "execution_failed", "error": str(error), "radial_cells": radial,
                       "angular_cells": angular, "frame_rpm": frame, "physical_wall_rpm": physical_rpm}
            row["case"] = name
            summary["rows"].append(row)
            summary["elapsed_seconds"] = time.monotonic() - start
            output.write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n")
            print(json.dumps({"case": name, "status": row["status"],
                              "forces": row.get("force_verification", {})}, allow_nan=False), flush=True)
        if len(completed) == 2:
            first, first_row = completed[0.0]
            second, second_row = completed[physical_rpm]
            first_u = mrf.base.read_vector_field(mrf.base.latest_time(first) / "U")
            second_u = mrf.base.read_vector_field(mrf.base.latest_time(second) / "U")
            first_f, second_f = first_row["force_verification"], second_row["force_verification"]
            summary["frame_comparisons"].append({"radial_cells": radial, "angular_cells": angular,
                "physical_wall_rpm": physical_rpm, "frames_rpm": [0.0, physical_rpm],
                "absolute_velocity_relative_l2_difference": float(np.linalg.norm(second_u - first_u) / np.linalg.norm(first_u)),
                "axial_flow_relative_difference": abs(second_row["flow_m3_s"] / first_row["flow_m3_s"] - 1),
                "viscous_torque_relative_difference": abs(second_f["native_moment"]["viscous"][2] / first_f["native_moment"]["viscous"][2] - 1),
                "viscous_axial_force_relative_difference": abs(second_f["native_force"]["viscous"][2] / first_f["native_force"]["viscous"][2] - 1)})
    finest = [r for r in summary["rows"] if (r["radial_cells"], r["angular_cells"]) == levels[-1]]
    expected_count = 4 if args.include_reverse else 2
    flow_gate = len(finest) == expected_count and all(r.get("status") == "executed_exact_reference_comparison"
        and max(r["flow_relative_error"], r["axial_velocity_relative_l2"], r["swirl_velocity_relative_l2"]) <= .002
        and r["radial_pressure_shape_relative_l2"] <= .01
        and r["mass_conservation"]["sum_abs_cell_flux_imbalance_over_axial_flux"] <= 1e-8 for r in finest)
    force_gate = len(finest) == expected_count and all("force_verification" in r and
        max(r["force_verification"]["viscous_torque_relative_error"], r["force_verification"]["viscous_axial_force_relative_error"]) <= .002
        and max(r["force_verification"]["pressure_torque_over_viscous_reference"], r["force_verification"]["pressure_axial_force_over_viscous_reference"]) <= 1e-8 for r in finest)
    comparisons = [r for r in summary["frame_comparisons"] if (r["radial_cells"], r["angular_cells"]) == levels[-1]]
    frame_gate = len(comparisons) == expected_count // 2 and all(max(r[key] for key in
        ("absolute_velocity_relative_l2_difference", "axial_flow_relative_difference", "viscous_torque_relative_difference", "viscous_axial_force_relative_difference")) <= .002 for r in comparisons)
    summary.update({"finest_flow_gate_pass": flow_gate, "finest_force_gate_pass": force_gate,
                    "finest_frame_gate_pass": frame_gate, "elapsed_seconds": time.monotonic() - start})
    summary["status"] = "executed_qualification_pass" if not failed and flow_gate and force_gate and frame_gate else "executed_criteria_not_met"
    output.write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n")
    print(json.dumps({key: summary[key] for key in ("status", "finest_flow_gate_pass", "finest_force_gate_pass", "finest_frame_gate_pass", "elapsed_seconds")}))
    return int(summary["status"] != "executed_qualification_pass")


if __name__ == "__main__":
    raise SystemExit(main())
