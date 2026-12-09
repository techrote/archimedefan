"""Boundary-control invariants for the exploratory blade-sector runner."""
import importlib.util
from pathlib import Path
import unittest
import numpy as np

SCRIPT=Path(__file__).resolve().parents[1]/'scripts/run_openfoam_rotor.py'
SPEC=importlib.util.spec_from_file_location('rotor_runner',SCRIPT)
RUNNER=importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(RUNNER)


class RotorBoundaryTests(unittest.TestCase):
    def test_inlet_conserves_requested_flux_on_nonuniform_actual_faces(self):
        patch={'centres':np.array([[.02,0,-.32],[.06,0,-.32]]),
            'area_vectors':np.array([[0,0,-.0003],[0,0,-.0007]])}
        velocity,record=RUNNER.pipe_inlet(patch,.081,.0001)
        self.assertAlmostEqual(-np.einsum('ij,ij->',velocity,patch['area_vectors']),.0001,places=16)
        self.assertAlmostEqual(record['sector_volume_flow_m3_s'],.0001,places=16)
        np.testing.assert_array_equal(velocity[:,:2],0)
        self.assertGreater(velocity[0,2],velocity[1,2])

    def test_nonaxial_inlet_is_not_silently_used_for_axial_normalization(self):
        patch={'centres':np.array([[.02,0,-.32]]),'area_vectors':np.array([[.001,0,-.001]])}
        with self.assertRaises(ValueError):
            RUNNER.pipe_inlet(patch,.081,.0001)


if __name__=='__main__':
    unittest.main()
