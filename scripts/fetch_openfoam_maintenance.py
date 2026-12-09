#!/usr/bin/env python3
"""Fetch two pinned official OpenCFD runtime packages into an isolated prefix.

No system installation, package maintainer scripts, local source patches, or
binary interposition are used.  SHA-256 values come from the official bookworm
Packages index retrieved during this research campaign.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import time
import urllib.request


BASE = "https://dl.openfoam.com/repos/deb/"
PACKAGES = (
    {
        "package": "openfoam1912", "version": "1912.260127-1",
        "filename": "dists/bookworm/main/pool/1912_260127/binary-amd64/openfoam1912_1912.260127-1_amd64.deb",
        "bytes": 68626352,
        "sha256": "51531968a2d505d501b13bc9b2e0bc3eb1a8234ee370f4ba42698cd5c1bd2b8b",
        "installed_kib": 417907,
    },
    {
        "package": "openfoam1912-common", "version": "1912.260127-1",
        "filename": "dists/bookworm/main/pool/1912_260127/binary-all/openfoam1912-common_1912.260127-1_all.deb",
        "bytes": 1104528,
        "sha256": "1155cf90c38722a0a5b24df65fd976fe93d3e9851db6a02eca3cca19660b0c67",
        "installed_kib": 6002,
    },
)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def fetch_runtime(output: Path) -> dict:
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    # Include archive and extracted footprint, with modest filesystem headroom.
    required = sum(p["bytes"] + p["installed_kib"] * 1024 for p in PACKAGES)
    if shutil.disk_usage(output).free < required + 64 * 1024**2:
        raise RuntimeError("Insufficient free space for the pinned isolated runtime")
    if shutil.which("dpkg-deb") is None:
        raise RuntimeError("dpkg-deb is needed to extract the official archives")
    receipt = {
        "source_index": BASE + "dists/bookworm/main/binary-amd64/Packages.gz",
        "started_at_utc": datetime.now(timezone.utc).isoformat(),
        "installation": "dpkg-deb --extract into an isolated prefix; package scripts are not run",
        "local_source_or_binary_modifications": False,
        "packages": [],
    }
    for package in PACKAGES:
        start = time.monotonic()
        path = output / Path(package["filename"]).name
        url = BASE + package["filename"]
        if not path.exists() or path.stat().st_size != package["bytes"]:
            temporary = path.with_suffix(".part")
            print(f"Downloading {package['package']} ({package['bytes']} bytes)", flush=True)
            with urllib.request.urlopen(url, timeout=180) as response, temporary.open("wb") as target:
                shutil.copyfileobj(response, target, 1024 * 1024)
            temporary.replace(path)
        digest = sha256(path)
        if path.stat().st_size != package["bytes"] or digest != package["sha256"]:
            raise RuntimeError(f"Official archive size or SHA-256 mismatch: {path.name}")
        prefix = output / "prefix"
        prefix.mkdir(exist_ok=True)
        # Bound decompressor concurrency on shared research hosts. The first
        # unbounded repeat extraction was interrupted despite a valid archive.
        subprocess.run(["dpkg-deb", "--threads-max=1", "--extract", str(path), str(prefix)], check=True)
        receipt["packages"].append({**package, "url": url, "verified_sha256": digest,
                                    "elapsed_seconds": time.monotonic() - start})
        (output / "download_receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")
        print(f"Verified and extracted {package['package']}", flush=True)
    project = output / "prefix/usr/lib/openfoam/openfoam1912"
    if not (project / "etc/bashrc").is_file():
        raise RuntimeError("Extracted runtime is missing its environment configuration")
    receipt["project_directory"] = str(project)
    receipt["completed_at_utc"] = datetime.now(timezone.utc).isoformat()
    (output / "download_receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")
    return receipt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("artifacts/openfoam-maintenance"))
    args = parser.parse_args()
    receipt = fetch_runtime(args.output)
    print(json.dumps({"project_directory": receipt["project_directory"],
                      "download_bytes": sum(p["bytes"] for p in PACKAGES)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
