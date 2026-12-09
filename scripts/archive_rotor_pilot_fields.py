#!/usr/bin/env python3
"""Archive immutable original rotor pilot fields with byte-level provenance.

Creates deterministic ZIP members, hashes every source before and after copying,
checks all ZIP CRCs/member hashes, splits into <=7 MB raw segments, and executes
independent reconstruction via the existing standard-library segment reader.
No OpenFOAM execution, field changes, or interpretation is performed.
"""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import sys
import zipfile

from reassemble_force_evidence import file_sha256, reassemble

VARIANTS = ("banded", "same_blade_free_tip")
SEGMENT_BYTES = 7_000_000


def digest_stream(stream):
    digest = hashlib.sha256()
    size = 0
    for block in iter(lambda: stream.read(1024 * 1024), b""):
        digest.update(block)
        size += len(block)
    return size, digest.hexdigest()


def inventory(root):
    files = sorted(path for path in root.rglob("*") if path.is_file())
    if not files or any(path.is_symlink() for path in root.rglob("*")):
        raise ValueError("Source must be a nonempty directory without symlinks")
    return [{"path": path.relative_to(root).as_posix(),
             "bytes": path.stat().st_size, "sha256": file_sha256(path)}
            for path in files]


def archive_case(source, destination, variant):
    source, destination = source.resolve(), destination.resolve()
    if destination.exists():
        raise ValueError("Choose a fresh output directory: " + str(destination))
    members = inventory(source)
    required = {f"{time}/{field}" for time in (1900, 2000) for field in ("U", "p", "phi")}
    if not required.issubset({item["path"] for item in members}):
        raise ValueError("Missing original saved U/p/phi fields")
    destination.mkdir(parents=True)
    archive = destination / ("rotor-pilot5291-" + variant + ".zip")
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as target:
        for item in members:
            info = zipfile.ZipInfo("flow/" + item["path"], date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            info._compresslevel = 9
            with (source / item["path"]).open("rb") as stream, target.open(info, "w", force_zip64=True) as out:
                shutil.copyfileobj(stream, out, length=1024 * 1024)
    with zipfile.ZipFile(archive) as target:
        if target.testzip() is not None:
            raise ValueError("ZIP CRC failed")
        if set(target.namelist()) != {"flow/" + item["path"] for item in members}:
            raise ValueError("ZIP member list differs from source inventory")
        for item in members:
            with target.open("flow/" + item["path"]) as stream:
                size, digest = digest_stream(stream)
            if size != item["bytes"] or digest != item["sha256"]:
                raise ValueError("ZIP member hash differs: " + item["path"])
    if inventory(source) != members:
        raise ValueError("Original case files changed while archiving")
    archive_size, archive_sha = archive.stat().st_size, file_sha256(archive)
    segments = []
    offset = 0
    with archive.open("rb") as stream:
        for index in range(1, (archive_size + SEGMENT_BYTES - 1) // SEGMENT_BYTES + 1):
            data = stream.read(SEGMENT_BYTES)
            name = archive.name + f".part{index:02d}"
            (destination / name).write_bytes(data)
            git_digest = hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
            segments.append({"index": index, "file": name, "offset": offset,
                             "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(),
                             "git_blob_sha1": git_digest})
            offset += len(data)
    original_study = json.loads((source / "rotor_study.json").read_text())
    manifest = {
        "format": "sha256_segmented_binary_v1", "schema_version": 1,
        "variant": variant, "archive_file": archive.name,
        "archive_bytes": archive_size, "archive_sha256": archive_sha,
        "segments": segments, "zip_member_root": "flow/",
        "zip_timestamp": "1980-01-01T00:00:00", "zip_member_mode": "100644",
        "source_case_path": str(source), "member_count": len(members),
        "source_bytes": sum(item["bytes"] for item in members), "members": members,
        "source_workflow_run_id": 48209217795,
        "original_study_status": original_study["status"],
        "original_study_error": original_study.get("error"),
        "original_solver_return_code": original_study["solver_execution"]["return_code"],
        "original_mesh_check_return_code": original_study["check_mesh"]["return_code"],
        "evidence_scope": "Exact original case bytes, including initial reduction failure; later corrected saved-field reductions and qualified native-force replays are separate evidence.",
        "spatial_solution_qualified": False, "physical_fan_validated": False,
        "physical_rotor_qualified": False,
        "checks": {"original_files_unchanged": True, "all_zip_crcs": True,
                   "all_zip_member_sha256": True},
        "packaging_script_sha256": file_sha256(Path(__file__)),
    }
    manifest_path = destination / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, allow_nan=False) + "\n")
    reconstructed = destination / "verified-reassembly.zip"
    result = reassemble(manifest_path, reconstructed)
    if result["sha256"] != archive_sha or result["bytes"] != archive_size:
        raise ValueError("Reconstruction failed")
    reconstructed.unlink()
    receipt = {"status": "pass", "archive": archive.name,
               "source_files_before_after_identical": True,
               "member_count": len(members), "archive_bytes": archive_size,
               "archive_sha256": archive_sha, "manifest_sha256": file_sha256(manifest_path),
               "segment_count": len(segments), "reassembly": result,
               "reassembly_note": "The temporary verified reconstruction was removed after the successful exact comparison; the original complete ZIP and all segments remain.",
               "reassembler_sha256": file_sha256(Path(__file__).with_name("reassemble_force_evidence.py"))}
    (destination / "archive_execution_receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")
    return {"variant": variant, "archive": str(archive), "manifest": str(manifest_path),
            "bytes": archive_size, "sha256": archive_sha, "segments": segments,
            "member_count": len(members), "status": "pass"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-pilot-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    summaries = []
    for variant in VARIANTS:
        summaries.append(archive_case(args.source_pilot_root / variant / "extracted/artifacts/rotor/flow",
                                      args.output / variant, variant))
        print(json.dumps(summaries[-1]), flush=True)
    (args.output / "summary.json").write_text(json.dumps({"status": "pass", "cases": summaries}, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
