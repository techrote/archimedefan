"""Prospective paired-efficiency design under explicit, uncalibrated assumptions.

The planner is not a prescription for physical rotor operation. It evaluates a
conditional Gaussian detection model and exposes the non-averaging Type B floor.
Pressure/flow/torque alone establish a net contrast, not separate leakage and
windage mechanisms. See docs/research/EXPERIMENT_DESIGN.md.
"""
from __future__ import annotations

import csv
from dataclasses import asdict, dataclass, field, replace
import hashlib
import json
import math
from pathlib import Path
from typing import Sequence

import numpy as np
from scipy import stats

from .uncertainty import standard_uncertainty, validate_covariance

OBSERVATION_ORDER = ("static_pressure_pa", "volume_flow_m3_s", "torque_nm", "rpm")
CALIBRATION_PARAMETER_ORDER = tuple(x + ".gain" for x in OBSERVATION_ORDER) + tuple(x + ".offset" for x in OBSERVATION_ORDER)
NOTICE = (
    "Illustrative prospective design calculation, not measured instrument statistics "
    "or a probability that a rotor design is better. Physical trials require separate "
    "controlled qualification; no operating limits are supplied."
)


def _finite(value, name: str) -> float:
    if isinstance(value, (bool, str, bytes)):
        raise ValueError(name + " must be a finite number")
    try:
        result = float(value)
    except (ValueError, TypeError, OverflowError) as exc:
        raise ValueError(name + " must be a finite number") from exc
    if not math.isfinite(result):
        raise ValueError(name + " must be a finite number")
    return result


def _integer(value, name: str, minimum: int, maximum: int) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, np.integer)) or not minimum <= value <= maximum:
        raise ValueError(f"{name} must be an integer in [{minimum}, {maximum}] (calculation bound)")
    return int(value)


def paired_observation_covariance(
    reference_standard_deviations: Sequence[float],
    candidate_standard_deviations: Sequence[float],
    within_correlation: Sequence[Sequence[float]] | None = None,
    paired_correlation: float = 0.6,
) -> list[list[float]]:
    """Build one explicitly assumed 8-channel independent-block covariance.

    Both specimens share a within-specimen correlation matrix. Cross-specimen
    correlations are rho times that matrix. This is a convenient selectable
    scenario family, not a constraint on the full covariance accepted by Config.
    """
    sa, sb = np.asarray(reference_standard_deviations, float), np.asarray(candidate_standard_deviations, float)
    if sa.shape != (4,) or sb.shape != (4,) or not np.all(np.isfinite(sa)) or not np.all(np.isfinite(sb)) or np.any(sa < 0) or np.any(sb < 0):
        raise ValueError("four finite non-negative standard deviations per specimen are required")
    rho = _finite(paired_correlation, "paired_correlation")
    if not -1 <= rho <= 1:
        raise ValueError("paired_correlation must lie in [-1, 1]")
    corr = np.eye(4) if within_correlation is None else validate_covariance(within_correlation, 4)
    if not np.allclose(np.diag(corr), 1, rtol=0, atol=1e-12):
        raise ValueError("within_correlation must have unit diagonal")
    joint = np.block([[corr, rho*corr], [rho*corr, corr]])
    scales = np.concatenate([sa, sb])
    return validate_covariance(joint * np.outer(scales, scales), 8).tolist()


def _default_repeat_covariance() -> list[list[float]]:
    corr = [[1, -.35, .2, 0], [-.35, 1, .3, 0], [.2, .3, 1, .1], [0, 0, .1, 1]]
    return paired_observation_covariance([2, .0015, .0015, 8], [2, .0015, .0015, 8], corr, .6)


def _default_calibration_covariance() -> list[list[float]]:
    # Shared scale/offset parameters, matching the illustrative teaching budget.
    std = np.array([.005, .01, .01, .001, .2, .0001, .00005, .5])
    corr = np.eye(8)
    corr[0, 1] = corr[1, 0] = -.25
    return (corr * np.outer(std, std)).tolist()


