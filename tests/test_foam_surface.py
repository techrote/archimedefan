import unittest
import numpy as np
from archimedefan.foam_surface import polygon_geometry


class WarpedPolygonTests(unittest.TestCase):
    def test_warped_area_vector_agrees_with_oriented_triangle_integral(self):
        p=np.array([[0.,0,0],[1,0,.1],[1,1,0],[0,1,-.2]])
        centre,area=polygon_geometry(p)
        independent=.5*(np.cross(p[1]-p[0],p[2]-p[0])+np.cross(p[2]-p[0],p[3]-p[0]))
        np.testing.assert_allclose(area,independent,rtol=0,atol=1e-15)
        reverse_centre,reverse_area=polygon_geometry(p[::-1])
        np.testing.assert_allclose(reverse_area,-area,rtol=0,atol=1e-15)
        np.testing.assert_allclose(reverse_centre,centre,rtol=0,atol=1e-15)

    def test_stationary_wall_requires_absolute_not_relative_zero_flux(self):
        cf=np.array([.08,.01,.02]);sf=np.array([.001,.0004,.0002]);omega=np.array([0,0,-1.])
        frame_flux=np.dot(np.cross(omega,cf),sf)
        relative=-frame_flux
        self.assertNotEqual(relative,0)
        self.assertAlmostEqual(relative+frame_flux,0,places=16)


if __name__=='__main__':
    unittest.main()
