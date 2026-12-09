"""Conditional same-flow/static-to-static-pressure comparisons.

Matching a model output does not validate that output or prescribe an operating
point. The finite scan detects brackets; it is not a global uniqueness proof.
"""
from __future__ import annotations

from dataclasses import asdict, replace
import math
from pathlib import Path
from typing import Mapping

import numpy as np
from scipy.optimize import brentq

from .aerodynamics import AeroConfig, default_designs, evaluate_point, matching_contract, validate_aero
from .aerodynamics import PRESSURE_DEFINITION as AERO_PRESSURE_DEFINITION

PRESSURE_DEFINITION = (
    "Static-to-static rise across the ideal constant-open-area blade-passage "
    "stream tube, with equal axial velocity at its stations and declared loss "
    "deductions. Not outlet static minus inlet total pressure. Physical station "
    "areas, mixing and recovery must be specified before comparing measurements."
)


def _positive(value, name):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
        raise ValueError(name + " must be finite and positive")
    return float(value)


def _search_options(rpm_bounds, scan_points):
    if not isinstance(rpm_bounds, (list, tuple)) or len(rpm_bounds) != 2:
        raise ValueError("rpm_bounds must contain two finite increasing positive values")
    bounds = [_positive(v, "rpm_bound") for v in rpm_bounds]
    if bounds[0] >= bounds[1]:
        raise ValueError("rpm_bounds must increase")
    if isinstance(scan_points, bool) or not isinstance(scan_points, int) or not 17 <= scan_points <= 257:
        raise ValueError("scan_points must be an integer from 17 to 257")
    return bounds


def match_static_pressure(config: AeroConfig, flow_m3_s: float, target_pressure_pa: float,
                          rpm_bounds=(600., 2400.), *, scan_points=65) -> dict:
    """Find a single detected supported pressure root, retaining the scan."""
    validate_aero(config)
    flow = _positive(flow_m3_s, "flow_m3_s")
    target = _positive(target_pressure_pa, "target_pressure_pa")
    bounds = _search_options(rpm_bounds, scan_points)
    scans, candidates, failed = [], [], []
    tolerance = 1e-9 * max(1., target)
    for rpm in np.linspace(*bounds, scan_points):
        point = evaluate_point(replace(config, rpm=float(rpm)), flow)
        residual = point["pressure_pa"]-target if point["supported"] else None
        scans.append({"rpm": float(rpm), "supported": point["supported"],
                      "pressure_residual_pa": residual, "reason": point.get("reason")})
        if residual is not None and abs(residual) <= tolerance:
            candidates.append(float(rpm))

    def residual(rpm):
        point = evaluate_point(replace(config, rpm=float(rpm)), flow)
        if not point["supported"]:
            raise ValueError("Pressure root search crossed an unsupported state")
        return point["pressure_pa"]-target

    for left, right in zip(scans, scans[1:]):
        a, b = left["pressure_residual_pa"], right["pressure_residual_pa"]
        if a is None or b is None or abs(a) <= tolerance or abs(b) <= tolerance or a*b >= 0:
            continue
        try:
            candidates.append(float(brentq(residual, left["rpm"], right["rpm"], xtol=1e-8)))
        except (ValueError, RuntimeError) as exc:
            failed.append({"rpm_bracket": [left["rpm"], right["rpm"]], "reason": str(exc)})
    roots = []
    for rpm in sorted(candidates):
        if not roots or abs(rpm-roots[-1]) > 1e-6:
            roots.append(rpm)
    result = {"status": "unavailable", "match": None, "flow_m3_s": flow,
              "target_pressure_pa": target, "search_rpm_bounds": bounds,
              "scan": scans, "detected_root_rpm": roots, "failed_brackets": failed,
              "pressure_definition": PRESSURE_DEFINITION, "pressure_observable": dict(AERO_PRESSURE_DEFINITION),
              "search_scope": "Finite supported-point scan and bracket refinement; tangent roots or narrower disconnected branches may be missed. No global uniqueness proof or physical operating recommendation."}
    if len(roots) != 1 or failed:
        result["reason"] = "No single unambiguous detected supported pressure root in the numerical interval."
        return result
    point = evaluate_point(replace(config, rpm=roots[0]), flow)
    if not point["supported"] or abs(point["pressure_pa"]-target) > max(tolerance, 1e-7):
        result["reason"] = "Final model state did not satisfy the pressure residual gate."
        return result
    result.update(status="conditional_match", match=point,
                  pressure_residual_pa=point["pressure_pa"]-target)
    return result


