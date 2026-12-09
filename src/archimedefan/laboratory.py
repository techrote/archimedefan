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
    from .conventional_geometry import ConventionalConfig, conventional_reference_family
    from .aerodynamics import AeroConfig, DEFAULT_CLOSURE_RANGES
    from .annular_gap import AnnularGapConfig
    from .structure import AnnulusConfig
    from .measurements import MeasurementConfig, measurement_schema, synthetic_csv_text
    from .experimental_design import ExperimentDesignConfig
    from .tip_coupling import TipCouplingConfig
    base = GeometryConfig()
    defaults = asdict(AeroConfig())
    return {
        "version": "0.1.0", "evidence": evidence(),
        "geometry": asdict(base),
        "geometry_presets": {name: asdict(config) for name, config in comparison_family(base).items()},
        "conventional_geometry": asdict(ConventionalConfig()),
        "conventional_presets": {name: asdict(config) for name, config in conventional_reference_family().items()},
        "matching": matching_contract(base),
        "aerodynamics": {k: defaults[k] for k in AERO_EDITABLE},
        "closure_ranges": DEFAULT_CLOSURE_RANGES,
        "gap": asdict(AnnularGapConfig()),
        "structure": {**asdict(AnnulusConfig()), "elements": 64},
        "measurements": asdict(MeasurementConfig()),
        "measurement_schema": measurement_schema(),
        "synthetic_csv": synthetic_csv_text(),
        "planning": asdict(ExperimentDesignConfig()),
        "tip_coupling": asdict(TipCouplingConfig()),
    }


def geometry_operation(payload: dict) -> dict:
    family = payload.get("geometry_family", "helical")
    if family == "conventional_axial_unmatched":
        from .conventional_geometry import ConventionalConfig, build_conventional_mesh, conventional_metrics, validate_conventional
        config = configure(ConventionalConfig, payload.get("config"))
        validation = validate_conventional(config)
        return {
            "data_kind": "unmeasured_parametric_proxy", "geometry_family": family,
            "config": asdict(config), "validation": validation,
            "mesh": build_conventional_mesh(config) if validation["valid"] else None,
            "metrics": conventional_metrics(config) if validation["valid"] else None,
            "aerodynamic_results": "unavailable_for_this_geometry_family",
        }
    if family != "helical":
        raise ValueError("Unknown geometry family")
    from .geometry import GeometryConfig, build_mesh, geometry_metrics, validate_geometry, matching_contract
    config = configure(GeometryConfig, payload.get("config"))
    validation = validate_geometry(config)
    if not validation["valid"]:
        return {"config": asdict(config), "validation": validation, "mesh": None, "metrics": None}
    return {
        "data_kind": "unmeasured_parametric_proxy",
        "geometry_family": "helical",
        "config": asdict(config), "validation": validation,
        "mesh": build_mesh(config), "metrics": geometry_metrics(config),
        "matching": matching_contract(config),
    }


def _aerodynamic_family(payload: dict):
    from .geometry import GeometryConfig, comparison_family, require_valid, matching_contract
    from .aerodynamics import aero_from_geometry
    if payload.get("geometry_family", "helical") != "helical":
        raise ValueError("Aerodynamic results are unavailable for the independent conventional axial family. Select a matched helical control to use this model.")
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
    return geometry, settings, configs


def aerodynamics_operation(payload: dict) -> dict:
    from .geometry import matching_contract
    from .aerodynamics import compare_designs
    geometry, settings, configs = _aerodynamic_family(payload)
    result = compare_designs(configs=configs, n_points=49)
    result["geometry"] = asdict(geometry)
    result["geometry_matching"] = matching_contract(geometry)
    result["input_closures"] = settings
    return result


def sensitivity_operation(payload: dict) -> dict:
    from .aerodynamics import uncertainty_comparison
    geometry, settings, configs = _aerodynamic_family(payload)
    samples = payload.get("samples", 32)
    seed = payload.get("seed", 50401)
    if isinstance(samples, bool) or not isinstance(samples, int) or not 8 <= samples <= 256:
        raise ValueError("Interactive samples must be an integer from 8 to 256; these are assigned scenarios, not physical trials")
    if isinstance(seed, bool) or not isinstance(seed, int) or not 0 <= seed <= 2**32-1:
        raise ValueError("seed must be an integer from 0 to 2^32-1")
    result = uncertainty_comparison(configs, flow_m3_s=payload.get("flow_m3_s", .075), samples=samples, seed=seed,
                                    closure_ranges=payload.get("closure_ranges"))
    result["geometry"] = asdict(geometry)
    result["input_closures"] = settings
    return result


