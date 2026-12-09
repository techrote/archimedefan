#!/usr/bin/env python3
"""Refine the already accepted, matched Q=0.0006 m3/s blade diagnostic.

Uses byte-verified committed original fields and qualified native C/force
overlays. The negative terminal pressure is retained; case selection is based
on completed qualification and matched conditions, not favorable performance.
"""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import zipfile


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def extract_verified(archive, target, members, prefix=""):
    expected = {prefix + row["path"]: row for row in members}
    target = Path(target)
    target.mkdir(parents=True, exist_ok=False)
    with zipfile.ZipFile(archive) as z:
        if set(z.namelist()) != set(expected) or z.testzip() is not None:
            raise ValueError("Archive inventory or CRC does not match the receipt")
        for name, row in expected.items():
            relative = Path(name)
            if relative.is_absolute() or ".." in relative.parts:
                raise ValueError("Archive member escapes its extraction directory")
            data = z.read(name)
            if len(data) != row["bytes"] or hashlib.sha256(data).hexdigest() != row["sha256"]:
                raise ValueError("Archive member bytes differ from the receipt")
            path = target / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--variant", choices=("banded", "same_blade_free_tip"), required=True)
    parser.add_argument("--project-directory", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    root = Path(__file__).resolve().parents[1]
    original = root / "results/cfd_rotor/raw_pilot5291"
    manifest_path = original / args.variant / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    archive = out / manifest["archive_file"]
    subprocess.run([sys.executable, str(root / "scripts/reassemble_force_evidence.py"),
                    "--manifest", str(manifest_path), "--output", str(archive)], check=True)
    extract_verified(archive, out / "source", manifest["members"], prefix="flow/")
    overlay_manifest = json.loads((original / "native_replay_overlays_manifest.json").read_text())
    overlay = original / overlay_manifest["archive_file"]
    if digest(overlay) != overlay_manifest["archive_sha256"] or overlay.stat().st_size != overlay_manifest["archive_bytes"]:
        raise ValueError("Native replay overlay bytes differ from the verified receipt")
    extract_verified(overlay, out / "native", overlay_manifest["members"])
    qualification = root / "results/cfd_toolchain/ci_48209636657/force_qualification.json"
    receipt = {"variant": args.variant, "original_archive_sha256": manifest["archive_sha256"],
               "native_overlay_sha256": overlay_manifest["archive_sha256"],
               "selection": "First completed matched condition with independently accepted flow and native-force audits; pressure rise is negative in both original cases",
               "flow_m3_s": 0.0006, "rpm_magnitude": 10, "refinement_factor": 2,
               "iteration_budget": 600, "solver_timeout_seconds": 2400,
               "physical_fan_validated": False, "physical_rotor_qualified": False,
               "commands": []}
    command = [sys.executable, "-m", "archimedefan.cfd_mesh", "--refinement", "2", "--output", str(out / "mesh")]
    if args.variant == "same_blade_free_tip":
        command.append("--unbanded")
    commands = [command,
        [sys.executable, str(root / "scripts/run_openfoam_rotor_refinement.py"),
         "--mesh-case", str(out / "mesh"), "--source-case", str(out / "source/flow"),
         "--source-native-audit", str(out / "native" / args.variant),
         "--project-directory", str(args.project_directory.resolve()),
         "--qualification-json", str(qualification), "--output", str(out / "flow"),
         "--iterations", "600", "--timeout", "2400"],
        [sys.executable, str(root / "scripts/audit_openfoam_rotor_native.py"),
         "--case", str(out / "flow"), "--output", str(out / "native_target"),
         "--project-directory", str(args.project_directory.resolve()),
         "--qualification-json", str(qualification), "--timeout", "300"]]
    for index, command in enumerate(commands):
        log = out / f"orchestration-{index}.log"
        with log.open("w") as stream:
            result = subprocess.run(command, cwd=root, stdout=stream, stderr=subprocess.STDOUT)
        receipt["commands"].append({"command": command, "returncode": result.returncode,
                                    "log": log.name, "log_sha256": digest(log)})
        receipt["status"] = "completed" if index == len(commands) - 1 and result.returncode == 0 else "incomplete_or_failed"
        (out / "ci_execution.json").write_text(json.dumps(receipt, indent=2) + "\n")
        print(json.dumps({"variant": args.variant, "step": index, "returncode": result.returncode}), flush=True)
        if result.returncode:
            return result.returncode
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
