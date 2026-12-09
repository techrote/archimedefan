#!/usr/bin/env python3
"""Preserve saved-field native geometry/force replay outputs without rerunning CFD."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import zipfile

from archive_rotor_pilot_fields import inventory, digest_stream
from reassemble_force_evidence import file_sha256

FILES = (
    "native_wall_audit.json", "log.force_replay", "log.writeCellCentres", "log.writeCellVolumes",
    "postprocess_case/2000/C", "postprocess_case/2000/V",
    "postprocess_case/postProcessing/rotorForces/0/force.dat",
    "postprocess_case/postProcessing/rotorForces/0/moment.dat",
    "postprocess_case/system/controlDict",
)
SOURCES = (
    "scripts/audit_openfoam_rotor_native.py", "scripts/run_openfoam_annulus.py",
    "src/archimedefan/foam_io.py", "src/archimedefan/foam_surface.py",
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--aero-repository", type=Path, required=True)
    parser.add_argument("--source-commit", default="74c53e1")
    parser.add_argument("--original-archives", type=Path, required=True)
    parser.add_argument("--qualification-json", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    repo, output = args.aero_repository.resolve(), args.output.resolve()
    if output.exists():
        raise ValueError("Use a fresh output directory")
    output.mkdir(parents=True)
    stage = output / "members"
    stage.mkdir()
    source_commit = subprocess.check_output(["git", "rev-parse", args.source_commit], cwd=repo, text=True).strip()
    source_hashes = {}
    for name in SOURCES:
        data = subprocess.check_output(["git", "show", source_commit + ":" + name], cwd=repo)
        target = stage / "source_snapshot" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        source_hashes[name] = hashlib.sha256(data).hexdigest()
    shutil.copyfile(args.qualification_json, stage / "force_qualification.json")
    qualification_sha = file_sha256(stage / "force_qualification.json")
    cases = []
    for variant, suffix in (("banded", "banded"), ("same_blade_free_tip", "free")):
        root = repo / "artifacts" / ("rotor5291-native-" + suffix + "-v2")
        audit = json.loads((root / "native_wall_audit.json").read_text())
        original_manifest = args.original_archives / variant / "manifest.json"
        original = json.loads(original_manifest.read_text())
        original_map = {item["path"]: item["sha256"] for item in original["members"]}
        if audit["status"] != "executed_native_wall_audit_pass":
            raise ValueError("Native audit is not the specified completed passing replay")
        if audit["source_sha256"] != source_hashes[SOURCES[0]] or audit["qualification_sha256"] != qualification_sha:
            raise ValueError("Source snapshot or force qualification differs from the executed audit")
        for name, digest in audit["original_file_sha256"].items():
            if original_map.get(name) != digest:
                raise ValueError("Native replay references a different original archive member: " + name)
        expected_outputs = {
            "postprocess_case/2000/C": audit["geometry"]["C_sha256"],
            "postprocess_case/2000/V": audit["geometry"]["V_sha256"],
            "postprocess_case/postProcessing/rotorForces/0/force.dat": audit["native_loads"]["force_file_sha256"],
            "postprocess_case/postProcessing/rotorForces/0/moment.dat": audit["native_loads"]["moment_file_sha256"],
            "log.force_replay": audit["force_replay"]["log_sha256"],
            "postprocess_case/system/controlDict": audit["force_replay"]["copied_control_dict_sha256"],
        }
        for name in FILES:
            source, target = root / name, stage / variant / name
            digest = file_sha256(source)
            if name in expected_outputs and digest != expected_outputs[name]:
                raise ValueError("Native output differs from executed audit: " + name)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
            if file_sha256(target) != digest or file_sha256(source) != digest:
                raise ValueError("Source or copied native output changed: " + name)
        reduction_path = "results/openfoam_rotor/pilot_5291/" + variant + "/flow_reduction.json"
        reduction = subprocess.check_output(["git", "show", source_commit + ":" + reduction_path], cwd=repo)
        if hashlib.sha256(reduction).hexdigest() != audit["separate_flow_reduction_sha256"]:
            raise ValueError("Snapshot flow reduction differs from executed audit")
        (stage / variant / "flow_reduction.json").write_bytes(reduction)
        shutil.copyfile(original_manifest, stage / variant / "original_archive_manifest.json")
        cases.append({"variant": variant, "source_path": str(root),
                      "original_archive_sha256": original["archive_sha256"],
                      "original_manifest_sha256": file_sha256(original_manifest),
                      "original_reference_count": len(audit["original_file_sha256"]),
                      "audit_source_sha256": audit["source_sha256"],
                      "all_declared_output_hashes_match": True,
                      "all_original_file_references_match_archived_members": True,
                      "flow_solver_rerun_for_packaging": False})
    (stage / "README.md").write_text("""# Original pilot native replay evidence overlay

