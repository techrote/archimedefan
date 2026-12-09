"""Numerical and adversarial checks for measurement/uncertainty semantics."""
from copy import deepcopy
from dataclasses import asdict, replace
import io
import csv
import json
import math
from pathlib import Path
import tempfile
import unittest

import numpy as np

from archimedefan.measurements import (
    Calibration, MeasurementConfig, CSV_COLUMNS, SENSORS, compare_measurement_groups,
    demo_rows, measurement_demo, measurement_schema, orifice_volume_flow, parse_measurements_csv,
    reduce_measurements, synthetic_csv_text, time_series_spectrum,
)
from archimedefan.uncertainty import (
    paired_comparison, propagate_linear, standard_uncertainty, validate_covariance,
)


def row(specimen="A", repeat=0, **changes):
    result = {
        "record_id": f"{specimen}-{repeat}", "data_kind": "synthetic",
        "specimen_id": specimen, "point_id": "one", "restriction_id": "same",
        "calibration_session": "one_session", "pair_id": f"pair-{repeat}",
        "rpm": 1000.0, "static_pressure_pa": 40.0, "volume_flow_m3_s": .03,
        "voltage_v": 12.0, "current_a": .5, "torque_nm": .03,
    }
    result.update(changes)
    return result


def csv_for(rows):
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=CSV_COLUMNS)
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue()


class UncertaintyTests(unittest.TestCase):
    def test_correlated_product_matches_analytic_gradient(self):
        cov = np.array([[.04, .01], [.01, .09]])
        out = propagate_linear(lambda x: x[0]*x[1], [2,3], cov)
        expected = np.array([3,2]) @ cov @ np.array([3,2])
        self.assertAlmostEqual(out["standard_uncertainty"][0]**2, expected, places=8)
        self.assertEqual(out["estimate"], [6.0])

    def test_invalid_covariances_fail_even_with_small_units(self):
        for cov in ([[1,2],[2,1]], [[1,0],[1,1]], [[0,1e-30],[1e-30,1e-40]],
                    [[1e-20,2e-20],[2e-20,1e-20]], [[float("nan")]]):
            with self.subTest(cov=cov), self.assertRaises(ValueError):
                validate_covariance(cov)
        self.assertEqual(standard_uncertainty([1,1], [[0,0],[0,0]]), 0)

    def test_pairing_preserves_common_offset_and_scale(self):
        a = [8,10,12,14]
        b = [10,12,14,16]
        result = paired_comparison(a,b,shared_absolute_standard_uncertainty=100,
                                   shared_relative_standard_uncertainty=.02)
        self.assertEqual(result["difference_candidate_minus_reference"],2)
        self.assertEqual(result["type_a_standard_uncertainty"],0)
        self.assertEqual(result["shared_additive_contribution"],0)
        self.assertAlmostEqual(result["type_b_standard_uncertainty"], .04)
        self.assertIn("coverage probability is not established",result["interpretation"])


