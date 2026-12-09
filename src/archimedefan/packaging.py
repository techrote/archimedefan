"""Portable source/evidence bundles with internal byte-integrity checks.

The manifest is an integrity record, not a digital signature or physical
qualification. A bundle is built from tracked working-tree files, which may be
edited; source hashes and the dirty flag preserve that distinction.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path, PurePosixPath
import subprocess
import tempfile
import zipfile

from .io import dumps, manifest, provenance, read_json, sha256_file, source_root


def _write_file(archive, name, path):
    """Write and hash the same bytes with bounded memory, including large CFD archives."""
    digest, size = hashlib.sha256(), 0
    with path.open("rb") as source, archive.open(name, "w", force_zip64=True) as destination:
        for chunk in iter(lambda: source.read(1 << 20), b""):
            destination.write(chunk)
            digest.update(chunk)
            size += len(chunk)
    return {"bytes": size, "sha256": digest.hexdigest()}


def create_bundle(campaign, destination, *, repository=None):
    root = Path(repository or source_root()).resolve()
    evidence = Path(campaign).resolve()
    target = Path(destination).resolve()
    if target.is_relative_to(evidence):
        raise ValueError("Write the bundle outside the campaign directory")
    summary = read_json(evidence / "summary.json")
    if summary.get("status") != "computational_workflow_completed":
        raise ValueError("Only a completed campaign can be packaged as completed evidence")
    expected = read_json(evidence / "manifest.json")
    actual = manifest(evidence)
    if expected != actual:
        changed = sorted(k for k in set(expected) | set(actual) if expected.get(k) != actual.get(k))
        raise ValueError("Campaign manifest does not match current bytes: " + ", ".join(changed[:12]))
    data_source = read_json(evidence / "provenance.json")
    current_source = provenance(root)
    if data_source.get("source_sha256") != current_source["source_sha256"]:
        raise ValueError("Campaign and current numerical source hashes differ; reproduce from the intended source before bundling")
    try:
        tracked = subprocess.run(["git", "ls-files", "-z"], cwd=root, check=True,
                                 capture_output=True, timeout=15).stdout.decode("utf-8").split("\0")
    except (OSError, UnicodeError, subprocess.SubprocessError) as exc:
        raise ValueError("Create a source bundle from a Git checkout with tracked source files") from exc
    payload = {}
    for relative in (x for x in tracked if x):
        path = root / relative
        if path.is_symlink() or not path.resolve().is_relative_to(root):
            raise ValueError("Source bundle does not dereference symlinks: " + relative)
        if not path.is_file():
            raise ValueError("Tracked source file is missing: " + relative)
        payload["source/" + Path(relative).as_posix()] = path
    for path in sorted(evidence.rglob("*")):
        if path.is_file():
            if path.is_symlink() or not path.resolve().is_relative_to(evidence):
                raise ValueError("Evidence bundle does not dereference symlinks")
            payload["evidence/" + path.relative_to(evidence).as_posix()] = path
    record = {
        "format": "archimedefan_source_evidence_bundle_v1",
        "physical_qualification": False,
        "source_provenance": current_source,
        "evidence_provenance": data_source,
        "instructions": "Read source/README.md. Install the pinned Python environment, launch the local laboratory, and reproduce into a new empty directory.",
        "integrity_scope": "SHA-256 checks the recorded bytes; this self-contained manifest is not a cryptographic signature or independent experimental validation.",
        "files": {},
    }
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(prefix=target.name + ".", suffix=".tmp", dir=target.parent, delete=False) as temporary:
        temporary_path = Path(temporary.name)
    try:
        with zipfile.ZipFile(temporary_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
            for name, path in sorted(payload.items()):
                record["files"][name] = _write_file(archive, name, path)
            for key, digest in current_source["source_sha256"].items():
                relative = "src/" + key if key.startswith("archimedefan/") else key
                written = record["files"].get("source/" + relative)
                if written is None or written["sha256"] != digest:
                    raise ValueError("A numerical source file is untracked or mismatched: " + relative)
            for relative, digest in expected.items():
                if record["files"].get("evidence/" + relative) != digest:
                    raise ValueError("Campaign bytes changed while bundling: " + relative)
            archive.writestr("bundle-manifest.json", dumps(record).encode("utf-8"))
        verify_bundle(temporary_path)
        temporary_path.replace(target)
    finally:
        temporary_path.unlink(missing_ok=True)
    return {"path": str(target), "bytes": target.stat().st_size, "sha256": sha256_file(target),
            "source_files": sum(k.startswith("source/") for k in payload),
            "evidence_files": sum(k.startswith("evidence/") for k in payload),
            "physical_qualification": False}


def _verify_bundle(filename):
    """Check member names, duplicate entries, file set and byte hashes without extraction."""
    with zipfile.ZipFile(filename) as archive:
        names = archive.namelist()
        if len(set(names)) != len(names):
            raise ValueError("Duplicate bundle member")
        for name in names:
            p = PurePosixPath(name)
            if p.is_absolute() or ".." in p.parts or "\\" in name or ":" in name:
                raise ValueError("Nonportable or unsafe bundle member: " + name)
        record = json.loads(archive.read("bundle-manifest.json"))
        if not isinstance(record, dict) or record.get("format") != "archimedefan_source_evidence_bundle_v1":
            raise ValueError("Unknown source/evidence bundle format")
        entries = record.get("files")
        if not isinstance(entries, dict):
            raise ValueError("Bundle manifest must contain a file mapping")
        if set(names) != set(entries) | {"bundle-manifest.json"}:
            raise ValueError("Bundle file set differs from its manifest")
        for name, expected in entries.items():
            digest, size = hashlib.sha256(), 0
            with archive.open(name) as stream:
                for chunk in iter(lambda: stream.read(1 << 20), b""):
                    digest.update(chunk)
                    size += len(chunk)
            if {"bytes": size, "sha256": digest.hexdigest()} != expected:
                raise ValueError("Bundle byte-integrity check failed: " + name)
    return {"status": "internal_byte_integrity_verified", "files": len(entries),
            "physical_qualification": False, "authenticated_signature": False}


def verify_bundle(filename):
    """Validate archive integrity while keeping malformed-file errors readable."""
    try:
        return _verify_bundle(filename)
    except (zipfile.BadZipFile, KeyError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError("Invalid source/evidence bundle: " + str(exc)) from exc