@dataclass(frozen=True)
class ExperimentDesignConfig:
    """Values and covariances are assumed planning inputs, not observed data.

    The first four entries of repeat covariance describe reference observations;
    the next four describe candidate observations. Calibration covariance describes
    four common gains followed by four common offsets, in OBSERVATION_ORDER.
    Efficiency differences are fractions: .01 means one percentage point.
    """
    reference_observations: tuple[float, ...] = (50.0, .04, .039788735772973836, 1200.0)
    candidate_observations: tuple[float, ...] = (51.25, .04, .039788735772973836, 1200.0)
    repeat_covariance: list[list[float]] = field(default_factory=_default_repeat_covariance)
    calibration_parameter_covariance: list[list[float]] = field(default_factory=_default_calibration_covariance)
    differential_floor_standard_uncertainty: float = .002
    minimum_detectable_efficiency_difference: float = .01
    familywise_alpha: float = .05
    target_power: float = .8
    primary_contrasts: int = 1
    matching_mode: str = "matched_rpm_and_flow"
    matching_relative_tolerance: float = .01
    minimum_blocks: int = 2
    maximum_blocks: int = 10000
    assumptions: str = "Illustrative known covariance and Gaussian error distributions; replace using calibration and pilot evidence."


def efficiency_and_gradient(observations: Sequence[float]) -> tuple[float, np.ndarray]:
    """Static shaft efficiency and independent analytical input sensitivities."""
    x = np.asarray(observations, float)
    if x.shape != (4,) or not np.all(np.isfinite(x)) or np.any(x <= 0):
        raise ValueError("planning observations [pressure, flow, torque, RPM] must be four positive finite values")
    p, q, torque, rpm = x
    omega = rpm * math.tau / 60
    eta = p*q / (torque*omega)
    gradient = np.array([q/(torque*omega), p/(torque*omega), -eta/torque, -eta/rpm])
    if not math.isfinite(eta) or not np.all(np.isfinite(gradient)):
        raise ValueError("efficiency calculation overflowed")
    return float(eta), gradient


def contrast_uncertainty(config: ExperimentDesignConfig) -> dict:
    """First-order paired-repeat and common calibration contribution to B-A."""
    if not isinstance(config, ExperimentDesignConfig):
        raise ValueError("config must be an ExperimentDesignConfig")
    eta_a, ja = efficiency_and_gradient(config.reference_observations)
    eta_b, jb = efficiency_and_gradient(config.candidate_observations)
    repeat_cov = validate_covariance(config.repeat_covariance, 8)
    cal_cov = validate_covariance(config.calibration_parameter_covariance, 8)
    floor = _finite(config.differential_floor_standard_uncertainty, "differential_floor_standard_uncertainty")
    if floor < 0:
        raise ValueError("differential floor standard uncertainty cannot be negative")
    repeat_jac = np.concatenate([-ja, jb])
    a, b = np.asarray(config.reference_observations), np.asarray(config.candidate_observations)
    # y = common_gain*x + common_offset for both specimens. Parameters do not
    # redraw per block and therefore their uncertainty does not average down.
    cal_jac = np.concatenate([jb*b-ja*a, jb-ja])
    repeat_sd = standard_uncertainty(repeat_jac, repeat_cov)
    shared_cal_u = standard_uncertainty(cal_jac, cal_cov)
    total_floor = math.hypot(shared_cal_u, floor)
    warnings = [
        "Repeat covariance is for one independent A/B block, not a DAQ sample.",
        "The differential floor represents additional non-averaging effects only if justified; its distribution is assumed Gaussian here.",
        "A fixed unknown calibration bias is not independently re-randomized by collecting more blocks.",
        "First-order sensitivities are local to the nominal observations; matching uncertainty, local curve-slope bias and between-build variability are not automatically covered.",
    ]
    if eta_a > 1 or eta_b > 1:
        warnings.append("Nominal efficiency exceeds unity; investigate pressure boundary, measurements and assumptions.")
    raw_sd = np.sqrt(np.diag(repeat_cov))
    near = []
    for offset, x, label in ((0, a, "reference"), (4, b, "candidate")):
        for j in (2, 3):
            # First-order planning is refused for a plainly ill-conditioned ratio.
            cal_sens = np.zeros(8)
            cal_sens[j], cal_sens[j+4] = x[j], 1
            marginal_u = math.hypot(raw_sd[offset+j], standard_uncertainty(cal_sens, cal_cov))
            if x[j] <= 5*marginal_u:
                near.append(label + "." + OBSERVATION_ORDER[j])
    if near:
        raise ValueError("ratio denominators require nonlinear planning: " + ", ".join(near))
    return {
        "reference_efficiency": eta_a, "candidate_efficiency": eta_b,
        "nominal_difference": eta_b-eta_a,
        "paired_repeat_standard_deviation": repeat_sd,
        "shared_calibration_standard_uncertainty": shared_cal_u,
        "additional_differential_standard_uncertainty": floor,
        "nonaveraging_standard_uncertainty_floor": total_floor,
        "repeat_contrast_sensitivity": repeat_jac.tolist(),
        "calibration_contrast_sensitivity": cal_jac.tolist(),
        "warnings": warnings,
    }


