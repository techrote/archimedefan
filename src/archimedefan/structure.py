"""Verified ideal-annulus structural calculations, never rotor qualification.

The finite element model solves small-strain, isotropic, axisymmetric radial
elasticity under centrifugal body force. Free inner and outer radial surfaces
are assumed. Blades, hub attachments, print defects, creep, fatigue, temperature,
and fracture are absent. Neither the examples nor the solver define an allowable
operating speed. See docs/research/STRUCTURE.md for the derivation and scope.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, replace
import csv
import json
import math
from pathlib import Path
from typing import Any, Sequence

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import spsolve


MODEL_NOTICE = (
    "Calculated ideal-annulus scenario; not a manufactured rotor analysis, "
    "material qualification, safety assessment, or operating-speed recommendation."
)


@dataclass(frozen=True)
class AnnulusConfig:
    """SI inputs. Defaults are illustrative assumptions, not PETG property data."""

    inner_radius_m: float = 0.078
    outer_radius_m: float = 0.080
    axial_length_m: float = 0.060
    density_kg_m3: float = 1270.0
    young_modulus_pa: float = 2.0e9
    poisson_ratio: float = 0.38
    rpm: float = 1000.0
    constraint: str = "plane_stress"


def _finite_number(value: Any, name: str) -> float:
    if isinstance(value, (bool, str, bytes)):
        raise ValueError(f"{name} must be a finite number")
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"{name} must be a finite number") from exc
    if not math.isfinite(result):
        raise ValueError(f"{name} must be a finite number")
    return result


def validate_annulus(config: AnnulusConfig) -> None:
    """Reject invalid mathematics, without defining physical operating limits."""
    if not isinstance(config, AnnulusConfig):
        raise ValueError("config must be an AnnulusConfig")
    values = asdict(config)
    for name, value in values.items():
        if name != "constraint":
            _finite_number(value, name)
    if not 0 <= config.inner_radius_m < config.outer_radius_m:
        raise ValueError("require 0 <= inner_radius_m < outer_radius_m")
    for name in ("axial_length_m", "density_kg_m3", "young_modulus_pa"):
        if values[name] <= 0:
            raise ValueError(f"{name} must be positive")
    if not -1.0 < config.poisson_ratio < 0.5:
        raise ValueError("isotropic elasticity requires -1 < poisson_ratio < 0.5")
    if config.rpm < 0:
        raise ValueError("rpm is a non-negative speed magnitude")
    if config.constraint not in {"plane_stress", "plane_strain"}:
        raise ValueError("constraint must be plane_stress or plane_strain")
    # Guard only representability: this is not a physical lower thickness limit.
    if config.outer_radius_m - config.inner_radius_m <= np.spacing(config.outer_radius_m) * 16:
        raise ValueError("radial thickness is below floating-point resolution")


def constitutive_matrix(config: AnnulusConfig) -> np.ndarray:
    validate_annulus(config)
    e, nu = config.young_modulus_pa, config.poisson_ratio
    if config.constraint == "plane_stress":
        return e / (1.0 - nu * nu) * np.array([[1.0, nu], [nu, 1.0]])
    return e / ((1.0 + nu) * (1.0 - 2.0 * nu)) * np.array(
        [[1.0 - nu, nu], [nu, 1.0 - nu]]
    )


def rotor_kinematics(
    mass_kg: float, polar_inertia_kg_m2: float, rpm: float,
    eccentricity_m: float = 0.0,
) -> dict[str, Any]:
    """Rigid-rotor stored energy and synchronous unbalance force, not stresses.

    Eccentricity is a centre-of-mass offset. It is not radial runout, and the
    result excludes mount dynamics, resonance, and aerodynamic forcing.
    """
    inputs = dict(mass_kg=mass_kg, polar_inertia_kg_m2=polar_inertia_kg_m2,
                  rpm=rpm, eccentricity_m=eccentricity_m)
    for name, value in inputs.items():
        if _finite_number(value, name) < 0:
            raise ValueError(f"{name} must be non-negative")
    omega = rpm * math.tau / 60.0
    result = {
        "data_kind": "calculated_scenario",
        "notice": MODEL_NOTICE,
        "inputs": inputs,
        "omega_rad_s": omega,
        "rotational_energy_j": 0.5 * polar_inertia_kg_m2 * omega * omega,
        "angular_momentum_kg_m2_s": polar_inertia_kg_m2 * omega,
        "unbalance_kg_m": mass_kg * eccentricity_m,
        "synchronous_unbalance_force_n": mass_kg * eccentricity_m * omega * omega,
    }
    _ensure_finite(result)
    return result


def thin_ring_screening(
    radius_m: float = 0.079, cross_section_m2: float = 0.00012,
    density_kg_m3: float = 1270.0, rpm: float = 1000.0,
    eccentricity_m: float = 0.0,
) -> dict[str, Any]:
    """Free slender ring: sigma_theta = rho (omega R)^2.

    This equation includes the ring's own mass only. Added blade loads and
    junction stresses are not represented.
    """
    for name, value in {"radius_m": radius_m, "cross_section_m2": cross_section_m2,
                        "density_kg_m3": density_kg_m3}.items():
        if _finite_number(value, name) <= 0:
            raise ValueError(f"{name} must be positive")
    mass = math.tau * radius_m * cross_section_m2 * density_kg_m3
    result = rotor_kinematics(mass, mass * radius_m * radius_m, rpm, eccentricity_m)
    result.update({
        "model": "free_slender_ring_self_mass",
        "radius_m": radius_m,
        "cross_section_m2": cross_section_m2,
        "density_kg_m3": density_kg_m3,
        "hoop_stress_pa": density_kg_m3 * (result["omega_rad_s"] * radius_m) ** 2,
        "exclusions": ["blade and hub forces", "joint concentrations", "print anisotropy",
                       "creep and fatigue", "temperature", "fracture", "dynamic instability"],
    })
    _ensure_finite(result)
    return result


def exact_rotating_annulus(config: AnnulusConfig, radii_m: Sequence[float]) -> dict[str, Any]:
    """Closed solution of the same ideal elasticity boundary value problem.

    For isotropic C=[c11,c12;c12,c11], displacement is A*r+B/r-k*r^3,
    k=rho*omega^2/(8*c11). Free radial tractions determine A and B.
    The solid-disc case has B=0 and a bounded displacement at r=0.
    """
    validate_annulus(config)
    r = np.asarray(radii_m, dtype=float)
    if r.ndim != 1 or len(r) == 0 or not np.all(np.isfinite(r)):
        raise ValueError("radii_m must be a nonempty finite one-dimensional sequence")
    a, b = config.inner_radius_m, config.outer_radius_m
    if np.any(r < a) or np.any(r > b):
        raise ValueError("evaluation radii must lie within the annulus")
    c = constitutive_matrix(config)
    c11, c12 = c[0]
    omega = config.rpm * math.tau / 60.0
    k = config.density_kg_m3 * omega * omega / (8.0 * c11)
    p = (3.0 * c11 + c12) * k
    aa = p * (a * a + b * b) / (c11 + c12)
    bb = p * a * a * b * b / (c11 - c12)
    inverse = np.divide(1.0, r, out=np.zeros_like(r), where=r > 0)
    u = aa * r + bb * inverse - k * r**3
    er = aa - bb * inverse**2 - 3 * k * r**2
    et = aa + bb * inverse**2 - k * r**2
    sr = c11 * er + c12 * et
    st = c12 * er + c11 * et
    sz = np.zeros_like(sr) if config.constraint == "plane_stress" else config.poisson_ratio * (sr + st)
    result = {
        "r_m": r.tolist(), "displacement_m": u.tolist(),
        "radial_strain": er.tolist(), "hoop_strain": et.tolist(),
        "radial_stress_pa": sr.tolist(), "hoop_stress_pa": st.tolist(),
        "axial_stress_pa": sz.tolist(),
    }
    _ensure_finite(result)
    return result


def _ensure_finite(value: Any) -> None:
    """Fail before serializing nonfinite numerical answers as plausible data."""
    if isinstance(value, dict):
        for item in value.values():
            _ensure_finite(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            _ensure_finite(item)
    elif isinstance(value, (float, np.floating)) and not math.isfinite(value):
        raise ValueError("inputs produced a nonfinite numerical result")


def solve_rotating_annulus(config: AnnulusConfig = AnnulusConfig(), elements: int = 64) -> dict[str, Any]:
    """Linear radial FE solution with 3-point quadrature and sparse direct solve.

    Displacements live at nodes; stresses/strains are evaluated at element
    centres. Peak FE stresses are consequently sampled, not boundary maxima.
    Independent closed-form values are returned for verification only.
    """
    validate_annulus(config)
    if isinstance(elements, bool) or not isinstance(elements, (int, np.integer)) or not 2 <= elements <= 16384:
        raise ValueError("elements must be an integer from 2 to 16384 (solver resource limit)")
    a, b, length = config.inner_radius_m, config.outer_radius_m, config.axial_length_m
    nodes = np.linspace(a, b, elements + 1)
    omega = config.rpm * math.tau / 60.0
    c = constitutive_matrix(config)
    rows, cols, entries = [], [], []
    f = np.zeros(elements + 1)
    gx, gw = np.polynomial.legendre.leggauss(3)
    for elem in range(elements):
        left, right = nodes[elem:elem + 2]
        h = right - left
        ke = np.zeros((2, 2))
        fe = np.zeros(2)
        for x, w in zip(gx, gw):
            n = np.array([(1.0 - x) / 2.0, (1.0 + x) / 2.0])
            r = float(n @ np.array([left, right]))
            strain = np.array([[-1.0 / h, 1.0 / h], n / r])
            dv = math.tau * r * length * h / 2.0 * w
            ke += strain.T @ c @ strain * dv
            fe += n * (config.density_kg_m3 * omega**2 * r) * dv
        for i in range(2):
            f[elem + i] += fe[i]
            for j in range(2):
                rows.append(elem + i)
                cols.append(elem + j)
                entries.append(ke[i, j])
    stiffness = coo_matrix((entries, (rows, cols)), shape=(elements + 1, elements + 1)).tocsr()
    u = np.zeros(elements + 1)
    free = np.arange(1 if a == 0 else 0, elements + 1)
    u[free] = spsolve(stiffness[free][:, free], f[free])
    if not np.all(np.isfinite(u)):
        raise ValueError("linear solve did not produce a finite displacement")
    centres = (nodes[:-1] + nodes[1:]) / 2.0
    er = np.diff(u) / np.diff(nodes)
    et = (u[:-1] + u[1:]) / (2.0 * centres)
    stresses = c @ np.stack([er, et])
    sr, st = stresses
    sz = np.zeros_like(sr) if config.constraint == "plane_stress" else config.poisson_ratio * (sr + st)
    von_mises = np.sqrt(0.5 * ((sr - st)**2 + (st - sz)**2 + (sz - sr)**2))
    exact_nodes = exact_rotating_annulus(config, nodes)
    exact_centres = exact_rotating_annulus(config, centres)
    stress_scale = config.density_kg_m3 * omega**2 * b**2
    displacement_scale = stress_scale * b / config.young_modulus_pa
    def normalized_rms_error(value: np.ndarray, exact: Sequence[float], scale: float) -> float:
        error = float(np.sqrt(np.mean((value - np.asarray(exact)) ** 2)))
        return error / scale if scale > 0 else error
    residual = stiffness @ u - f
    f_norm = float(np.linalg.norm(f[free]))
    residual_rel = float(np.linalg.norm(residual[free])) / f_norm if f_norm else 0.0
    strain_energy = float(0.5 * u @ (stiffness @ u))
    load_work = float(u @ f)
    energy_residual = abs(2.0 * strain_energy - load_work) / abs(load_work) if load_work else 0.0
    mass = math.pi * (b*b - a*a) * length * config.density_kg_m3
    inertia = 0.5 * mass * (a*a + b*b)
    peak_strain = float(max(np.max(np.abs(er)), np.max(np.abs(et))))
    warnings = [
        "Isotropic homogeneous elasticity does not represent a printed polymer rotor.",
        "Free annulus excludes all blade, splitter, hub and attachment loads.",
        "No strength, fracture, fatigue, creep, temperature or containment model is included.",
        "Plane stress and plane strain are alternative assumptions, not conservative bounds.",
    ]
    if config.constraint == "plane_stress":
        warnings.append("Plane stress is a thin free-face idealization; the default 60 mm axial band is not a thin disc.")
    else:
        warnings.append("Plane strain assumes prevented axial strain; a free finite-length ring is not axially constrained this way.")
    if peak_strain > 0.01:
        warnings.append("Predicted strain exceeds 1%; the small-strain approximation needs reassessment. This is a model-validity flag, not a speed limit.")
    result = {
        "data_kind": "calculated_scenario",
        "model": "axisymmetric_isotropic_free_annulus_linear_fe",
        "notice": MODEL_NOTICE,
        "config": asdict(config), "elements": int(elements),
        "nodes_r_m": nodes.tolist(), "displacement_m": u.tolist(),
        "centres_r_m": centres.tolist(),
        "radial_stress_pa": sr.tolist(), "hoop_stress_pa": st.tolist(),
        "axial_stress_pa": sz.tolist(), "von_mises_stress_pa": von_mises.tolist(),
        "exact_at_nodes": exact_nodes, "exact_at_centres": exact_centres,
        "mass_kg": mass, "polar_inertia_kg_m2": inertia,
        "rotational_energy_j": 0.5 * inertia * omega**2,
        "strain_energy_j": strain_energy, "load_work_j": load_work,
        "max_displacement_m": float(np.max(np.abs(u))),
        "peak_hoop_stress_fe_sampled_pa": float(np.max(st)),
        "peak_hoop_stress_exact_boundary_pa": float(max(exact_rotating_annulus(config, [a, b])["hoop_stress_pa"])),
        "peak_von_mises_stress_fe_sampled_pa": float(np.max(von_mises)),
        "max_abs_strain": peak_strain,
        "verification": {
            "stress_normalization_pa": stress_scale,
            "displacement_normalization_m": displacement_scale,
            "displacement_normalized_rms_error": normalized_rms_error(u, exact_nodes["displacement_m"], displacement_scale),
            "radial_stress_normalized_rms_error": normalized_rms_error(sr, exact_centres["radial_stress_pa"], stress_scale),
            "hoop_stress_normalized_rms_error": normalized_rms_error(st, exact_centres["hoop_stress_pa"], stress_scale),
            "linear_system_relative_residual": residual_rel,
            "energy_identity_relative_residual": energy_residual,
            "boundary_condition": "free radial surfaces; u(0)=0 only for a solid disc",
        },
        "warnings": warnings,
    }
    _ensure_finite(result)
    return result


def structural_campaign(output_dir: str | Path) -> dict[str, Any]:
    """Execute verification, scaling and assumption sensitivity; write raw data."""
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    base = AnnulusConfig()
    verification = []
    for inner in (0.0, 0.020, 0.078):
        for constraint in ("plane_stress", "plane_strain"):
            previous = None
            for n in (8, 16, 32, 64, 128):
                config = replace(base, inner_radius_m=inner, constraint=constraint)
                solution = solve_rotating_annulus(config, elements=n)
                v = solution["verification"]
                err = v["displacement_normalized_rms_error"]
                rate = math.log(previous / err, 2) if previous and err > 0 else None
                verification.append({"inner_radius_m": inner, "constraint": constraint,
                                     "elements": n, "observed_displacement_order": rate, **v})
                previous = err
    scenarios = []
    for thickness in (0.001, 0.002, 0.004):
        for rpm in (0.0, 250.0, 500.0, 1000.0, 2000.0):
            for constraint in ("plane_stress", "plane_strain"):
                config = replace(base, inner_radius_m=base.outer_radius_m-thickness,
                                 rpm=rpm, constraint=constraint)
                solution = solve_rotating_annulus(config, 64)
                kin = rotor_kinematics(solution["mass_kg"], solution["polar_inertia_kg_m2"], rpm, 0.0001)
                scenarios.append({"radial_thickness_m": thickness, "rpm_scenario": rpm,
                                  "constraint": constraint,
                                  **{key: solution[key] for key in (
                                      "mass_kg", "polar_inertia_kg_m2", "rotational_energy_j",
                                      "peak_hoop_stress_exact_boundary_pa", "max_displacement_m")},
                                  "unbalance_force_for_assumed_0p1mm_com_offset_n": kin["synchronous_unbalance_force_n"]})
    # Deterministic illustrative parameter ensemble: assigned distributions are
    # assumptions, not confidence intervals or a distribution of real prints.
    rng = np.random.default_rng(20261208)
    draws = 4096
    density = rng.uniform(1150.0, 1400.0, draws)
    modulus = rng.uniform(1.0e9, 3.0e9, draws)
    radius = rng.uniform(0.0785, 0.0795, draws)
    rpm = rng.uniform(990.0, 1010.0, draws)
    sigma = density * (rpm * math.tau / 60.0 * radius)**2
    expansion = sigma * radius / modulus
    ensemble = {
        "data_kind": "assumed_parameter_ensemble",
        "seed": 20261208, "samples": draws,
        "model": "free_slender_ring_self_mass_plane_stress",
        "input_distributions": {
            "density_kg_m3": {"distribution": "uniform", "range": [1150.0, 1400.0]},
            "young_modulus_pa": {"distribution": "uniform", "range": [1.0e9, 3.0e9]},
            "mean_radius_m": {"distribution": "uniform", "range": [0.0785, 0.0795]},
            "rpm_scenario": {"distribution": "uniform", "range": [990.0, 1010.0]},
        },
        "assumption": "Independent assigned uniform distributions, not measured properties or manufacturing statistics.",
        "quantiles": {
            "probabilities": [0.025, 0.5, 0.975],
            "hoop_stress_pa": np.quantile(sigma, [0.025, 0.5, 0.975]).tolist(),
            "radial_expansion_m": np.quantile(expansion, [0.025, 0.5, 0.975]).tolist(),
        },
        "interpretation": "Conditional model quantiles; not a physical coverage interval or safety margin.",
    }
    report = {
        "data_kind": "calculated_scenario", "notice": MODEL_NOTICE,
        "base_config": asdict(base), "verification": verification,
        "scenarios": scenarios, "assumption_ensemble": ensemble,
        "default_profile": solve_rotating_annulus(base, 128),
    }
    _ensure_finite(report)
    (output / "structural_screening.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    for name, records in (("structural_scenarios.csv", scenarios), ("structural_convergence.csv", verification)):
        with (output / name).open("w", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(records[0]))
            writer.writeheader()
            writer.writerows(records)
    return report
