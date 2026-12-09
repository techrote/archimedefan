"""Portable archive roundtrip and changes occurring during actual streaming."""
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from archimedefan import packaging
from archimedefan.io import manifest


class BundleIntegrityTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.base = Path(self.directory.name)
        self.root = self.base / "checkout"
        self.root.mkdir()
        self.source = self.root / "src/archimedefan/demo.py"
        self.source.parent.mkdir(parents=True)
        self.source.write_bytes(b"VALUE = 42\n")
        self.binary = bytes(range(256)) * 12289
        (self.root / "actual-fields.bin").write_bytes(self.binary)
        subprocess.run(["git", "init", "-q", str(self.root)], check=True, capture_output=True)
        subprocess.run(["git", "add", "."], cwd=self.root, check=True, capture_output=True)
        self.provenance = {"source_sha256": {"archimedefan/demo.py": hashlib.sha256(self.source.read_bytes()).hexdigest()}}
        self.campaign = self.base / "campaign"
        self.campaign.mkdir()
        (self.campaign / "summary.json").write_text(json.dumps({"status": "computational_workflow_completed"}))
        (self.campaign / "provenance.json").write_text(json.dumps(self.provenance))
        (self.campaign / "observations.csv").write_bytes(b"value\n1\n2\n")
        (self.campaign / "manifest.json").write_text(json.dumps(manifest(self.campaign)))
        self.target = self.base / "bundle.zip"

    def build(self):
        with patch.object(packaging, "provenance", return_value=self.provenance):
            return packaging.create_bundle(self.campaign, self.target, repository=self.root)

    def test_binary_roundtrip_and_verification_without_git(self):
        result = self.build()
        self.assertEqual(result["source_files"], 2)
        self.assertFalse(result["physical_qualification"])
        with zipfile.ZipFile(self.target) as archive:
            self.assertEqual(archive.read("source/actual-fields.bin"), self.binary)
            archive.extractall(self.base / "extracted")
        self.assertFalse((self.base / "extracted/source/.git").exists())
        self.assertEqual(packaging.verify_bundle(self.target)["status"], "internal_byte_integrity_verified")

    def test_evidence_changed_during_streaming_never_publishes_bundle(self):
        actual_writer = packaging._write_file
        changed = False
        def writer(archive, name, path):
            nonlocal changed
            if not changed:
                (self.campaign / "observations.csv").write_bytes(b"value\n900\n")
                changed = True
            return actual_writer(archive, name, path)
        with patch.object(packaging, "_write_file", side_effect=writer):
            with self.assertRaisesRegex(ValueError, "Campaign bytes changed"):
                self.build()
        self.assertFalse(self.target.exists())
        self.assertEqual(list(self.base.glob("bundle.zip.*.tmp")), [])

    def test_source_changed_during_streaming_never_publishes_bundle(self):
        actual_writer = packaging._write_file
        def writer(archive, name, path):
            if name == "source/src/archimedefan/demo.py":
                self.source.write_bytes(b"VALUE = 99\n")
            return actual_writer(archive, name, path)
        with patch.object(packaging, "_write_file", side_effect=writer):
            with self.assertRaisesRegex(ValueError, "source file is untracked or mismatched"):
                self.build()
        self.assertFalse(self.target.exists())

    def test_tampered_archived_evidence_is_rejected(self):
        self.build()
        damaged = self.base / "damaged.zip"
        with zipfile.ZipFile(self.target) as original, zipfile.ZipFile(damaged, "w") as changed:
            for name in original.namelist():
                data = original.read(name)
                if name == "evidence/observations.csv":
                    data = b"value\n99\n"
                changed.writestr(name, data)
        with self.assertRaisesRegex(ValueError, "byte-integrity check failed"):
            packaging.verify_bundle(damaged)


if __name__ == "__main__":
    unittest.main()
