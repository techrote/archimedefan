"""Conservation, matching, domain refusal, and closure-sensitivity checks."""
import json
import math
import unittest
from dataclasses import replace
from archimedefan.aerodynamics import (
    AeroConfig, evaluate_point, fan_curve, default_designs, matching_contract,
    uncertainty_comparison, match_shaft_power, matched_power_comparison, aero_from_geometry)


class AerodynamicsTests(unittest.TestCase):
    def test_shaft_energy_ledger_across_all_variants(self):
        for name,c in default_designs().items():
            for flow in (.055,.065,.075):
                with self.subTest(name=name,flow=flow):
                    r=evaluate_point(c,flow)
                    self.assertTrue(r["supported"],r["reason"])
                    self.assertLess(r["energy_balance_relative"],1e-8)
                    self.assertGreater(r["static_efficiency"],0)
                    self.assertLessEqual(r["static_efficiency"],1)
                    self.assertAlmostEqual(r["gross_flow_m3_s"],flow+r["leakage_flow_m3_s"],places=12)
                    self.assertLess(abs(r["diagnostics"]["bypass_balance_residual_m3_s"]),1e-10)

    def test_outside_incidence_is_null_not_stall_extrapolation(self):
        r=evaluate_point(AeroConfig(),.01)
        self.assertFalse(r["supported"])
        self.assertIsNone(r["pressure_pa"])
        self.assertIsNone(r["static_efficiency"])

    def test_stopped_and_zero_flow_contract(self):
        stopped=evaluate_point(AeroConfig(rpm=0),0.)
        self.assertEqual(stopped["status"],"stopped")
        self.assertEqual(stopped["shaft_power_w"],0)
        self.assertIsNone(stopped["static_efficiency"])
        self.assertFalse(evaluate_point(AeroConfig(),0.)["supported"])
        self.assertFalse(evaluate_point(AeroConfig(rpm=0),.05)["supported"])

    def test_no_band_bonus_in_zero_loss_limit(self):
        band=AeroConfig(housing_radius_m=.080001,ring_windage_multiplier=0)
        free=replace(band,banded=False,tip_loss_coefficient=0)
        a,b=evaluate_point(band,.065),evaluate_point(free,.065)
        self.assertTrue(a["supported"] and b["supported"])
        self.assertAlmostEqual(a["pressure_pa"],b["pressure_pa"],places=7)
        self.assertAlmostEqual(a["shaft_power_w"],b["shaft_power_w"],places=7)

    def test_windage_is_a_cost_not_a_pressure_multiplier(self):
        a=evaluate_point(AeroConfig(ring_windage_multiplier=1),.065)
        b=evaluate_point(AeroConfig(ring_windage_multiplier=20),.065)
        self.assertEqual(a["pressure_pa"],b["pressure_pa"])
        self.assertGreater(b["shaft_power_w"],a["shaft_power_w"])
        self.assertLess(b["static_efficiency"],a["static_efficiency"])

    def test_ineffective_splitter_has_drag_cost(self):
        base=AeroConfig()
        split=replace(base,splitter_count_per_passage=1,splitter_span_fraction=.2,splitter_lift_effectiveness=0)
        a,b=evaluate_point(base,.065),evaluate_point(split,.065)
        self.assertTrue(a["supported"] and b["supported"])
        self.assertLess(b["static_efficiency"],a["static_efficiency"])

    def test_matching_contract_exposes_nonmatching_clearance_and_area(self):
        d=default_designs()
        b=matching_contract(d["banded_proxy"])
        same=matching_contract(d["conventional_equal_blades"])
        envelope=matching_contract(d["conventional_equal_envelope"])
        clearance=matching_contract(d["conventional_equal_clearance"])
        self.assertEqual(same["swept_annulus_m2"],b["swept_annulus_m2"])
        self.assertAlmostEqual(same["blade_free_tip_gap_m"],.003)
        self.assertGreater(envelope["swept_annulus_m2"],b["swept_annulus_m2"])
        self.assertAlmostEqual(clearance["blade_free_tip_gap_m"],.001)
        self.assertNotEqual(clearance["housing_radius_m"],b["housing_radius_m"])

    def test_geometry_adapter_tracks_every_comparator_and_root_collar(self):
        from archimedefan.geometry import comparison_family, geometry_metrics
        for name,g in comparison_family().items():
            c=aero_from_geometry(g)
            m=geometry_metrics(g)
            a=matching_contract(c)
            self.assertAlmostEqual(c.tip_radius_m,m["blade_tip_radius_m"],places=13,msg=name)
            self.assertAlmostEqual(c.housing_radius_m,m["housing_inner_radius_m"],places=13)
            self.assertAlmostEqual(a["open_flow_area_m2"],m["open_section_area_m2"],places=12)

    def test_radial_quadrature_converges(self):
        c=AeroConfig(splitter_count_per_passage=1,splitter_span_fraction=.2)
        a=evaluate_point(replace(c,radial_stations=16),.065)
        b=evaluate_point(replace(c,radial_stations=64),.065)
        self.assertTrue(a["supported"] and b["supported"])
        self.assertLess(abs(a["pressure_pa"]/b["pressure_pa"]-1),1e-4)
        self.assertLess(abs(a["shaft_power_w"]/b["shaft_power_w"]-1),1e-4)

    def test_seeded_scenarios_reproducible_and_not_probabilities(self):
        d=default_designs()
        pair={k:d[k] for k in ("banded_proxy","conventional_equal_blades")}
        a=uncertainty_comparison(pair,samples=8,seed=9)
        b=uncertainty_comparison(pair,samples=8,seed=9)
        self.assertEqual(a,b)
        self.assertFalse(a["physical_ranking_established"])
        self.assertIn("not physical benefit probability",a["interpretation"])
        self.assertEqual(a["configurations"]["banded_proxy"]["rpm"],pair["banded_proxy"].rpm)
        self.assertIn("matching",a)
        json.dumps(a,allow_nan=False)

    def test_ill_conditioned_bypass_is_audited_not_silently_accepted(self):
        c=AeroConfig(housing_radius_m=.3,gap_entrance_loss_coefficient=.01,incidence_limit_deg=20,radial_stations=8)
        r=evaluate_point(c,.09)
        if r["supported"]:
            self.assertLessEqual(abs(r["diagnostics"]["bypass_balance_residual_m3_s"]),max(1e-10,1e-7*r["gross_flow_m3_s"]))
        else:
            self.assertIsNone(r["pressure_pa"])

    def test_equal_shaft_power_reproduces_known_supported_point(self):
        c=AeroConfig()
        r=evaluate_point(c,.065)
        match=match_shaft_power(c,.065,r["shaft_power_w"],(1000.,1400.))
        self.assertEqual(match["status"],"conditional_match")
        self.assertAlmostEqual(match["match"]["rpm"],1200.,places=5)

    def test_duty_grid_matches_power_and_flow_but_not_speed(self):
        designs=default_designs()
        selected={name:designs[name] for name in ("banded_proxy","conventional_equal_blades")}
        result=matched_power_comparison(selected,flows_m3_s=(.065,),power_factors=(1.,))
        self.assertFalse(result["speed_is_matched"])
        self.assertEqual(result["matched_rows"],2)
        self.assertTrue(all(row["flow_m3_s"]==.065 for row in result["rows"]))
        for row in result["rows"]:
            self.assertLess(abs(row["shaft_power_residual_w"]),1e-7)
        self.assertGreater(abs(result["rows"][0]["matched_rpm"]-result["rows"][1]["matched_rpm"]),1.)
        json.dumps(result,allow_nan=False)

    def test_duty_grid_keeps_unsupported_reference_rows(self):
        result=matched_power_comparison(flows_m3_s=(0.,),power_factors=(1.,))
        self.assertEqual(result["matched_rows"],0)
        self.assertTrue(all(row["target_shaft_power_w"] is None for row in result["rows"]))
        json.dumps(result,allow_nan=False)

    def test_impossible_equal_power_is_unavailable(self):
        r=match_shaft_power(AeroConfig(),.065,1e6,(1000.,1400.))
        self.assertEqual(r["status"],"unavailable")
        self.assertIsNone(r["match"])

    def test_json_domain_holes_remain_null(self):
        r=fan_curve(AeroConfig(),n_points=9)
        self.assertTrue(any(not row["supported"] for row in r["rows"]))
        json.dumps(r,allow_nan=False)

    def test_invalid_inputs(self):
        for change in ({"rpm":-1},{"rpm":math.nan},{"banded":1},{"blade_count":True},
                       {"profile_cd0":-1},{"root_flare_span_m":0},{"tip_radius_m":.019}):
            with self.subTest(change=change):
                with self.assertRaises(ValueError):
                    evaluate_point(replace(AeroConfig(),**change),.065)
        for flow in (-1,math.inf,math.nan,True):
            with self.assertRaises(ValueError):
                evaluate_point(AeroConfig(),flow)


if __name__=="__main__":
    unittest.main()