This archive contains the actual native C/V fields, force and moment tables,
logs and copied controlDict from the two completed saved-field audits.
It also retains the exact auditor source snapshot, the force qualification
JSON, the exact separate flow reductions and the original case archive manifests.

The member directories are evidence overlays, not standalone solver cases.
The complete original meshes, 1900/2000 U/p/phi and physical dictionaries are
retained in the separate original case archives identified by SHA-256.
Native postprocessing used copies; original fields were unchanged. The copied
controlDict changes force output cadence only. Qualified replay output is
separate from the original solver force files.

The auditor main-source SHA matches its executed receipts. Its imported
repository helpers are snapshots from the same source commit and recorded
as such; the original audit did not separately hash every imported module.
The replay runtime binaries and native output hashes are in each audit.

Archive creation executes no solver. A passing native audit verifies wall
kinematics, geometric field consistency and qualified load extraction; it
does not establish spatially converged rotor performance, transient stability,
a complete energy balance, physical fan validity or hardware qualification.
""")
    members = inventory(stage)
    archive = output / "native_replay_overlays.zip"
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as target:
        for item in members:
            info = zipfile.ZipInfo(item["path"], date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            info._compresslevel = 9
            with (stage / item["path"]).open("rb") as stream, target.open(info, "w", force_zip64=True) as dest:
                shutil.copyfileobj(stream, dest, length=1024 * 1024)
    with zipfile.ZipFile(archive) as zipped:
        if zipped.testzip() is not None or set(zipped.namelist()) != {item["path"] for item in members}:
            raise ValueError("Overlay ZIP CRC or membership failure")
        for item in members:
            with zipped.open(item["path"]) as stream:
                size, digest = digest_stream(stream)
            if size != item["bytes"] or digest != item["sha256"]:
                raise ValueError("Overlay ZIP member differs from staging")
    if inventory(stage) != members:
        raise ValueError("Staging members changed")
    blob_hash = hashlib.sha1()
    blob_hash.update(b"blob " + str(archive.stat().st_size).encode() + b"\0")
    with archive.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            blob_hash.update(block)
    manifest = {"schema_version": 1, "status": "archive_integrity_pass",
                "archive_file": archive.name, "archive_bytes": archive.stat().st_size,
                "archive_sha256": file_sha256(archive), "git_blob_sha1": blob_hash.hexdigest(),
                "cases": cases, "source_snapshot_commit": source_commit,
                "source_snapshot_sha256": source_hashes,
                "source_snapshot_scope": "Main auditor hash matches executed receipt; helper snapshots are from the same Git commit, not independently runtime-hashed by the original audit",
                "qualification_sha256": qualification_sha, "members": members,
                "member_count": len(members), "all_zip_crcs_and_member_hashes_pass": True,
                "packaging_script_sha256": file_sha256(Path(__file__)),
                "spatial_solution_qualified": False, "physical_fan_validated": False,
                "physical_rotor_qualified": False}
    (output / "native_replay_overlays_manifest.json").write_text(json.dumps(manifest, indent=2, allow_nan=False) + "\n")
    print(json.dumps({k: manifest[k] for k in ("status", "archive_file", "archive_bytes", "archive_sha256", "git_blob_sha1", "member_count")}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
