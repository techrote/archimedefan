"""Exportable scientific figures with embedded scope and source metadata."""
from __future__ import annotations
import json
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from .io import read_json, write_json, sha256_file, provenance as current_provenance

COLORS = ["#007f78", "#d08a24", "#326bb3", "#9b4b96", "#708a28", "#7955ad"]


def campaign_figures(directory, reports):
    root = Path(directory)
    out = root / "figures"
    out.mkdir(parents=True, exist_ok=True)
    provenance = read_json(root / "provenance.json")
    renderer_provenance = current_provenance()
    index = []
    plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False,
                         "svg.fonttype": "none", "figure.dpi": 120, "savefig.facecolor": "white"})
    def save(fig, name, title, caption, sources):
        fig.suptitle(title, fontsize=14, fontweight="semibold", y=.98)
        fig.text(.06, .025, caption, va="bottom", fontsize=8, wrap=True, color="#34495e")
        fig.tight_layout(rect=(.02, .13, .98, .92))
        metadata = {"Title": title, "Creator": "Archimedefan research laboratory",
                    "Description": json.dumps({"scope": caption, "source_files": sources,
                                               "source_sha256": {p: sha256_file(root / p) for p in sources},
                                               "data_provenance": provenance,
                                               "renderer_provenance": renderer_provenance}, ensure_ascii=False)}
        fig.savefig(out / (name+".svg"), metadata=metadata)
        fig.savefig(out / (name+".png"), dpi=180, metadata=metadata)
        plt.close(fig)
        index.append({"file": name+".svg", "png_file": name+".png", "title": title, "caption": caption, "source_files": sources})

    curves = read_json(root / "aerodynamics/fan_scenarios.json")
    fig, axes = plt.subplots(1, 2, figsize=(12, 5.4))
    for i, (name, curve) in enumerate(curves["curves"].items()):
        rows = curve["rows"]
        x = np.array([r["flow_m3_s"]*1000 for r in rows])
        for axis, key in zip(axes, ("pressure_pa", "shaft_power_w")):
            y = np.array([r[key] if r["supported"] and r[key] is not None else np.nan for r in rows])
            axis.plot(x, y, label=name.replace("_", " "), color=COLORS[i % len(COLORS)], linewidth=1.7)
    axes[0].set_ylabel("Calculated static-to-static pressure rise [Pa]")
    axes[1].set_ylabel("Calculated shaft power [W]")
    for axis in axes:
        axis.set_xlabel("Useful volume flow [L/s]")
        axis.grid(alpha=.2)
    axes[1].legend(fontsize=7, loc="best")
    save(fig, "fan-scenarios", "Uncalibrated helical-fan scenarios",
         "Assumed section polars and losses; no measured fan curve or physical ranking. Gaps mark unsupported model states.\nThese free-tip controls retain the same broad helical blade family; separate conventional axial CAD is not modelled here.",
         ["aerodynamics/fan_scenarios.json"])

    sensitivity = read_json(root / "aerodynamics/closure_sensitivity.json")
    paired = [p for p in sensitivity["paired"] if p["efficiency_delta_median"] is not None]
    fig, axis = plt.subplots(figsize=(10.2, 6))
    for i, row in enumerate(paired):
        median, lower, upper = [row[k]*100 for k in ("efficiency_delta_median", "efficiency_delta_p05", "efficiency_delta_p95")]
        axis.errorbar(median, i, xerr=[[median-lower], [upper-median]], fmt="o", capsize=5, color=COLORS[i % len(COLORS)])
    axis.axvline(0, color="#607080", linewidth=1)
    axis.set_yticks(range(len(paired)), [r["name"].replace("_", " ")+" (n="+str(r["paired_supported_samples"])+")" for r in paired])
    axis.set_xlabel("Model efficiency difference vs same-blade free-tip control [percentage points]")
    axis.grid(axis="x", alpha=.2)
    save(fig, "closure-sensitivity", "Dependence on assumed aerodynamic closures",
         "Markers: scenario medians. Bars: 5th–95th quantiles of analyst-selected uniform draws, conditional on both models being supported.\nThese are not confidence intervals, real-print variability, or probabilities of an aerodynamic benefit.",
         ["aerodynamics/closure_sensitivity.json", "aerodynamics/closure_draws.csv"])

    matched_path = root / "aerodynamics/matched_power_scenarios.json"
    if matched_path.exists():
        matched = read_json(matched_path)
        flow = matched["flows_m3_s"][-1]
        fig, axis = plt.subplots(figsize=(9.5, 5.7))
        for i, name in enumerate(matched["configurations"]):
            rows = [r for r in matched["rows"] if r["name"] == name and r["flow_m3_s"] == flow]
            axis.plot([r["target_shaft_power_w"] if r["target_shaft_power_w"] is not None else np.nan for r in rows],
                      [r["pressure_pa"] if r["matched_point"] else np.nan for r in rows], "o-",
                      label=name.replace("_", " "), color=COLORS[i % len(COLORS)])
        axis.set_xlabel("Matched shaft input power [W]")
        axis.set_ylabel("Calculated static-to-static pressure rise [Pa]")
        axis.legend(fontsize=7)
        axis.grid(alpha=.2)
        save(fig, "matched-power", "Equal useful flow and shaft power: "+str(round(flow*1000, 5))+" L/s scenario",
             "Each point solves a different numerical RPM under the assumed closures. Lines connect the sampled duty targets only.\nNo physical fan curve, operating recommendation or established performance ranking is implied.",
             ["aerodynamics/matched_power_scenarios.json"])

    duty_path = root / "duty_matching/matched_duty.json"
    if duty_path.exists():
        duty = read_json(duty_path)
        flow = duty["flows_m3_s"][-1]
        fig, axes = plt.subplots(1, 2, figsize=(12, 5.8))
        for i, name in enumerate(duty["configurations"]):
            rows = [r for r in duty["rows"] if r["name"] == name and r["flow_m3_s"] == flow]
            x = [r["target_pressure_pa"] if r["target_pressure_pa"] is not None else np.nan for r in rows]
            for axis, key in zip(axes, ("shaft_power_w", "matched_rpm")):
                axis.plot(x, [r[key] if r["matched_point"] else np.nan for r in rows], "o-",
                          label=name.replace("_", " "), color=COLORS[i % len(COLORS)])
                axis.set_xlabel("Matched model static-to-static pressure [Pa]")
                axis.grid(alpha=.2)
        axes[0].set_ylabel("Calculated shaft input [W]")
        axes[1].set_ylabel("Solved numerical speed [RPM]")
        axes[0].legend(fontsize=7)
        save(fig, "matched-duty", "Same useful flow and model pressure: "+str(round(flow*1000, 5))+" L/s scenario",
             "Each geometry supplies the same model duty at a separately solved speed. Lines connect three numerical pressure targets.\nStatic-to-static model pressure is not standardized fan-static pressure; closures are uncalibrated and no physical ranking is established.",
             ["duty_matching/matched_duty.json"])

    mechanism_path = root / "aerodynamics/mechanism_tradeoff.json"
    if mechanism_path.exists():
        mechanism = read_json(mechanism_path)
        x = np.asarray(mechanism["ring_windage_multipliers"] if "ring_windage_multipliers" in mechanism else mechanism["windage_multipliers"])
        y = np.asarray(mechanism["tip_loss_coefficients"])
        z = np.full((len(y), len(x)), np.nan)
        for row in mechanism["rows"]:
            if row["supported"]:
                z[row["tip_loss_index"], row["windage_index"]] = 100*row["efficiency_delta"]
        fig, axis = plt.subplots(figsize=(9.5, 5.9))
        limit = max(float(np.nanmax(np.abs(z))) if np.any(np.isfinite(z)) else 1., 1e-6)
        field = axis.pcolormesh(x, y, np.ma.masked_invalid(z), cmap="RdBu", vmin=-limit, vmax=limit, shading="nearest")
        roots = mechanism["zero_delta_contour"]
        axis.plot([r["ring_windage_multiplier"] if r["ring_windage_multiplier"] is not None else np.nan for r in roots],
                  [r["tip_loss_coefficient"] for r in roots], color="black", linestyle="--", label="Conditional equal-efficiency contour")
        axis.set_xlabel("Assigned ring-windage multiplier")
        axis.set_ylabel("Assigned free-tip loss coefficient")
        axis.legend(fontsize=8)
        fig.colorbar(field, ax=axis, label="Band − same-blade efficiency [percentage points]")
        save(fig, "mechanism-tradeoff", "Competing closure assumptions can reverse the model ranking",
             "Useful flow "+str(round(mechanism["flow_m3_s"]*1000, 5))+" L/s; common speed "+str(mechanism["rpm"])+" RPM; other inputs held as recorded.\nCoefficients are uncalibrated and axes are not probabilities. The zero contour is a conditional model result, not a physical design boundary.",
             ["aerodynamics/mechanism_tradeoff.json", "aerodynamics/mechanism_zero_contour.csv"])

    convergence = read_json(root / "aerodynamics/gap_convergence.json")
    rows = convergence["rows"]
    fig, axis = plt.subplots(figsize=(8.5, 5.5))
    for key, label, color in (("flow_relative_error", "Axial volume flow", COLORS[0]),
                              ("torque_relative_error", "Inner-wall torque", COLORS[1])):
        axis.loglog([r["cells"] for r in rows], [max(r[key], 1e-17) for r in rows], "o-", label=label, color=color)
    x = np.array([r["cells"] for r in rows])
    anchor = rows[0]["flow_relative_error"]
    axis.loglog(x, anchor*(x[0]/x)**2, "--", color="#555e69", label="Second-order reference")
    axis.set_xlabel("Radial finite volumes")
    axis.set_ylabel("Relative error against independent exact solution")
    axis.grid(which="both", alpha=.2)
    axis.legend()
    save(fig, "annular-convergence", "Convergence of the concentric laminar annular model",
         "Numerical verification of fully developed laminar base-flow equations only. Finite ends, roughness, eccentricity,\ncentrifugal instability, turbulence and blade interaction are not represented.",
         ["aerodynamics/gap_convergence.json"])

    structural = reports["structure"]
    profile = structural["default_profile"]
    fig, axes = plt.subplots(1, 2, figsize=(11.2, 5.5))
    x = np.asarray(profile["centres_r_m"])*1000
    axes[0].plot(x, np.asarray(profile["hoop_stress_pa"])/1e6, label="Hoop FE", color=COLORS[0])
    axes[0].plot(x, np.asarray(profile["exact_at_centres"]["hoop_stress_pa"])/1e6, "--", label="Hoop closed solution", color=COLORS[1])
    axes[0].plot(x, np.asarray(profile["radial_stress_pa"])/1e6, label="Radial FE", color=COLORS[2])
    axes[0].set_ylabel("Stress [MPa]")
    xn = np.asarray(profile["nodes_r_m"])*1000
    axes[1].plot(xn, np.asarray(profile["displacement_m"])*1e6, label="FE", color=COLORS[0])
    axes[1].plot(xn, np.asarray(profile["exact_at_nodes"]["displacement_m"])*1e6, "--", label="Closed solution", color=COLORS[1])
    axes[1].set_ylabel("Radial displacement [µm]")
    for axis in axes:
        axis.set_xlabel("Radius [mm]")
        axis.grid(alpha=.2)
        axis.legend(fontsize=8)
    save(fig, "annular-elasticity", "Ideal free-annulus elasticity: numerical versus closed solution",
         "Isotropic homogeneous material with assumed properties and hypothetical speed. This is not a full printed-rotor analysis.\nBlade roots, attachments, defects, anisotropy, creep, fatigue, fracture and containment are excluded; no allowable speed.",
         ["structure/structural_screening.json"])

    measurements = reports["measurements"]
    comparisons = [p for p in measurements.get("comparisons", []) if p.get("metrics")]
    fig, axis = plt.subplots(figsize=(9, 5.5))
    x = np.arange(len(comparisons))
    shared = [p["metrics"]["static_pressure_pa"]["type_b_standard_uncertainty"] for p in comparisons]
    independent = [p["metrics"]["static_pressure_pa"]["type_b_if_calibrations_were_independent"] for p in comparisons]
    axis.bar(x-.18, shared, width=.36, label="Shared calibration covariance retained", color=COLORS[0])
    axis.bar(x+.18, independent, width=.36, label="If calibrations were independent", color=COLORS[1])
    axis.set_xticks(x, ["Synthetic point "+str(i+1) for i in x])
    axis.set_ylabel("Type B standard uncertainty of pressure difference [Pa]")
    axis.legend(fontsize=9)
    axis.grid(axis="y", alpha=.2)
    save(fig, "shared-calibration", "Synthetic A/B example: common errors do not act independently",
         "All observations and calibration distributions in this figure are synthetic assumptions. No fan was measured.\nThe comparison illustrates covariance only; unmodelled fixture bias and physical coverage are not established.",
         ["measurements/measurement_reduction.json", "measurements/synthetic_measurements.csv"])
    write_json(out / "figure-index.json", {"figures": index, "data_provenance": provenance,
                                          "renderer_provenance": renderer_provenance})
    return index