def gaussian_two_sided_power(effect: float, standard_uncertainty: float, alpha: float = .05) -> float:
    """Exact rejection probability under an explicitly known Gaussian model."""
    effect, u, alpha = (_finite(effect, "effect"), _finite(standard_uncertainty, "standard_uncertainty"), _finite(alpha, "alpha"))
    if u < 0 or not 0 < alpha < 1:
        raise ValueError("require non-negative uncertainty and 0 < alpha < 1")
    if u == 0:
        return float(effect != 0)
    z = stats.norm.isf(alpha/2)
    shift = abs(effect)/u
    return float(stats.norm.sf(z-shift) + stats.norm.cdf(-z-shift))


def repeat_only_paired_t_power(effect: float, paired_standard_deviation: float, blocks: int, alpha: float = .05) -> float:
    """Exact normal-independent-pairs t-test power, with NO Type B floor.

    This is a distinct repeat-only diagnostic. It is not used as an exact t
    distribution for a mixture of finite-repeat variance and calibration bias.
    """
    effect = _finite(effect, "effect")
    sd = _finite(paired_standard_deviation, "paired_standard_deviation")
    alpha = _finite(alpha, "alpha")
    n = _integer(blocks, "blocks", 2, 10000000)
    if sd < 0 or not 0 < alpha < 1:
        raise ValueError("require non-negative repeat SD and 0 < alpha < 1")
    if sd == 0:
        return float(effect != 0)
    df = n-1
    critical = stats.t.isf(alpha/2, df)
    nc = abs(effect)*math.sqrt(n)/sd
    # Symmetry allows both tails to use sf. Some SciPy/Boost versions return
    # NaN from cdf(-critical, df, large_nc) although opposite-nc sf is finite.
    result = float(stats.nct.sf(critical, df, nc) + stats.nct.sf(critical, df, -nc))
    if not math.isfinite(result) or not -1e-12 <= result <= 1+1e-12:
        raise ValueError("noncentral-t tail evaluation failed")
    return min(1.0, max(0.0, result))


def _first_reaching(function, target: float, minimum: int, maximum: int) -> int | None:
    if function(maximum) < target:
        return None
    low, high = minimum, maximum
    while low < high:
        middle = (low+high)//2
        if function(middle) >= target:
            high = middle
        else:
            low = middle+1
    return low


def pilot_repeat_sd_interval(sample_standard_deviation: float, independent_pairs: int, coverage: float = .9) -> dict:
    """Chi-square interval for Gaussian independent paired-difference SD.

    This quantifies uncertainty in a pilot SD under its own assumptions. It is
    not a physical coverage interval for all sources of experimental error.
    """
    sd = _finite(sample_standard_deviation, "sample_standard_deviation")
    n = _integer(independent_pairs, "independent_pairs", 2, 10000000)
    coverage = _finite(coverage, "coverage")
    if sd <= 0 or not 0 < coverage < 1:
        raise ValueError("pilot SD must be positive and coverage strictly in (0, 1)")
    tail = (1-coverage)/2
    df = n-1
    return {"pilot_independent_pairs": n, "sample_standard_deviation": sd,
            "gaussian_model_interval_coverage": coverage,
            "standard_deviation_interval": [sd*math.sqrt(df/stats.chi2.isf(tail, df)),
                                             sd*math.sqrt(df/stats.chi2.ppf(tail, df))],
            "scope": "Exact only for independent Gaussian paired differences; this does not estimate calibration or between-specimen variation."}


