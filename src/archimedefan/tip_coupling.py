"""Dimensionless counterexample for free blade-tip coupling and added mass.

This is not a ring beam/shell model, a fit to CAD, or a rotating-rotor modal
prediction. No stiffness, modal mass, frequency in Hz or operating speed is
identified. Its purpose is to separate possible stiffness and mass effects
without imposing a grounded blade-tip boundary.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, replace
import csv
import hashlib
import json
import math
from pathlib import Path
import platform

import numpy as np
import scipy
from scipy.linalg import eigh


NOTICE = (
    "Unidentified dimensionless mechanical counterexample. The free coupling "
    "preserves a rigid band's axial translation and tilts, but it does not "
    "identify actual ring/joint stiffness or prototype modes. No rotor "
    "qualification, allowable speed or strength inference."
)


@dataclass(frozen=True)
class TipCouplingConfig:
    blade_count: int = 6
    coupling_ratio: float = 4.0
    added_mass_ratio: float = 1.0


def _validate(config):
    if not isinstance(config, TipCouplingConfig):
        raise ValueError("config must be TipCouplingConfig")
    if isinstance(config.blade_count, bool) or not isinstance(config.blade_count, int) or not 4 <= config.blade_count <= 64:
        raise ValueError("blade_count must be an integer from 4 to 64 for this reduced model")
    for name in ("coupling_ratio", "added_mass_ratio"):
        value = getattr(config, name)
        if isinstance(value, (bool, str, bytes)) or not isinstance(value, (int, float)) or not math.isfinite(value) or not 0 <= value <= 1e6:
            raise ValueError(name+" must be finite and non-negative within the numerical range 0..1e6")


def solve_tip_coupling(config: TipCouplingConfig = TipCouplingConfig()) -> dict:
    """Solve a passive cyclic surrogate with three free band-motion patterns.

    q contains one axial tip coordinate per identical blade. Each blade has
    assumed unit hub-referenced stiffness and effective mass. H=[1,cos,sin]
    spans a band's rigid translation/two tilts at these positions. The
    dimensionless coupling is kappa*P, P=I-H(H.T H)^-1 H.T. There is no spring
    from the band to ground. Added mass is mu*I in these chosen coordinates.

    The model omits actual joint rotations, distributed blade/shell fields,
    hub/support compliance, centrifugal prestress, gyroscopic and spin terms.
    """
    _validate(config)
    n = config.blade_count
    kappa, mu = float(config.coupling_ratio), float(config.added_mass_ratio)
    theta = math.tau*np.arange(n)/n
    h = np.column_stack((np.ones(n), np.cos(theta), np.sin(theta)))
    orthogonal, _ = np.linalg.qr(h, mode="reduced")
    rigid = orthogonal @ orthogonal.T
    projection = np.eye(n)-rigid
    stiffness = np.eye(n)+kappa*projection
    mass = (1+mu)*np.eye(n)
    eigenvalues, modes = eigh(stiffness, mass)
    if np.any(eigenvalues <= 0) or not np.all(np.isfinite(eigenvalues)):
        raise ValueError("Generalized eigenproblem did not produce positive finite eigenvalues")
    omega = np.sqrt(eigenvalues)
    exact_eigenvalues = np.sort(np.r_[np.full(3, 1/(1+mu)),
                                    np.full(n-3, (1+kappa)/(1+mu))])
    inverse_exact = rigid+projection/(1+kappa)
    uniform = np.ones(n)
    differential = np.cos(2*theta)
    differential /= np.linalg.norm(differential)
    point = np.zeros(n); point[0] = 1
    loads = {"uniform": uniform, "differential_cosine_order_2": differential, "single_tip": point}
    responses = {}
    static_errors = []
    balance_errors = []
    for name, force in loads.items():
        displacement = np.linalg.solve(stiffness, force)
        expected = inverse_exact @ force
        coupling_force = kappa*projection @ displacement
        static_errors.append(float(np.linalg.norm(displacement-expected)/np.linalg.norm(expected)))
        balance_errors.append(float(np.linalg.norm(h.T @ coupling_force)))
        responses[name] = {
            "normalized_applied_force": force.tolist(),
            "normalized_displacement": displacement.tolist(),
            "normalized_blade_spring_reactions": displacement.tolist(),
            "normalized_coupling_force": coupling_force.tolist(),
            "force_direction_compliance_ratio_to_uncoupled": float(force @ displacement/(force @ force)),
            "loaded_tip_displacement_ratio": float(displacement[0]) if name == "single_tip" else None,
            "displacement_sum": float(displacement.sum()),
        }
    residual = stiffness @ modes-(mass @ modes)*eigenvalues
    denom = np.linalg.norm(stiffness @ modes)
    verification = {
        "coupling_translation_tilt_null_residual": float(np.linalg.norm(projection @ h)/np.linalg.norm(h)),
        "projection_idempotence_residual": float(np.linalg.norm(projection @ projection-projection)),
        "projection_symmetry_residual": float(np.linalg.norm(projection-projection.T)),
        "generalized_eigen_relative_residual": float(np.linalg.norm(residual)/denom),
        "mass_orthonormality_residual": float(np.linalg.norm(modes.T @ mass @ modes-np.eye(n))),
        "eigenvalues_max_relative_error_vs_closed_form": float(np.max(abs(eigenvalues-exact_eigenvalues)/exact_eigenvalues)),
        "static_max_relative_error_vs_closed_form": max(static_errors),
        "coupling_force_net_and_tilt_moment_residual": max(balance_errors),
    }
    result = {
        "data_kind": "dimensionless_mechanism_counterexample", "notice": NOTICE,
        "config": asdict(config),
        "coordinate_definition": "One axial tip displacement per blade relative to a prescribed hub reference. No tip or band support is grounded.",
        "normalization": {
            "blade_stiffness": 1.0, "blade_effective_mass": 1.0,
            "omega_reference": "sqrt(k_blade/m_blade), unknown for the prototype; output is omega/omega_reference, not Hz",
            "force_and_displacement": "Arbitrary force scale F and displacement scale F/k_blade",
            "mass_ratio_meaning": "Added mass per tip coordinate / assumed effective blade mass; not automatically CAD ring mass / total blade mass",
        },
        "angles_rad": theta.tolist(),
        "free_band_motion_basis": h.tolist(),
        "coupling_projection": projection.tolist(),
        "dimensionless_stiffness": stiffness.tolist(), "dimensionless_mass": mass.tolist(),
        "normalized_omega": omega.tolist(), "mode_shapes_mass_normalized": modes.tolist(),
        "closed_form": {
            "free_band_motion_pattern_count": 3, "differential_pattern_count": n-3,
            "free_band_motion_pattern_frequency_ratio": 1/math.sqrt(1+mu),
            "differential_pattern_frequency_ratio": math.sqrt((1+kappa)/(1+mu)),
            "uniform_load_compliance_ratio": 1.0,
            "differential_load_compliance_ratio": 1/(1+kappa),
            "single_tip_compliance_ratio": 3/n+(1-3/n)/(1+kappa),
            "frequency_increase_condition_for_differential_family": "coupling_ratio > added_mass_ratio, within this surrogate only",
        },
        "static_responses": responses, "verification": verification,
        "assumptions": [
            "Positive semidefinite coupling energy penalizes departures from a freely translating/tilting plane, with one assigned stiffness for every remaining pattern.",
            "An actual ring has mode-dependent shell/beam stiffness; this projector is a counterexample, not its constitutive law.",
            "Actual blade-tip rotations and continuous helical joint lines are absent. Their constraints can change even collective blade stiffness; the toy's uniform response is not a prototype prediction.",
            "Identical uncoupled blade tip springs/effective masses are assumed, and the hub reference is prescribed. Hub/shaft/bearing motion is excluded.",
            "No centrifugal prestress, geometric stiffness, Coriolis/gyroscopic coupling, damping, aerodynamic forcing, anisotropy or strength model is included.",
            "Frequency shifts do not establish forced-response amplitude, fatigue resistance, safe clearance or safe operating speed.",
        ],
    }
    return json.loads(json.dumps(result, allow_nan=False))


def _figures(report, output):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams["svg.hashsalt"] = "archimedefan-free-tip-coupling-v1"
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.9))
    kappa = np.geomspace(.01, 100, 200)
    axes[0].plot(kappa, np.full_like(kappa, 1/math.sqrt(2)),
                 label="Free translation/tilt patterns")
    axes[0].plot(kappa, np.sqrt((1+kappa)/2), label="Differential patterns")
    axes[0].axhline(1, color="0.4", ls="--", label="Uncoupled reference")
    axes[0].set(xscale="log", xlabel="Assigned coupling ratio κ",
                ylabel="Normalized angular frequency ω/ω₀",
                title="Added mass ratio μ = 1; no physical frequency")
    axes[0].legend(fontsize=8)
    for value in (0., 1., 4.):
        solved = solve_tip_coupling(TipCouplingConfig(coupling_ratio=value))
        angles = np.degrees(solved["angles_rad"])
        response = solved["static_responses"]["single_tip"]["normalized_displacement"]
        axes[1].plot(angles, response, "o-", label=f"κ = {value:g}")
    axes[1].axhline(0, color="0.6", lw=.7)
    axes[1].set(xlabel="Tip position around assumed circle [degrees]",
                ylabel="Displacement / uncoupled loaded-tip displacement",
                title="A unit load at one tip; free coupling redistributes it")
    axes[1].legend(fontsize=8)
    for axis in axes:
        axis.grid(alpha=.2)
    fig.suptitle("Dimensionless stiffness–mass counterexample", fontsize=14)
    fig.text(.5, .015, "No identified ring stiffness, prototype modes, spin terms or rotor qualification.",
             ha="center", fontsize=9)
    fig.tight_layout(rect=(0, .06, 1, .94))
    path = output/"free_coupling_counterexample.svg"
    fig.savefig(path, metadata={"Date": None})
    plt.close(fig)
    return [path.name]


def tip_coupling_campaign(output_dir: str | Path, *, make_figures: bool = True) -> dict:
    """Execute a declared 20-case dimensionless stiffness/mass design grid."""
    output = Path(output_dir); output.mkdir(parents=True, exist_ok=True)
    base = TipCouplingConfig()
    scenarios = [solve_tip_coupling(replace(base, coupling_ratio=kappa, added_mass_ratio=mu))
                 for kappa in (0., .25, 1., 4., 16.) for mu in (0., .25, 1., 4.)]
    default = solve_tip_coupling(base)
    verification = {key: max(row["verification"][key] for row in scenarios)
                    for key in default["verification"]}
    report = {
        "data_kind": "executed_dimensionless_coupling_study", "notice": NOTICE,
        "runtime": {"python": platform.python_version(), "numpy": np.__version__, "scipy": scipy.__version__},
        "source_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "design_grid": {"blade_count": base.blade_count, "coupling_ratios": [0., .25, 1., 4., 16.],
                        "added_mass_ratios": [0., .25, 1., 4.], "probabilistic_interpretation": False},
        "default": default, "scenarios": scenarios, "maximum_verification_residuals": verification,
        "physical_modal_model_identified": False, "physical_rotor_qualification": False,
    }
    report["figures"] = _figures(report, output) if make_figures else []
    (output/"coupling_study.json").write_text(json.dumps(report, indent=2, allow_nan=False)+"\n")
    compact = []
    for row in scenarios:
        exact = row["closed_form"]
        compact.append({**row["config"],
                        **{key:exact[key] for key in ("free_band_motion_pattern_frequency_ratio",
                           "differential_pattern_frequency_ratio", "uniform_load_compliance_ratio",
                           "differential_load_compliance_ratio", "single_tip_compliance_ratio")}})
    with (output/"coupling_scenarios.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(compact[0])); writer.writeheader(); writer.writerows(compact)
    return report
