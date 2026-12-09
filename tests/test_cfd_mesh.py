"""Geometric and topological contracts; these tests do not solve a flow field."""
import json
from dataclasses import asdict,replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import numpy as np
from archimedefan.cfd_mesh import SectorResolution,build_sector_mesh,sector_mesh_plan,write_sector_mesh
from archimedefan.geometry import GeometryConfig,blade_thickness_mm


SMALL=SectorResolution(core_radial=2,blade_radial=8,band_radial=2,gap_radial=2,
                       passage_each_side=5,blade_azimuth=2,rotor_axial=8,
                       upstream_axial=6,downstream_axial=10)


class SectorMeshTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.banded=build_sector_mesh(resolution=SMALL)
        cls.free=build_sector_mesh(GeometryConfig(banded=False),resolution=SMALL)

    def test_cell_counts_and_exact_ring_only_topological_difference(self):
        for m in (self.banded,self.free):
            self.assertEqual(len(m["cell_volumes"]),m["plan"]["fluid_cells"])
            self.assertTrue(np.all(m["cell_volumes"]>0))
            self.assertTrue(m["audit"]["primary_and_outer_gap_connected_through_end_regions"])
            self.assertEqual(m["audit"]["connected_fluid_components_without_periodic_wrap"],1)
        delta=len(self.free["cell_volumes"])-len(self.banded["cell_volumes"])
        self.assertEqual(delta,SMALL.band_radial*(2*SMALL.passage_each_side+SMALL.blade_azimuth)*SMALL.rotor_axial)
        self.assertGreater(self.free["audit"]["fluid_volume_m3"],self.banded["audit"]["fluid_volume_m3"])

    def test_matching_contract_and_common_bore_treatment(self):
        a,b=self.banded["plan"],self.free["plan"]
        for key in ("radial_nodes_m","axial_nodes_m","resolution"):
            self.assertEqual(a[key],b[key])
        for p in (a,b):
            self.assertEqual(p["source_config"]["bore_diameter_mm"],8)
            self.assertEqual(p["effective_config"]["bore_diameter_mm"],0)
            self.assertEqual(p["units"],"m")
            self.assertFalse(p["performance_available"])
        self.assertAlmostEqual(a["nominal_clearance_m"],.001)
        self.assertAlmostEqual(b["nominal_clearance_m"],.003)

    def test_axis_is_open_outside_original_hub(self):
        p=self.banded["points"];axis=np.hypot(p[:,0],p[:,1])<1e-14
        self.assertTrue(np.any(axis))
        self.assertTrue(np.all(np.abs(p[axis,2])>=.03-1e-12))
        self.assertAlmostEqual(float(p[axis,2].min()),-.32)
        self.assertAlmostEqual(float(p[axis,2].max()),.8)

    def test_periodic_face_points_and_anchors_are_directly_congruent(self):
        m=self.banded;p=m["points"];f=m["faces"];angle=np.pi/3
        R=np.array([[np.cos(angle),-np.sin(angle),0],[np.sin(angle),np.cos(angle),0],[0,0,1]])
        pairs=0
        for name,a in m["patches"].items():
            if not name.startswith("cyclicMinus_"):continue
            b=m["patches"][name.replace("Minus","Plus")]
            fa=f[a["start_face"]:a["start_face"]+a["face_count"]]
            fb=f[b["start_face"]:b["start_face"]+b["face_count"]]
            self.assertEqual(a["type"],"cyclic")
            np.testing.assert_allclose(p[fa[:,[0,3,2,1]]]@R.T,p[fb],atol=1e-14,rtol=0)
            pairs+=1
        self.assertEqual(pairs,SMALL.rotor_axial+SMALL.upstream_axial+SMALL.downstream_axial)
        self.assertGreater(m["audit"]["cyclic_max_radius_face_selection_margin_m"],1e-7)
        self.assertLess(m["audit"]["cyclic_inferred_angle_error_rad"],1e-12)

    def test_internal_addressing_and_cell_area_closure(self):
        m=self.banded;n=len(m["neighbour"]);o=m["owner"][:n];q=m["neighbour"]
        self.assertTrue(np.all(o<q))
        np.testing.assert_array_equal(np.lexsort((q,o)),np.arange(n))
        self.assertLess(m["audit"]["maximum_cell_area_closure_m2"],1e-14)
        self.assertTrue(m["audit"]["all_rotor_wall_owners_in_rotor_zone"])

    def test_exposed_blade_nodes_follow_exact_source_parameter_surfaces(self):
        m=self.banded;a=m["patches"]["rotorBlade"]
        ids=np.unique(m["faces"][a["start_face"]:a["start_face"]+a["face_count"]]);p=m["points"][ids]
        radius=np.hypot(p[:,0],p[:,1]);keep=(radius>.0200001)&(radius<.0779999)&(np.abs(p[:,2])<.029999)
        p=p[keep];radius=radius[keep];self.assertGreater(len(p),20)
        phase=np.radians(70)*(p[:,2]/.06+.5)+np.radians(20)*(radius-.02)/.058
        offset=np.arctan2(np.sin(np.arctan2(p[:,1],p[:,0])-phase),np.cos(np.arctan2(p[:,1],p[:,0])-phase))
        expected=blade_thickness_mm(GeometryConfig(),radius*1000)*.001/(2*radius)
        np.testing.assert_allclose(np.abs(offset),expected,atol=1e-12,rtol=0)

    def test_refinement_reduces_independent_clearance_geometry_bound(self):
        finer=SectorResolution(**{k:v*2 for k,v in asdict(SMALL).items()})
        a=self.banded["audit"];b=build_sector_mesh(resolution=finer)["audit"]
        self.assertLess(b["maximum_clearance_relative_geometry_deviation_bound"],a["maximum_clearance_relative_geometry_deviation_bound"]*.3)
        self.assertLess(abs(b["relative_fluid_volume_error"]),abs(a["relative_fluid_volume_error"]))
        self.assertEqual(a["clearance_geometry_status"],"refinement_required")

    def test_unsupported_geometry_and_invalid_resolution_are_rejected(self):
        for c in (GeometryConfig(splitter_count_per_passage=1,splitter_span_fraction=.2),
                  GeometryConfig(banded=False,reference_mode="equal_envelope")):
            with self.assertRaises(ValueError):build_sector_mesh(c,resolution=SMALL)
        for r in (replace(SMALL,gap_radial=True),replace(SMALL,blade_radial=0),replace(SMALL,rotor_axial=2.5)):
            with self.assertRaises(ValueError):sector_mesh_plan(resolution=r)
        with self.assertRaises(ValueError):SectorResolution.from_mapping({"unknown":1})
        with self.assertRaises(ValueError):SectorResolution.refined(True)
        with self.assertRaises(ValueError):build_sector_mesh(resolution=SMALL,max_logical_cells=100)

    def test_openfoam_export_is_complete_and_finite(self):
        with TemporaryDirectory() as directory:
            report=write_sector_mesh(directory,resolution=SMALL)
            self.assertEqual(json.loads(json.dumps(report,allow_nan=False)),report)
            poly=Path(directory)/"constant/polyMesh"
            self.assertEqual(set(report["mesh_files_sha256"]),{"points","faces","owner","neighbour","boundary","cellZones","pointZones","faceZones"})
            self.assertIn("_sector_topology.py",report["source_sha256"])
            self.assertIn("transform rotational",(poly/"boundary").read_text())
            self.assertNotIn("type cyclicAMI",(poly/"boundary").read_text())
            self.assertTrue((Path(directory)/"system/fvSchemes").exists())
            self.assertFalse(report["physical_rotor_qualified"])

    def test_large_plan_is_allocation_free_and_budget_precedes_mesh_creation(self):
        huge=SectorResolution(**{key:1024 for key in asdict(SMALL)})
        plan=sector_mesh_plan(resolution=huge)
        self.assertGreater(plan["logical_cells_before_solid_removal"],10**9)
        with self.assertRaisesRegex(ValueError,"budget"):
            build_sector_mesh(resolution=huge,max_logical_cells=100000)
        for budget in (True,0,float("nan"),1.5):
            with self.assertRaisesRegex(ValueError,"positive integer"):
                build_sector_mesh(resolution=SMALL,max_logical_cells=budget)

    def test_domain_endpoints_must_enclose_the_source_rotor(self):
        with self.assertRaisesRegex(ValueError,"outside the rotor"):
            sector_mesh_plan(GeometryConfig(axial_length_mm=400),upstream_diameters=1)


if __name__=="__main__":unittest.main()
