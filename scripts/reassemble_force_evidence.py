#!/usr/bin/env python3
"""Reassemble and verify the exact archived native-force CI evidence ZIP.

Uses only the Python standard library.  Every segment and the final archive
are checked against SHA-256 and byte counts before the output is published.
"""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import re
import tempfile


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def reassemble(manifest_path: Path, output: Path) -> dict:
    manifest_path, output = manifest_path.resolve(), output.resolve()
    manifest = json.loads(manifest_path.read_text())
    if manifest.get("format") != "sha256_segmented_binary_v1":
        raise ValueError("Unsupported archive manifest")
    total = manifest["archive_bytes"]
    expected = manifest["archive_sha256"]
    if isinstance(total, bool) or not isinstance(total, int) or total <= 0 or re.fullmatch(r"[0-9a-f]{64}", expected) is None:
        raise ValueError("Invalid full-archive size or digest")
    segments = manifest["segments"]
    if not isinstance(segments, list) or not segments:
        raise ValueError("Manifest has no archive segments")
    offset = 0
    for index, segment in enumerate(segments, 1):
        name, size = segment["file"], segment["bytes"]
        if not isinstance(name, str) or Path(name).name != name or name in (".", ".."):
            raise ValueError("Segment filename must be a single local filename")
        if isinstance(size, bool) or not isinstance(size, int) or not 0 < size <= 10_000_000:
            raise ValueError("Invalid segment byte count")
        if segment["index"] != index or segment["offset"] != offset or re.fullmatch(r"[0-9a-f]{64}", segment["sha256"]) is None:
            raise ValueError("Invalid segment ordering, offset or SHA-256")
        path = (manifest_path.parent / name).resolve()
        if not path.is_relative_to(manifest_path.parent) or not path.is_file() or path.stat().st_size != size:
            raise ValueError("Missing, relocated or incorrectly sized segment: " + name)
        offset += size
    if offset != total:
        raise ValueError("Segment sizes do not sum to the full archive size")
    if output.exists():
        if output.is_file() and output.stat().st_size == total and file_sha256(output) == expected:
            return {"status": "existing_archive_verified", "path": str(output), "bytes": total, "sha256": expected}
        raise ValueError("Output exists and does not match the requested archive; choose a fresh path")
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        digest = hashlib.sha256()
        written = 0
        with tempfile.NamedTemporaryFile(mode="wb", prefix=output.name + ".", suffix=".partial",
                                         dir=output.parent, delete=False) as target:
            temporary = Path(target.name)
            for segment in segments:
                part_digest = hashlib.sha256()
                count = 0
                with (manifest_path.parent / segment["file"]).open("rb") as source:
                    for block in iter(lambda: source.read(1024 * 1024), b""):
                        target.write(block)
                        digest.update(block)
                        part_digest.update(block)
                        count += len(block)
                if count != segment["bytes"] or part_digest.hexdigest() != segment["sha256"]:
                    raise ValueError("Segment checksum mismatch: " + segment["file"])
                written += count
        if written != total or digest.hexdigest() != expected:
            raise ValueError("Reassembled archive checksum mismatch")
        temporary.replace(output)
        temporary = None
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return {"status": "archive_reassembled_and_verified", "path": str(output), "bytes": total, "sha256": expected}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path,
                        default=Path(__file__).resolve().parents[1] / "results/cfd_toolchain/raw/manifest.json")
    parser.add_argument("--output", type=Path, default=Path("artifacts/native-force-ci48209636657.zip"))
    args = parser.parse_args()
    print(json.dumps(reassemble(args.manifest, args.output), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
