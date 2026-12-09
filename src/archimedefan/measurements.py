"""Calibrated fan-measurement reduction and reproducible synthetic examples.

The supplied examples are synthetic. No result from this module is evidence of
the performance or mechanical qualification of the printed prototype.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import csv
import io
import hashlib
import json
import math
from pathlib import Path
from typing import Any, Mapping, Sequence

import numpy as np
from scipy.integrate import trapezoid
from scipy.signal import welch

from .uncertainty import numerical_jacobian, standard_uncertainty, validate_covariance


SENSORS = ("rpm", "static_pressure_pa", "volume_flow_m3_s", "orifice_dp_pa",
           "voltage_v", "current_a", "torque_nm")
METADATA = ("record_id", "data_kind", "specimen_id", "point_id", "restriction_id",
            "calibration_session", "pair_id")
CSV_COLUMNS = (*METADATA, *SENSORS, "timestamp_utc", "notes")
METRIC_UNITS = {
    "rpm": "rev/min", "static_pressure_pa": "Pa", "volume_flow_m3_s": "m^3/s",
    "electrical_power_w": "W", "shaft_power_w": "W", "air_power_static_w": "W",
    "wire_to_air_static_efficiency": "1", "shaft_static_efficiency": "1",
    "torque_nm": "N m",
}


@dataclass(frozen=True)
class Calibration:
    """Corrected reading = scale * indicated reading + offset, in SI units.

    Uncertainties are standard uncertainties of calibration parameters, not
    repeatability per row. They are shared by every row of one calibration
    session. Convert certificate coverage factors/distributions before input.
    """
    scale: float = 1.0
    offset: float = 0.0
    standard_uncertainty_scale: float = 0.0
    standard_uncertainty_offset: float = 0.0
    reference: str = "not_supplied"


def _example_calibrations() -> dict[str, Calibration]:
    # Explicit teaching budget; none of these numbers is an instrument spec.
    return {
        "rpm": Calibration(1, 0, .001, .5, "illustrative_assumption"),
        "static_pressure_pa": Calibration(1, 0, .005, .2, "illustrative_assumption"),
        "volume_flow_m3_s": Calibration(1, 0, .01, .0001, "illustrative_assumption"),
        "orifice_dp_pa": Calibration(1, 0, .005, .1, "illustrative_assumption"),
        "voltage_v": Calibration(1, 0, .002, .01, "illustrative_assumption"),
        "current_a": Calibration(1, 0, .005, .001, "illustrative_assumption"),
        "torque_nm": Calibration(1, 0, .01, .00005, "illustrative_assumption"),
    }


@dataclass(frozen=True)
class MeasurementConfig:
    flow_method: str = "calibrated_volume"
    air_density_kg_m3: float = 1.2041
    air_density_standard_uncertainty_kg_m3: float = .012
    orifice_diameter_m: float = .050
    orifice_diameter_standard_uncertainty_m: float = .00005
    duct_diameter_m: float = .100
    duct_diameter_standard_uncertainty_m: float = .00005
    discharge_coefficient: float = .61
    discharge_coefficient_standard_uncertainty: float = .0122
    expansibility: float = 1.0
    expansibility_standard_uncertainty: float = .002
    calibrations: dict[str, Calibration | dict] = field(default_factory=_example_calibrations)
    calibration_correlations: list[dict] = field(default_factory=list)
    calibration_basis: str = "illustrative_assumed_standard_uncertainties"
    flow_calibration_reference: str = "illustrative_assumption_not_a_calibrated_rig"
    pressure_station_reference: str = "not_supplied"
    flow_station_reference: str = "not_supplied"
    repeat_basis: str = "independent_settled_repeats"
    coverage_factor: float = 2.0


def _number(value: Any, name: str) -> float:
    if isinstance(value, (bool, str, bytes)):
        raise ValueError(f"{name} must be a finite number")
    try:
        v = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"{name} must be a finite number") from exc
    if not math.isfinite(v):
        raise ValueError(f"{name} must be a finite number")
    return v


def _calibration(config: MeasurementConfig, sensor: str) -> Calibration:
    item = config.calibrations.get(sensor)
    if item is None:
        raise ValueError(f"missing explicit calibration for {sensor}")
    try:
        result = item if isinstance(item, Calibration) else Calibration(**item)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"invalid calibration for {sensor}") from exc
    for name in ("scale", "offset", "standard_uncertainty_scale", "standard_uncertainty_offset"):
        value = _number(getattr(result, name), f"{sensor}.{name}")
        if name.startswith("standard_uncertainty") and value < 0:
            raise ValueError("standard uncertainties must be non-negative")
    if result.scale <= 0:
        raise ValueError("calibration scale must be positive; supply readings with the documented polarity")
    if not isinstance(result.reference, str) or not result.reference.strip():
        raise ValueError("each calibration needs a reference or an explicit not_supplied label")
    return result


def validate_measurement_config(config: MeasurementConfig) -> None:
    if not isinstance(config, MeasurementConfig):
        raise ValueError("config must be MeasurementConfig")
    if config.flow_method not in {"calibrated_volume", "orifice"}:
        raise ValueError("flow_method must be calibrated_volume or orifice")
    if config.repeat_basis != "independent_settled_repeats":
        raise ValueError("mean uncertainty requires independent settled repeats, not raw correlated time samples")
    numeric = ("air_density_kg_m3", "air_density_standard_uncertainty_kg_m3",
               "orifice_diameter_m", "orifice_diameter_standard_uncertainty_m",
               "duct_diameter_m", "duct_diameter_standard_uncertainty_m",
               "discharge_coefficient", "discharge_coefficient_standard_uncertainty",
               "expansibility", "expansibility_standard_uncertainty", "coverage_factor")
    for name in numeric:
        number = _number(getattr(config, name), name)
        if "uncertainty" in name:
            if number < 0:
                raise ValueError(f"{name} must be non-negative")
        elif number <= 0:
            raise ValueError(f"{name} must be positive")
    if config.orifice_diameter_m >= config.duct_diameter_m:
        raise ValueError("orifice diameter must be smaller than duct diameter")
    if not isinstance(config.calibrations, dict) or set(config.calibrations) - set(SENSORS):
        raise ValueError("calibrations must use known sensor names")
    for sensor in SENSORS:
        _calibration(config, sensor)
    for name in ("calibration_basis", "flow_calibration_reference",
                 "pressure_station_reference", "flow_station_reference"):
        if not isinstance(getattr(config, name), str) or not getattr(config, name).strip():
            raise ValueError(f"{name} must identify its evidence or explicitly say not_supplied")


def measurement_observable_contract(config: MeasurementConfig = MeasurementConfig()) -> dict:
    """Name the actual equations without implying standard fan-test observables.

    Descriptors record the caller's station mapping; their presence is not
    verification. No pressure, kinetic-energy or density conversion is made.
    """
    def status(reference: str) -> str:
        return ("not_supplied" if reference.strip().lower() in {"not_supplied", "unprovided", "unknown"}
                else "description_supplied_not_independently_verified")
    return {
        "pressure": {
            "kind": "static_to_static",
            "equation": "p_static(outlet) - p_static(inlet)",
            "input_column": "static_pressure_pa",
            "station_reference": config.pressure_station_reference,
            "station_reference_status": status(config.pressure_station_reference),
            "standardized_fan_static_pressure_established": False,
            "distinction": "Outlet static minus inlet total pressure is a different observable. No inlet kinetic-pressure subtraction is inferred.",
        },
        "flow": {
            "reference": config.flow_station_reference,
            "station_reference_status": status(config.flow_station_reference),
            "method_quantity": ("volume_flow_at_flow_element_upstream_density" if config.flow_method == "orifice"
                                else "volume_flow_at_supplied_calibration_reference"),
            "delivered_fan_flow_equivalence": "not_verified",
            "geometric_flow_allocation": "none",
            "scope": "No density/reference-plane conversion or split between blade-passage, bypass and net housing flow is inferred from geometric areas.",
        },
        "efficiency": {
            "shaft_equation": "Q * (p_static(outlet) - p_static(inlet)) / (torque * omega)",
            "electrical_equation": "Q * (p_static(outlet) - p_static(inlet)) / (voltage * current)",
            "aggregation": "Mean of per-repeat derived quantities; not a ratio formed from unrelated group averages.",
            "legacy_metric_names": True,
            "standardized_fan_efficiency_established": False,
        },
        "comparison_scope": "Pressure and flow stations, density reference, leakage boundary and kinetic-energy accounting must be mapped before comparing rig observations with a model or a published fan curve. Equal geometric area alone does not establish that mapping.",
    }


def measurement_schema() -> dict:
    return {
        "columns": list(CSV_COLUMNS),
        "required_metadata": list(METADATA[:-1]),
        "optional_metadata": ["pair_id", "timestamp_utc", "notes"],
        "required_numeric": ["rpm", "static_pressure_pa", "voltage_v", "current_a"],
        "flow_columns": {"calibrated_volume": "volume_flow_m3_s", "orifice": "orifice_dp_pa"},
        "optional_numeric": ["torque_nm"],
        "data_kind_values": ["synthetic", "measured"],
        "row_definition": "One independently settled repeat, not a raw DAQ sample.",
        "pressure_definition": "Signed static-to-static rise: p_static(outlet) - p_static(inlet). Not outlet static minus inlet total pressure.",
        "observable_contract": measurement_observable_contract(),
        "torque_definition": "Shaft torque at the rotor after drivetrain losses; omit if not measured.",
        "calibration_session": "One session and shared instruments per reduction; split unrelated calibrations.",
    }


def parse_measurements_csv(text: str) -> list[dict]:
    """Parse the strict, explicitly unit-labelled interchange format."""
    if not isinstance(text, str):
        raise ValueError("CSV input must be text")
    reader = csv.DictReader(io.StringIO(text.lstrip("\ufeff")))
    if reader.fieldnames is None:
        raise ValueError("CSV is missing a header")
    if len(set(reader.fieldnames)) != len(reader.fieldnames):
        raise ValueError("duplicate CSV column names")
    unknown = set(reader.fieldnames) - set(CSV_COLUMNS)
    if unknown:
        raise ValueError(f"unknown CSV columns: {sorted(unknown)}")
    required = set(METADATA[:-1]) | {"rpm", "static_pressure_pa", "voltage_v", "current_a"}
    if required - set(reader.fieldnames):
        raise ValueError(f"missing CSV columns: {sorted(required - set(reader.fieldnames))}")
    rows = []
    for line, row in enumerate(reader, 2):
        if None in row:
            raise ValueError(f"CSV line {line} has extra cells")
        result = {}
        for key in CSV_COLUMNS:
            value = row.get(key, "")
            value = "" if value is None else value.strip()
            if key in SENSORS:
                if not value:
                    result[key] = None
                else:
                    try:
                        number = float(value)
                    except ValueError as exc:
                        raise ValueError(f"CSV line {line}: {key} is not numeric") from exc
                    if not math.isfinite(number):
                        raise ValueError(f"CSV line {line}: {key} must be finite")
                    result[key] = number
            else:
                result[key] = value
        rows.append(result)
        if len(rows) > 50000:
            raise ValueError("CSV exceeds the 50000-repeat processing resource limit")
    if not rows:
        raise ValueError("CSV contains no measurement rows")
    return rows


def load_measurements_csv(path: str | Path) -> list[dict]:
    return parse_measurements_csv(Path(path).read_text(encoding="utf-8-sig"))


def orifice_volume_flow(
    differential_pressure_pa: float, density_kg_m3: float, orifice_diameter_m: float,
    duct_diameter_m: float, discharge_coefficient: float, expansibility: float = 1.0,
) -> float:
    """Q=C*epsilon*A/sqrt(1-beta^4)*sqrt(2*dp/rho), upstream volume basis.

    C and epsilon must come from a justified calibration/model. This function
    does not implement ISO 5167 geometry, tap, Reynolds, installation checks or
    a discharge coefficient correlation, and cannot establish conformance.
    """
    values = locals().copy()
    for name, value in values.items():
        number = _number(value, name)
        if number < 0 or (name != "differential_pressure_pa" and number == 0):
            raise ValueError(f"{name} is outside the positive-flow equation domain")
    if orifice_diameter_m >= duct_diameter_m:
        raise ValueError("orifice diameter must be smaller than duct diameter")
    beta = orifice_diameter_m / duct_diameter_m
    area = math.pi * orifice_diameter_m**2 / 4.0
    value = discharge_coefficient * expansibility * area / math.sqrt(1.0-beta**4) * math.sqrt(2.0*differential_pressure_pa/density_kg_m3)
    if not math.isfinite(value):
        raise ValueError("orifice flow calculation produced a nonfinite result")
    return value


def _parameter_model(config: MeasurementConfig) -> tuple[list[str], np.ndarray, np.ndarray]:
    names, values, sigmas = [], [], []
    for sensor in SENSORS:
        cal = _calibration(config, sensor)
        for key in ("scale", "offset"):
            names.append(f"{sensor}.{key}")
            values.append(getattr(cal, key))
            sigmas.append(getattr(cal, f"standard_uncertainty_{key}"))
    if config.flow_method == "orifice":
        for name, uncertainty in (
            ("air_density_kg_m3", "air_density_standard_uncertainty_kg_m3"),
            ("orifice_diameter_m", "orifice_diameter_standard_uncertainty_m"),
            ("duct_diameter_m", "duct_diameter_standard_uncertainty_m"),
            ("discharge_coefficient", "discharge_coefficient_standard_uncertainty"),
            ("expansibility", "expansibility_standard_uncertainty"),
        ):
            names.append(name)
            values.append(getattr(config, name))
            sigmas.append(getattr(config, uncertainty))
    sigma = np.asarray(sigmas, dtype=float)
    covariance = np.diag(sigma**2)
    seen = set()
    if not isinstance(config.calibration_correlations, list):
        raise ValueError("calibration_correlations must be a list")
    for correlation in config.calibration_correlations:
        if not isinstance(correlation, dict) or set(correlation) != {"a", "b", "correlation"}:
            raise ValueError("correlation entries require a, b, correlation")
        aa, bb = correlation["a"], correlation["b"]
        if aa not in names or bb not in names or aa == bb:
            raise ValueError("correlations must name two distinct active calibration parameters")
        pair = frozenset((aa, bb))
        if pair in seen:
            raise ValueError("duplicate calibration correlation")
        seen.add(pair)
        value = _number(correlation["correlation"], "correlation")
        if not -1 <= value <= 1:
            raise ValueError("correlation must lie in [-1,1]")
        i, j = names.index(aa), names.index(bb)
        covariance[i, j] = covariance[j, i] = value*sigma[i]*sigma[j]
    validate_covariance(covariance, len(names))
    return names, np.asarray(values, dtype=float), covariance


def _reduced_row(row: Mapping[str, Any], config: MeasurementConfig, parameters: Mapping[str, float]) -> dict:
    corrected = {}
    for sensor in SENSORS:
        value = row.get(sensor)
        corrected[sensor] = None if value is None else parameters[f"{sensor}.scale"] * value + parameters[f"{sensor}.offset"]
    if config.flow_method == "calibrated_volume":
        flow = corrected["volume_flow_m3_s"]
    else:
        flow = orifice_volume_flow(corrected["orifice_dp_pa"], parameters["air_density_kg_m3"],
                                   parameters["orifice_diameter_m"], parameters["duct_diameter_m"],
                                   parameters["discharge_coefficient"], parameters["expansibility"])
    rpm, pressure = corrected["rpm"], corrected["static_pressure_pa"]
    electrical = corrected["voltage_v"] * corrected["current_a"]
    torque = corrected["torque_nm"]
    shaft = None if torque is None else torque * rpm * math.tau / 60
    air = pressure * flow
    return {
        "rpm": rpm, "static_pressure_pa": pressure, "volume_flow_m3_s": flow,
        "electrical_power_w": electrical, "shaft_power_w": shaft,
        "air_power_static_w": air,
        "wire_to_air_static_efficiency": air/electrical if electrical > 0 else None,
        "shaft_static_efficiency": air/shaft if shaft is not None and shaft > 0 else None,
        "torque_nm": torque,
    }


def reduce_measurements(rows: Sequence[Mapping[str, Any]], config: MeasurementConfig = MeasurementConfig()) -> dict:
    """Reduce independent repeat groups with shared calibration covariance.

    The reported estimate is mean(f(each repeat)), not f(mean(inputs)). Type A
    comes from the repeat-to-repeat variation of each derived quantity. Type B
    propagates the common calibration parameters through that same estimator.
    A one-repeat group reports unknown Type A and combined uncertainty, never
    a spurious zero repeat uncertainty.
    """
    validate_measurement_config(config)
    if not rows or len(rows) > 50000:
        raise ValueError("one to 50000 independent repeat rows are required")
    groups: dict[tuple[str, str], list[dict]] = {}
    record_ids, kinds, sessions = set(), set(), set()
    required_numeric = ["rpm", "static_pressure_pa", "voltage_v", "current_a",
                        "volume_flow_m3_s" if config.flow_method == "calibrated_volume" else "orifice_dp_pa"]
    for index, raw in enumerate(rows):
        if not isinstance(raw, Mapping):
            raise ValueError(f"row {index+1} must be an object")
        unknown = set(raw)-set(CSV_COLUMNS)
        if unknown:
            raise ValueError(f"row {index+1} has unknown fields {sorted(unknown)}")
        row = dict(raw)
        for key in METADATA[:-1]:
            if not isinstance(row.get(key), str) or not row[key].strip():
                raise ValueError(f"row {index+1} requires nonempty {key}")
        if row["record_id"] in record_ids:
            raise ValueError(f"duplicate record_id {row['record_id']}")
        record_ids.add(row["record_id"])
        kinds.add(row["data_kind"])
        sessions.add(row["calibration_session"])
        if row["data_kind"] not in {"synthetic", "measured"}:
            raise ValueError("data_kind must be synthetic or measured")
        for key in SENSORS:
            if row.get(key) is not None:
                row[key] = _number(row[key], f"row {index+1}.{key}")
        for key in required_numeric:
            if row.get(key) is None:
                raise ValueError(f"row {index+1} needs {key} for this measurement method")
        if row["rpm"] < 0:
            raise ValueError("rpm is a non-negative magnitude")
        if config.flow_method == "orifice" and row["orifice_dp_pa"] <= 0:
            raise ValueError("orifice reduction requires positive differential pressure; uncertainty at zero needs a nonlinear method")
        row.setdefault("pair_id", "")
        if not isinstance(row["pair_id"], str):
            raise ValueError("pair_id must be text")
        groups.setdefault((row["specimen_id"], row["point_id"]), []).append(row)
    if len(kinds) != 1:
        raise ValueError("do not mix synthetic and measured observations in a report")
    if len(sessions) != 1:
        raise ValueError("one shared calibration session per report is required; split unrelated sessions")
    kind = next(iter(kinds))
    names, parameters, covariance = _parameter_model(config)
    param_dict = dict(zip(names, parameters))
    scales = np.maximum.reduce([np.abs(parameters), np.sqrt(np.diag(covariance)), np.full(len(parameters), 1e-8)])
    output_groups = []
    for (specimen_id, point_id), samples in sorted(groups.items()):
        restrictions = {s["restriction_id"] for s in samples}
        if len(restrictions) != 1:
            raise ValueError("a specimen/point group must have a single restriction_id")
        pair_ids = [s["pair_id"] for s in samples if s["pair_id"]]
        if len(set(pair_ids)) != len(pair_ids):
            raise ValueError("pair_id must be unique within a group")
        reduced = [_reduced_row(row, config, param_dict) for row in samples]
        metrics = {}
        warnings = []
        for metric, unit in METRIC_UNITS.items():
            values = [row[metric] for row in reduced]
            if any(value is None for value in values):
                metrics[metric] = {"estimate": None, "unit": unit, "status": "unavailable_for_one_or_more_repeats",
                                   "combined_standard_uncertainty": None}
                continue
            y = np.asarray(values, dtype=float)
            if not np.all(np.isfinite(y)):
                raise ValueError("measurement equation produced nonfinite output")
            def estimator(p: np.ndarray) -> float:
                mapped = dict(zip(names, p))
                out = [_reduced_row(row, config, mapped)[metric] for row in samples]
                if any(v is None for v in out):
                    raise ValueError("measurement equation undefined near calibration inputs")
                return float(np.mean(out))
            jac = numerical_jacobian(estimator, parameters, scales)[0]
            ub = standard_uncertainty(jac, covariance)
            ua = float(y.std(ddof=1) / math.sqrt(len(y))) if len(y) >= 2 else None
            uc = math.hypot(ua, ub) if ua is not None else None
            estimate = float(y.mean())
            expanded = config.coverage_factor * uc if uc is not None else None
            metrics[metric] = {
                "estimate": estimate, "unit": unit,
                "status": "conditional_uncertainty" if uc is not None else "insufficient_repeats_for_type_a",
                "type_a_standard_uncertainty": ua, "type_b_standard_uncertainty": ub,
                "combined_standard_uncertainty": uc,
                "coverage_factor": config.coverage_factor, "expanded_uncertainty": expanded,
                "expanded_interval": [estimate-expanded, estimate+expanded] if expanded is not None else None,
                "shared_calibration_sensitivity": jac.tolist(),
                "repeat_standard_deviation": float(y.std(ddof=1)) if len(y) >= 2 else None,
            }
        if len(samples) < 2:
            warnings.append("A single repeat cannot estimate repeatability; combined uncertainty is unavailable.")
        if any(row["static_pressure_pa"] < 0 or row["volume_flow_m3_s"] < 0 for row in reduced):
            warnings.append("Signed negative pressure/flow is retained; this is outside a positive-flow fan-efficiency comparison.")
        if any(row["electrical_power_w"] <= 0 or (row["shaft_power_w"] is not None and row["shaft_power_w"] <= 0) for row in reduced):
            warnings.append("A nonpositive input power prevents the corresponding fan-efficiency calculation.")
        if any((row["wire_to_air_static_efficiency"] or 0) > 1 or (row["shaft_static_efficiency"] or 0) > 1 for row in reduced):
            warnings.append("A static efficiency exceeds unity: check pressure/flow definitions, calibration and input-power measurement.")
        for efficiency_name, power_name in (("wire_to_air_static_efficiency", "electrical_power_w"),
                                            ("shaft_static_efficiency", "shaft_power_w")):
            power_metric = metrics[power_name]
            if metrics[efficiency_name]["estimate"] is None:
                continue
            power_uncertainty = power_metric.get("combined_standard_uncertainty")
            if power_uncertainty is None:
                power_uncertainty = power_metric.get("type_b_standard_uncertainty")
            if power_uncertainty and power_metric["estimate"] <= 5 * power_uncertainty:
                metrics[efficiency_name]["linearization_status"] = "requires_nonlinear_assessment"
                warnings.append(f"{power_name} is close to its stated uncertainty scale; first-order {efficiency_name} uncertainty can be unreliable near the denominator boundary.")
        if config.flow_method == "orifice":
            cal = _calibration(config, "orifice_dp_pa")
            corrected_dp = [row["orifice_dp_pa"]*cal.scale+cal.offset for row in samples]
            dp_u = max(math.hypot(row["orifice_dp_pa"]*cal.standard_uncertainty_scale, cal.standard_uncertainty_offset) for row in samples)
            if min(corrected_dp) <= 5 * dp_u:
                warnings.append("Orifice dp is close to its uncertainty scale; first-order square-root propagation may be inadequate.")
        output_groups.append({
            "group_id": len(output_groups), "specimen_id": specimen_id, "point_id": point_id,
            "restriction_id": next(iter(restrictions)), "repeat_count": len(samples),
            "metrics": metrics, "warnings": warnings,
            "repeat_values": [{"record_id": s["record_id"], "pair_id": s["pair_id"], **r}
                              for s, r in zip(samples, reduced)],
        })
    notice = "Synthetic example observations; no fan performance was measured." if kind == "synthetic" else "User-labelled measured observations; authenticity, calibration and rig conformity are not verified by this software."
    active_sensors = set(required_numeric)
    if any(row.get("torque_nm") is not None for row in rows):
        active_sensors.add("torque_nm")
    references = {sensor: _calibration(config, sensor).reference for sensor in sorted(active_sensors)}
    missing_references = [sensor for sensor, reference in references.items()
                          if reference.strip().lower() in {"not_supplied", "unprovided", "unknown"}]
    if config.flow_calibration_reference.strip().lower() in {"not_supplied", "unprovided", "unknown"}:
        missing_references.append("flow_measurement_method")
    assumed_references = any(reference == "illustrative_assumption" for reference in references.values())
    assumed_references = assumed_references or config.flow_calibration_reference == "illustrative_assumption_not_a_calibrated_rig"
    evidence_status = ("incomplete_references" if missing_references else
                       "illustrative_assumptions" if assumed_references or "illustrative" in config.calibration_basis.lower()
                       else "references_supplied_not_independently_verified")
    report = {
        "schema_version": 1, "data_kind": kind, "notice": notice,
        "config": asdict(config), "calibration_session": next(iter(sessions)),
        "observable_contract": measurement_observable_contract(config),
        "calibration_evidence": {"status": evidence_status, "active_channel_references": references,
                                 "flow_calibration_reference": config.flow_calibration_reference,
                                 "missing_references": missing_references,
                                 "interpretation": "Software records references; it does not verify certificates or establish that the budget covers all significant effects."},
        "calibration_model": {"parameter_names": names, "parameter_values": parameters.tolist(),
                              "covariance": covariance.tolist(),
                              "assumption": "The same calibration parameters apply to every row; other parameters independent unless explicit correlations supplied."},
        "groups": output_groups,
        "interpretation": "Expanded uncertainty uses the stated coverage factor; coverage probability is not established. Repeat independence and the uncertainty budget must be justified separately.",
        "warnings": ["Legacy static-efficiency keys use static-to-static tap pressure rise. They are not standardized fan-static efficiency or total-pressure efficiency.",
            "Q and pressure must use a documented compatible fan measurement boundary; no density or reference-plane conversion is inferred.",
                     "Wire-to-air efficiency includes motor/controller losses and is not aerodynamic shaft efficiency.",
                     "Electrical power is mean of per-repeat V*I. For ripple or PWM, supply a synchronized power measurement; products of unrelated averages are inadequate.",
                     "No ISO/AMCA conformance is established; pressure tap layout, leakage, flow calibration and installation effects remain external requirements."]
    }
    if "illustrative" in config.calibration_basis.lower():
        report["warnings"].append("The uncertainty budget is illustrative; replace it with actual instrument and calibration evidence before interpreting physical comparisons.")
    if missing_references:
        report["warnings"].append("Calibration references are missing for: " + ", ".join(missing_references) + ". A supplied zero uncertainty must not be interpreted as evidence of exact physical measurement.")
    json.dumps(report, allow_nan=False)
    return report


def compare_measurement_groups(
    report: Mapping[str, Any], reference_group: int, candidate_group: int,
    matching: Mapping[str, float] | None = None,
    require_same_restriction: bool = True,
) -> dict:
    """Compare B-A using paired variation and common-calibration covariance.

    Default matching requires RPM within 1% and identical restriction labels.
    More controlled comparisons can require multiple quantities, e.g.
    {'rpm': .01, 'volume_flow_m3_s': .01}. No extrapolation or affinity-law
    normalization is silently performed.
    """
    if reference_group == candidate_group:
        raise ValueError("choose two distinct groups")
    groups = {group["group_id"]: group for group in report["groups"]}
    if reference_group not in groups or candidate_group not in groups:
        raise ValueError("unknown group_id")
    a, b = groups[reference_group], groups[candidate_group]
    matching = {"rpm": .01} if matching is None else dict(matching)
    if not matching:
        raise ValueError("at least one explicit matching quantity is required")
    if not isinstance(require_same_restriction, bool):
        raise ValueError("require_same_restriction must be a boolean")
    if not require_same_restriction and not (set(matching) & {"volume_flow_m3_s", "static_pressure_pa"}):
        raise ValueError("different restrictions require an explicit matched flow or pressure target")
    matches = {}
    eligible = not require_same_restriction or a["restriction_id"] == b["restriction_id"]
    for name, tolerance in matching.items():
        if name not in METRIC_UNITS or not math.isfinite(tolerance) or tolerance < 0:
            raise ValueError("matching requires known metrics and finite non-negative relative tolerances")
        va, vb = a["metrics"][name]["estimate"], b["metrics"][name]["estimate"]
        if va is None or vb is None:
            delta, matched = None, False
        else:
            scale = max(abs(va), abs(vb))
            delta = abs(vb-va)/scale if scale else 0.0
            matched = delta <= tolerance
        eligible = eligible and matched
        matches[name] = {"reference": va, "candidate": vb,
                         "relative_difference": delta, "tolerance_relative": tolerance, "matched": matched}
    result = {
        "data_kind": report["data_kind"], "notice": report["notice"],
        "reference_group": reference_group, "candidate_group": candidate_group,
        "reference_identity": {key: a[key] for key in ("specimen_id", "point_id", "restriction_id")},
        "candidate_identity": {key: b[key] for key in ("specimen_id", "point_id", "restriction_id")},
        "calibration_session": report["calibration_session"],
        "calibration_evidence": report.get("calibration_evidence"),
        "observable_contract": report.get("observable_contract", {"status": "not_supplied_in_report"}),
        "matching": matches,
        "matching_basis": "Point estimates within stated tolerances. Uncertainty of the match and slope-related bias from residual mismatch are not propagated.",
        "same_restriction_id": a["restriction_id"] == b["restriction_id"],
        "require_same_restriction": require_same_restriction,
        "comparison_status": "matched_within_declared_tolerances" if eligible else "not_matched_no_ranking",
        "metrics": {},
    }
    if not eligible:
        return result
    covariance = validate_covariance(report["calibration_model"]["covariance"])
    coverage = report["config"]["coverage_factor"]
    map_a = {row["pair_id"]: row for row in a["repeat_values"] if row["pair_id"]}
    map_b = {row["pair_id"]: row for row in b["repeat_values"] if row["pair_id"]}
    complete_pairing = (len(map_a) == a["repeat_count"] and len(map_b) == b["repeat_count"]
                        and set(map_a) == set(map_b))
    shared_pairs = set(map_a) & set(map_b)
    paired = complete_pairing and len(map_a) >= 2
    partial_pairing = bool(shared_pairs) and not complete_pairing
    result["pairing_evidence"] = {
        "reference_repeat_count": a["repeat_count"], "candidate_repeat_count": b["repeat_count"],
        "reference_identified_pairs": len(map_a), "candidate_identified_pairs": len(map_b),
        "shared_pair_count": len(shared_pairs), "complete_pairing": complete_pairing,
        "partial_pairing": partial_pairing,
    }
    if partial_pairing:
        result["repeat_comparison"] = "partially_paired_covariance_not_modelled"
        result["uncertainty_status"] = "partial_pairing_type_a_and_combined_unavailable"
        result["warnings"] = [
            "Pair IDs overlap incompletely. Cross-group repeat covariance is not modelled; Type A and combined uncertainty are unavailable. The observed group-mean contrast and shared calibration contribution are retained.",
            "Do not erase known pairing to obtain an independent-groups interval. Use a preregistered complete-pair analysis or an appropriate partially paired covariance model, retaining excluded observations and reasons.",
        ]
    elif complete_pairing:
        result["repeat_comparison"] = ("paired_independent_blocks" if paired
                                       else "paired_single_block_type_a_unavailable")
    else:
        result["repeat_comparison"] = "unpaired_independent_group_means"
    for name in METRIC_UNITS:
        ma, mb = a["metrics"][name], b["metrics"][name]
        if ma["estimate"] is None or mb["estimate"] is None:
            result["metrics"][name] = {"difference_candidate_minus_reference": None, "status": "unavailable"}
            continue
        delta = mb["estimate"] - ma["estimate"]
        ja, jb = np.asarray(ma["shared_calibration_sensitivity"]), np.asarray(mb["shared_calibration_sensitivity"])
        ub = standard_uncertainty(jb-ja, covariance)
        if partial_pairing:
            ua = None
        elif paired:
            differences = np.array([map_b[p][name]-map_a[p][name] for p in sorted(map_a)])
            ua = float(differences.std(ddof=1)/math.sqrt(len(differences)))
        else:
            ua = math.hypot(ma["type_a_standard_uncertainty"], mb["type_a_standard_uncertainty"]) if ma["type_a_standard_uncertainty"] is not None and mb["type_a_standard_uncertainty"] is not None else None
        uc = math.hypot(ua, ub) if ua is not None else None
        expanded = coverage*uc if uc is not None else None
        result["metrics"][name] = {
            "unit": METRIC_UNITS[name], "difference_candidate_minus_reference": delta,
            "type_a_standard_uncertainty": ua, "type_b_standard_uncertainty": ub,
            "combined_standard_uncertainty": uc, "coverage_factor": coverage,
            "expanded_uncertainty": expanded,
            "expanded_interval": [delta-expanded, delta+expanded] if expanded is not None else None,
            "type_b_if_calibrations_were_independent": math.hypot(ma["type_b_standard_uncertainty"], mb["type_b_standard_uncertainty"]),
        }
        if ma.get("linearization_status") == "requires_nonlinear_assessment" or mb.get("linearization_status") == "requires_nonlinear_assessment":
            result["metrics"][name]["linearization_status"] = "requires_nonlinear_assessment"
    result["interpretation"] = "Conditional difference estimate. Shared calibration may cancel partially; model/installation bias and coverage probability are not established. A synthetic comparison supports no physical ranking."
    if partial_pairing:
        result["interpretation"] += " Partial pairing leaves the Type A covariance model unresolved; no combined interval is supplied."
    return result


def time_series_spectrum(
    time_s: Sequence[float], values: Sequence[float], rpm: float | None = None,
    signal_unit: str = "arbitrary", calibration_reference: str = "",
    nperseg: int | None = None, jitter_tolerance: float = .01,
) -> dict:
    """Welch PSD and optional fixed-speed order axis; no inferred dBA or SPL.

    Variable-speed order tracking requires a tachometer and angle resampling,
    which this fixed-speed analysis does not implement. Nonuniform timing is
    rejected instead of silently treating it as uniform.
    """
    t, y = np.asarray(time_s, dtype=float), np.asarray(values, dtype=float)
    if t.ndim != 1 or y.shape != t.shape or len(t) < 16 or not np.all(np.isfinite(t)) or not np.all(np.isfinite(y)):
        raise ValueError("at least 16 finite, equally sized time/signal samples are required")
    dt = np.diff(t)
    if np.any(dt <= 0):
        raise ValueError("timestamps must increase strictly")
    if not math.isfinite(jitter_tolerance) or not 0 <= jitter_tolerance <= .1:
        raise ValueError("jitter_tolerance must lie between zero and 0.1")
    median_dt = float(np.median(dt))
    jitter = float(np.max(np.abs(dt-median_dt))/median_dt)
    if jitter > jitter_tolerance:
        raise ValueError("nonuniform sampling exceeds the declared timing tolerance; resampling needs a separate justified method")
    if signal_unit not in {"arbitrary", "V", "Pa", "m/s^2"}:
        raise ValueError("signal_unit must be arbitrary, V, Pa or m/s^2")
    if not isinstance(calibration_reference, str):
        raise ValueError("calibration_reference must be text")
    if signal_unit != "arbitrary" and not calibration_reference.strip():
        raise ValueError("physical signal units require a calibration reference")
    if rpm is not None and (_number(rpm, "rpm") <= 0):
        raise ValueError("fixed-speed order axis requires positive rpm")
    segment = min(1024, len(y)) if nperseg is None else nperseg
    if isinstance(segment, bool) or not isinstance(segment, int) or not 16 <= segment <= len(y):
        raise ValueError("nperseg must be an integer between 16 and sample count")
    fs = 1.0/median_dt
    if not math.isfinite(fs) or fs <= 0:
        raise ValueError("sampling interval is not numerically representable as a finite positive rate")
    if rpm is not None and rpm/60 <= 0:
        raise ValueError("rotation frequency is below numerical resolution")
    freq, psd = welch(y, fs=fs, window="hann", nperseg=segment, noverlap=segment//2,
                      detrend="constant", scaling="density")
    if not np.all(np.isfinite(freq)) or not np.all(np.isfinite(psd)):
        raise ValueError("spectral estimate overflowed or became nonfinite")
    integrated = float(trapezoid(psd, freq))
    result = {
        "method": "Welch_Hann_50percent_overlap_constant_detrend",
        "sample_count": len(y), "sample_rate_hz": fs, "maximum_relative_timing_jitter": jitter,
        "nperseg": segment, "frequency_hz": freq.tolist(), "psd": psd.tolist(),
        "psd_unit": f"({signal_unit})^2/Hz", "signal_unit": signal_unit,
        "fixed_speed_rpm": rpm, "order": (freq/(rpm/60)).tolist() if rpm is not None else None,
        "rms_from_psd": math.sqrt(max(0, integrated)),
        "calibration_reference": calibration_reference or "uncalibrated",
        "notice": "A fixed-speed spectrum only; no A weighting, sound level, acoustic power, balance acceptance or variable-speed order tracking is inferred.",
    }
    json.dumps(result, allow_nan=False)
    return result


def demo_rows(seed: int = 20261208) -> list[dict]:
    """Pure deterministic synthetic repeats; no filesystem or actual observations."""
    if isinstance(seed, bool) or not isinstance(seed, int) or seed < 0:
        raise ValueError("seed must be a non-negative integer")
    rng = np.random.default_rng(seed)
    rows = []
    for point, (pressure, flow, torque) in enumerate([(20.0, .04, .025), (40.0, .03, .030), (60.0, .015, .035)]):
        for repeat in range(8):
            common_rpm = rng.normal(0, .8)
            common_pressure = rng.normal(0, .3)
            # Randomized A/B order in each independent synthetic block.
            for specimen in rng.permutation(["example_A", "example_B"]):
                is_b = specimen == "example_B"
                row = {
                    "record_id": f"synthetic-{len(rows)+1:03d}", "data_kind": "synthetic",
                    "specimen_id": str(specimen), "point_id": f"load_{point+1}",
                    "restriction_id": f"hypothetical_restriction_{point+1}",
                    "calibration_session": "synthetic_same_instruments", "pair_id": f"block_{repeat+1}",
                    "rpm": 1000+common_rpm+rng.normal(0,.3),
                    "static_pressure_pa": pressure+([1.0,-.5,2.0][point] if is_b else 0)+common_pressure+rng.normal(0,.2),
                    "volume_flow_m3_s": flow+(0.0002 if is_b else 0)+rng.normal(0,.00015),
                    "orifice_dp_pa": None, "voltage_v": 12+rng.normal(0,.01),
                    "current_a": .45+.05*point+(.003 if is_b else 0)+rng.normal(0,.002),
                    "torque_nm": torque+(0.0003 if is_b else 0)+rng.normal(0,.0001),
                    "timestamp_utc": "", "notes": "Generated example; not prototype observations.",
                }
                rows.append(row)
    return rows


def synthetic_csv_text(seed: int = 20261208) -> str:
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=CSV_COLUMNS)
    writer.writeheader()
    writer.writerows(demo_rows(seed))
    return stream.getvalue()


def measurement_uncertainty_study(samples: int = 65536, seed: int = 20261209) -> dict:
    """Check first-order ratio propagation against assumed correlated draws.

    This is a numerical teaching study of Type B calibration distributions.
    Input distributions are explicitly assumed, not inferred from instruments.
    Draws with a nonpositive power denominator are counted, never silently
    discarded into a purported unconditional uncertainty estimate.
    """
    if isinstance(samples, bool) or not isinstance(samples, int) or not 128 <= samples <= 1000000:
        raise ValueError("samples must be an integer from 128 to 1000000")
    if isinstance(seed, bool) or not isinstance(seed, int) or seed < 0:
        raise ValueError("seed must be a non-negative integer")
    nominal_config = MeasurementConfig(calibration_correlations=[
        {"a": "voltage_v.scale", "b": "current_a.scale", "correlation": .6},
        {"a": "static_pressure_pa.scale", "b": "volume_flow_m3_s.scale", "correlation": -.25},
    ])
    boundary_cals = {name: Calibration(reference="assigned_normal_distribution") for name in SENSORS}
    boundary_cals["voltage_v"] = Calibration(1, 0, .002, .01, "assigned_normal_distribution")
    boundary_cals["current_a"] = Calibration(1, 0, .005, .001, "assigned_normal_distribution")
    boundary_config = MeasurementConfig(calibrations=boundary_cals,
        calibration_correlations=[{"a": "voltage_v.scale", "b": "current_a.offset", "correlation": .6}],
        calibration_basis="illustrative_assumed_correlated_normal_distributions")
    cases = [
        ("nominal_small_relative_uncertainty", nominal_config,
         {"static_pressure_pa": 40., "volume_flow_m3_s": .03, "voltage_v": 12., "current_a": .5}),
        ("power_denominator_near_zero", boundary_config,
         {"static_pressure_pa": 1., "volume_flow_m3_s": .00001, "voltage_v": 12., "current_a": .001}),
    ]
    outputs = []
    for index, (name, config, indications) in enumerate(cases):
        repeats = [{"record_id": f"study-{name}-{i}", "data_kind": "synthetic",
                    "specimen_id": "numerical_ratio_example", "point_id": name,
                    "restriction_id": "no_physical_rig", "calibration_session": "assumed_distribution",
                    "pair_id": f"repeat-{i}", "rpm": 1000., "torque_nm": None, **indications}
                   for i in range(2)]
        reduced = reduce_measurements(repeats, config)
        metric = reduced["groups"][0]["metrics"]["wire_to_air_static_efficiency"]
        power_metric = reduced["groups"][0]["metrics"]["electrical_power_w"]
        names, means, covariance = _parameter_model(config)
        sigmas = np.sqrt(np.diag(covariance))
        active = sigmas > 0
        correlation = covariance[np.ix_(active, active)] / np.outer(sigmas[active], sigmas[active])
        factor = np.linalg.cholesky(correlation)
        rng = np.random.default_rng(seed + index)
        draws = np.broadcast_to(means, (samples, len(means))).copy()
        draws[:, active] += (rng.standard_normal((samples, int(np.sum(active)))) @ factor.T) * sigmas[active]
        channels = {}
        for sensor in indications:
            channels[sensor] = (indications[sensor] * draws[:, names.index(sensor+".scale")]
                                + draws[:, names.index(sensor+".offset")])
        power = channels["voltage_v"] * channels["current_a"]
        positive = (channels["voltage_v"] > 0) & (channels["current_a"] > 0)
        numerator = channels["static_pressure_pa"] * channels["volume_flow_m3_s"]
        positive &= np.isfinite(power) & np.isfinite(numerator)
        efficiencies = numerator[positive] / power[positive]
        efficiencies = efficiencies[np.isfinite(efficiencies)]
        invalid = samples - len(efficiencies)
        standard = float(efficiencies.std(ddof=1)) if invalid == 0 else None
        # Eight independent batches quantify Monte Carlo sampling variation,
        # not physical uncertainty of the device or the assumed distributions.
        batch_values = [float(chunk.std(ddof=1)) for chunk in np.array_split(efficiencies, 8)] if invalid == 0 else []
        sampling_se = float(np.std(batch_values, ddof=1)/math.sqrt(8)) if batch_values else None
        power_u = power_metric["type_b_standard_uncertainty"]
        output = {
            "name": name, "data_kind": "assumed_calibration_distribution_study",
            "indicated_readings": indications, "config": asdict(config),
            "draw_provenance": {"distribution": "multivariate_normal_calibration_parameters",
                "generator": type(rng.bit_generator).__name__, "seed": seed+index, "samples": samples,
                "parameter_names": names, "parameter_means": means.tolist(),
                "parameter_covariance": covariance.tolist(),
                "factorization": "Cholesky of active standardized correlation matrix",
                "draws_sha256_float64_little_endian": hashlib.sha256(np.asarray(draws, dtype="<f8").tobytes()).hexdigest(),
                "first_four_parameter_draws": draws[:4].tolist()},
            "first_order_estimate": metric["estimate"],
            "first_order_type_b_standard_uncertainty": metric["type_b_standard_uncertainty"],
            "first_order_linearization_status": metric.get("linearization_status", "conditional_first_order"),
            "nonpositive_power_denominator_draws": int(np.sum(power <= 0)),
            "nonpositive_voltage_or_current_draws": int(np.sum(~((channels["voltage_v"] > 0) & (channels["current_a"] > 0)))),
            "invalid_draws": invalid, "invalid_fraction_of_assumed_draws": invalid/samples,
            "positive_power_within_one_standard_uncertainty_of_zero_fraction": float(np.mean((power > 0) & (power <= power_u))),
            "near_zero_power_threshold_w": power_u,
            "mc_standard_uncertainty_all_draws": standard,
            "mc_dispersion_scope": "Finite sampled dispersion only. An unbounded normal approximation does not establish valid physical tails or existence of exact ratio moments.",
            "mc_std_sampling_standard_error_estimate_eight_batches": sampling_se,
            "relative_std_difference_from_first_order": (standard/metric["type_b_standard_uncertainty"]-1) if standard is not None else None,
            "conditional_positive_power_efficiency_quantiles": {
                "probabilities": [.05, .5, .95],
                "values": np.quantile(efficiencies, [.05, .5, .95]).tolist() if len(efficiencies) else None,
                "conditioning": "Only finite draws with positive voltage and current; not an unconditional coverage interval."},
            "interpretation": ("All sampled denominators valid; compare numerical propagation methods under these assumed distributions."
                if invalid == 0 else "Invalid denominators present. No unconditional Monte Carlo standard uncertainty is reported; truncating draws changes the question."),
        }
        outputs.append(output)
    report = {"data_kind": "assumed_distribution_numerical_experiment", "samples_per_case": samples,
        "cases": outputs,
        "notice": "Calibration distributions are arbitrary declared assumptions. Fractions describe selected mathematical draws, not the probability of a real fan benefit or a physical coverage claim."}
    json.dumps(report, allow_nan=False)
    return report


def measurement_demo(output_dir: str | Path, seed: int = 20261208) -> dict:
    """Generate, reduce and compare labelled synthetic observations reproducibly."""
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    rows = demo_rows(seed)
    (output / "synthetic_measurements.csv").write_text(synthetic_csv_text(seed), encoding="utf-8")
    config = MeasurementConfig()
    report = reduce_measurements(rows, config)
    report["synthetic_generator"] = {"seed": seed, "description": "Arbitrary teaching examples A/B; not banded/conventional simulation or measured data."}
    report["comparisons"] = [compare_measurement_groups(report, i, i+3) for i in range(3)]
    t = np.arange(8192)/2048.0
    rng = np.random.default_rng(seed+1)
    signal = .15*np.sin(math.tau*50*t)+.05*np.sin(math.tau*200*t)+rng.normal(0,.01,len(t))
    report["synthetic_spectrum"] = time_series_spectrum(t, signal, rpm=3000, nperseg=2048)
    report["uncertainty_linearization_study"] = measurement_uncertainty_study(seed=seed+1)
    (output / "uncertainty_linearization_study.json").write_text(json.dumps(report["uncertainty_linearization_study"], indent=2, allow_nan=False)+"\n")
    (output / "measurement_reduction.json").write_text(json.dumps(report, indent=2, allow_nan=False)+"\n")
    (output / "measurement_config.json").write_text(json.dumps(asdict(config), indent=2, allow_nan=False)+"\n")
    with (output / "synthetic_signal.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["time_s", "signal_arbitrary_units", "data_kind"])
        writer.writerows(zip(t, signal, ["synthetic"]*len(t)))
    return report