class MeasurementTests(unittest.TestCase):
    def test_pressure_observable_keeps_static_taps_distinct_from_fan_static(self):
        rows = [row(specimen, i, static_pressure_pa=40.0+(specimen == "B"))
                for specimen in ("A", "B") for i in range(2)]
        config = replace(MeasurementConfig(),
                         pressure_station_reference="rig-A: inlet taps S1 and outlet taps S2",
                         flow_station_reference="meter-F1, local actual volume")
        report = reduce_measurements(rows, config)
        contract = report["observable_contract"]
        self.assertEqual(contract["pressure"]["kind"], "static_to_static")
        self.assertFalse(contract["pressure"]["standardized_fan_static_pressure_established"])
        self.assertIn("not_independently_verified", contract["pressure"]["station_reference_status"])
        self.assertFalse(contract["efficiency"]["standardized_fan_efficiency_established"])
        self.assertEqual(contract["flow"]["geometric_flow_allocation"], "none")
        self.assertEqual(contract["flow"]["delivered_fan_flow_equivalence"], "not_verified")
        # Station labels cannot silently subtract a dynamic pressure or change Q.
        self.assertAlmostEqual(report["groups"][0]["metrics"]["air_power_static_w"]["estimate"], 1.2)
        comparison = compare_measurement_groups(report, 0, 1)
        self.assertEqual(comparison["observable_contract"], contract)
        self.assertAlmostEqual(comparison["metrics"]["air_power_static_w"]["difference_candidate_minus_reference"], .03)
        self.assertEqual(measurement_schema()["observable_contract"]["pressure"]["station_reference_status"], "not_supplied")

    def test_station_descriptors_are_explicit_and_do_not_verify_boundary(self):
        rows = [row(repeat=i) for i in range(2)]
        report = reduce_measurements(rows)
        self.assertEqual(report["observable_contract"]["flow"]["station_reference_status"], "not_supplied")
        for field in ("pressure_station_reference", "flow_station_reference"):
            for invalid in ("", "  ", None, 5):
                with self.subTest(field=field, invalid=invalid), self.assertRaises(ValueError):
                    reduce_measurements(rows, replace(MeasurementConfig(), **{field: invalid}))

    def test_power_uses_mean_of_products(self):
        rows = [row(repeat=0,voltage_v=10.,current_a=.3),
                row(repeat=1,voltage_v=14.,current_a=.7)]
        result=reduce_measurements(rows)
        self.assertAlmostEqual(result["groups"][0]["metrics"]["electrical_power_w"]["estimate"],6.4)
        shaft=result["groups"][0]["metrics"]["shaft_power_w"]["estimate"]
        self.assertAlmostEqual(shaft, .03*1000*math.tau/60)
        self.assertNotEqual(result["groups"][0]["metrics"]["shaft_static_efficiency"]["estimate"],
                            result["groups"][0]["metrics"]["wire_to_air_static_efficiency"]["estimate"])

    def test_shared_calibration_does_not_average_away(self):
        two = reduce_measurements([row(repeat=i) for i in range(2)])
        twenty = reduce_measurements([row(repeat=i) for i in range(20)])
        a=two["groups"][0]["metrics"]["static_pressure_pa"]
        b=twenty["groups"][0]["metrics"]["static_pressure_pa"]
        self.assertAlmostEqual(a["type_b_standard_uncertainty"],b["type_b_standard_uncertainty"],places=7)
        self.assertAlmostEqual(a["type_b_standard_uncertainty"],math.hypot(40*.005,.2),places=7)

    def test_missing_calibration_evidence_is_explicit(self):
        config=MeasurementConfig(calibrations={name:Calibration() for name in SENSORS},
            calibration_basis="user_assigned", flow_calibration_reference="not_supplied")
        report=reduce_measurements([row(repeat=i,data_kind="measured") for i in range(2)],config)
        self.assertEqual(report["calibration_evidence"]["status"],"incomplete_references")
        self.assertIn("static_pressure_pa",report["calibration_evidence"]["missing_references"])
        self.assertTrue(any("zero uncertainty" in warning for warning in report["warnings"]))

    def test_efficiency_near_uncertain_denominator_is_flagged(self):
        rows=[row(repeat=i,current_a=.001,volume_flow_m3_s=1e-6,torque_nm=None) for i in range(2)]
        group=reduce_measurements(rows)["groups"][0]
        metric=group["metrics"]["wire_to_air_static_efficiency"]
        self.assertGreater(metric["estimate"],0)
        self.assertLess(metric["estimate"],1)
        self.assertEqual(metric["linearization_status"],"requires_nonlinear_assessment")
        rows += [row("B",i,current_a=.001,volume_flow_m3_s=1e-6,torque_nm=None) for i in range(2)]
        comparison=compare_measurement_groups(reduce_measurements(rows),0,1)
        self.assertEqual(comparison["metrics"]["wire_to_air_static_efficiency"]["linearization_status"],"requires_nonlinear_assessment")
        self.assertEqual(comparison["reference_identity"]["specimen_id"],"A")
        self.assertEqual(comparison["candidate_identity"]["specimen_id"],"B")

    def test_orifice_uncertainty_matches_analytic_sensitivities(self):
        config=MeasurementConfig(flow_method="orifice")
        report=reduce_measurements([row(repeat=i,volume_flow_m3_s=None,orifice_dp_pa=100.) for i in range(2)],config)
        metric=report["groups"][0]["metrics"]["volume_flow_m3_s"]
        beta=config.orifice_diameter_m/config.duct_diameter_m
        dp_u=math.hypot(100*.005,.1)
        relative=math.sqrt((.0122/.61)**2+.002**2+(.5*dp_u/100)**2+
            (.5*.012/1.2041)**2+(2*.00005/(.05*(1-beta**4)))**2+
            (2*beta**4*.00005/(.1*(1-beta**4)))**2)
        self.assertAlmostEqual(metric["type_b_standard_uncertainty"]/metric["estimate"],relative,places=8)

    def test_single_repeat_does_not_claim_zero_uncertainty(self):
        metric=reduce_measurements([row()])["groups"][0]["metrics"]["static_pressure_pa"]
        self.assertIsNone(metric["type_a_standard_uncertainty"])
        self.assertIsNone(metric["combined_standard_uncertainty"])
        self.assertIsNone(metric["expanded_interval"])
        self.assertGreater(metric["type_b_standard_uncertainty"],0)

    def test_missing_torque_does_not_become_aerodynamic_efficiency(self):
        rows=[row(repeat=i,torque_nm=None) for i in range(2)]
        metrics=reduce_measurements(rows)["groups"][0]["metrics"]
        self.assertIsNone(metrics["shaft_static_efficiency"]["estimate"])
        self.assertIsNotNone(metrics["wire_to_air_static_efficiency"]["estimate"])

    def test_zero_power_is_explicitly_unavailable(self):
        rows=[row(repeat=i,current_a=0.,torque_nm=0.) for i in range(2)]
        metrics=reduce_measurements(rows)["groups"][0]["metrics"]
        self.assertIsNone(metrics["shaft_static_efficiency"]["estimate"])
        self.assertIsNone(metrics["wire_to_air_static_efficiency"]["estimate"])

    def test_paired_group_difference_cancels_shared_offset(self):
        c=MeasurementConfig()
        calibrations=deepcopy(c.calibrations)
        calibrations["static_pressure_pa"]=Calibration(1,0,.01,10,"hypothetical")
        config=replace(c,calibrations=calibrations)
        rows=[row("A",i,static_pressure_pa=p) for i,p in enumerate([38.,40.,42.,44.])]
        rows += [row("B",i,static_pressure_pa=p+2) for i,p in enumerate([38.,40.,42.,44.])]
        report=reduce_measurements(rows,config)
        difference=compare_measurement_groups(report,0,1)
        self.assertEqual(difference["repeat_comparison"],"paired_independent_blocks")
        m=difference["metrics"]["static_pressure_pa"]
        self.assertAlmostEqual(m["difference_candidate_minus_reference"],2)
        self.assertAlmostEqual(m["type_a_standard_uncertainty"],0)
        self.assertAlmostEqual(m["type_b_standard_uncertainty"],.02,places=6)
        self.assertGreater(m["type_b_if_calibrations_were_independent"],14)
        # Offset cancellation in pressure does not imply cancellation in a
        # ratio whose A/B denominators (and hence sensitivities) are different.
        calibrations={name:Calibration(reference="hypothetical") for name in SENSORS}
        calibrations["static_pressure_pa"]=Calibration(1,0,0,10,"hypothetical")
        unequal=[row("A",i,torque_nm=.03) for i in range(2)]
        unequal += [row("B",i,torque_nm=.04) for i in range(2)]
        derived=compare_measurement_groups(reduce_measurements(unequal,replace(c,calibrations=calibrations)),0,1)
        self.assertAlmostEqual(derived["metrics"]["static_pressure_pa"]["type_b_standard_uncertainty"],0)
        expected=10*.03*abs(1/(.04*1000*math.tau/60)-1/(.03*1000*math.tau/60))
        self.assertAlmostEqual(derived["metrics"]["shaft_static_efficiency"]["type_b_standard_uncertainty"],expected,places=8)

    def test_mismatched_points_are_not_ranked(self):
        rows=[row("A",i) for i in range(2)]+[row("B",i,rpm=1100.) for i in range(2)]
        report=reduce_measurements(rows)
        compared=compare_measurement_groups(report,0,1)
        self.assertEqual(compared["comparison_status"],"not_matched_no_ranking")
        self.assertEqual(compared["metrics"],{})
        rows[2]["rpm"]=rows[3]["rpm"]=1000.
        rows[2]["restriction_id"]=rows[3]["restriction_id"]="different"
        self.assertFalse(compare_measurement_groups(reduce_measurements(rows),0,1)["same_restriction_id"])

    def test_partial_pairing_does_not_assume_independent_group_means(self):
        rows=[row("A",i,static_pressure_pa=p,pair_id=f"pair-{i}")
              for i,p in enumerate([38.,40.,42.])]
        rows += [row("B",i,static_pressure_pa=p,pair_id=f"pair-{j}")
                 for i,(p,j) in enumerate(zip([39.,41.,43.],[0,1,3]))]
        report=reduce_measurements(rows)
        result=compare_measurement_groups(report,0,1)
        self.assertEqual(result["repeat_comparison"],"partially_paired_covariance_not_modelled")
        self.assertEqual(result["pairing_evidence"]["shared_pair_count"],2)
        self.assertTrue(result["pairing_evidence"]["partial_pairing"])
        metric=result["metrics"]["static_pressure_pa"]
        self.assertAlmostEqual(metric["difference_candidate_minus_reference"],1.)
        self.assertAlmostEqual(metric["type_b_standard_uncertainty"],.005,places=7)
        for key in ("type_a_standard_uncertainty","combined_standard_uncertainty",
                    "expanded_uncertainty","expanded_interval"):
            self.assertIsNone(metric[key])
        # Exact finite enumeration: one negatively correlated shared block,
        # plus one independent unmatched repeat in each group. Ignoring the
        # shared block's covariance underestimates variance (1 instead of 1.5).
        outcomes=[((s+a)/2,(-s+b)/2) for s in (-1.,1.) for a in (-1.,1.) for b in (-1.,1.)]
        means=np.array(outcomes)
        self.assertAlmostEqual(float(np.var(means[:,0])+np.var(means[:,1])),1.)
        self.assertAlmostEqual(float(np.var(means[:,1]-means[:,0])),1.5)

    def test_matched_flow_allows_explicitly_different_throttle(self):
        rows=[row("A",i) for i in range(2)]+[row("B",i,restriction_id="other") for i in range(2)]
        report=reduce_measurements(rows)
        with self.assertRaises(ValueError):
            compare_measurement_groups(report,0,1,require_same_restriction=False)
        compared=compare_measurement_groups(report,0,1,
            matching={"rpm":.01,"volume_flow_m3_s":.01}, require_same_restriction=False)
        self.assertEqual(compared["comparison_status"],"matched_within_declared_tolerances")
        self.assertFalse(compared["same_restriction_id"])
        self.assertFalse(compared["require_same_restriction"])

    def test_json_roundtrip_config_and_csv(self):
        config=MeasurementConfig(**json.loads(json.dumps(asdict(MeasurementConfig()))))
        rows=parse_measurements_csv(synthetic_csv_text())
        result=reduce_measurements(rows,config)
        self.assertEqual(result["data_kind"],"synthetic")
        self.assertEqual(len(result["groups"]),6)
        json.dumps(result,allow_nan=False)
        self.assertEqual(synthetic_csv_text(),synthetic_csv_text())
        self.assertNotEqual(synthetic_csv_text(),synthetic_csv_text(7))

    def test_no_mixed_or_unidentified_data(self):
        mutations=[
            lambda rows: rows[1].update(data_kind="measured"),
            lambda rows: rows[1].update(calibration_session="another"),
            lambda rows: rows[1].update(record_id=rows[0]["record_id"]),
            lambda rows: rows[1].update(pair_id=rows[0]["pair_id"]),
            lambda rows: rows[1].update(static_pressure_pa=float("nan")),
            lambda rows: rows[1].update(volume_flow_m3_s=None),
            lambda rows: rows[1].update(specimen_id=""),
            lambda rows: rows[1].update(flow_l_s=30),
        ]
        for mutation in mutations:
            rows=[row(repeat=0),row(repeat=1)]
            mutation(rows)
            with self.assertRaises(ValueError):
                reduce_measurements(rows)

    def test_csv_rejects_nonfinite_unknown_duplicate_columns(self):
        text=csv_for([row()])
        for bad in [text.replace("1000.0","NaN"),text.replace("volume_flow_m3_s","flow_l_s"),
                    text.replace("rpm,","rpm,rpm,"), "", "rpm\n1000\n"]:
            with self.subTest(bad=bad[:50]),self.assertRaises(ValueError):
                parse_measurements_csv(bad)

    def test_orifice_equation_and_flow_scaling(self):
        q=orifice_volume_flow(100,1.2,.05,.1,.61,.99)
        expected=.61*.99*math.pi*.05**2/4/math.sqrt(1-.5**4)*math.sqrt(200/1.2)
        self.assertAlmostEqual(q,expected)
        self.assertAlmostEqual(orifice_volume_flow(400,1.2,.05,.1,.61,.99),2*q)
        self.assertAlmostEqual(orifice_volume_flow(100,4.8,.05,.1,.61,.99),q/2)
        for args in [(-1,1.2,.05,.1,.61), (10,0,.05,.1,.61),(10,1.2,.1,.05,.61)]:
            with self.assertRaises(ValueError):
                orifice_volume_flow(*args)

    def test_orifice_reduction_has_coefficient_uncertainty(self):
        config=MeasurementConfig(flow_method="orifice")
        report=reduce_measurements([row(repeat=i,volume_flow_m3_s=None,orifice_dp_pa=100.) for i in range(2)],config)
        metric=report["groups"][0]["metrics"]["volume_flow_m3_s"]
        self.assertGreater(metric["type_b_standard_uncertainty"]/metric["estimate"],.02)
        self.assertIn("discharge_coefficient",report["calibration_model"]["parameter_names"])
        with self.assertRaises(ValueError):
            reduce_measurements([row(orifice_dp_pa=0)],config)

    def test_ill_formed_config_and_correlations_fail(self):
        for config in [MeasurementConfig(flow_method="venturi"),
                       MeasurementConfig(repeat_basis="raw_time_samples"),
                       MeasurementConfig(air_density_standard_uncertainty_kg_m3=float("inf")),
                       MeasurementConfig(calibration_correlations=[{"a":"rpm.scale","b":"current_a.scale","correlation":2}])]:
            with self.assertRaises(ValueError):
                reduce_measurements([row(),row(repeat=1)],config)

    def test_synthetic_campaign_can_be_reproduced(self):
        with tempfile.TemporaryDirectory() as directory:
            report=measurement_demo(directory)
            self.assertEqual(report["data_kind"],"synthetic")
            self.assertEqual(len(report["comparisons"]),3)
            self.assertEqual(len(parse_measurements_csv((Path(directory)/"synthetic_measurements.csv").read_text())),48)
            for comparison in report["comparisons"]:
                self.assertEqual(comparison["data_kind"],"synthetic")
                self.assertEqual(comparison["comparison_status"],"matched_within_declared_tolerances")
            study=report["uncertainty_linearization_study"]
            nominal,boundary=study["cases"]
            self.assertEqual(nominal["invalid_draws"],0)
            self.assertLess(abs(nominal["relative_std_difference_from_first_order"]),.02)
            self.assertGreater(boundary["invalid_draws"],0)
            self.assertIsNone(boundary["mc_standard_uncertainty_all_draws"])
            self.assertEqual(boundary["first_order_linearization_status"],"requires_nonlinear_assessment")
            self.assertEqual(len(nominal["draw_provenance"]["draws_sha256_float64_little_endian"]),64)


