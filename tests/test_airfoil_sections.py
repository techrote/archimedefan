import math
from pathlib import Path
import tempfile
import unittest

import numpy as np

from archimedefan.airfoil_sections import (
    completed_viscous_iterations, joukowski_coordinates, joukowski_lift,
    joukowski_pressure, planar_section, pressure_force, read_polar,
)


class SectionVerification(unittest.TestCase):
    def test_fractional_transition_indices_detect_an_interleaved_output_header(self):
        from archimedefan.airfoil_sections import transition_geometry_check
        xy=np.array([[1,0],[.5,.05],[0,0],[.5,-.05],[1,0]])
        correct={"Top_Xtr":.9,"Bot_Xtr":.9,"Top_Itr":1.2,"Bot_Itr":4.8}
        self.assertEqual(transition_geometry_check(correct,xy)["status"],"pass")
        wrong={"Top_Xtr":.9,"Bot_Xtr":1.2,"Top_Itr":.9,"Bot_Itr":4.8}
        self.assertEqual(transition_geometry_check(wrong,xy)["status"],"fail")
        # Finite, individually in-range columns can still disagree geometrically.
        inconsistent={**correct,"Top_Xtr":.5}
        self.assertEqual(transition_geometry_check(inconsistent,xy)["status"],"fail")

    def test_cad_generating_sections_preserve_blunt_edges_and_symmetry(self):
        for name, te, chord in [("cad_root",.04,20),("cad_mid",.8/24,24),("cad_tip",.8/28,28)]:
            xy, meta = planar_section(name)
            self.assertAlmostEqual(xy[0,1]-xy[-1,1],te,places=14)
            np.testing.assert_allclose(xy[:,0],xy[::-1,0],atol=1e-15)
            np.testing.assert_allclose(xy[:,1],-xy[::-1,1],atol=1e-15)
            self.assertEqual(meta["chord_mm"],chord)
        _, reference = planar_section("naca0012")
        self.assertAlmostEqual(reference["trailing_edge_over_chord"],.00252,places=12)

    def test_exact_pressure_independently_recovers_lift_and_zero_drag(self):
        for angle in (-4.,0.,4.):
            xy, _ = joukowski_coordinates(points=8001)
            p = joukowski_pressure(xy,angle)
            force = pressure_force(xy,p["cp"],angle)
            self.assertLess(abs(force["cl"]-joukowski_lift(angle)),2e-7)
            self.assertLess(abs(force["cd_pressure"]),2e-7)
            self.assertLess(p["maximum_generating_circle_mismatch"],2e-14)

    def test_te_limit_is_finite_and_lift_is_odd(self):
        p = joukowski_pressure([[1.,0.]],4.)["cp"][0]
        self.assertAlmostEqual(p,1-math.cos(math.radians(4))**2/1.1**2)
        self.assertAlmostEqual(joukowski_lift(4),-joukowski_lift(-4))

    def test_parser_does_not_turn_missing_or_nonfinite_rows_into_results(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/"polar.dat"
            self.assertEqual(read_polar(path)["status"],"missing")
            path.write_text(" alpha CL CD\n ----- --- ---\n 2 .2 .01\n 4 NaN .02\n 6 **** .03\n")
            parsed = read_polar(path)
            self.assertEqual(parsed["rows"],[{"alpha":2.,"CL":.2,"CD":.01}])
            self.assertEqual(len(parsed["rejected_lines"]),2)

    def test_only_saved_viscous_points_receive_a_residual(self):
        text = "1 rms: .1E-05\na = 2.000 CL = .2\nPoint added to stored polar 1\n2 rms: .5E+00\na = 4.000 CL = .4\nVISCAL: Convergence failed\n"
        self.assertEqual(completed_viscous_iterations(text),[{"alpha":2.,"final_rms":1e-6}])

    def test_applied_reynolds_and_transition_are_read_from_actual_header(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/"polar.dat"
            path.write_text(" Mach = 0.000 Re = 0.020 e 6 Ncrit = 1.000 1.000\n alpha CL CD\n ----- --- ---\n 0 0 .02\n")
            applied=read_polar(path)["applied_conditions"]
            self.assertEqual(applied["reynolds"],20000)
            self.assertEqual(applied["ncrit"],[1.,1.])
            self.assertEqual(applied["reynolds_header_rounding_half_unit"],500)


if __name__ == "__main__":
    unittest.main()
