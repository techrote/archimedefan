import json
import math
from dataclasses import asdict, replace
from pathlib import Path
import tempfile
import unittest

import numpy as np
from scipy import integrate, stats

from archimedefan.experimental_design import (
    ExperimentDesignConfig, contrast_uncertainty, efficiency_and_gradient,
    experimental_design_study, gaussian_two_sided_power,
    mechanism_identifiability, paired_observation_covariance,
    plan_paired_efficiency_experiment, preregistration_template, repeat_only_paired_t_power,
)
from archimedefan.uncertainty import numerical_jacobian


class ExperimentalDesignTests(unittest.TestCase):
    def test_efficiency_gradient_matches_independent_perturbation(self):
        x = np.array([51.0, .041, .043, 1180.0])
        eta, gradient = efficiency_and_gradient(x)
        def equation(y):
            return y[0]*y[1]/(y[2]*y[3]*math.tau/60)
        jac = numerical_jacobian(equation, x, scales=np.abs(x))
        self.assertAlmostEqual(eta, equation(x), places=14)
        np.testing.assert_allclose(gradient, jac[0], rtol=1e-9)

    def test_paired_correlation_and_common_calibration_have_distinct_roles(self):
        c = ExperimentDesignConfig()
        std = [1.0, .001, .001, 5.0]
        equal = replace(c, candidate_observations=c.reference_observations,
                        repeat_covariance=paired_observation_covariance(std, std, paired_correlation=0),
                        differential_floor_standard_uncertainty=0)
        correlated = replace(equal, repeat_covariance=paired_observation_covariance(std, std, paired_correlation=.8))
        u0, u8 = contrast_uncertainty(equal), contrast_uncertainty(correlated)
        self.assertAlmostEqual(u8['paired_repeat_standard_deviation']**2,
                               .2*u0['paired_repeat_standard_deviation']**2, places=15)
        self.assertEqual(u0['shared_calibration_standard_uncertainty'], 0)
        cov = np.zeros((8, 8)); cov[0, 0] = .01**2
        gain = contrast_uncertainty(replace(c, calibration_parameter_covariance=cov.tolist(),
                                           differential_floor_standard_uncertainty=0))
        self.assertAlmostEqual(gain['shared_calibration_standard_uncertainty'], .01*.01, places=14)
        cov[:] = 0; cov[4, 4] = .2**2
        offset = contrast_uncertainty(replace(c, calibration_parameter_covariance=cov.tolist(),
                                             differential_floor_standard_uncertainty=0))
        self.assertEqual(offset['shared_calibration_standard_uncertainty'], 0)

    def test_gaussian_probability_and_minimum_block_search(self):
        for uncertainty in (.001, .03, 10):
            self.assertAlmostEqual(gaussian_two_sided_power(0, uncertainty), .05, places=14)
        u, effect, critical = .014, .02, 1.959963984540054
        independent = .5*math.erfc((critical-effect/u)/math.sqrt(2)) + .5*math.erfc((critical+effect/u)/math.sqrt(2))
        self.assertAlmostEqual(gaussian_two_sided_power(effect, u), independent, places=14)
        p = plan_paired_efficiency_experiment()
        n = p['decision']['required_independent_paired_blocks']
        comp = p['uncertainty']; sd = comp['paired_repeat_standard_deviation']; floor = comp['nonaveraging_standard_uncertainty_floor']
        self.assertGreaterEqual(gaussian_two_sided_power(.01, math.hypot(sd/math.sqrt(n), floor)), .8)
        self.assertLess(gaussian_two_sided_power(.01, math.hypot(sd/math.sqrt(n-1), floor)), .8)
        self.assertGreater(p['power_curve'][-1]['nonaveraging_standard_uncertainty'], 0)

    def test_noncentral_t_agrees_with_independent_normal_chi_square_integral(self):
        n, effect, sd = 12, .5, 1.0
        df = n-1; crit = stats.t.isf(.025, df); nc = effect*math.sqrt(n)/sd
        def integrand(v):
            threshold = crit*math.sqrt(v/df)
            return (stats.norm.sf(threshold-nc)+stats.norm.cdf(-threshold-nc))*stats.chi2.pdf(v, df)
        expected, error = integrate.quad(integrand, 0, np.inf, epsabs=2e-11, epsrel=2e-11)
        self.assertLess(error, 1e-9)
        self.assertAlmostEqual(repeat_only_paired_t_power(effect, sd, n), expected, places=10)
        self.assertAlmostEqual(repeat_only_paired_t_power(0, 1, 5), .05, places=12)
        # Regression for an extreme negative-tail CDF NaN in SciPy/Boost 1.17.
        self.assertTrue(math.isfinite(repeat_only_paired_t_power(.01, .016212869679803035, 512)))

    def test_calibration_floor_and_multiplicity_can_prevent_design_target(self):
        base = ExperimentDesignConfig()
        impossible = plan_paired_efficiency_experiment(replace(base, differential_floor_standard_uncertainty=.006))
        self.assertEqual(impossible['decision']['status'], 'nonaveraging_floor_prevents_target')
        self.assertIsNone(impossible['decision']['required_independent_paired_blocks'])
        self.assertLess(impossible['decision']['limiting_power_as_blocks_increase'], .8)
        one = plan_paired_efficiency_experiment(base)
        many = plan_paired_efficiency_experiment(replace(base, primary_contrasts=9))
        self.assertGreater(many['decision']['required_independent_paired_blocks'], one['decision']['required_independent_paired_blocks'])
        self.assertAlmostEqual(many['decision']['per_contrast_alpha_bonferroni'], .05/9)

    def test_speed_and_shaft_power_are_different_matching_contracts(self):
        c = ExperimentDesignConfig()
        candidate = list(c.candidate_observations)
        candidate[3] *= .9; candidate[2] /= .9
        changed = replace(c, candidate_observations=tuple(candidate))
        with self.assertRaisesRegex(ValueError, 'matching mode'):
            plan_paired_efficiency_experiment(changed)
        p = plan_paired_efficiency_experiment(replace(changed, matching_mode='matched_shaft_power_and_flow'))
        self.assertIn('shaft_power_w', p['matching']['quantities'])
        self.assertAlmostEqual(p['uncertainty']['candidate_efficiency'], .41, places=14)
        template = preregistration_template(p)
        self.assertEqual(p['decision']['pressure_basis'], 'static_to_static')
        self.assertFalse(p['decision']['standardized_fan_efficiency_established'])
        self.assertEqual(template['pressure_observable']['kind'], 'static_to_static')
        self.assertFalse(template['pressure_observable']['standardized_fan_efficiency_established'])
        self.assertEqual(template['comparison_mode'], 'matched_shaft_power_and_flow')
        self.assertEqual(template['primary_cell']['matching'], ['shaft_power', 'delivered_volume_flow'])
        self.assertEqual(template['secondary_cells'][0]['matching'], ['RPM', 'delivered_volume_flow'])
        speed_template = preregistration_template(plan_paired_efficiency_experiment(c))
        self.assertEqual(speed_template['primary_cell']['matching'], ['RPM', 'delivered_volume_flow'])
        self.assertEqual(speed_template['secondary_cells'][0]['matching'], ['shaft_power', 'delivered_volume_flow'])

    def test_invalid_and_nonlinear_planning_inputs_are_refused(self):
        c = ExperimentDesignConfig()
        for changes in ({'target_power': .01}, {'minimum_detectable_efficiency_difference': 0},
                        {'maximum_blocks': True}, {'differential_floor_standard_uncertainty': -1},
                        {'primary_contrasts': 1.5}, {'matching_relative_tolerance': float('nan')}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                plan_paired_efficiency_experiment(replace(c, **changes))
        bad_cov = np.eye(8); bad_cov[0, 1] = bad_cov[1, 0] = 2
        with self.assertRaises(ValueError):
            plan_paired_efficiency_experiment(replace(c, repeat_covariance=bad_cov.tolist()))
        large_torque_sd = np.array(c.repeat_covariance); large_torque_sd[2, 2] = .02**2
        with self.assertRaisesRegex(ValueError, 'nonlinear'):
            plan_paired_efficiency_experiment(replace(c, repeat_covariance=large_torque_sd.tolist()))

    def test_repetition_does_not_fix_mechanism_nonidentifiability(self):
        s = np.array([.7, .9, 1.1, 1.3]); x = np.column_stack([s**3, -(s*s)**1.5])
        deficient = mechanism_identifiability(x)
        self.assertEqual(deficient['rank'], 1)
        self.assertIsNone(deficient['parameter_covariance_if_model_correct'])
        self.assertEqual(mechanism_identifiability(np.tile(x, (10, 1)))['rank'], 1)
        full = np.column_stack([np.ones(4), -np.array([.4, .7, 1.0, 1.4])**1.5])
        once, twice = mechanism_identifiability(full), mechanism_identifiability(np.tile(full, (2, 1)))
        self.assertEqual(once['rank'], 2)
        np.testing.assert_allclose(twice['parameter_covariance_if_model_correct'],
                                   .5*np.array(once['parameter_covariance_if_model_correct']), rtol=1e-12)

    def test_executed_study_and_preregistration_are_reproducible(self):
        with tempfile.TemporaryDirectory() as tmp:
            a = experimental_design_study(Path(tmp)/'a', monte_carlo_samples=2048, make_figures=False)
            b = experimental_design_study(Path(tmp)/'b', monte_carlo_samples=2048, make_figures=False)
            self.assertEqual(a, b)
            self.assertEqual(len(a['scenarios']), 27)
            self.assertEqual(len(a['monte_carlo_verification']['rows']), 8)
            self.assertEqual(a['mechanism_identifiability']['affinity_like_speed_sweep']['rank'], 1)
            self.assertEqual(a['mechanism_identifiability']['laminar_couette_poiseuille_speed_sweep']['rank'], 2)
            self.assertTrue(all(abs(r['discrepancy_in_monte_carlo_standard_errors']) < 6
                                for r in a['monte_carlo_verification']['rows']))
            pre = a['preregistration_template']
            self.assertIsNone(pre['physical_setpoints'])
            orders = pre['randomization']['within_block_order']
            self.assertLessEqual(abs(orders.count('AB')-orders.count('BA')), 1)
            self.assertEqual(json.loads((Path(tmp)/'a'/'design_study.json').read_text()), a)
            # JSON inputs work without tuple-specific behaviour.
            p = plan_paired_efficiency_experiment(ExperimentDesignConfig(**json.loads(json.dumps(asdict(ExperimentDesignConfig())))))
            self.assertEqual(p['decision']['required_independent_paired_blocks'], 31)


if __name__ == '__main__':
    unittest.main()
