#!/usr/bin/env python3
"""Execute matched sector-mesh geometry gates, retaining failures and resources.

This runner does not solve a fluid field or qualify a physical rotor. Raw meshes
are reproducible from the recorded source and parameters; CI archives their
hashes, manifests, command logs and checkMesh receipts rather than large meshes.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
import time


def execute(command, log_path, timeout=1200):
    started = time.perf_counter()
    peak_rss_kib = 0
    timed_out = False
    with log_path.open("w") as stream:
        process = subprocess.Popen(command, stdout=stream, stderr=subprocess.STDOUT)
        while process.poll() is None:
            try:
                text = Path(f"/proc/{process.pid}/status").read_text()
                match = re.search(r"^VmRSS:\s*(\d+)", text, re.M)
                if match:
                    peak_rss_kib = max(peak_rss_kib, int(match.group(1)))
            except OSError:
                pass
            if time.perf_counter() - started > timeout:
                timed_out = True
                process.kill()
                process.wait()
                break
            time.sleep(.05)
    return {"command": command, "returncode": process.returncode,
            "elapsed_seconds": time.perf_counter() - started,
            "peak_sampled_parent_rss_kib": peak_rss_kib,
            "rss_sampling_interval_s": .05, "timed_out": timed_out,
            "log_sha256": hashlib.sha256(log_path.read_bytes()).hexdigest()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refinement", type=int, choices=(2, 3), required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--openfoam-prefix", default="/")
    args = parser.parse_args()
    root = args.output.resolve()
    if root.exists() and any(root.iterdir()):
        raise ValueError("A new or empty evidence directory is required")
    root.mkdir(parents=True, exist_ok=True)
    results = []
    for variant in ("banded", "same_blade_free_tip"):
        case = root / variant / f"factor{args.refinement}"
        case.parent.mkdir(parents=True, exist_ok=True)
        generation_log = case.parent / "log.generate"
        command = [sys.executable, "-m", "archimedefan.cfd_mesh",
                   "--refinement", str(args.refinement), "--output", str(case),
                   "--max-logical-cells", "3000000"]
        if variant == "same_blade_free_tip":
            command.append("--unbanded")
        row = {"variant": variant, "refinement": args.refinement,
               "generation": execute(command, generation_log), "status": "fail"}
        manifest_path = case / "mesh_manifest.json"
        if row["generation"]["returncode"] == 0 and manifest_path.is_file():
            manifest = json.loads(manifest_path.read_text())
            row["manifest_sha256"] = hashlib.sha256(manifest_path.read_bytes()).hexdigest()
            row["geometry_gates"] = {k: manifest["audit"][k] for k in
                                     ("numerical_mesh_screen_status", "clearance_geometry_status")}
            check_command = [sys.executable, "scripts/verify_sector_mesh.py", str(case),
                             "--openfoam-prefix", args.openfoam_prefix, "--timeout", "600"]
            row["check_mesh"] = execute(check_command, case.parent / "log.verify", timeout=660)
            receipt_path = case / "check_mesh_receipt.json"
            if receipt_path.is_file():
                receipt = json.loads(receipt_path.read_text())
                row["check_mesh_receipt_sha256"] = hashlib.sha256(receipt_path.read_bytes()).hexdigest()
                row["check_mesh_child_peak_rss_kib"] = receipt["peak_sampled_rss_kib"]
                row["check_mesh_status"] = receipt["status"]
                row["cells"] = receipt["cells"]
            passed = (all(v == "pass" for v in row["geometry_gates"].values()) and
                      row["check_mesh"]["returncode"] == 0 and
                      row.get("check_mesh_status") == "pass")
            row["status"] = "pass" if passed else "fail"
        results.append(row)
        # Preserve completed cases immediately if a later process is interrupted.
        report = {"schema_version": 1, "recorded_utc": datetime.now(timezone.utc).isoformat(),
                  "git_commit": os.environ.get("GITHUB_SHA"), "python": platform.python_version(),
                  "platform": platform.platform(), "cases": results,
                  "status": "pass" if len(results) == 2 and all(r["status"] == "pass" for r in results) else "incomplete_or_failed",
                  "raw_meshes_archived_in_ci": False,
                  "scope": "Executed mesh geometry and OpenFOAM topology audit only; no fluid solution, performance prediction or physical rotor qualification."}
        (root / "sector_mesh_qualification.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
        print(json.dumps({"variant": variant, "status": row["status"], "cells": row.get("cells")}), flush=True)
    return 0 if all(r["status"] == "pass" for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
