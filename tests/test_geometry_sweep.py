import csv
from dataclasses import replace
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET
import numpy as np
from archimedefan.geometry import GeometryConfig,blade_section,blade_thickness_mm,geometry_metrics,radii_mm,validate_geometry
from archimedefan.geometry_sweep import independent_shell_integrals,continuous_constraint_minima,sampled_constraint_minima,run_geometry_sweep


class GeometrySweepTests(unittest.TestCase):
    def test_independent_shell_integrals_match_three_geometries(self):
        configs=[GeometryConfig(),replace(GeometryConfig(),band_thickness_mm=4,blade_count=12,splitter_count_per_passage=3,splitter_span_fraction=.65),
                 replace(GeometryConfig(),banded=False,reference_mode="equal_envelope")]
        for c in configs:
            exact=geometry_metrics(c);sampled=independent_shell_integrals(c)
            for k in sampled:self.assertLess(abs(sampled[k]/exact[k]-1),1e-5)

    def test_polar_midpoint_error_converges_quadratically(self):
        c=GeometryConfig();exact=geometry_metrics(c)["polar_volume_moment_m5"]
        errors=[abs(independent_shell_integrals(c,n)["polar_volume_moment_m5"]/exact-1) for n in (8,16,32)]
        self.assertGreater(errors[0]/errors[1],3.95)
        self.assertGreater(errors[1]/errors[2],3.95)

    def test_shell_similarity_scaling_has_correct_dimensions(self):
        c=GeometryConfig();scaled={k:2*v if k.endswith("_mm") else v for k,v in c.to_dict().items()}
        a=independent_shell_integrals(c);b=independent_shell_integrals(scaled)
        self.assertAlmostEqual(b["rotor_volume_m3"]/a["rotor_volume_m3"],8)
        self.assertAlmostEqual(b["polar_volume_moment_m5"]/a["polar_volume_moment_m5"],32)

    def test_continuous_normal_check_is_no_less_strict_than_sampled_sections(self):
        for twist in (-100,0,100):
            c=replace(GeometryConfig(),twist_deg=twist);rr=radii_mm(c)
            exact=min(blade_section(c,float(r))["normal_thickness_local_mm"] for r in np.linspace(rr["hub"],rr["blade_tip"],129))
            continuous=validate_geometry(c)["checks"]["minimum_normal_thickness_mm"]
            self.assertLessEqual(continuous,exact+1e-12)
            self.assertLess(exact-continuous,.003)

    def test_edited_wall_threshold_between_samples_is_rejected(self):
        c=GeometryConfig();sampled=sampled_constraint_minima(c)["minimum_normal_thickness_mm"]
        continuous=continuous_constraint_minima(c)["minimum_normal_thickness_mm"]
        self.assertGreater(sampled-continuous,1e-7)
        edited=replace(c,minimum_wall_mm=(sampled+continuous)/2)
        self.assertGreater(sampled,edited.minimum_wall_mm)
        report=validate_geometry(edited)
        self.assertFalse(report["valid"])
        self.assertIn("Main blade normal thickness is below minimum_wall_mm",report["errors"])

    def test_edited_passage_threshold_between_samples_is_rejected(self):
        c=replace(GeometryConfig(),root_flare_mm=15,splitter_count_per_passage=3,splitter_span_fraction=.2,housing_clearance_mm=10)
        sampled=sampled_constraint_minima(c)["minimum_circumferential_passage_mm"]
        continuous=continuous_constraint_minima(c)["minimum_circumferential_passage_mm"]
        self.assertGreater(sampled-continuous,1e-5)
        edited=replace(c,minimum_clearance_mm=(sampled+continuous)/2)
        self.assertGreater(sampled,edited.minimum_clearance_mm)
        report=validate_geometry(edited)
        self.assertFalse(report["valid"])
        self.assertIn("Blade/splitter sectors overlap or have inadequate passage clearance",report["errors"])

    def test_continuous_constraint_extrema_agree_with_independent_dense_sampling(self):
        c=replace(GeometryConfig(),band_thickness_mm=1.2,blade_count=24,splitter_count_per_passage=3,splitter_span_fraction=.65)
        result=continuous_constraint_minima(c);rr=radii_mm(c)
        radius=np.linspace(rr["hub"],rr["blade_tip"],8193)
        k2=(np.radians(c.twist_deg)/c.axial_length_mm)**2+(np.radians(c.sweep_deg)/(rr["blade_tip"]-rr["hub"]))**2
        dense_normal=float(np.min(blade_thickness_mm(c,radius)/np.sqrt(1+k2*radius*radius)))
        start=rr["blade_tip"]-(rr["blade_tip"]-rr["hub"])*c.splitter_span_fraction
        radius=np.linspace(start,rr["blade_tip"],8193)
        width=(blade_thickness_mm(c,radius)+blade_thickness_mm(c,radius,splitter=True))/2
        dense_passage=float(np.min(2*np.pi*radius/(c.blade_count*(c.splitter_count_per_passage+1))-width))
        self.assertLessEqual(result["minimum_normal_thickness_mm"],dense_normal+1e-12)
        self.assertLess(dense_normal-result["minimum_normal_thickness_mm"],1e-6)
        self.assertAlmostEqual(result["minimum_circumferential_passage_mm"],dense_passage,places=10)
        self.assertGreater(result["minimum_circumferential_passage_mm"],.25)

    def test_valid_and_rejected_cases_are_retained_without_physical_inference(self):
        axes={"band_thickness_mm":[.4,2],"housing_clearance_mm":[.1,1],"blade_count":[6],"twist_deg":[70,170],"splitter_pattern":[[0,0]]}
        with tempfile.TemporaryDirectory() as d:
            r=run_geometry_sweep(d,axes=axes)
            self.assertEqual((r["case_count"],r["accepted_count"],r["rejected_count"]),(8,1,7))
            self.assertEqual(r["status"],"pass")
            self.assertFalse(r["physical_rotor_qualified"])
            self.assertTrue(all(v["status"]=="not_requested" for v in r["cad_subset"].values()))
            with (Path(d)/"cases.csv").open() as f:rows=list(csv.DictReader(f))
            self.assertEqual(len(rows),8)
            self.assertTrue(all(row["rotor_volume_m3"]=="" for row in rows if row["geometry_status"]=="rejected"))
            self.assertEqual(ET.parse(Path(d)/"geometry_validity.svg").getroot().tag,"{http://www.w3.org/2000/svg}svg")
            json.dumps(r,allow_nan=False)

    def test_missing_requested_cad_never_counts_as_pass(self):
        axes={"band_thickness_mm":[2],"housing_clearance_mm":[1],"blade_count":[6],"twist_deg":[70],"splitter_pattern":[[0,0]]}
        with tempfile.TemporaryDirectory() as d:
            with patch("archimedefan.cad.qualified_stl_export",return_value={"geometry_status":"fail","executed":False,"status":"unavailable"}):
                r=run_geometry_sweep(d,axes=axes,fused=True)
            self.assertEqual(r["status"],"fail")
            self.assertTrue(all(v["status"]=="fail" for v in r["cad_subset"].values()))

    def test_bad_sampling_controls_rejected(self):
        for value in (True,0,3,4.5,8193):
            with self.assertRaises(ValueError):independent_shell_integrals(GeometryConfig(),value)
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):run_geometry_sweep(d,axes={})


if __name__=="__main__":unittest.main()