def plan_paired_efficiency_experiment(config: ExperimentDesignConfig = ExperimentDesignConfig()) -> dict:
    """Compute effect-specific N and uncertainty floor under stated assumptions."""
    components = contrast_uncertainty(config)
    if config.matching_mode not in {"matched_rpm_and_flow", "matched_shaft_power_and_flow"}:
        raise ValueError("matching_mode must be matched_rpm_and_flow or matched_shaft_power_and_flow")
    tolerance = _finite(config.matching_relative_tolerance, "matching_relative_tolerance")
    if not 0 <= tolerance < 1:
        raise ValueError("matching_relative_tolerance must be in [0, 1)")
    a, b = np.asarray(config.reference_observations), np.asarray(config.candidate_observations)
    power_a, power_b = a[2]*a[3]*math.tau/60, b[2]*b[3]*math.tau/60
    matching = {"volume_flow_m3_s": (float(a[1]), float(b[1]))}
    matching["rpm" if config.matching_mode == "matched_rpm_and_flow" else "shaft_power_w"] = (float(a[3]), float(b[3])) if config.matching_mode == "matched_rpm_and_flow" else (float(power_a), float(power_b))
    matching_record = {key: {"reference": va, "candidate": vb, "relative_difference": abs(vb-va)/max(abs(va), abs(vb)),
                             "tolerance": tolerance} for key, (va, vb) in matching.items()}
    if any(row["relative_difference"] > tolerance for row in matching_record.values()):
        raise ValueError("nominal planning inputs do not satisfy the declared matching mode")
    effect = _finite(config.minimum_detectable_efficiency_difference, "minimum_detectable_efficiency_difference")
    alpha = _finite(config.familywise_alpha, "familywise_alpha")
    target = _finite(config.target_power, "target_power")
    comparisons = _integer(config.primary_contrasts, "primary_contrasts", 1, 10000)
    minimum = _integer(config.minimum_blocks, "minimum_blocks", 2, 10000000)
    maximum = _integer(config.maximum_blocks, "maximum_blocks", minimum, 10000000)
    if effect <= 0 or not 0 < alpha < 1 or not 0 < target < 1:
        raise ValueError("require positive minimum detectable difference and alpha/power strictly in (0, 1)")
    if not isinstance(config.assumptions, str) or not config.assumptions.strip():
        raise ValueError("assumptions must be explicit nonempty text")
    per_alpha = alpha/comparisons
    if target <= per_alpha:
        raise ValueError("target_power must exceed the per-contrast false-positive probability")
    sd, floor = components["paired_repeat_standard_deviation"], components["nonaveraging_standard_uncertainty_floor"]
    def at(n):
        return gaussian_two_sided_power(effect, math.hypot(sd/math.sqrt(n), floor), per_alpha)
    required = _first_reaching(at, target, minimum, maximum)
    limit = gaussian_two_sided_power(effect, floor, per_alpha)
    if required is not None:
        status = "target_reached_under_assumed_model"
    elif limit <= target:
        status = "nonaveraging_floor_prevents_target"
    else:
        status = "target_not_reached_within_search_bound"
    repeat_t_n = _first_reaching(lambda n: repeat_only_paired_t_power(effect, sd, n, per_alpha), target, minimum, maximum)
    grid = {minimum, maximum}
    n = 2
    while n <= maximum:
        if n >= minimum:
            grid.add(n)
        n *= 2
    if required is not None:
        grid.update(n for n in (required-1, required, required+1) if minimum <= n <= maximum)
    rows = []
    for n in sorted(grid):
        uc = math.hypot(sd/math.sqrt(n), floor)
        rows.append({
            "independent_paired_blocks": n,
            "type_a_standard_uncertainty": sd/math.sqrt(n),
            "nonaveraging_standard_uncertainty": floor,
            "combined_standard_uncertainty": uc,
            "two_sided_decision_threshold": float(stats.norm.isf(per_alpha/2))*uc,
            "conditional_gaussian_power": at(n),
            "repeat_only_paired_t_power": repeat_only_paired_t_power(effect, sd, n, per_alpha),
        })
    report = {
        "schema_version": 1, "data_kind": "assumed_experimental_design", "notice": NOTICE,
        "config": asdict(config), "observation_order": list(OBSERVATION_ORDER),
        "repeat_covariance_order": ["reference."+x for x in OBSERVATION_ORDER] + ["candidate."+x for x in OBSERVATION_ORDER],
        "calibration_parameter_order": list(CALIBRATION_PARAMETER_ORDER),
        "calibration_parameter_means": [1.0]*4+[0.0]*4,
        "matching": {"mode": config.matching_mode, "quantities": matching_record,
                     "scope": "Nominal planning means only; actual match uncertainty and response-slope bias require separate assessment."},
        "uncertainty": components,
        "decision": {
            "model": "two_sided_known_gaussian_variance_with_assigned_gaussian_nonaveraging_errors",
            "power_scope": "With a nonzero Type B floor this is marginal design assurance under assigned bias distributions, not conditional frequentist power for an arbitrary fixed unknown bias.",
            "estimand": "candidate_minus_reference_static_shaft_efficiency",
            "pressure_basis": "static_to_static",
            "pressure_equation": "p_static(outlet) - p_static(inlet)",
            "standardized_fan_efficiency_established": False,
            "effect_unit": "fraction; 0.01 = one percentage point",
            "minimum_detectable_difference": effect,
            "familywise_alpha": alpha, "per_contrast_alpha_bonferroni": per_alpha,
            "target_power": target, "required_independent_paired_blocks": required,
            "limiting_power_as_blocks_increase": limit, "status": status,
            "repeat_only_paired_t_required_blocks": repeat_t_n,
            "repeat_only_t_scope": "No Type B floor; independent Gaussian paired differences with variance estimated from those blocks.",
        },
        "power_curve": rows,
        "interpretation": [
            "This is prospective detection under chosen error distributions, not evidence of a rotor advantage.",
            "The minimum detectable difference is an effect at which power is assessed; detecting a nonzero contrast does not establish that its magnitude exceeds that difference.",
            "Known covariance is assumed for Gaussian planning. Pilot covariance estimation uncertainty and non-Gaussian effects are not included.",
            "Changing the target effect holds the supplied local uncertainty model fixed. Revisit nominal observations and calibration sensitivities when a different effect would materially change that model.",
            "The calibration distribution describes assigned uncertainty across hypothetical campaigns. It does not guarantee a frequentist false-positive rate for one fixed unknown bias.",
            "Bonferroni allocation concerns the specified primary contrasts only; exploratory curves and selected post-hoc contrasts are not covered.",
            "More repeats cannot remove a shared bias, create independent specimens, or resolve a rank-deficient mechanism model.",
        ],
    }
    return json.loads(json.dumps(report, allow_nan=False))


