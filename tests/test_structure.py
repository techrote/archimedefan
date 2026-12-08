"""Independent analytical/scaling checks for ideal elasticity; no safety tests."""
from dataclasses import replace
import json
import math
import unittest

import numpy as np

from archimedefan.structure import (
    AnnulusConfig, exact_rotating_annulus, rotor_kinematics,
    solve_rotating_annulus, thin_ring_screening, validate_annulus,
)


class StructuralVerification(unittest.TestCase):
    def test_classical_plane_stress_annulus_formula(self):
        c = AnnulusConfig(inner_radius_m=.02, axial_length_m=.005)
        r = np.linspace(c.inner_radius_m, c.outer_radius_m, 25)
        result = exact_rotating_annulus(c, r)
        a, b, nu = c.inner_radius_m, c.outer_radius_m, c.poisson_ratio
        rho_omega2 = c.density_kg_m3 * (c.rpm * math.tau / 60)**2
        expected_radial = rho_omega2*(3+nu)/8*(a*a+b*b-r*r-a*a*b*b/(r*r))
        expected_hoop = rho_omega2/8*((3+nu)*(a*a+b*b+a*a*b*b/(r*r))-(1+3*nu)*r*r)
        np.testing.assert_allclose(result['radial_stress_pa'], expected_radial, atol=1e-9)
        np.testing.assert_allclose(result['hoop_stress_pa'], expected_hoop, atol=1e-9)
        np.testing.assert_allclose(result['displacement_m'], r/c.young_modulus_pa*(expected_hoop-nu*expected_radial), rtol=1e-13)

    def test_solid_disc_centre_is_regular(self):
        c = AnnulusConfig(inner_radius_m=0, axial_length_m=.005)
        exact = exact_rotating_annulus(c, [0, c.outer_radius_m])
        expected = (3+c.poisson_ratio)/8*c.density_kg_m3*(c.rpm*math.tau/60)**2*c.outer_radius_m**2
        self.assertEqual(exact['displacement_m'][0], 0)
        self.assertAlmostEqual(exact['hoop_stress_pa'][0], expected, places=7)
        self.assertAlmostEqual(exact['radial_stress_pa'][0], expected, places=7)
        self.assertAlmostEqual(exact['radial_stress_pa'][-1], 0, places=7)

    def test_finite_element_converges_second_order(self):
        for constraint in ['plane_stress', 'plane_strain']:
            for radius in [0, .02, .078]:
                with self.subTest(constraint=constraint, radius=radius):
                    c = AnnulusConfig(inner_radius_m=radius, constraint=constraint)
                    coarse = solve_rotating_annulus(c, 16)
                    fine = solve_rotating_annulus(c, 32)
                    ec = coarse['verification']['displacement_normalized_rms_error']
                    ef = fine['verification']['displacement_normalized_rms_error']
                    self.assertGreater(ec/ef, 3.5)
                    self.assertLess(fine['verification']['linear_system_relative_residual'], 1e-7)
                    self.assertLess(fine['verification']['energy_identity_relative_residual'], 1e-7)

    def test_speed_and_density_scaling(self):
        c = AnnulusConfig(inner_radius_m=.02)
        base = solve_rotating_annulus(c, 32)
        speed = solve_rotating_annulus(replace(c, rpm=2*c.rpm), 32)
        density = solve_rotating_annulus(replace(c, density_kg_m3=2*c.density_kg_m3), 32)
        np.testing.assert_allclose(speed['hoop_stress_pa'], np.array(base['hoop_stress_pa'])*4, rtol=1e-11)
        np.testing.assert_allclose(speed['displacement_m'], np.array(base['displacement_m'])*4, rtol=1e-11)
        self.assertAlmostEqual(speed['rotational_energy_j']/base['rotational_energy_j'],4)
        np.testing.assert_allclose(density['hoop_stress_pa'], np.array(base['hoop_stress_pa'])*2, rtol=1e-11)

    def test_modulus_changes_displacement_not_free_stress(self):
        c = AnnulusConfig(inner_radius_m=.02)
        base = solve_rotating_annulus(c, 32)
        stiff = solve_rotating_annulus(replace(c, young_modulus_pa=2*c.young_modulus_pa), 32)
        np.testing.assert_allclose(stiff['hoop_stress_pa'], base['hoop_stress_pa'], rtol=1e-10)
        np.testing.assert_allclose(stiff['displacement_m'], np.array(base['displacement_m'])/2, rtol=1e-10)

    def test_axial_length_changes_mass_not_radial_field(self):
        c = AnnulusConfig(inner_radius_m=.02)
        base = solve_rotating_annulus(c, 16)
        long = solve_rotating_annulus(replace(c, axial_length_m=3*c.axial_length_m), 16)
        np.testing.assert_allclose(base['hoop_stress_pa'], long['hoop_stress_pa'], rtol=1e-10)
        self.assertAlmostEqual(long['mass_kg']/base['mass_kg'], 3)
        self.assertAlmostEqual(long['strain_energy_j']/base['strain_energy_j'], 3)

    def test_annulus_thin_limit_matches_ring(self):
        c = AnnulusConfig(inner_radius_m=.07999, outer_radius_m=.08)
        exact = exact_rotating_annulus(c, [c.inner_radius_m,c.outer_radius_m])
        ring = thin_ring_screening(radius_m=.079995, rpm=c.rpm, density_kg_m3=c.density_kg_m3)
        self.assertLess(abs(exact['hoop_stress_pa'][0]/ring['hoop_stress_pa']-1), 0.0002)

    def test_rest_has_zero_stress_and_energy(self):
        result = solve_rotating_annulus(AnnulusConfig(rpm=0), 16)
        self.assertEqual(result['rotational_energy_j'], 0)
        self.assertEqual(result['strain_energy_j'], 0)
        self.assertTrue(all(x == 0 for x in result['hoop_stress_pa']))
        json.dumps(result, allow_nan=False)

    def test_rigid_kinematics_independent_of_elastic_model(self):
        result = rotor_kinematics(.1, .0005, 60, .0001)
        self.assertAlmostEqual(result['rotational_energy_j'], .5*.0005*math.tau**2)
        self.assertAlmostEqual(result['synchronous_unbalance_force_n'], .1*.0001*math.tau**2)

    def test_invalid_inputs_rejected(self):
        for changes in [dict(inner_radius_m=.081), dict(inner_radius_m=-.01),
                        dict(density_kg_m3=0), dict(young_modulus_pa=-1),
                        dict(poisson_ratio=.5), dict(poisson_ratio=-1),
                        dict(rpm=-1), dict(rpm=float('nan')), dict(rpm=float('inf')),
                        dict(constraint='anisotropic'), dict(rpm=True)]:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                validate_annulus(replace(AnnulusConfig(), **changes))
        for elements in [1, 2.5, True, 20000]:
            with self.assertRaises(ValueError):
                solve_rotating_annulus(AnnulusConfig(), elements)
        with self.assertRaises(ValueError):
            exact_rotating_annulus(AnnulusConfig(), [.02])


if __name__ == '__main__':
    unittest.main()
