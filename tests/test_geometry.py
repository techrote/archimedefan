import json, math, tempfile, unittest
from dataclasses import replace
from pathlib import Path
import numpy as np
from archimedefan.geometry import GeometryConfig, blade_section, blade_thickness_mm, build_mesh, comparison_family, geometry_metrics, matching_contract, mesh_audit, radii_mm, validate_geometry
from archimedefan.cad import export_geometry, obj_text, openscad_text, stl_bytes

class GeometryValidationTests(unittest.TestCase):
    def test_default_and_family_valid(self):
        for name,c in comparison_family().items():
            with self.subTest(name=name):
                self.assertTrue(validate_geometry(c)['valid'])
                self.assertTrue(build_mesh(c,radial_segments=4,axial_segments=8,circumferential_segments=24)['topology_valid'])
    def test_strict_json_input(self):
        for v in ([],False,'geometry',{'unknown':3},{'blade_count':True},{'banded':1},{'blade_count':4.0},{'twist_deg':float('nan')},{'outer_diameter_mm':float('inf')}):
            with self.subTest(v=v):self.assertFalse(validate_geometry(v)['valid'])
    def test_invalid_dimensions_fail(self):
        for v in ({'hub_diameter_mm':158},{'bore_diameter_mm':42},{'band_thickness_mm':0},{'housing_clearance_mm':.01},{'blade_thickness_mm':.1},{'blade_count':1},{'root_flare_span_mm':60},{'join_overlap_mm':5},{'minimum_wall_mm':0},{'outer_diameter_mm':-1},{'twist_deg':200},{'reference_mode':'magic'}):
            with self.subTest(v=v):self.assertFalse(validate_geometry(v)['valid'])
    def test_splitters_require_band_and_paired_controls(self):
        for v in ({'splitter_span_fraction':.2},{'splitter_count_per_passage':1},{'splitter_count_per_passage':1,'splitter_span_fraction':.9},{'banded':False,'splitter_count_per_passage':1,'splitter_span_fraction':.2}):
            self.assertFalse(validate_geometry(v)['valid'])
    def test_crossing_sectors_rejected(self):
        self.assertFalse(validate_geometry(GeometryConfig(blade_count=24,blade_thickness_mm=20))['valid'])
    def test_normal_thickness_is_not_tangential(self):
        c=GeometryConfig(root_flare_mm=0); s=blade_section(c,70)
        self.assertLess(s['normal_thickness_local_mm'],c.blade_thickness_mm)
        self.assertGreater(s['normal_thickness_local_mm'],0)
        self.assertEqual(blade_section(replace(c,twist_deg=0,sweep_deg=0),70)['normal_thickness_local_mm'],c.blade_thickness_mm)
    def test_roundtrip(self):
        c=GeometryConfig(); self.assertEqual(GeometryConfig.from_mapping(json.loads(json.dumps(c.to_dict()))),c)
    def test_mesh_resource_bounds(self):
        for kw in ({'radial_segments':1},{'axial_segments':10000},{'circumferential_segments':False},{'include_housing':1}):
            with self.assertRaises(ValueError):build_mesh(**kw)

