"""Duty inversion, distinct matching constraints and rejected ambiguous roots."""
from dataclasses import replace
import unittest
from unittest.mock import patch

from archimedefan.aerodynamics import default_designs, evaluate_point
from archimedefan.duty_matching import match_static_pressure, matched_duty_comparison


class DutyMatching(unittest.TestCase):
    def test_inverse_recovers_independently_selected_supported_speed(self):
        config = default_designs()["conventional_equal_blades"]
        expected = evaluate_point(replace(config, rpm=1183.), .075)
        self.assertTrue(expected["supported"])
        result = match_static_pressure(config, .075, expected["pressure_pa"])
        self.assertAlmostEqual(result["match"]["rpm"], 1183., places=6)
        self.assertLess(abs(result["pressure_residual_pa"]), 1e-7)
        self.assertIn("Not outlet static minus inlet total", result["pressure_definition"])

    def test_same_duty_does_not_force_equal_speed_or_power(self):
        designs = default_designs()
        chosen = {k:designs[k] for k in ("banded_proxy", "conventional_equal_blades")}
        result = matched_duty_comparison(chosen, flows_m3_s=[.075], pressure_factors=[1.])
        band, ref = result["rows"]
        self.assertEqual(result["matched_rows"], 2)
        self.assertAlmostEqual(band["pressure_pa"], ref["pressure_pa"], places=7)
        self.assertNotAlmostEqual(band["matched_rpm"], ref["matched_rpm"], places=1)
        self.assertNotAlmostEqual(band["shaft_power_w"], ref["shaft_power_w"], places=4)
        self.assertFalse(result["physical_ranking_established"])
        self.assertAlmostEqual(result["paired"][0]["shaft_power_delta_w"], band["shaft_power_w"]-ref["shaft_power_w"])

    def test_multiple_detected_roots_are_unavailable(self):
        config = default_designs()["conventional_equal_blades"]
        def two_roots(c, flow):
            return {"supported": True, "pressure_pa": 10.+(c.rpm-950.)*(c.rpm-1350.)/1e5, "rpm": c.rpm}
        with patch("archimedefan.duty_matching.evaluate_point", side_effect=two_roots):
            result = match_static_pressure(config, .075, 10.)
        self.assertIsNone(result["match"])
        self.assertEqual(len(result["detected_root_rpm"]), 2)

    def test_unsupported_hole_cannot_be_bridged_by_interpolation(self):
        config = default_designs()["conventional_equal_blades"]
        def interrupted(c, flow):
            ok = abs(c.rpm-1100.) > 10.
            return {"supported": ok, "pressure_pa": c.rpm/100. if ok else None, "rpm": c.rpm}
        with patch("archimedefan.duty_matching.evaluate_point", side_effect=interrupted):
            result = match_static_pressure(config, .075, 11., scan_points=17)
        self.assertIsNone(result["match"])
        self.assertTrue(result["failed_brackets"])

    def test_validation_and_unattainable_targets(self):
        config = default_designs()["conventional_equal_blades"]
        for value in (0, -1, float("nan"), True):
            with self.assertRaises(ValueError):
                match_static_pressure(config, .075, value)
        with self.assertRaises(ValueError):
            matched_duty_comparison(flows_m3_s=[100.], rpm_bounds=(100., 100.))
        result = match_static_pressure(config, .075, 1e9)
        self.assertEqual(result["status"], "unavailable")
        self.assertIsNone(result["match"])


if __name__ == "__main__":
    unittest.main()
