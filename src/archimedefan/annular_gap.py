"""Conservative finite-volume verification of concentric annular base flow.

This is a restricted Navier--Stokes problem, not a rotor CFD simulation.
Steady, incompressible, fully developed, laminar, axisymmetric flow is assumed.
A correctly solved base flow can be unstable and physically unrealised.
"""
from __future__ import annotations
from dataclasses import asdict, dataclass, replace
import math
from typing import Iterable
import numpy as np
from scipy.linalg import solve_banded


@dataclass(frozen=True)
class AnnularGapConfig:
    inner_radius_m: float = 0.080
    outer_radius_m: float = 0.081
    length_m: float = 0.060
    density_kg_m3: float = 1.20
    dynamic_viscosity_pa_s: float = 1.81e-5
    rpm: float = 1200.0
    outer_rpm: float = 0.0
    delta_pressure_pa: float = 50.0
    cells: int = 64


def validate_gap(config: AnnularGapConfig) -> None:
    """Validate numerical inputs. The limits below are not operating limits."""
    if not isinstance(config, AnnularGapConfig):
        raise TypeError("config must be AnnularGapConfig")
    for key, value in asdict(config).items():
        if key == "cells":
            continue
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise ValueError(f"{key} must be a finite real number")
        if abs(value) > 1e12:
            raise ValueError(f"{key} exceeds this implementation's numerical range")
    for key in ("inner_radius_m", "outer_radius_m", "length_m", "density_kg_m3", "dynamic_viscosity_pa_s"):
        if getattr(config, key) < 1e-12:
            raise ValueError(f"{key} must be at least 1e-12 in this numerical implementation")
    if config.outer_radius_m <= config.inner_radius_m:
        raise ValueError("outer_radius_m must exceed inner_radius_m")
    ratio = (config.outer_radius_m - config.inner_radius_m) / config.inner_radius_m
    if not 1e-6 <= ratio <= 1e3:
        raise ValueError("gap/radius must lie between 1e-6 and 1e3 for this numerical implementation")
    if isinstance(config.cells, bool) or not isinstance(config.cells, int) or not 4 <= config.cells <= 65536:
        raise ValueError("cells must be an integer between 4 and 65536")


def _flow_bracket(t: float) -> float:
    """Stable expm1(4t)-expm1(2t)**2/t, including narrow annuli."""
    if t < 0.1:
        return math.fsum((4.0**m * (m-3) + 2.0**(m+2)) / math.factorial(m+1) * t**m
                         for m in range(3, 24))
    return math.expm1(4*t) - math.expm1(2*t)**2 / t


def exact_gap(config: AnnularGapConfig, radii_m: np.ndarray | None = None) -> dict:
    """Independent closed-form annular Poiseuille and Couette solutions."""
    validate_gap(config)
    a, b = config.inner_radius_m, config.outer_radius_m
    mu, length = config.dynamic_viscosity_pa_s, config.length_m
    gradient = config.delta_pressure_pa / length
    wi, wo = config.rpm * math.tau / 60, config.outer_rpm * math.tau / 60
    r = np.linspace(a, b, config.cells+1) if radii_m is None else np.asarray(radii_m, dtype=float)
    if not np.all(np.isfinite(r)) or np.any(r < a) or np.any(r > b):
        raise ValueError("radii_m must be finite and inside the annulus")
    t = math.log1p((b-a)/a)
    x = np.log1p((r-a)/a)
    axial = gradient*a*a/(4*mu) * (math.expm1(2*t)*x/t - np.expm1(2*x))
    angular = wo + (wi-wo)*a*a*(b-r)*(b+r)/(r*r*(b-a)*(b+a))
    flow = math.pi*gradient*a**4/(8*mu)*_flow_bracket(t)
    torque = 4*math.pi*mu*length*(wi-wo)*a*a*b*b/((b-a)*(b+a))
    return {"radius_m": r, "axial_velocity_m_s": axial,
            "azimuthal_velocity_m_s": r*angular, "angular_velocity_rad_s": angular,
            "flow_m3_s": flow, "inner_torque_nm": torque,
            "axial_pressure_work_w": config.delta_pressure_pa*flow,
            "rotation_dissipation_w": torque*(wi-wo)}