class MatchingAndMetricsTests(unittest.TestCase):
    def test_matching_contracts_are_explicit(self):
        m=matching_contract()
        self.assertEqual(m['banded']['blade_tip_radius_mm'],78)
        self.assertEqual(m['conventional_equal_blades']['free_tip_gap_mm'],3)
        self.assertEqual(m['conventional_equal_envelope']['free_tip_gap_mm'],1)
        self.assertEqual(m['conventional_equal_clearance']['housing_inner_radius_mm'],79)
        self.assertEqual(m['banded']['housing_inner_radius_mm'],81)
        self.assertEqual(m['banded']['swept_area_m2'],m['conventional_equal_blades']['swept_area_m2'])
        self.assertGreater(m['conventional_equal_envelope']['swept_area_m2'],m['banded']['swept_area_m2'])
    def test_identical_exposed_blade_thickness(self):
        f=comparison_family(); r=np.linspace(20,78,200)
        np.testing.assert_array_equal(blade_thickness_mm(f['banded'],r),blade_thickness_mm(f['conventional_equal_blades'],r))
        self.assertEqual(geometry_metrics(f['banded'])['main_blade_volume_m3'],geometry_metrics(f['conventional_equal_blades'])['main_blade_volume_m3'])
    def test_volume_does_not_double_count_joins(self):
        f=comparison_family(); a=geometry_metrics(f['banded']); b=geometry_metrics(f['conventional_equal_blades'])
        self.assertAlmostEqual(a['rotor_volume_m3']-b['rotor_volume_m3'],a['band_volume_m3'],places=14)
        self.assertEqual(geometry_metrics(replace(f['banded'],join_overlap_mm=.2))['rotor_volume_m3'],a['rotor_volume_m3'])
    def test_exact_straight_plate_integral(self):
        m=geometry_metrics(GeometryConfig(root_flare_mm=0,twist_deg=0,sweep_deg=0))
        self.assertAlmostEqual(m['main_blade_volume_m3'],6*.0024*(.078-.020)*.060,places=14)
        self.assertAlmostEqual(m['swept_area_m2'],math.pi*(.078**2-.020**2),places=14)
    def test_scaling_similarity(self):
        c=GeometryConfig(); scaled={k:(v*2 if k.endswith('_mm') else v) for k,v in c.to_dict().items()}
        a=geometry_metrics(c,1000); b=geometry_metrics(scaled,1000)
        self.assertAlmostEqual(b['rotor_mass_kg']/a['rotor_mass_kg'],8)
        self.assertAlmostEqual(b['polar_inertia_kg_m2']/a['polar_inertia_kg_m2'],32)
        self.assertAlmostEqual(b['swept_area_m2']/a['swept_area_m2'],4)
        self.assertAlmostEqual(a['section_blockage_fraction'],b['section_blockage_fraction'])
    def test_density_is_supplied_not_inferred_strength(self):
        a=geometry_metrics(); self.assertIsNone(a['rotor_mass_kg']); self.assertIsNone(a['polar_inertia_kg_m2'])
        self.assertAlmostEqual(geometry_metrics(density_kg_m3=1000)['rotor_mass_kg'],a['rotor_volume_m3']*1000)
        for rho in (-1,0,float('nan'),True):
            with self.assertRaises(ValueError):geometry_metrics(density_kg_m3=rho)
    def test_splitters_increase_geometric_blockage(self):
        f=comparison_family(); a,b,d=[geometry_metrics(f[n]) for n in ('banded','banded_small_splitters','banded_large_splitters')]
        self.assertLess(a['section_blockage_fraction'],b['section_blockage_fraction'])
        self.assertLess(b['section_blockage_fraction'],d['section_blockage_fraction'])
        self.assertEqual(a['swept_area_m2'],d['swept_area_m2'])
    def test_standards_compliant_json(self):
        for c in comparison_family().values():
            json.dumps(geometry_metrics(c),allow_nan=False);json.dumps(validate_geometry(c),allow_nan=False)

