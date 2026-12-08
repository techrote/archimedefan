"""Independent limiting cases, conservation, and convergence of gap equations."""
import json
import math
import unittest
from dataclasses import replace
import numpy as np
from archimedefan.annular_gap import AnnularGapConfig, exact_gap, solve_annular_gap, gap_convergence


class AnnularGapTests(unittest.TestCase):
    def test_second_order_flow_and_torque_on_wide_gap(self):
        c=AnnularGapConfig(inner_radius_m=.02,outer_radius_m=.05,rpm=10,delta_pressure_pa=.001)
        study=gap_convergence(c,(8,16,32,64,128))
        for row in study["rows"][-2:]:
            self.assertGreater(row["flow_observed_order"],1.95)
            self.assertLess(row["flow_observed_order"],2.05)
            self.assertGreater(row["torque_observed_order"],1.95)
            self.assertLess(row["torque_observed_order"],2.05)

    def test_narrow_gap_planar_asymptote(self):
        a,gap,L,mu,dp=.08,1e-6,.06,1.81e-5,.1
        c=AnnularGapConfig(inner_radius_m=a,outer_radius_m=a+gap,length_m=L,dynamic_viscosity_pa_s=mu,delta_pressure_pa=dp)
        q=exact_gap(c)["flow_m3_s"]
        planar=math.tau*(a+gap/2)*gap**3*dp/(12*mu*L)
        self.assertAlmostEqual(q/planar,1.,places=8)

    def test_power_force_and_torque_balances(self):
        r=solve_annular_gap(AnnularGapConfig(cells=128))
        v=r["verification"]
        for key in ("axial_force_balance_relative","axial_power_balance_relative","rotational_power_balance_relative","angular_flux_balance_relative"):
            self.assertLess(v[key],1e-9,key)
        t=r["profiles"]["torque_at_faces_nm"]
        self.assertLess((max(t)-min(t))/abs(r["inner_torque_nm"]),1e-9)

    def test_zero_driving_forces(self):
        r=solve_annular_gap(AnnularGapConfig(rpm=0,delta_pressure_pa=0))
        self.assertEqual(r["flow_m3_s"],0)
        self.assertEqual(r["inner_torque_nm"],0)
        self.assertTrue(all(v==0 for v in r["verification"].values()))
        json.dumps(r,allow_nan=False)

    def test_rigid_body_rotation_has_no_viscous_torque(self):
        r=solve_annular_gap(AnnularGapConfig(rpm=12,outer_rpm=12,delta_pressure_pa=0))
        self.assertEqual(r["inner_torque_nm"],0)
        self.assertEqual(r["rotation_dissipation_w"],0)
        self.assertLess(r["verification"]["azimuthal_profile_linf_m_s"],1e-14)

    def test_signed_reversal_and_scaling(self):
        c=AnnularGapConfig()
        base=solve_annular_gap(c)
        reverse=solve_annular_gap(replace(c,rpm=-c.rpm,delta_pressure_pa=-c.delta_pressure_pa))
        self.assertAlmostEqual(reverse["flow_m3_s"],-base["flow_m3_s"],places=14)
        self.assertAlmostEqual(reverse["inner_torque_nm"],-base["inner_torque_nm"],places=14)
        self.assertAlmostEqual(reverse["rotation_dissipation_w"],base["rotation_dissipation_w"],places=13)
        doubled=solve_annular_gap(replace(c,rpm=2*c.rpm,delta_pressure_pa=2*c.delta_pressure_pa))
        self.assertAlmostEqual(doubled["flow_m3_s"]/base["flow_m3_s"],2,places=10)
        self.assertAlmostEqual(doubled["rotation_dissipation_w"]/base["rotation_dissipation_w"],4,places=10)

    def test_density_does_not_change_laminar_velocity_at_fixed_dynamic_viscosity(self):
        c=AnnularGapConfig()
        a=solve_annular_gap(c)
        b=solve_annular_gap(replace(c,density_kg_m3=2*c.density_kg_m3))
        self.assertEqual(a["flow_m3_s"],b["flow_m3_s"])
        self.assertEqual(a["inner_torque_nm"],b["inner_torque_nm"])
        self.assertAlmostEqual(b["rotational_reynolds_inner_gap"]/a["rotational_reynolds_inner_gap"],2.)

    def test_invalid_inputs_fail_before_solver(self):
        for changes in ({"rpm":math.nan},{"cells":True},{"cells":3},{"inner_radius_m":0},
                        {"outer_radius_m":.079},{"dynamic_viscosity_pa_s":-1},{"delta_pressure_pa":math.inf}):
            with self.subTest(changes=changes):
                with self.assertRaises(ValueError):
                    solve_annular_gap(replace(AnnularGapConfig(),**changes))

    def test_wall_boundary_values(self):
        c=AnnularGapConfig(rpm=100,outer_rpm=20)
        r=solve_annular_gap(c)
        p=r["profiles"]
        self.assertEqual(p["axial_velocity_m_s"][0],0.)
        self.assertEqual(p["axial_velocity_m_s"][-1],0.)
        self.assertAlmostEqual(p["azimuthal_velocity_m_s"][0],c.inner_radius_m*c.rpm*math.tau/60)
        self.assertAlmostEqual(p["azimuthal_velocity_m_s"][-1],c.outer_radius_m*c.outer_rpm*math.tau/60)

    def test_curvature_and_narrow_gap_exact_profile(self):
        for outer in (.080001,.081,.12):
            c=AnnularGapConfig(outer_radius_m=outer,rpm=1,delta_pressure_pa=.001,cells=128)
            r=solve_annular_gap(c)
            self.assertLess(r["verification"]["flow_relative_error"],1e-4)
            self.assertLess(r["verification"]["torque_relative_error"],1e-4)
            json.dumps(r,allow_nan=False)

    def test_incompressible_warning_uses_peak_not_mean_velocity(self):
        r=solve_annular_gap(AnnularGapConfig(rpm=0,delta_pressure_pa=1100))
        self.assertLess(abs(r["mean_axial_velocity_m_s"]),.3*343)
        self.assertGreater(max(r["profiles"]["axial_velocity_m_s"]),.3*343)
        self.assertIn("incompressible_assumption_requires_review",r["flags"])


if __name__=="__main__":
    unittest.main()
