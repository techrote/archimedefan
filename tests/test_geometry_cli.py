import json
from pathlib import Path
import tempfile
import subprocess
import unittest
from unittest.mock import patch
from archimedefan.cad import qualified_stl_export
from archimedefan.conventional_geometry import ConventionalConfig

class QualifiedExportInterfaceTests(unittest.TestCase):
    def test_browser_conventional_wrapper_is_recognized_without_aero_adapter(self):
        wrapper={"geometry_family":"conventional_axial_unmatched","config":ConventionalConfig().to_dict()}
        with tempfile.TemporaryDirectory() as d:
            with patch("archimedefan.cad.render_openscad",return_value={"executed":False,"status":"unavailable"}):
                result=qualified_stl_export(wrapper,Path(d)/"reference.stl",radial_segments=3,chord_segments=8)
            self.assertEqual(result["family"],"conventional")
            self.assertEqual(result["geometry_status"],"fail")
            self.assertFalse(result["physical_rotor_qualified"])
            self.assertEqual(result["metrics"]["aerodynamic_results"],"unavailable_for_this_geometry_family")
            saved=json.loads((Path(d)/"reference.parameters.json").read_text())
            self.assertEqual(saved["geometry_family"],"conventional_axial_unmatched")
            self.assertEqual(saved["config"]["chord_root_mm"],20)
            with patch("archimedefan.cad.render_openscad",return_value={"executed":False,"status":"unavailable"}):
                repeated=qualified_stl_export(saved,Path(d)/"roundtrip.stl",radial_segments=3,chord_segments=8)
            self.assertEqual(repeated["config"],result["config"])

    def test_conflicting_or_unknown_family_wrapper_rejected(self):
        wrapper={"geometry_family":"conventional_axial_unmatched","config":ConventionalConfig().to_dict()}
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):qualified_stl_export(wrapper,Path(d)/"r.stl",family="helical")
            with self.assertRaises(ValueError):qualified_stl_export({"geometry_family":"unknown","config":{}},Path(d)/"r.stl")

    def test_timeout_writes_failed_audit_without_reusing_old_stl(self):
        with tempfile.TemporaryDirectory() as d:
            target=Path(d)/"r.stl";target.write_bytes(b"previous artifact")
            with patch("archimedefan.cad.render_openscad",side_effect=subprocess.TimeoutExpired("openscad",300)):
                r=qualified_stl_export({},target,radial_segments=3,axial_segments=4,circumferential_segments=12)
            self.assertEqual(r["geometry_status"],"fail")
            self.assertEqual(r["render_status"],"failed")
            self.assertNotIn("stl_sha256",r)
            self.assertEqual(target.read_bytes(),b"previous artifact")
            self.assertEqual(json.loads(target.with_suffix(".audit.json").read_text())["geometry_status"],"fail")

if __name__=="__main__":unittest.main()
