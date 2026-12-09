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

    def test_independent_axial_geometry_cannot_inherit_helical_aerodynamics(self):
        payload = {"geometry_family": "conventional_axial_unmatched", "config": {"chord_tip_mm": 30.}}
        report = dispatch("geometry", payload)
        self.assertTrue(report["validation"]["valid"])
        self.assertEqual(report["metrics"]["blade_profiles"][-1]["chord_mm"], 30.)
        self.assertEqual(report["aerodynamic_results"], "unavailable_for_this_geometry_family")
        exported, _, _ = export_download({**payload, "format": "json"})
        data = json.loads(exported)
        self.assertEqual(data["geometry_family"], "conventional_axial_unmatched")
        self.assertEqual(data["config"]["chord_tip_mm"], 30.)
        with self.assertRaisesRegex(ValueError, "unavailable"):
            dispatch("aerodynamics", {"geometry_family": "conventional_axial_unmatched"})

    def test_equal_power_and_paired_sensitivity_have_distinct_matching(self):
        result = dispatch("matched_power", {"flow_m3_s": .075, "power_factor": 1.})
        matched = {row["name"]: row for row in result["rows"]}
        a, b = matched["banded"], matched["conventional_equal_blades"]
        self.assertFalse(result["speed_is_matched"])
        self.assertNotAlmostEqual(a["matched_rpm"], b["matched_rpm"], places=1)
        self.assertAlmostEqual(a["shaft_power_w"], b["shaft_power_w"], places=6)
        paired = dispatch("sensitivity", {"samples": 8, "seed": 50401})
        self.assertEqual(len(paired["draws"]), 8)
        self.assertFalse(paired["physical_ranking_established"])
        with self.assertRaises(ValueError):
            dispatch("sensitivity", {"samples": 1000000})

    def test_same_duty_preserves_edited_geometry_and_observable(self):
        result = dispatch("matched_duty", {"geometry": {"outer_diameter_mm": 170.}, "flow_m3_s": .075})
        self.assertEqual(result["geometry"]["outer_diameter_mm"], 170.)
        self.assertAlmostEqual(result["configurations"]["banded"]["tip_radius_m"], .083)
        self.assertIn("Static-to-static", result["pressure_definition"])
        self.assertGreater(result["matched_rows"], 0)
        with self.assertRaisesRegex(ValueError, "unavailable"):
            dispatch("matched_duty", {"geometry_family": "conventional_axial_unmatched"})

    def test_interactive_resource_bounds_do_not_define_operating_bounds(self):
        with self.assertRaises(ValueError):
            dispatch("structure", {"config": {"elements": 100000000}})
        with self.assertRaises(ValueError):
            dispatch("gap", {"config": {"cells": True}})

    def test_dimensionless_coupling_does_not_accept_a_hidden_rotor_mapping(self):
        result = dispatch("tip_coupling", {"config": bootstrap()["tip_coupling"]})
        self.assertEqual(result["data_kind"], "dimensionless_mechanism_counterexample")
        self.assertLess(min(result["normalized_omega"]), 1)
        self.assertGreater(max(result["normalized_omega"]), 1)
        for extra in ({"geometry": {}}, {"rpm": 1000}, {"config": {"young_modulus_pa": 2e9}}):
            with self.assertRaises(ValueError):
                dispatch("tip_coupling", extra)

    def test_planning_exposes_assigned_floor_and_unreachable_effect(self):
        result = dispatch("planning", {"config": bootstrap()["planning"]})
        self.assertEqual(result["data_kind"], "assumed_experimental_design")
        self.assertIsNotNone(result["decision"]["required_independent_paired_blocks"])
        self.assertIn("marginal design assurance", result["decision"]["power_scope"])
        limited = dispatch("planning", {"config": {"differential_floor_standard_uncertainty": .006}})
        self.assertEqual(limited["decision"]["status"], "nonaveraging_floor_prevents_target")
        self.assertIsNone(limited["decision"]["required_independent_paired_blocks"])
        self.assertLess(limited["decision"]["limiting_power_as_blocks_increase"], limited["config"]["target_power"])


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

    def test_dimensionless_coupling_route_returns_separate_units_and_scope(self):
        request = Request(self.url+"/api/tip_coupling", data=b'{"config":{"coupling_ratio":0.25,"added_mass_ratio":1.0}}',
                          headers={"Content-Type":"application/json"})
        with urlopen(request) as response:
            value = json.load(response)
        self.assertEqual(value["data_kind"],"dimensionless_mechanism_counterexample")
        self.assertLess(max(value["normalized_omega"]),1)
        self.assertIn("not Hz",value["normalization"]["omega_reference"])

    def test_nonfinite_json_rejected_over_http(self):
        request = Request(self.url+"/api/geometry", data=b'{"config":{"outer_diameter_mm":1e999}}',
                          headers={"Content-Type": "application/json"})
        with self.assertRaises(HTTPError) as error:
            urlopen(request)
        self.assertEqual(error.exception.code, 400)


if __name__ == "__main__":
    unittest.main()
