"""Verify a dimensionless free-coupling counterexample, not rotor modes."""
from dataclasses import replace
import json
import math
from pathlib import Path
import tempfile
import unittest

import numpy as np

from archimedefan.tip_coupling import TipCouplingConfig, solve_tip_coupling, tip_coupling_campaign


class TipCouplingTests(unittest.TestCase):
    def test_translation_and_two_rigid_tilts_are_not_grounded(self):
        result = solve_tip_coupling()
        theta = np.asarray(result["angles_rad"])
        projection = np.asarray(result["coupling_projection"])
        stiffness = np.asarray(result["dimensionless_stiffness"])
        for pattern in (np.ones(len(theta)), np.sin(theta), np.cos(theta)):
            np.testing.assert_allclose(projection @ pattern, 0, atol=2e-15)
            np.testing.assert_allclose(stiffness @ pattern, pattern, atol=4e-15)
            self.assertAlmostEqual(float(pattern @ projection @ pattern), 0, places=14)

    def test_mass_only_scaling_and_closed_form_eigenvalue_multiplicities(self):
        for count in (4, 6, 9):
            with self.subTest(count=count):
                mass_only = solve_tip_coupling(TipCouplingConfig(count, 0, 3))
                np.testing.assert_allclose(mass_only["normalized_omega"], .5, rtol=1e-13)
                coupled = solve_tip_coupling(TipCouplingConfig(count, 3, .5))
                expected = [math.sqrt(1/1.5)]*3+[math.sqrt(4/1.5)]*(count-3)
                np.testing.assert_allclose(coupled["normalized_omega"], expected, rtol=1e-13)
                self.assertLess(coupled["verification"]["generalized_eigen_relative_residual"], 2e-14)
                self.assertLess(coupled["verification"]["mass_orthonormality_residual"], 2e-14)

    def test_nonnegative_energy_from_independent_best_fit_plane(self):
        result = solve_tip_coupling()
        theta = np.asarray(result["angles_rad"]); n = len(theta)
        p = np.asarray(result["coupling_projection"])
        q = np.array([1., -2., 4., -.5, .7, 3.])
        # Analytic Fourier coefficients, independent of the implementation's QR.
        mean = np.mean(q)
        cosine = 2*np.dot(q, np.cos(theta))/n
        sine = 2*np.dot(q, np.sin(theta))/n
        departure = q-(mean+cosine*np.cos(theta)+sine*np.sin(theta))
        self.assertGreater(float(q @ p @ q), 0)
        self.assertAlmostEqual(float(q @ p @ q), float(departure @ departure), places=13)
        shift = np.roll(np.eye(n), 1, axis=0)
        np.testing.assert_allclose(shift @ p @ shift.T, p, atol=8e-16)
        np.testing.assert_allclose(np.asarray(result["free_band_motion_basis"]).T @ (p @ q), 0, atol=5e-15)

    def test_static_responses_and_load_redistribution_match_closed_form(self):
        for kappa in (0., 1., 4., 1000.):
            result = solve_tip_coupling(TipCouplingConfig(coupling_ratio=kappa, added_mass_ratio=100.))
            static = result["static_responses"]
            # Forward error scales with cond(K)=1+kappa; this is a numerical
            # tolerance, not a physical modelling uncertainty.
            tolerance = 50*np.finfo(float).eps*(1+kappa)
            np.testing.assert_allclose(static["uniform"]["normalized_displacement"], 1, rtol=tolerance)
            self.assertAlmostEqual(static["differential_cosine_order_2"]["force_direction_compliance_ratio_to_uncoupled"],
                                   1/(1+kappa), places=13)
            # Six coordinates: rigid-plane projection has diagonal 3/6.
            self.assertAlmostEqual(static["single_tip"]["loaded_tip_displacement_ratio"],
                                   .5+.5/(1+kappa), places=12)
            self.assertLess(abs(static["single_tip"]["displacement_sum"]-1), tolerance)

    def test_added_stiffness_does_not_imply_all_frequencies_increase(self):
        weak = solve_tip_coupling(TipCouplingConfig(coupling_ratio=.25, added_mass_ratio=1))
        self.assertTrue(all(value < 1 for value in weak["normalized_omega"]))
        self.assertAlmostEqual(weak["closed_form"]["differential_load_compliance_ratio"], .8)
        stronger = solve_tip_coupling()
        self.assertEqual(sum(value < 1 for value in stronger["normalized_omega"]), 3)
        self.assertEqual(sum(value > 1 for value in stronger["normalized_omega"]), 3)
        self.assertNotIn("frequency_hz", stronger)
        self.assertIn("not Hz", stronger["normalization"]["omega_reference"])

    def test_input_contract_and_executed_grid_provenance(self):
        for config in (TipCouplingConfig(blade_count=True), TipCouplingConfig(blade_count=3),
                       TipCouplingConfig(coupling_ratio=-1), TipCouplingConfig(added_mass_ratio=-.1),
                       TipCouplingConfig(coupling_ratio=float("nan")), TipCouplingConfig(added_mass_ratio=True)):
            with self.subTest(config=config), self.assertRaises(ValueError):
                solve_tip_coupling(config)
        with tempfile.TemporaryDirectory() as tmp:
            report = tip_coupling_campaign(tmp, make_figures=False)
            self.assertEqual(len(report["scenarios"]), 20)
            self.assertEqual(report["design_grid"]["blade_count"], 6)
            self.assertFalse(report["physical_modal_model_identified"])
            self.assertFalse(report["physical_rotor_qualification"])
            self.assertEqual(json.loads((Path(tmp)/"coupling_study.json").read_text()), report)
            self.assertLess(report["maximum_verification_residuals"]["eigenvalues_max_relative_error_vs_closed_form"], 1e-13)


if __name__ == "__main__":
    unittest.main()