def matched_duty_comparison(configs: Mapping[str, AeroConfig] | None = None, *,
                            flows_m3_s=(.05, .065, .075), pressure_factors=(.8, 1., 1.2),
                            reference_name="conventional_equal_blades", rpm_bounds=(600., 2400.),
                            scan_points=65) -> dict:
    """Select model pressure targets relative to the stated reference baseline."""
    designs = default_designs() if configs is None else dict(configs)
    if not 1 <= len(designs) <= 12 or reference_name not in designs:
        raise ValueError("Provide 1..12 designs including the named reference")
    flows, factors = list(flows_m3_s), list(pressure_factors)
    if not 1 <= len(flows) <= 12 or not 1 <= len(factors) <= 8:
        raise ValueError("Provide 1..12 flows and 1..8 pressure factors")
    flows = [_positive(v, "flow_m3_s") for v in flows]
    factors = [_positive(v, "pressure_factor") for v in factors]
    _search_options(rpm_bounds, scan_points)
    for config in designs.values():
        validate_aero(config)
    rows = []
    for fi, flow in enumerate(flows):
        baseline = evaluate_point(designs[reference_name], flow)
        for pi, factor in enumerate(factors):
            target = baseline["pressure_pa"]*factor if baseline["supported"] else None
            for name, config in designs.items():
                search = match_static_pressure(config, flow, target, rpm_bounds, scan_points=scan_points) if target is not None else {
                    "status": "unavailable", "match": None, "reason": "Reference baseline is outside the supported domain."}
                point = search["match"]
                rows.append({"flow_index": fi, "pressure_factor_index": pi, "name": name,
                             "flow_m3_s": flow, "pressure_factor": factor, "target_pressure_pa": target,
                             "reference_baseline_rpm": designs[reference_name].rpm,
                             "status": search["status"], "matched_rpm": point["rpm"] if point else None,
                             "pressure_pa": point["pressure_pa"] if point else None,
                             "shaft_power_w": point["shaft_power_w"] if point else None,
                             "static_efficiency": point["static_efficiency"] if point else None,
                             "pressure_residual_pa": point["pressure_pa"]-target if point else None,
                             "reason": search.get("reason", "Conditional same-flow and model-pressure match"),
                             "matched_point": point, "search": {k:v for k,v in search.items() if k != "match"}})
    by_id = {(r["flow_index"], r["pressure_factor_index"], r["name"]):r for r in rows}
    paired = []
    for row in rows:
        ref = by_id[row["flow_index"], row["pressure_factor_index"], reference_name]
        if row["name"] == reference_name or not row["matched_point"] or not ref["matched_point"]:
            continue
        delta = row["shaft_power_w"]-ref["shaft_power_w"]
        paired.append({"name": row["name"], "reference": reference_name,
                       "flow_m3_s": row["flow_m3_s"], "pressure_factor": row["pressure_factor"],
                       "target_pressure_pa": row["target_pressure_pa"],
                       "design_rpm": row["matched_rpm"], "reference_rpm": ref["matched_rpm"],
                       "shaft_power_delta_w": delta, "shaft_power_delta_fraction": delta/ref["shaft_power_w"],
                       "static_efficiency_delta": row["static_efficiency"]-ref["static_efficiency"]})
    return {"model": "matched_static_to_static_duty_conditional_v1", "pressure_definition": PRESSURE_DEFINITION, "pressure_observable": dict(AERO_PRESSURE_DEFINITION),
            "comparison_basis": "Same useful volumetric flow and model static-to-static pressure; separately solved speed and shaft input.",
            "reference_name": reference_name, "speed_is_matched": False, "shaft_power_is_matched": False,
            "flows_m3_s": flows, "pressure_factors": factors, "search_rpm_bounds": list(rpm_bounds),
            "scan_points": scan_points, "configurations": {k:asdict(v) for k,v in designs.items()},
            "matching": {k:matching_contract(v) for k,v in designs.items()}, "rows": rows, "paired": paired,
            "matched_rows": sum(r["matched_point"] is not None for r in rows), "physical_ranking_established": False,
            "interpretation": "Uncalibrated conditional duty matches. Pressure factors select numerical targets, not operating instructions. No motor/controller map, standardized fan-static conversion or physical performance ranking is supplied. Unsupported or ambiguous detected branches remain unavailable."}


def duty_matching_campaign(directory) -> dict:
    from .io import write_json
    import csv
    out = Path(directory)
    out.mkdir(parents=True, exist_ok=True)
    result = matched_duty_comparison()
    write_json(out / "matched_duty.json", result)
    rows = [{k:v for k,v in row.items() if k not in ("matched_point", "search")} for row in result["rows"]]
    with (out / "matched_duty.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    return result