def mechanism_identifiability(
    design_matrix: Sequence[Sequence[float]],
    observation_standard_uncertainties: Sequence[float] | None = None,
) -> dict:
    """Audit an explicitly supplied two-amplitude linear mechanism hypothesis.

    Columns represent assumed added-windage and avoided-leakage contributions to
    the static residual power. No such closure is established for the real fan.
    """
    x = np.asarray(design_matrix, float)
    if x.ndim != 2 or x.shape[1] != 2 or len(x) < 2 or not np.all(np.isfinite(x)):
        raise ValueError("finite design_matrix must have at least two rows and two columns")
    noise = np.ones(len(x)) if observation_standard_uncertainties is None else np.asarray(observation_standard_uncertainties, float)
    if noise.shape != (len(x),) or not np.all(np.isfinite(noise)) or np.any(noise <= 0):
        raise ValueError("positive finite observation standard uncertainties must match rows")
    whitened = x/noise[:, None]
    _, singular, vh = np.linalg.svd(whitened, full_matrices=False)
    tolerance = max(whitened.shape)*np.finfo(float).eps*singular[0]
    rank = int(np.sum(singular > tolerance)) if singular[0] else 0
    covariance = (vh.T / singular**2) @ vh if rank == 2 else None
    corr = float(covariance[0, 1]/math.sqrt(covariance[0, 0]*covariance[1, 1])) if covariance is not None else None
    return {
        "data_kind": "assumed_mechanism_design_matrix",
        "columns": ["added_windage_amplitude", "avoided_leakage_amplitude"],
        "design_matrix": x.tolist(), "assumed_independent_observation_standard_uncertainties": noise.tolist(),
        "singular_values": singular.tolist(), "rank": rank,
        "condition_number": float(singular[0]/singular[-1]) if rank == 2 else None,
        "null_space_directions": vh[rank:].tolist(),
        "parameter_covariance_if_model_correct": covariance.tolist() if covariance is not None else None,
        "parameter_error_correlation_if_model_correct": corr,
        "interpretation": "Rank audits this chosen closure only. Unmodelled blade loading, exit kinetic energy, profile loss and installation effects remain confounders.",
    }


