"""Check the distinction between moving-surface velocity and projection."""
import importlib.util
from pathlib import Path
import tempfile
import unittest
import numpy as np

SPEC=importlib.util.spec_from_file_location('rotor_native_auditor',Path(__file__).resolve().parents[1]/'scripts/audit_openfoam_rotor_native.py')
MODULE=importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class NativeAuditTests(unittest.TestCase):
    def test_full_rotation_velocity_is_required_on_oblique_face(self):
        centre=np.array([[.05,.02,.01]])
        omega=-1.2
        full=np.array([[-omega*.02,omega*.05,0.]])
        self.assertTrue(MODULE.wall_velocity_check(centre,full,omega)['pass'])
        normal=np.array([1.,1.,1.])/np.sqrt(3)
        projected=full-np.dot(full[0],normal)*normal
        self.assertFalse(MODULE.wall_velocity_check(centre,projected,omega)['pass'])

    def test_native_component_sum_and_time_order_are_checked(self):
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/'moment.dat'
            path.write_text('# native sample\n100 (0 0 3) (0 0 1) (0 0 2)\n200 (0 0 3) (0 0 1) (0 0 2)\n')
            self.assertEqual(MODULE.native_loads(path)[-1][0],200)
            path.write_text('100 (0 0 4) (0 0 1) (0 0 2)\n')
            with self.assertRaises(ValueError):
                MODULE.native_loads(path)


if __name__=='__main__':
    unittest.main()