def matched_power_operation(payload: dict) -> dict:
    from .aerodynamics import matched_power_comparison
    geometry, settings, configs = _aerodynamic_family(payload)
    result = matched_power_comparison(
        configs, flows_m3_s=[payload.get("flow_m3_s", .075)],
        power_factors=[payload.get("power_factor", 1.)],
        reference_name=payload.get("reference_name", "conventional_equal_blades"),
        rpm_bounds=tuple(payload.get("rpm_bounds", [600., 2400.])),
    )
    result["geometry"] = asdict(geometry)
    result["input_closures"] = settings
    return result


def matched_duty_operation(payload: dict) -> dict:
    from .duty_matching import matched_duty_comparison
    geometry, settings, configs = _aerodynamic_family(payload)
    result = matched_duty_comparison(
        configs, flows_m3_s=[payload.get("flow_m3_s", .075)],
        pressure_factors=[payload.get("pressure_factor", 1.)],
        reference_name=payload.get("reference_name", "conventional_equal_blades"),
        rpm_bounds=payload.get("rpm_bounds", [600., 2400.]),
    )
    result["geometry"] = asdict(geometry)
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


def tip_coupling_operation(payload: dict) -> dict:
    from .tip_coupling import TipCouplingConfig, solve_tip_coupling
    if set(payload) - {"config"}:
        raise ValueError("The dimensionless coupling counterexample accepts only its separate config; no rotor geometry, material or speed mapping is identified")
    return solve_tip_coupling(configure(TipCouplingConfig, payload.get("config")))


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


def planning_operation(payload: dict) -> dict:
    from .experimental_design import ExperimentDesignConfig, plan_paired_efficiency_experiment
    return plan_paired_efficiency_experiment(configure(ExperimentDesignConfig, payload.get("config")))


def solver_evidence_operation(payload: dict) -> dict:
    from .solver_evidence import archived_annular_evidence
    if payload:
        raise ValueError("Archived solver cases have fixed inputs; this operation accepts no geometry or solver overrides")
    return archived_annular_evidence()


def dispatch(operation: str, payload: dict) -> dict:
    operations = {
        "geometry": geometry_operation, "aerodynamics": aerodynamics_operation,
        "gap": gap_operation, "structure": structure_operation,
        "measurements": measurements_operation,
        "sensitivity": sensitivity_operation, "matched_power": matched_power_operation,
        "planning": planning_operation, "matched_duty": matched_duty_operation,
        "solver_evidence": solver_evidence_operation,
        "tip_coupling": tip_coupling_operation,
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
    family = payload.get("geometry_family", "helical")
    if family == "conventional_axial_unmatched":
        from .conventional_geometry import ConventionalConfig, build_conventional_mesh, conventional_openscad_text, validate_conventional
        config = configure(ConventionalConfig, payload.get("config"))
        validation = validate_conventional(config)
        if not validation["valid"]:
            raise ValueError("Invalid conventional geometry: " + "; ".join(validation["errors"]))
        kind = payload.get("format")
        if kind == "json":
            return dumps({"geometry_family": family, "config": asdict(config)}).encode(), "application/json", "archimedefan-axial-parameters.json"
        if kind == "scad":
            return conventional_openscad_text(config).encode(), "text/plain; charset=utf-8", "archimedefan-axial-preview.scad"
        if kind == "obj":
            return obj_text(build_conventional_mesh(config)).encode(), "text/plain; charset=utf-8", "archimedefan-axial-preview.obj"
        if kind == "stl":
            return stl_bytes(build_conventional_mesh(config)), "model/stl", "archimedefan-axial-preview-components.stl"
        raise ValueError("Export format must be json, scad, obj or stl")
    if family != "helical":
        raise ValueError("Unknown geometry family")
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
