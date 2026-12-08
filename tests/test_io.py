import json
from dataclasses import dataclass
from pathlib import Path
import tempfile
import unittest
from archimedefan.io import configure, dumps, loads, manifest, write_json


class StrictResearchIO(unittest.TestCase):
    def test_nonfinite_input_rejected_including_exponent_overflow(self):
        for content in ('{"x":NaN}', '{"x":Infinity}', '{"x":-Infinity}', '{"x":1e999}'):
            with self.assertRaises(ValueError):
                loads(content)

    def test_failed_write_preserves_existing_evidence(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "result.json"
            write_json(p, {"valid": True})
            with self.assertRaises(ValueError):
                write_json(p, {"value": float("nan")})
            self.assertEqual(json.loads(p.read_text()), {"valid": True})

    def test_unknown_key_not_silently_ignored(self):
        @dataclass
        class Config:
            radius_m: float = 0.08
        self.assertEqual(configure(Config, {"radius_m": 0.09}).radius_m, 0.09)
        with self.assertRaisesRegex(ValueError, "radius_mm"):
            configure(Config, {"radius_mm": 90})

    def test_manifest_identifies_changed_result(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "result.json"
            write_json(p, {"flow": 1})
            before = manifest(d)
            write_json(p, {"flow": 2})
            self.assertNotEqual(before["result.json"]["sha256"], manifest(d)["result.json"]["sha256"])


if __name__ == "__main__":
    unittest.main()
