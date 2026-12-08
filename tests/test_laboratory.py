"""Cross-module data contracts and the local server boundary."""
import json
import threading
import unittest
from urllib.request import Request, urlopen
from urllib.error import HTTPError

from archimedefan.laboratory import dispatch, bootstrap, export_download
from archimedefan.webserver import LaboratoryServer


class LaboratoryIntegration(unittest.TestCase):
    def test_bootstrap_and_nested_calibration_roundtrip(self):
        initial = bootstrap()
        report = dispatch("measurements", {"config": initial["measurements"], "csv": initial["synthetic_csv"],
                                          "comparison": {"reference_group": 0, "candidate_group": 3}})
        self.assertEqual(report["data_kind"], "synthetic")
        self.assertEqual(report["comparison"]["comparison_status"], "matched_within_declared_tolerances")
        self.assertTrue(report["provenance"]["source_sha256"])
        self.assertFalse(initial["evidence"]["prototype_measurements_available"])

    def test_invalid_geometry_is_explicit_and_unexportable(self):
        report = dispatch("geometry", {"config": {"band_thickness_mm": 0}})
        self.assertFalse(report["validation"]["valid"])
        self.assertIsNone(report["mesh"])
        with self.assertRaises(ValueError):
            export_download({"format": "stl", "config": {"band_thickness_mm": 0}})

    def test_aero_uses_edited_geometry_and_rejects_hidden_overrides(self):
        report = dispatch("aerodynamics", {"geometry": {"outer_diameter_mm": 180, "band_thickness_mm": 3},
                                          "config": {"radial_stations": 16}})
        self.assertAlmostEqual(report["curves"]["banded"]["config"]["tip_radius_m"], .087)
        self.assertAlmostEqual(report["curves"]["conventional_equal_envelope"]["config"]["tip_radius_m"], .09)
        self.assertFalse(report["physical_ranking_established"])
        with self.assertRaises(ValueError):
            dispatch("aerodynamics", {"config": {"tip_radius_m": .2}})

    def test_parameter_export_is_exact_and_standard_json(self):
        payload, mime, name = export_download({"format": "json", "config": {"outer_diameter_mm": 180}})
        self.assertEqual(json.loads(payload)["outer_diameter_mm"], 180)
        self.assertEqual(mime, "application/json")

    def test_interactive_resource_bounds_do_not_define_operating_bounds(self):
        with self.assertRaises(ValueError):
            dispatch("structure", {"config": {"elements": 100000000}})
        with self.assertRaises(ValueError):
            dispatch("gap", {"config": {"cells": True}})


class LocalHTTPBoundary(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = LaboratoryServer(("127.0.0.1", 0))
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.url = "http://127.0.0.1:"+str(cls.server.server_port)

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def test_static_resources_and_health(self):
        with urlopen(self.url+"/") as r:
            self.assertIn(b"ARCHIMEDEFAN", r.read())
            self.assertIn("frame-ancestors", r.headers["Content-Security-Policy"])
        with urlopen(self.url+"/api/health") as r:
            self.assertFalse(json.load(r)["physical_qualification"])

    def test_no_arbitrary_file_reads_or_foreign_origins(self):
        for request in (Request(self.url+"/../README.md"),
                        Request(self.url+"/api/health", headers={"Host": "attacker.invalid"}),
                        Request(self.url+"/api/health", headers={"Origin": "https://attacker.invalid"})):
            with self.assertRaises(HTTPError) as error:
                urlopen(request)
            self.assertIn(error.exception.code, (403, 404))

    def test_nonfinite_json_rejected_over_http(self):
        request = Request(self.url+"/api/geometry", data=b'{"config":{"outer_diameter_mm":1e999}}',
                          headers={"Content-Type": "application/json"})
        with self.assertRaises(HTTPError) as error:
            urlopen(request)
        self.assertEqual(error.exception.code, 400)


if __name__ == "__main__":
    unittest.main()