def _solve(conductance: np.ndarray, source: np.ndarray, left: float, right: float) -> np.ndarray:
    n = len(source)
    matrix = np.zeros((3, n))
    matrix[1] = conductance[:-1] + conductance[1:]
    matrix[0, 1:] = -conductance[1:-1]
    matrix[2, :-1] = -conductance[1:-1]
    rhs = source.copy()
    rhs[0] += conductance[0]*left
    rhs[-1] += conductance[-1]*right
    return np.r_[left, solve_banded((1, 1), matrix, rhs, check_finite=True), right]


def _relative(error: float, reference: float) -> float:
    return float(abs(error/reference)) if reference != 0 else float(abs(error))


def solve_annular_gap(config: AnnularGapConfig = AnnularGapConfig(), *, include_profiles: bool = True) -> dict:
    """N radial cells; node-centred conservative finite volumes.

    Axial: -d(r du/dr)/dr = (delta_p / L / mu) r.
    Angular velocity: -d(r^3 dOmega/dr)/dr = 0.
    The quadrature and fluxes preserve the discrete power balance.
    """
    validate_gap(config)
    a, b, length, mu = config.inner_radius_m, config.outer_radius_m, config.length_m, config.dynamic_viscosity_pa_s
    wi, wo = config.rpm*math.tau/60, config.outer_rpm*math.tau/60
    r = np.linspace(a, b, config.cells+1)
    h = (b-a)/config.cells
    faces = (r[:-1]+r[1:])/2
    volumes = (faces[1:]**2-faces[:-1]**2)/2
    gradient = config.delta_pressure_pa/length
    source = gradient/mu*volumes
    axial = _solve(faces/h, source, 0, 0)
    angular = np.full_like(r, wi) if wi == wo else _solve(faces**3/h, np.zeros(config.cells-1), wi, wo)
    swirl = r*angular
    axial_flux = faces*np.diff(axial)/h
    angular_flux = faces**3*np.diff(angular)/h
    flow = 2*math.pi*float(np.dot(axial[1:-1], volumes))
    torque_faces = -2*math.pi*mu*length*angular_flux
    torque = float(np.mean(torque_faces))
    axial_dissipation = 2*math.pi*mu*length*float(np.sum(faces/h*np.diff(axial)**2))
    rotation_dissipation = 2*math.pi*mu*length*float(np.sum(faces**3/h*np.diff(angular)**2))
    axial_residual = axial_flux[:-1]-axial_flux[1:]-source
    angular_residual = angular_flux[:-1]-angular_flux[1:]
    fi = axial_flux[0]+gradient/(2*mu)*(faces[0]**2-a*a)
    fo = axial_flux[-1]-gradient/(2*mu)*(b*b-faces[-1]**2)
    pressure_force = config.delta_pressure_pa*math.pi*(b*b-a*a)
    wall_force = 2*math.pi*mu*length*(fo-fi)
    exact = exact_gap(config, r)
    area = math.pi*(b*b-a*a)
    mean_u = flow/area
    gap, nu = b-a, mu/config.density_kg_m3
    flags = ["fully_developed_laminar_base_solution_only", "no_finite_end_or_entrance_model",
             "concentric_smooth_rigid_walls", "no_fan_performance_validation"]
    if wi != wo:
        flags.extend(["centrifugal_instability_not_resolved", "taylor_vortices_and_turbulent_windage_not_resolved"])
    if abs(mean_u)*2*gap/nu > 1000:
        flags.append("axial_reynolds_number_requires_regime_assessment")
    if max(abs(wi*a), abs(wo*b), float(np.max(np.abs(axial)))) > 0.3*343:
        flags.append("incompressible_assumption_requires_review")
    result = {"model": "concentric_annular_laminar_base_flow_v1",
        "status": "numerically_solved_unvalidated_for_rotor", "config": asdict(config), "flags": flags,
        "flow_m3_s": flow, "flow_exact_m3_s": exact["flow_m3_s"],
        "inner_torque_nm": torque, "inner_torque_exact_nm": exact["inner_torque_nm"],
        "inner_rotation_power_w": torque*wi, "rotation_dissipation_w": rotation_dissipation,
        "axial_pressure_work_w": config.delta_pressure_pa*flow, "axial_viscous_dissipation_w": axial_dissipation,
        "mean_axial_velocity_m_s": mean_u, "axial_reynolds_hydraulic_diameter": abs(mean_u)*2*gap/nu,
        "rotational_reynolds_inner_gap": abs(wi-wo)*a*gap/nu,
        "centrifugal_parameter_omega2_r_gap3_over_nu2": (wi-wo)**2*a*gap**3/nu**2,
        "gap_aspect_ratio_length_over_gap": length/gap,
        "verification": {
            "flow_relative_error": _relative(flow-exact["flow_m3_s"], exact["flow_m3_s"]),
            "torque_relative_error": _relative(torque-exact["inner_torque_nm"], exact["inner_torque_nm"]),
            "axial_profile_linf_m_s": float(np.max(np.abs(axial-exact["axial_velocity_m_s"]))),
            "azimuthal_profile_linf_m_s": float(np.max(np.abs(swirl-exact["azimuthal_velocity_m_s"]))),
            "axial_equation_residual_relative": float(np.max(np.abs(axial_residual)))/max(float(np.max(np.abs(source))), 1e-30),
            "angular_flux_balance_relative": float(np.max(np.abs(angular_residual)))/max(float(np.max(np.abs(angular_flux))), 1e-30),
            "axial_force_balance_relative": _relative(pressure_force+wall_force, pressure_force),
            "axial_power_balance_relative": _relative(axial_dissipation-config.delta_pressure_pa*flow, config.delta_pressure_pa*flow),
            "rotational_power_balance_relative": _relative(rotation_dissipation-torque*(wi-wo), torque*(wi-wo))}}
    if include_profiles:
        result["profiles"] = {"radius_m": r.tolist(), "axial_velocity_m_s": axial.tolist(),
            "axial_exact_m_s": exact["axial_velocity_m_s"].tolist(), "azimuthal_velocity_m_s": swirl.tolist(),
            "azimuthal_exact_m_s": exact["azimuthal_velocity_m_s"].tolist(), "torque_at_faces_nm": torque_faces.tolist()}
    return result


def gap_convergence(config: AnnularGapConfig = AnnularGapConfig(),
                    cell_counts: Iterable[int] = (8, 16, 32, 64, 128, 256)) -> dict:
    counts = list(cell_counts)
    if len(counts) < 3 or any(b <= a for a, b in zip(counts, counts[1:])):
        raise ValueError("cell_counts must contain at least three strictly increasing counts")
    rows = []
    for count in counts:
        result = solve_annular_gap(replace(config, cells=count), include_profiles=False)
        row = {"cells": count, "flow_m3_s": result["flow_m3_s"], "torque_nm": result["inner_torque_nm"],
               **result["verification"]}
        for quantity in ("flow", "torque"):
            row[f"{quantity}_observed_order"] = None
            if rows:
                old, new = rows[-1][f"{quantity}_relative_error"], row[f"{quantity}_relative_error"]
                if old > 1e-14 and new > 1e-14:
                    row[f"{quantity}_observed_order"] = math.log(old/new)/math.log(count/rows[-1]["cells"])
        rows.append(row)
    return {"model": "annular_gap_grid_verification_v1", "config": asdict(config), "rows": rows,
            "interpretation": "Numerical verification of a restricted base flow, not physical fan validation."}
