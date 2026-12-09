#!/usr/bin/env python3
"""Archive numerical evidence exactly, including failed or incomplete attempts.

No solver is run, no source report is rewritten, and no numerical result is
accepted or rejected by this archive-integrity operation. Complete source trees
are retained with deterministic ZIP metadata and <=7 MB raw binary segments.
"""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import re
import shutil
import zipfile

from archive_rotor_pilot_fields import inventory, digest_stream
from reassemble_force_evidence import file_sha256, reassemble

SEGMENT_BYTES = 7_000_000
REPORT_NAMES = {"rotor_study.json", "ci_execution.json", "receipt.simpleFoam.json",
                "receipt.checkMesh.json", "native_wall_audit.json", "flow_reduction.json"}
REPORT_KEYS = ("status", "error", "return_code", "timed_out", "elapsed_seconds",
               "physical_fan_validated", "physical_rotor_qualified", "spatial_solution_qualified",
               "criteria_pass", "variant", "requested_full_housing_flow_m3_s")


def strict_json(path):
    def invalid(value):
        raise ValueError("Nonfinite JSON token: " + value)
    return json.loads(path.read_text(), parse_constant=invalid)


def observations(source, members):
    """Record source claims and field presence without creating result claims."""
    reports, states = [], {}
    for member in members:
        relative = Path(member["path"])
        if relative.name in REPORT_NAMES:
            report = {"path": member["path"], "sha256": member["sha256"]}
            try:
                data = strict_json(source / relative)
                if not isinstance(data, dict):
                    raise ValueError("Report root is not an object")
                report["original_values"] = {key: data[key] for key in REPORT_KEYS if key in data}
                for key in ("solver_execution", "check_mesh"):
                    value = data.get(key)
                    if isinstance(value, dict):
                        report[key] = {name: value[name] for name in
                                       ("return_code", "timed_out", "elapsed_seconds", "log_sha256") if name in value}
            except (OSError, UnicodeError, ValueError) as error:
                report["read_error"] = str(error)
                report["raw_file_preserved"] = True
            reports.append(report)
        if relative.name in ("U", "p", "phi") and re.fullmatch(r"[0-9]+(?:\.[0-9]*)?(?:[eE][+-]?[0-9]+)?", relative.parent.name):
            directory = relative.parent.as_posix()
            entry = states.setdefault(directory, {"directory": directory,
                "time_or_iteration_label": relative.parent.name, "present_fields": {}})
            entry["present_fields"][relative.name] = {"bytes": member["bytes"], "sha256": member["sha256"]}
    for entry in states.values():
        entry["U_p_phi_all_present"] = all(key in entry["present_fields"] for key in ("U", "p", "phi"))
        entry["missing_fields"] = [key for key in ("U", "p", "phi") if key not in entry["present_fields"]]
        entry["is_zero_directory"] = Decimal(entry["time_or_iteration_label"]) == 0
    return {"source_reports": reports, "saved_state_inventory": [states[key] for key in sorted(states)],
            "interpretation": "Original report values and byte-level field presence only; archive success does not change any original numerical status or imply state convergence"}


