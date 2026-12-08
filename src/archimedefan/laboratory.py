"""Shared validated operations for the browser and command-line laboratory."""
from __future__ import annotations
from dataclasses import asdict, replace
from typing import Any

from .io import configure, dumps, native, provenance
from .research import evidence

AERO_EDITABLE = (
    "rpm", "density_kg_m3", "dynamic_viscosity_pa_s", "lift_slope_per_rad",
    "profile_cd0", "profile_cd2", "incidence_limit_deg",
    "splitter_lift_effectiveness", "tip_loss_coefficient",
    "gap_entrance_loss_coefficient", "ring_windage_multiplier", "radial_stations",
)


def bootstrap() -> dict:
    from .geometry import GeometryConfig, comparison_family, matching_contract
    from .aerodynamics import AeroConfig
    from .annular_gap import AnnularGapConfig
    from .structure import AnnulusConfig
    from .measurements import MeasurementConfig, measurement_schema, synthetic_csv_text
    base = GeometryConfig()
    defaults = asdict(AeroConfig())
    return {
        "version": "0.1.0", "evidence": evidence(),
        "geometry": asdict(base),
        "geometry_presets": {name: asdict(config) for name, config in comparison_family(base).items()},
        "matching": matching_contract(base),
        "aerodynamics": {k: defaults[k] for k in AERO_EDITABLE},
        "gap": asdict(AnnularGapConfig()),
        "structure": {**asdict(AnnulusConfig()), "elements": 64},
        "measurements": asdict(MeasurementConfig()),
        "measurement_schema": measurement_schema(),
        "synthetic_csv": synthetic_csv_text(),
    }


def geometry_operation(payload: dict) -> dict:
    from .geometry import GeometryConfig, build_mesh, geometry_metrics, validate_geometry, matching_contract
    config = configure(GeometryConfig, payload.get("config"))
    validation = validate_geometry(config)
    if not validation["valid"]:
        return {"config": asdict(config), "validation": validation, "mesh": None, "metrics": None}
    return {
        "data_kind": "unmeasured_parametric_proxy",
        "config": asdict(config), "validation": validation,
        "mesh": build_mesh(config), "metrics": geometry_metrics(config),
        "matching": matching_contract(config),
    }


def aerodynamics_operation(payload: dict) -> dict:
    from .geometry import GeometryConfig, comparison_family, require_valid, matching_contract
    from .aerodynamics import aero_from_geometry, compare_designs
    geometry = require_valid(configure(GeometryConfig, payload.get("geometry")))
    settings = payload.get("config", {})
    if not isinstance(settings, dict):
        raise ValueError("Aerodynamic config must be an object")
    unknown = set(settings) - set(AERO_EDITABLE)
    if unknown:
        raise ValueError("Geometry-derived fields cannot be overridden here: " + ", ".join(sorted(unknown)))
    rpm = settings.get("rpm", 1200.0)
    overrides = {k: v for k, v in settings.items() if k != "rpm"}
    configs = {name: aero_from_geometry(config, rpm=rpm, **overrides)
               for name, config in comparison_family(geometry).items()}
    # Preserve readable family labels while ensuring all geometry-derived values
    # originate in the actual CAD family, not a duplicate default parameter set.
    configs = {name: replace(config, name=name) for name, config in configs.items()}
    result = compare_designs(configs=configs, n_points=49)
    result["geometry"] = asdict(geometry)
    result["geometry_matching"] = matching_contract(geometry)
    result["input_closures"] = settings
    return result


def gap_operation(payload: dict) -> dict:
    from .annular_gap import AnnularGapConfig, solve_annular_gap, gap_convergence
    config = configure(AnnularGapConfig, payload.get("config"))
    if not isinstance(config.cells, int) or isinstance(config.cells, bool) or not 4 <= config.cells <= 2048:
        raise ValueError("Interactive cells must be an integer from 4 to 2048 (computational bound)")
    result = solve_annular_gap(config)
    result["convergence"] = gap_convergence(config)
    return result


def structure_operation(payload: dict) -> dict:
    from .structure import AnnulusConfig, solve_rotating_annulus
    settings = dict(payload.get("config", {}))
    elements = settings.pop("elements", 64)
    if isinstance(elements, bool) or not isinstance(elements, int) or not 2 <= elements <= 1024:
        raise ValueError("Interactive elements must be an integer from 2 to 1024 (computational bound)")
    return solve_rotating_annulus(configure(AnnulusConfig, settings), elements=elements)


def measurements_operation(payload: dict) -> dict:
    from .measurements import MeasurementConfig, parse_measurements_csv, reduce_measurements, compare_measurement_groups
    text = payload.get("csv")
    if not isinstance(text, str) or not text.strip():
        raise ValueError("A nonempty CSV string is required")
    if len(text) > 1_000_000:
        raise ValueError("Interactive CSV input is limited to one million characters")
    rows = parse_measurements_csv(text)
    if len(rows) > 5000:
        raise ValueError("Interactive CSV input is limited to 5000 rows")
    report = reduce_measurements(rows, configure(MeasurementConfig, payload.get("config")))
    if payload.get("comparison") is not None:
        comparison = payload["comparison"]
        if not isinstance(comparison, dict):
            raise ValueError("Comparison parameters must be an object")
        report["comparison"] = compare_measurement_groups(report, **comparison)
    return report


def dispatch(operation: str, payload: dict) -> dict:
    operations = {
        "geometry": geometry_operation, "aerodynamics": aerodynamics_operation,
        "gap": gap_operation, "structure": structure_operation,
        "measurements": measurements_operation,
    }
    if operation not in operations:
        raise ValueError("Unknown laboratory operation")
    if not isinstance(payload, dict):
        raise ValueError("Payload must be an object")
    result = native(operations[operation](payload))
    result["provenance"] = provenance()
    return result


def export_download(payload: dict) -> tuple[bytes, str, str]:
    from .geometry import GeometryConfig, build_mesh, require_valid
    from .cad import obj_text, stl_bytes, openscad_text
    config = require_valid(configure(GeometryConfig, payload.get("config")))
    kind = payload.get("format")
    if kind == "json":
        return dumps(asdict(config)).encode(), "application/json", "archimedefan-parameters.json"
    if kind == "scad":
        return openscad_text(config).encode(), "text/plain; charset=utf-8", "archimedefan-editable.scad"
    if kind == "obj":
        return obj_text(build_mesh(config)).encode(), "text/plain; charset=utf-8", "archimedefan-preview.obj"
    if kind == "stl":
        return stl_bytes(build_mesh(config)), "model/stl", "archimedefan-preview-components.stl"
    raise ValueError("Export format must be json, scad, obj or stl")
