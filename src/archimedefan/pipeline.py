"""One auditable workflow for source, geometry, models and synthetic data."""
from __future__ import annotations
from datetime import datetime, timezone
from pathlib import Path
import time

from .io import manifest, provenance, write_json
from .research import evidence


def run_campaign(output_dir, *, samples=128, seed=50401, fused=False):
    if isinstance(samples, bool) or not isinstance(samples, int) or not 8 <= samples <= 4096:
        raise ValueError("samples must be an integer from 8 to 4096 (computational bound)")
    if isinstance(seed, bool) or not isinstance(seed, int) or not 0 <= seed <= 2**32-1:
        raise ValueError("seed must be an integer from 0 to 2^32-1")
    output = Path(output_dir)
    if output.exists() and any(output.iterdir()):
        raise ValueError("Use a new or empty campaign directory to avoid mixing evidence from different runs")
    output.mkdir(parents=True, exist_ok=True)
    source = provenance()
    write_json(output / "provenance.json", source)
    write_json(output / "evidence_scope.json", evidence())
    started = time.perf_counter()
    completed = []
    results = {}
    try:
        from .geometry_experiments import run_geometry_campaign
        from .geometry_sweep import run_geometry_sweep
        from .aerodynamics import run_aero_campaign
        from .structure import structural_campaign
        from .measurements import measurement_demo
        from .experimental_design import experimental_design_study
        from .duty_matching import duty_matching_campaign
        from .tip_coupling import tip_coupling_campaign
        tasks = [
            ("geometry", lambda: run_geometry_campaign(output / "geometry", fused=fused)),
            ("geometry_sweep", lambda: run_geometry_sweep(output / "geometry_sweep", fused=fused)),
            ("aerodynamics", lambda: run_aero_campaign(output / "aerodynamics", samples=samples, seed=seed)),
            ("duty_matching", lambda: duty_matching_campaign(output / "duty_matching")),
            ("structure", lambda: structural_campaign(output / "structure")),
            ("tip_coupling", lambda: tip_coupling_campaign(output / "tip_coupling")),
            ("measurements", lambda: measurement_demo(output / "measurements")),
            ("experimental_design", lambda: experimental_design_study(output / "experimental_design")),
        ]
        for name, task in tasks:
            before = time.perf_counter()
            print("Executing " + name + " research workflow…", flush=True)
            results[name] = task()
            completed.append({"stage": name, "elapsed_seconds": time.perf_counter()-before})
        from .figures import campaign_figures
        campaign_figures(output, results)
        final_source = provenance()
        if final_source["source_sha256"] != source["source_sha256"]:
            changed = sorted(k for k in set(source["source_sha256"]) | set(final_source["source_sha256"])
                             if source["source_sha256"].get(k) != final_source["source_sha256"].get(k))
            write_json(output / "source_change.json", {"initial": source, "final": final_source, "changed_files": changed})
            raise RuntimeError("Numerical source changed during the campaign; start a fresh campaign after edits finish")
    except Exception as exc:
        write_json(output / "failure.json", {
            "status": "incomplete", "error_type": type(exc).__name__, "error": str(exc),
            "completed_stages": completed, "provenance": source,
        })
        write_json(output / "manifest.json", manifest(output))
        raise
    summary = {
        "status": "computational_workflow_completed",
        "physical_qualification": False,
        "validated_prototype_performance": False,
        "prototype_measurements_used": False,
        "geometry_is_unmeasured_proxy": True,
        "full_rotor_cfd_executed": False,
        "assumed_coefficient_scenarios": samples, "seed": seed,
        "fused_cad_requested": fused,
        "completed_utc": datetime.now(timezone.utc).isoformat(),
        "elapsed_seconds": time.perf_counter()-started,
        "stages": completed, "provenance": source,
        "interpretation": [
            "Convergence verifies ideal equations, not the prototype.",
            "Aerodynamic ensembles are analyst scenario sensitivity, not physical probability.",
            "Measurement examples are synthetic; no physical fan data are present.",
            "Structural outputs contain no strength allowables or allowable rotor speed.",
            "Consult each geometry/export report for exact CAD qualification status.",
        ],
        "artifact_count": len(manifest(output))+2,
    }
    write_json(output / "summary.json", summary)
    write_json(output / "manifest.json", manifest(output))
    return summary
