import json
from pathlib import Path
import tempfile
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

if __name__=="__main__":unittest.main()