def archive_evidence(source: Path, output: Path, label: str, *, workflow_run_id=None,
                     source_commit=None, evidence_kind="numerical_run"):
    source, output = source.resolve(), output.resolve()
    if not source.is_dir() or output.exists() or output.is_relative_to(source):
        raise ValueError("Use an existing source directory and a fresh output directory outside it")
    if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,120}", label) is None:
        raise ValueError("Label must be a short filename-safe identifier")
    if workflow_run_id is not None and (isinstance(workflow_run_id, bool) or not isinstance(workflow_run_id, int) or workflow_run_id <= 0):
        raise ValueError("Workflow run identifier must be a positive integer")
    if source_commit is not None and re.fullmatch(r"[0-9a-f]{40}", source_commit) is None:
        raise ValueError("Source commit must be an exact 40-character Git SHA")
    members = inventory(source)
    observed = observations(source, members)
    output.mkdir(parents=True)
    archive = output / (label + ".zip")
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as target:
        for member in members:
            info = zipfile.ZipInfo("evidence/" + member["path"], date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            info._compresslevel = 9
            with (source / member["path"]).open("rb") as stream, target.open(info, "w", force_zip64=True) as dest:
                shutil.copyfileobj(stream, dest, length=1024 * 1024)
    with zipfile.ZipFile(archive) as zipped:
        if zipped.testzip() is not None or set(zipped.namelist()) != {"evidence/" + item["path"] for item in members}:
            raise ValueError("ZIP CRC or membership differs from original inventory")
        for member in members:
            with zipped.open("evidence/" + member["path"]) as stream:
                size, digest = digest_stream(stream)
            if size != member["bytes"] or digest != member["sha256"]:
                raise ValueError("Archive member differs from original: " + member["path"])
    if inventory(source) != members:
        raise ValueError("Source tree changed during archiving")
    archive_bytes, archive_sha = archive.stat().st_size, file_sha256(archive)
    segments, offset = [], 0
    with archive.open("rb") as stream:
        for index in range(1, (archive_bytes + SEGMENT_BYTES - 1) // SEGMENT_BYTES + 1):
            content = stream.read(SEGMENT_BYTES)
            name = archive.name + f".part{index:02d}"
            (output / name).write_bytes(content)
            git_sha = hashlib.sha1(b"blob " + str(len(content)).encode() + b"\0" + content).hexdigest()
            segments.append({"index": index, "file": name, "offset": offset, "bytes": len(content),
                             "sha256": hashlib.sha256(content).hexdigest(), "git_blob_sha1": git_sha})
            offset += len(content)
    manifest = {"format": "sha256_segmented_binary_v1", "schema_version": 1,
                "label": label, "evidence_kind": evidence_kind,
                "recorded_utc": datetime.now(timezone.utc).isoformat(),
                "archive_file": archive.name, "archive_bytes": archive_bytes, "archive_sha256": archive_sha,
                "segments": segments, "zip_member_root": "evidence/",
                "zip_timestamp": "1980-01-01T00:00:00", "zip_member_mode": "100644",
                "source_path": str(source), "source_workflow_run_id": workflow_run_id,
                "source_commit": source_commit, "member_count": len(members),
                "source_bytes": sum(item["bytes"] for item in members), "members": members,
                "observations": observed, "qualification_inferred_by_archiving": False,
                "checks": {"source_tree_unchanged": True, "all_zip_crcs": True, "all_zip_member_sha256": True},
                "source_script_sha256": {name: file_sha256(Path(__file__).with_name(name)) for name in
                   (Path(__file__).name, "archive_rotor_pilot_fields.py", "reassemble_force_evidence.py")}}
    manifest_path = output / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, allow_nan=False) + "\n")
    recovered = output / "verified-reassembly.zip"
    reconstructed = reassemble(manifest_path, recovered)
    if reconstructed["sha256"] != archive_sha or reconstructed["bytes"] != archive_bytes:
        raise ValueError("Full archive reconstruction differs")
    recovered.unlink()
    receipt = {"status": "archive_integrity_pass", "label": label,
               "archive_bytes": archive_bytes, "archive_sha256": archive_sha,
               "manifest_sha256": file_sha256(manifest_path), "member_count": len(members),
               "segments": len(segments), "source_tree_before_after_identical": True,
               "zip_crcs_and_member_hashes_match": True, "reassembly": reconstructed,
               "temporary_reassembly_removed_after_verification": True,
               "original_numerical_status_modified": False, "flow_solver_executed_by_archiver": False}
    (output / "archive_execution_receipt.json").write_text(json.dumps(receipt, indent=2, allow_nan=False) + "\n")
    return {"status": receipt["status"], "label": label, "archive": str(archive),
            "manifest": str(manifest_path), "archive_bytes": archive_bytes,
            "archive_sha256": archive_sha, "member_count": len(members), "segment_count": len(segments)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--label", required=True)
    parser.add_argument("--workflow-run-id", type=int)
    parser.add_argument("--source-commit")
    parser.add_argument("--evidence-kind", default="numerical_run")
    args = parser.parse_args()
    print(json.dumps(archive_evidence(args.source, args.output, args.label,
        workflow_run_id=args.workflow_run_id, source_commit=args.source_commit,
        evidence_kind=args.evidence_kind)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
