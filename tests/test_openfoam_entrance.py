"""Finite-entry boundary/provenance invariants; these do not run CFD."""
from dataclasses import replace
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

SCRIPT=Path(__file__).resolve().parents[1]/'scripts/run_openfoam_entrance.py'
SPEC=importlib.util.spec_from_file_location('entry_runner',SCRIPT)
RUNNER=importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(RUNNER)


class FiniteEntryGenerationTests(unittest.TestCase):
    def test_pressure_boundaries_replace_periodic_forcing(self):
        config=replace(RUNNER.AnnularGapConfig(),rpm=30,delta_pressure_pa=.05,length_m=.005,cells=8)
        with tempfile.TemporaryDirectory() as temp:
            case=Path(temp)
            manifest=RUNNER.write_entry_case(case,config,8,iterations=1000)
            velocity=(case/'0/U').read_text()
            pressure=(case/'0/p').read_text()
            mesh=(case/'system/blockMeshDict').read_text()
            options=(case/'constant/fvOptions').read_text()
            self.assertIn('pressureInletUniformVelocity',velocity)
            self.assertNotIn('cyclic',velocity+pressure+mesh)
            self.assertNotIn('injectionRateSuSp',options)
            self.assertIn('value uniform 0.04166666666666667',pressure)
            self.assertFalse(manifest['boundary_conditions']['body_force'])
            self.assertEqual(manifest['radial_cells']*manifest['axial_cells'],384)
            self.assertIn('convergence_criteria',manifest)
            self.assertTrue(all(len(value)==64 for value in manifest['inputs_sha256'].values()))

    def test_nonphysical_or_unknown_entry_parameters_are_rejected(self):
        original=json.loads((SCRIPT.parents[1]/'configs/openfoam_entrance.json').read_text())
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'config.json'
            for updates in ({'gap_m':0},{'rpm':[float('nan')]},{'length_over_gap':[1]},
                            {'pressure_gradient_scale_pa_m':[-1]},{'unexpected':1}):
                with self.subTest(updates=updates):
                    path.write_text(json.dumps({**original,**updates}))
                    with self.assertRaises(ValueError):
                        RUNNER.scenario_configs(path)

    def test_two_chambers_have_explicit_stationary_shoulders_and_mesh_dependent_inlet(self):
        config=replace(RUNNER.AnnularGapConfig(),rpm=10,delta_pressure_pa=.05,length_m=.005,cells=8)
        with tempfile.TemporaryDirectory() as temp:
            case=Path(temp)
            manifest=RUNNER.write_entry_case(case,config,8,inlet_geometry='annular_chamber')
            self.assertEqual(manifest['mesh_cells'],26*8*8)
            self.assertAlmostEqual(manifest['upstream_chamber']['outer_radius_m'],.085)
            self.assertAlmostEqual(manifest['downstream_chamber']['length_m'],.01)
            self.assertNotIn('pressureInletUniformVelocity',(case/'0/U').read_text())
            self.assertIn('lip { type fixedValue',(case/'0/U').read_text())
            self.assertEqual(manifest['input_preparation_state'],'generated_before_actual_mesh_initialization')
            self.assertFalse(manifest['boundary_conditions']['body_force'])

    def test_default_cases_preserve_pressure_gradient_and_length_relation(self):
        cases=RUNNER.scenario_configs(SCRIPT.parents[1]/'configs/openfoam_entrance.json')
        self.assertEqual(len(cases),12)
        for name,config in cases.items():
            self.assertGreater(config.delta_pressure_pa,0)
            self.assertEqual(config.outer_rpm,0)
            self.assertAlmostEqual(config.outer_radius_m-config.inner_radius_m,.001)


if __name__=='__main__':
    unittest.main()