class MeshAndExportTests(unittest.TestCase):
    def test_closed_oriented_components(self):
        m=build_mesh()
        for p in m['parts']:
            a=p['audit'];self.assertTrue(a['valid']);self.assertEqual(a['boundary_edges'],0)
            self.assertEqual(a['nonmanifold_edges'],0);self.assertEqual(a['inconsistent_edges'],0)
        self.assertEqual(m['representation'],'closed_overlapping_components_not_boolean_union')
    def test_gap_and_dimensions(self):
        m=build_mesh();v=np.array(m['vertices']);rotor=[];housing=[]
        for p in m['parts']:
            pts=v[p['vertex_start']:p['vertex_start']+p['vertex_count']]
            (rotor if p['role']=='rotor' else housing).extend(np.hypot(pts[:,0],pts[:,1]))
        self.assertAlmostEqual(max(rotor),80);self.assertAlmostEqual(min(housing),81)
        self.assertAlmostEqual(v[:,2].min(),-30);self.assertAlmostEqual(v[:,2].max(),30)
    def test_solid_hub_without_bore(self):
        m=build_mesh(GeometryConfig(bore_diameter_mm=0))
        self.assertTrue(m['topology_valid']);self.assertEqual(m['parts'][0]['audit']['euler_characteristic'],2)
    def test_orientation_audit_rejects_open_and_reversed_mesh(self):
        m=build_mesh();p=m['parts'][0];v=m['vertices'][:p['vertex_count']];f=m['faces'][:p['face_count']]
        self.assertFalse(mesh_audit(v,f[:-1])['valid']);self.assertFalse(mesh_audit(v,[x[::-1] for x in f])['valid'])
    def test_ring_mesh_convergence(self):
        errors=[];exact=geometry_metrics()['band_volume_m3']*1e9
        for n in (24,48,96):
            m=build_mesh(radial_segments=3,axial_segments=4,circumferential_segments=n)
            ring=next(p for p in m['parts'] if p['name']=='rotating_band')
            errors.append(abs(ring['audit']['signed_volume_mm3']/exact-1))
        self.assertGreater(errors[0]/errors[1],3.9);self.assertGreater(errors[1]/errors[2],3.9)
    def test_export_formats_are_labelled(self):
        m=build_mesh(radial_segments=3,axial_segments=4,circumferential_segments=24)
        self.assertIn('not a fused',obj_text(m));self.assertIn(b'OVERLAPPING',stl_bytes(m)[:80])
        text=openscad_text(GeometryConfig(),radial_segments=4,axial_segments=8,circumferential_segments=24)
        self.assertIn('outer_diameter_mm = 160.0;',text);self.assertIn('module rotor()',text)
        with tempfile.TemporaryDirectory() as d:
            result=export_geometry(GeometryConfig(),d)
            for p in result['paths'].values():self.assertTrue(Path(p).is_file())
            with self.assertRaises(ValueError):export_geometry(GeometryConfig(),d,name='../bad')


class SectionAreaTests(unittest.TestCase):
    def test_open_blade_passage_and_outer_gap_are_distinct(self):
        family=comparison_family()
        a=geometry_metrics(family["banded"]);b=geometry_metrics(family["conventional_equal_blades"])
        self.assertAlmostEqual(a["open_section_area_m2"],b["open_section_area_m2"])
        for m in (a,b):
            self.assertAlmostEqual(m["total_housing_open_section_area_m2"],m["open_section_area_m2"]+m["outer_gap_area_m2"])
        removed_ring_area=math.pi*(.080**2-.078**2)
        self.assertAlmostEqual(b["total_housing_open_section_area_m2"]-a["total_housing_open_section_area_m2"],removed_ring_area)

    def test_section_area_excludes_bore_in_both_hub_assumptions(self):
        a=geometry_metrics(GeometryConfig());b=geometry_metrics(GeometryConfig(bore_diameter_mm=0))
        for k in ("open_section_area_m2","outer_gap_area_m2","total_housing_open_section_area_m2"):
            self.assertEqual(a[k],b[k])
        self.assertIn("including bore",a["section_area_definition"])


class MeshMomentTests(unittest.TestCase):
    def test_annulus_polar_moment_matches_polygon_integral(self):
        from archimedefan.geometry import _tube
        v,f=_tube(4,20,60,48)
        m=mesh_audit(v,f)
        angle=2*math.pi/48
        expected=60*48*(20**4-4**4)*math.sin(angle)*(2+math.cos(angle))/12
        self.assertAlmostEqual(m["polar_volume_moment_mm5"]/expected,1,places=12)
        np.testing.assert_allclose(m["centroid_mm"],[0,0,0],atol=1e-12)

    def test_parallel_axis_shift(self):
        from archimedefan.geometry import _tube
        v,f=_tube(4,20,60,24)
        a=mesh_audit(v,f);b=mesh_audit(v+np.array([10,-5,3]),f)
        np.testing.assert_allclose(b["centroid_mm"],[10,-5,3],atol=1e-12)
        expected=a["polar_volume_moment_mm5"]+125*a["signed_volume_mm3"]
        self.assertAlmostEqual(b["polar_volume_moment_mm5"]/expected,1,places=12)


if __name__=='__main__':unittest.main()