def preregistration_template(plan: dict, seed: int = 20261210) -> dict:
    """Inspectable analysis commitment template without physical setpoints."""
    seed = _integer(seed, "seed", 0, 2**63-1)
    n = plan["decision"]["required_independent_paired_blocks"]
    mode = plan["matching"]["mode"]
    speed_cell = {"matching": ["RPM", "delivered_volume_flow"],
                  "response": "pressure and shaft power at matched speed/flow; static shaft efficiency"}
    power_cell = {"matching": ["shaft_power", "delivered_volume_flow"],
                  "response": "pressure and static shaft efficiency at matched power/flow; actual RPM is an outcome"}
    primary_cell, secondary_cell = (speed_cell, power_cell) if mode == "matched_rpm_and_flow" else (power_cell, speed_cell)
    rng = np.random.default_rng(seed)
    # Illustrative ordering only; the search bound is not an operation count.
    orders = ["AB" if i % 2 == 0 else "BA" for i in range(n or 0)]
    rng.shuffle(orders)
    return {
        "data_kind": "preregistration_template_not_authorization",
        "status": "requires_completed_physical_qualification_and_measurement_plan",
        "primary_estimand": plan["decision"]["estimand"],
        "pressure_observable": {
            "kind": plan["decision"].get("pressure_basis", "not_supplied"),
            "equation": plan["decision"].get("pressure_equation", "not_supplied"),
            "standardized_fan_efficiency_established": False,
            "required_station_record": "Identify static-tap planes, flow/density reference and delivered-flow mapping before collection; no automatic conversion to outlet-static minus inlet-total pressure.",
        },
        "comparison_mode": mode,
        "primary_contrasts": plan["config"]["primary_contrasts"],
        "minimum_detectable_difference": plan["decision"]["minimum_detectable_difference"],
        "planned_independent_paired_blocks_per_primary_cell": n,
        "planning_status": plan["decision"]["status"],
        "randomization": {"generator": "NumPy PCG64", "seed": seed, "within_block_order": orders,
                          "basis": "Balanced AB/BA order, shuffled across independent blocks; odd N has one extra AB."},
        "physical_setpoints": None,
        "setpoint_rule": "Select attainable speed/flow/power targets only from separately qualified hardware and rig conditions; register them before comparison data collection.",
        "primary_cell": {**primary_cell, "tolerances": "specify from actual instrumentation and allowable matching bias before collection",
                         "reference_geometry": "equal blades and declared common housing; record other references separately"},
        "secondary_cells": [
            secondary_cell,
            {"matching": ["RPM", "restriction_setting"], "response": "installed-system pressure, flow and shaft power; a different estimand"},
        ],
        "sweep_registration": "Register a primary duty cell plus distinct throttle and qualified speed levels for secondary mechanism fitting; do not pool different duties as repeat rows.",
        "stopping": "Fixed complete-block count per preregistered primary cell; no effect-driven optional stopping. Independent engineering abort criteria apply separately.",
        "exclusions": "Predefine instrument faults, incomplete pairs and stationarity/matching criteria without inspecting the A/B effect; retain rejected rows and reasons.",
        "replication_scope": "Repeated runs of one rotor pair estimate that pair's conditional contrast. Generalization to fabrication requires independently built specimens and a hierarchical design.",
        "analysis": "Use paired contrasts and the recorded common calibration covariance; report effect estimate and interval, not significance alone.",
        "null_result": "Failure to detect a difference does not establish equivalence. Equivalence requires separate preregistered bounds and analysis.",
    }


