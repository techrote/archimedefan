import unittest
import numpy as np
from archimedefan.geometry import _tube,mesh_audit
from archimedefan.cad import _twist_prismatic_mesh

class ConservativeTwistTests(unittest.TestCase):
    def test_untwisted_profile_volume_is_exact(self):
        v,f=_tube(0,20,60,24)
        out,faces,report=_twist_prismatic_mesh(v,f,0,8)
        self.assertTrue(mesh_audit(out,faces)["valid"])
        self.assertLess(abs(report["relative_volume_error_against_profile"]),1e-12)

    def test_opposite_handedness_has_same_volume(self):
        v,f=_tube(4,20,60,24)
        a,fa,pa=_twist_prismatic_mesh(v,f,70,32)
        b,fb,pb=_twist_prismatic_mesh(v,f,-70,32)
        self.assertAlmostEqual(mesh_audit(a,fa)["signed_volume_mm3"],mesh_audit(b,fb)["signed_volume_mm3"],places=7)
        self.assertLess(abs(pa["relative_volume_error_against_profile"]),2e-4)

    def test_volume_error_refines_quadratically(self):
        v,f=_tube(4,20,60,16)
        errors=[]
        for n in (8,16,32):
            _,_,report=_twist_prismatic_mesh(v,f,70,n)
            errors.append(abs(report["relative_volume_error_against_profile"]))
        self.assertGreater(errors[0]/errors[1],3.8)
        self.assertGreater(errors[1]/errors[2],3.8)

    def test_bore_topology_preserved(self):
        v,f=_tube(4,20,60,24)
        out,faces,_=_twist_prismatic_mesh(v,f,70,16)
        audit=mesh_audit(out,faces)
        self.assertTrue(audit["valid"])
        self.assertEqual(audit["euler_characteristic"],0)
        self.assertEqual(audit["boundary_edges"],0)

    def test_bad_axial_discretization_rejected(self):
        v,f=_tube(0,20,60,12)
        for n in (0,3,193,True,8.5):
            with self.assertRaises(ValueError):_twist_prismatic_mesh(v,f,70,n)
        with self.assertRaises(ValueError):_twist_prismatic_mesh(v,f,float("nan"),8)

if __name__=="__main__":unittest.main()
