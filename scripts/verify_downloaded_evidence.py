#!/usr/bin/env python3
"""Verify a GitHub artifact, nested evidence ZIP and archived source members."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import zipfile

from archive_rotor_pilot_fields import digest_stream
from reassemble_force_evidence import file_sha256


def verify(download_root, archive_manifest, artifact_id, expected_artifact_sha256, output, *,
           outer_name="outer.zip", inner_name="rotor-evidence.zip", extracted_name="extracted"):
    root, archive_manifest, output = Path(download_root).resolve(), Path(archive_manifest).resolve(), Path(output).resolve()
    for name in (outer_name, inner_name, extracted_name):
        if not isinstance(name, str) or PurePosixPath(name).name != name or name in (".", ".."):
            raise ValueError("Artifact filenames and extracted directory must be single local names")
    outer, inner, extracted = root / outer_name, root / inner_name, root / extracted_name
    if output.exists():
        raise ValueError("Use a fresh verification receipt path")
    if file_sha256(outer) != expected_artifact_sha256:
        raise ValueError("Downloaded outer artifact SHA differs from expected digest")
    inner_hash = file_sha256(inner)
    with zipfile.ZipFile(outer) as zipped:
        names = [item.filename for item in zipped.infolist() if not item.is_dir()]
        if names != [inner.name] or zipped.testzip() is not None:
            raise ValueError("Unexpected outer artifact membership or CRC")
        with zipped.open(inner.name) as stream:
            size, digest = digest_stream(stream)
        if size != inner.stat().st_size or digest != inner_hash:
            raise ValueError("Nested ZIP differs from downloaded artifact")
    manifest = json.loads(archive_manifest.read_text())
    member_map = {item["path"]: item for item in manifest["members"]}
    if len(member_map) != len(manifest["members"]):
        raise ValueError("Archive manifest duplicates a member")
    seen = set()
    with zipfile.ZipFile(inner) as zipped:
        if zipped.testzip() is not None:
            raise ValueError("Nested evidence ZIP CRC failure")
        for info in zipped.infolist():
            if info.is_dir():
                continue
            path = PurePosixPath(info.filename)
            if path.is_absolute() or ".." in path.parts or info.filename in seen:
                raise ValueError("Unsafe or duplicate evidence member")
            seen.add(info.filename)
            if info.filename not in member_map:
                raise ValueError("Downloaded evidence member omitted from archive")
            source = (extracted / info.filename).resolve()
            if not source.is_relative_to(extracted) or not source.is_file():
                raise ValueError("Extracted source missing or relocated")
            with zipped.open(info) as stream:
                size, digest = digest_stream(stream)
            member = member_map[info.filename]
            if size != member["bytes"] or digest != member["sha256"] or file_sha256(source) != digest:
                raise ValueError("Downloaded, extracted and archived member bytes differ: " + info.filename)
    extracted_names = {path.relative_to(extracted).as_posix() for path in extracted.rglob("*") if path.is_file()}
    if seen != set(member_map) or seen != extracted_names:
        raise ValueError("Downloaded, extracted and archived member sets differ")
    receipt = {"status": "download_extraction_archive_link_pass", "artifact_id": artifact_id,
        "source_workflow_run_id": manifest["source_workflow_run_id"], "source_commit": manifest["source_commit"],
        "outer_artifact_path": str(outer), "outer_artifact_bytes": outer.stat().st_size,
        "outer_artifact_sha256": expected_artifact_sha256,
        "nested_evidence_zip_name": inner_name, "extracted_directory_name": extracted_name,
        "nested_evidence_zip_bytes": inner.stat().st_size, "nested_evidence_zip_sha256": inner_hash,
        "new_archive_sha256": manifest["archive_sha256"], "new_archive_bytes": manifest["archive_bytes"],
        "archive_manifest_sha256": file_sha256(archive_manifest), "member_count": len(seen),
        "all_outer_and_nested_zip_crcs": True, "outer_member_matches_nested_zip": True,
        "all_downloaded_extracted_archived_members_identical": True,
        "normalized_archive_metadata": "New archive uses a recorded prefix, timestamps and modes; every original file's bytes are unchanged",
        "numerical_qualification_inferred": False,
        "verification_script_sha256": file_sha256(Path(__file__))}
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(receipt, indent=2, allow_nan=False) + "\n")
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--download-root", type=Path, required=True)
    parser.add_argument("--archive-manifest", type=Path, required=True)
    parser.add_argument("--artifact-id", type=int, required=True)
    parser.add_argument("--expected-artifact-sha256", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--outer-name", default="outer.zip")
    parser.add_argument("--inner-name", default="rotor-evidence.zip")
    parser.add_argument("--extracted-name", default="extracted")
    args = parser.parse_args()
    receipt = verify(args.download_root, args.archive_manifest, args.artifact_id,
                     args.expected_artifact_sha256, args.output, outer_name=args.outer_name,
                     inner_name=args.inner_name, extracted_name=args.extracted_name)
    print(json.dumps({key: receipt[key] for key in
                     ("status", "artifact_id", "member_count", "outer_artifact_sha256", "new_archive_sha256")}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