def experimental_design_figures(report: dict, output_dir: str | Path) -> list[str]:
    """Create a standalone scientific figure with its assumption scope visible."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    fig, axes = plt.subplots(1, 2, figsize=(12.2, 5.1))
    blocks = np.unique(np.geomspace(2, 10000, 180).astype(int))
    for scenario in report["scenarios"]:
        if scenario["effect"] != .01 or scenario["paired_correlation"] != .6:
            continue
        sd = scenario["uncertainty"]["paired_repeat_standard_deviation"]
        floor = scenario["uncertainty"]["nonaveraging_standard_uncertainty_floor"]
        alpha = scenario["decision"]["per_contrast_alpha_bonferroni"]
        powers = [gaussian_two_sided_power(.01, math.hypot(sd/math.sqrt(n), floor), alpha) for n in blocks]
        axes[0].semilogx(blocks, powers, label=f"Total floor {100*floor:.3f} percentage points")
    axes[0].axhline(.8, color="0.35", linestyle="--", linewidth=1, label="Selected target 0.8")
    axes[0].set(xlabel="Independent paired blocks", ylabel="Conditional detection probability / assurance",
                ylim=(0, 1.02), title="More repeats cannot remove the uncertainty floor")
    axes[0].grid(alpha=.2)
    axes[0].legend(fontsize=8, loc="lower right")
    pilot = report["pilot_variance_sensitivity"]
    nominal = report["default_plan"]["decision"]["required_independent_paired_blocks"]
    for i, row in enumerate(pilot):
        lo, hi = row["required_blocks_at_sd_interval_bounds"]
        if lo is None or hi is None:
            continue
        axes[1].errorbar(nominal, i, xerr=[[nominal-lo], [hi-nominal]], fmt="o", capsize=5, color="#24647a")
        axes[1].text(hi+1.5, i, f"{lo}–{hi}", va="center", fontsize=9)
    axes[1].set(yticks=list(range(len(pilot))), yticklabels=[str(r["pilot_independent_pairs"]) for r in pilot],
                xlabel="Required blocks at 90% Gaussian SD interval bounds", ylabel="Illustrative pilot pair count",
                title="Pilot variance changes the planning count", xlim=(0, 114))
    axes[1].grid(axis="x", alpha=.2)
    fig.suptitle("Prospective design study: assigned Gaussian errors, 1 percentage-point effect", fontsize=13)
    fig.text(.5, .02, "Illustrative assumptions only · paired correlation 0.6 · two-sided α=0.05 · no rotor performance or operation claim", ha="center", fontsize=9)
    fig.tight_layout(rect=(0, .06, 1, .93))
    name = "conditional_design_study.svg"
    with matplotlib.rc_context({"svg.hashsalt": "archimedefan-experimental-design-001"}):
        fig.savefig(output/name, metadata={"Title": "Conditional experimental design study", "Date": None,
                                         "Description": NOTICE + " Inputs and full results: design_study.json."})
    plt.close(fig)
    return [name]


def experimental_design_study(output_dir: str | Path, monte_carlo_samples: int = 65536, seed: int = 20261210, make_figures: bool = True) -> dict:
    """Execute effect/covariance/floor sensitivities and mechanism-rank examples."""
    samples = _integer(monte_carlo_samples, "monte_carlo_samples", 1000, 1000000)
    seed = _integer(seed, "seed", 0, 2**63-1)
    if not isinstance(make_figures, bool):
        raise ValueError("make_figures must be a boolean")
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    base = ExperimentDesignConfig()
    default = plan_paired_efficiency_experiment(base)
    within = [[1, -.35, .2, 0], [-.35, 1, .3, 0], [.2, .3, 1, .1], [0, 0, .1, 1]]
    scenarios = []
    # Full scenario configs are retained; effects are not posterior beliefs.
    for effect in (.005, .01, .02):
        for pairing in (0.0, .6, .9):
            for floor in (0.0, .002, .006):
                candidate = list(base.reference_observations)
                candidate[0] *= (default["uncertainty"]["reference_efficiency"]+effect)/default["uncertainty"]["reference_efficiency"]
                config = replace(base, candidate_observations=tuple(candidate),
                                 minimum_detectable_efficiency_difference=effect,
                                 repeat_covariance=paired_observation_covariance([2, .0015, .0015, 8], [2, .0015, .0015, 8], within, pairing),
                                 differential_floor_standard_uncertainty=floor)
                planned = plan_paired_efficiency_experiment(config)
                scenarios.append({"effect": effect, "paired_correlation": pairing, "additional_floor": floor,
                                  "decision": planned["decision"], "uncertainty": planned["uncertainty"],
                                  "config": asdict(config), "power_curve": planned["power_curve"]})
    # Independent scalar Monte Carlo checks the exact Gaussian rejection
    # probability; it does not validate the assumed errors or local linearization.
    rng = np.random.default_rng(seed)
    verification = []
    sd = default["uncertainty"]["paired_repeat_standard_deviation"]
    floor = default["uncertainty"]["nonaveraging_standard_uncertainty_floor"]
    alpha = default["decision"]["per_contrast_alpha_bonferroni"]
    for n in (4, 16, 64, 256):
        for effect in (0.0, .01):
            draws = rng.standard_normal((samples, 2))
            estimates = effect + sd/math.sqrt(n)*draws[:, 0] + floor*draws[:, 1]
            uc = math.hypot(sd/math.sqrt(n), floor)
            threshold = stats.norm.isf(alpha/2)*uc
            expected = gaussian_two_sided_power(effect, uc, alpha)
            observed = float(np.mean(np.abs(estimates) > threshold))
            se = math.sqrt(expected*(1-expected)/samples)
            verification.append({"independent_blocks": n, "effect": effect, "samples": samples,
                                 "analytical_rejection_probability": expected,
                                 "simulated_rejection_fraction": observed,
                                 "binomial_monte_carlo_standard_error": se,
                                 "discrepancy_in_monte_carlo_standard_errors": (observed-expected)/se if se else None,
                                 "standard_normal_draws_sha256": hashlib.sha256(draws.astype("<f8").tobytes()).hexdigest()})
    speed = np.array([.7, .85, 1.0, 1.15, 1.3])
    # In an affinity-like path, pressure/pressure0 = (speed/speed0)^2.
    affinity = np.column_stack([speed**3, -(speed**2)**1.5])
    laminar_affinity = np.column_stack([speed**2, -speed**4])
    pressure = np.array([.35, .6, .85, 1.1, 1.4])
    throttle = np.column_stack([np.ones(len(pressure)), -pressure**1.5])
    controls = np.vstack([affinity, [1.0, 0.0], [0.0, -1.0]])
    identifiability = {
        "notice": "Dimensionless invented design examples, not attainable fan setpoints or established scaling laws.",
        "assumed_residual_model": "static residual = added_windage_amplitude*speed_ratio^3 - avoided_leakage_amplitude*pressure_ratio^1.5",
        "regime_scope": "The chosen cubic windage basis is not the laboratory's fixed-gap laminar Couette law, whose power is proportional to angular speed squared. Pure laminar Poiseuille leakage power is proportional to pressure squared. No actual rotor loss fit is implied.",
        "affinity_like_speed_sweep": mechanism_identifiability(affinity),
        "laminar_couette_poiseuille_speed_sweep": mechanism_identifiability(laminar_affinity),
        "laminar_counterexample": "On pressure_ratio=speed_ratio^2, ideal laminar Couette windage and Poiseuille leakage-power columns become speed_ratio^2 and -speed_ratio^4. This selected sweep has full rank; speed sweeps are not universally rank deficient.",
        "fixed_speed_throttle_variation": mechanism_identifiability(throttle),
        "affinity_sweep_plus_independent_mechanism_channels": mechanism_identifiability(controls),
        "interpretation": "Additional rows on a collinear path reduce noise in one combination but cannot uniquely identify two amplitudes. Independent variation/channels help only if their closure and measurement model are justified.",
    }
    pilot_sensitivity = []
    for pilot_n in (8, 16, 32):
        interval = pilot_repeat_sd_interval(sd, pilot_n)
        required_at_bounds = []
        for bound in interval["standard_deviation_interval"]:
            config = replace(base, repeat_covariance=(np.asarray(base.repeat_covariance)*(bound/sd)**2).tolist())
            required_at_bounds.append(plan_paired_efficiency_experiment(config)["decision"]["required_independent_paired_blocks"])
        pilot_sensitivity.append({**interval, "required_blocks_at_sd_interval_bounds": required_at_bounds,
                                  "interpretation": "Illustrates propagation of pilot variance uncertainty into planning; pilot counts are selected examples, not recommended counts."})
    report = {"data_kind": "executed_assumed_design_study", "notice": NOTICE,
              "default_plan": default, "scenarios": scenarios,
              "monte_carlo_verification": {"generator": "NumPy PCG64", "seed": seed, "rows": verification,
                                          "scope": "Checks Gaussian probability implementation, not empirical noise distributions or nonlinear instrument response."},
              "mechanism_identifiability": identifiability,
              "pilot_variance_sensitivity": pilot_sensitivity,
              "preregistration_template": preregistration_template(default, seed)}
    report["figures"] = experimental_design_figures(report, output) if make_figures else []
    (output/"design_study.json").write_text(json.dumps(report, indent=2, allow_nan=False)+"\n", encoding="utf-8")
    (output/"default_design_config.json").write_text(json.dumps(asdict(base), indent=2, allow_nan=False)+"\n", encoding="utf-8")
    (output/"preregistration_template.json").write_text(json.dumps(report["preregistration_template"], indent=2, allow_nan=False)+"\n", encoding="utf-8")
    compact = []
    curves = []
    for s in scenarios:
        compact.append({"effect": s["effect"], "paired_correlation": s["paired_correlation"], "additional_floor": s["additional_floor"],
                        "paired_repeat_sd": s["uncertainty"]["paired_repeat_standard_deviation"],
                        "total_nonaveraging_floor": s["uncertainty"]["nonaveraging_standard_uncertainty_floor"],
                        "required_blocks": s["decision"]["required_independent_paired_blocks"],
                        "limiting_power": s["decision"]["limiting_power_as_blocks_increase"],
                        "status": s["decision"]["status"]})
        for row in s["power_curve"]:
            curves.append({"effect": s["effect"], "paired_correlation": s["paired_correlation"], "additional_floor": s["additional_floor"], **row})
    for name, rows in (("design_scenarios.csv", compact), ("power_frontiers.csv", curves)):
        with (output/name).open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    return json.loads(json.dumps(report, allow_nan=False))
