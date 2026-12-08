import json
from dataclasses import replace
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import numpy as np
from archimedefan.conventional_geometry import (ConventionalConfig, build_conventional_mesh,
    conventional_metrics, conventional_reference_family, conventional_openscad_text,
    section, validate_conventional)
from archimedefan.geometry_experiments import run_geometry_campaign

class ConventionalReferenceTests(unittest.TestCase):
    def test_default_and_swept_topology(self):
        for c in conventional_reference_family().values():
            self.assertTrue(validate_conventional(c)["valid"])
            mesh=build_conventional_mesh(c,radial_segments=8,chord_segments=16,circumferential_segments=32)
            self.assertTrue(mesh["topology_valid"])
            self.assertEqual(mesh["aerodynamic_results"],"unavailable_for_this_geometry_family")

    def test_moderate_solidity_and_unmatched_label(self):
        m=conventional_metrics()
        self.assertTrue(all(.3<p["solidity"]<1 for p in m["blade_profiles"]))
        self.assertIn("Not an isolated ring-benefit",m["comparison_note"])
        self.assertEqual(m["aerodynamic_results"],"unavailable_for_this_geometry_family")

    def test_exact_nominal_tip_envelope(self):
        mesh=build_conventional_mesh()
        verts=np.array(mesh["vertices"])
        rotor=np.concatenate([verts[p["vertex_start"]:p["vertex_start"]+p["vertex_count"]]
                              for p in mesh["parts"] if p["role"]=="rotor"])
        self.assertAlmostEqual(float(np.hypot(rotor[:,0],rotor[:,1]).max()),80)
        self.assertLessEqual(float(np.abs(rotor[:,2]).max()),30+1e-10)

    def test_sweep_preserves_analytic_mass(self):
        f=conventional_reference_family()
        a=conventional_metrics(f["axial_straight"]);b=conventional_metrics(f["axial_swept"])
        self.assertEqual(a["rotor_volume_m3"],b["rotor_volume_m3"])
        self.assertEqual(a["polar_volume_moment_m5"],b["polar_volume_moment_m5"])

    def test_density_and_overlap_accounting(self):
        c=ConventionalConfig();m=conventional_metrics(c,1000)
        self.assertAlmostEqual(m["rotor_mass_kg"],m["rotor_volume_m3"]*1000)
        self.assertEqual(m["rotor_volume_m3"],conventional_metrics(replace(c,root_overlap_mm=.2))["rotor_volume_m3"])
        self.assertIsNone(conventional_metrics()["rotor_mass_kg"])

    def test_similarity_scaling(self):
        c=ConventionalConfig();b={k:v*2 if k.endswith("_mm") else v for k,v in c.to_dict().items()}
        x=conventional_metrics(c);y=conventional_metrics(b)
        self.assertAlmostEqual(y["rotor_volume_m3"]/x["rotor_volume_m3"],8)
        self.assertAlmostEqual(y["polar_volume_moment_m5"]/x["polar_volume_moment_m5"],32)

    def test_invalid_conventional_input(self):
        for c in ([],False,{"unknown":2},{"blade_count":True},{"pitch_tip_deg":0},
                  {"outer_diameter_mm":30},{"trailing_edge_thickness_mm":.1},
                  {"chord_root_mm":100},{"hub_diameter_mm":8},
                  {"thickness_ratio":float("nan")},{"axial_envelope_mm":1}):
            with self.subTest(c=c):self.assertFalse(validate_conventional(c)["valid"])

    def test_exports_and_json_roundtrip(self):
        c=ConventionalConfig.from_mapping(json.loads(json.dumps(ConventionalConfig().to_dict())))
        text=conventional_openscad_text(c,radial_segments=3,chord_segments=8)
        self.assertIn("unmatched",text)
        self.assertIn("union()",text)
        json.dumps(conventional_metrics(c),allow_nan=False)

class GeometryCampaignTests(unittest.TestCase):
    def test_lightweight_campaign_is_complete_without_claiming_fused_execution(self):
        with tempfile.TemporaryDirectory() as d:
            report=run_geometry_campaign(d)
            self.assertEqual(report["status"],"pass")
            self.assertEqual(report["fused_status"],"not_requested")
            self.assertEqual(len(report["matched_family"]),6)
            self.assertEqual(len(report["unmatched_conventional_family"]),2)
            self.assertTrue((Path(d)/"geometry_family.csv").exists())
            self.assertTrue((Path(d)/"manifest.json").exists())
            self.assertEqual(json.loads((Path(d)/"summary.json").read_text())["status"],"pass")

    def test_unavailable_cad_does_not_pass_fused_gate(self):
        with tempfile.TemporaryDirectory() as d:
            with patch("archimedefan.geometry_experiments.render_openscad",
                       return_value={"executed":False,"status":"unavailable","reason":"fixture"}):
                report=run_geometry_campaign(d,fused=True)
            self.assertEqual(report["status"],"fail")
            self.assertEqual(report["fused_status"],"unavailable")

if __name__=="__main__":unittest.main()
