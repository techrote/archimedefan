"""Command-line entry points for reproducible, explicitly scoped research."""
from __future__ import annotations
import argparse
from dataclasses import asdict
from pathlib import Path
import sys

from .io import configure, dumps, read_json, write_json


def _mapping(path):
    if not path:
        return {}
    value = read_json(path)
    if isinstance(value, dict) and isinstance(value.get("config"), dict):
        return value["config"]
    if not isinstance(value, dict):
        raise ValueError("Configuration file must contain a JSON object")
    return value


def _emit(value, output):
    if output:
        write_json(output, value)
        print(str(Path(output).resolve()))
    else:
        print(dumps(value), end="")


def parser():
    p = argparse.ArgumentParser(prog="archimedefan", description="Computational research laboratory; no physical rotor qualification.")
    p.add_argument("--version", action="version", version="archimedefan 0.1.0")
    sub = p.add_subparsers(dest="command", required=True)
    serve = sub.add_parser("serve", help="Open the loopback-only browser laboratory")
    serve.add_argument("--port", type=int, default=8765)
    serve.add_argument("--open", action="store_true", help="Open the system browser")
    geometry = sub.add_parser("geometry", help="Export an editable proxy and geometry report")
    geometry.add_argument("--config")
    geometry.add_argument("--out", default="artifacts/geometry")
    geometry.add_argument("--formats", default="json,obj,scad", help="Comma-separated formats supported by the geometry exporter")
    compare = sub.add_parser("compare", help="Compare a matched helical family under explicit model assumptions")
    compare.add_argument("--geometry")
    compare.add_argument("--config", help="Aerodynamic closure overrides; geometry fields are derived")
    compare.add_argument("--out")
    duty = sub.add_parser("duty", help="Match useful flow and model static-to-static pressure, then compare shaft power")
    duty.add_argument("--geometry")
    duty.add_argument("--config", help="Aerodynamic closure overrides")
    duty.add_argument("--flow", type=float, default=.075, help="Useful flow in cubic metres per second")
    duty.add_argument("--pressure-factor", type=float, default=1., help="Factor of same-blade reference baseline model pressure")
    duty.add_argument("--rpm-bounds", type=float, nargs=2, default=[600., 2400.], help="Numerical search bounds, not operating limits")
    duty.add_argument("--out")
    gap = sub.add_parser("gap", help="Solve and refine the ideal concentric laminar gap")
    gap.add_argument("--config")
    gap.add_argument("--out")
    structure = sub.add_parser("structure", help="Solve the ideal elastic free annulus")
    structure.add_argument("--config")
    structure.add_argument("--elements", type=int, default=64)
    structure.add_argument("--out")
    planning = sub.add_parser("plan", help="Calculate an experiment design under explicit covariance and effect assumptions")
    planning.add_argument("--config")
    planning.add_argument("--out")
    reduction = sub.add_parser("reduce", help="Reduce explicitly labelled measured or synthetic CSV observations")
    reduction.add_argument("csv")
    reduction.add_argument("--config")
    reduction.add_argument("--out")
    reduction.add_argument("--reference-group", type=int)
    reduction.add_argument("--candidate-group", type=int)
    reduction.add_argument("--matching", help='JSON object of relative matching tolerances, e.g. {"rpm":0.01}')
    campaign = sub.add_parser("campaign", help="Execute the reproducible geometry/numerical/synthetic-data workflow")
    campaign.add_argument("--out", required=True, help="New or empty output directory")
    campaign.add_argument("--samples", type=int, default=128, help="Number of assumed-coefficient scenarios, not physical trials")
    campaign.add_argument("--seed", type=int, default=50401)
    campaign.add_argument("--fused", action="store_true", help="Also execute OpenSCAD fused-solid exports (OpenSCAD required)")
    evidence = sub.add_parser("evidence", help="Print the claim and primary-source registry")
    evidence.add_argument("--out")
    bundle = sub.add_parser("bundle", help="Package matching tracked source and a completed campaign")
    bundle.add_argument("--campaign", required=True)
    bundle.add_argument("--out", required=True)
    verify = sub.add_parser("verify-bundle", help="Verify bundle member hashes without extracting")
    verify.add_argument("file")
    return p


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        if args.command == "serve":
            from .webserver import serve
            serve(port=args.port, open_browser=args.open)
        elif args.command == "geometry":
            from .geometry import GeometryConfig
            from .cad import export_geometry
            formats = tuple(x.strip() for x in args.formats.split(",") if x.strip())
            result = export_geometry(configure(GeometryConfig, _mapping(args.config)), args.out, formats=formats)
            _emit(result, Path(args.out) / "export_report.json")
        elif args.command in ("compare", "gap", "structure", "reduce", "plan", "duty"):
            from .laboratory import dispatch
            payload = {"config": _mapping(args.config)}
            if args.command == "compare":
                payload["geometry"] = _mapping(args.geometry)
                operation = "aerodynamics"
            elif args.command == "duty":
                payload.update(geometry=_mapping(args.geometry), flow_m3_s=args.flow,
                               pressure_factor=args.pressure_factor, rpm_bounds=args.rpm_bounds)
                operation = "matched_duty"
            elif args.command == "structure":
                payload["config"]["elements"] = args.elements
                operation = "structure"
            elif args.command == "plan":
                operation = "planning"
            elif args.command == "reduce":
                from .io import loads
                payload["csv"] = Path(args.csv).read_text(encoding="utf-8-sig")
                if (args.reference_group is None) != (args.candidate_group is None):
                    raise ValueError("A comparison requires both reference-group and candidate-group")
                if args.reference_group is not None:
                    payload["comparison"] = {
                        "reference_group": args.reference_group, "candidate_group": args.candidate_group,
                        "matching": loads(args.matching) if args.matching else {"rpm": .01},
                    }
                operation = "measurements"
            else:
                operation = args.command
            _emit(dispatch(operation, payload), args.out)
        elif args.command == "campaign":
            from .pipeline import run_campaign
            result = run_campaign(args.out, samples=args.samples, seed=args.seed, fused=args.fused)
            print("Completed reproducible research workflow:", Path(args.out).resolve())
            print("Physical qualification: not provided. See summary.json and the methods documents.")
            print("Artifact count:", result["artifact_count"])
        elif args.command == "evidence":
            from .research import evidence
            _emit(evidence(), args.out)
        elif args.command == "bundle":
            from .packaging import create_bundle
            _emit(create_bundle(args.campaign, args.out), None)
        elif args.command == "verify-bundle":
            from .packaging import verify_bundle
            _emit(verify_bundle(args.file), None)
        return 0
    except (ValueError, OSError, RuntimeError, TypeError) as exc:
        print("archimedefan: " + str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