class SpectralTests(unittest.TestCase):
    def test_psd_recovers_sinusoid_energy_and_order(self):
        t=np.arange(4096)/1024.
        y=np.sin(math.tau*50*t)
        result=time_series_spectrum(t,y,rpm=3000,nperseg=1024)
        peak=int(np.argmax(result["psd"]))
        self.assertAlmostEqual(result["frequency_hz"][peak],50)
        self.assertAlmostEqual(result["order"][peak],1)
        self.assertAlmostEqual(result["rms_from_psd"],1/math.sqrt(2),places=6)
        self.assertEqual(result["calibration_reference"],"uncalibrated")

    def test_nonfinite_spectral_outputs_are_rejected(self):
        with self.assertRaises(ValueError):
            time_series_spectrum(np.arange(16)*1e-309,np.arange(16,dtype=float))
        with np.errstate(over="ignore",invalid="ignore",divide="ignore"):
            with self.assertRaises(ValueError):
                time_series_spectrum(np.arange(32)/100,1e200*np.sin(np.arange(32)))

    def test_timing_and_physical_units_are_not_invented(self):
        t=np.arange(32)/100.
        y=np.sin(t)
        with self.assertRaises(ValueError):
            time_series_spectrum(t,y,signal_unit="Pa")
        bad=t.copy()
        bad[10]+=.005
        with self.assertRaises(ValueError):
            time_series_spectrum(bad,y)
        with self.assertRaises(ValueError):
            time_series_spectrum(t,y,rpm=0)


if __name__=="__main__":
    unittest.main()
