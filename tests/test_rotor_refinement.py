"""Manufactured periodic image/rotation and target-boundary preservation checks."""
import importlib.util
from pathlib import Path
import tempfile
import unittest
import numpy as np

SPEC = importlib.util.spec_from_file_location('rotor_refinement', Path(__file__).resolve().parents[1] / 'scripts/run_openfoam_rotor_refinement.py')
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class RefinementGuessTests(unittest.TestCase):
    def test_rotational_images_rotate_absolute_vector_not_pressure(self):
        c = np.array([[.07, 0., .02], [.03, 0., -.1]])
        u = np.array([[0., .14, .03], [0., .06, .04]])
        p = np.array([3., -1.])
        target = np.concatenate([MODULE.rotate_z(c, np.pi / 3), MODULE.rotate_z(c, -np.pi / 3)])
        actual_u, actual_p, info = MODULE.periodic_nearest_guess(c, u, p, target, 60.)
        expected_u = np.concatenate([MODULE.rotate_z(u, np.pi / 3), MODULE.rotate_z(u, -np.pi / 3)])
        np.testing.assert_allclose(actual_u, expected_u, atol=1e-15)
        np.testing.assert_allclose(actual_p, np.tile(p, 2))
        self.assertEqual(info['selected_image_counts'], [2, 0, 2])
        self.assertFalse(info['conservative_transfer'])

    def test_boundary_text_is_preserved_for_uniform_and_list_internal_fields(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'U'
            boundary = '\nboundaryField\n{ inlet { type fixedValue; value uniform (1 2 3); } }\n'
            path.write_text('dimensions [0 1 -1 0 0 0 0];\ninternalField uniform (0 0 0);' + boundary)
            MODULE.replace_internal_field(path, np.array([[4., 5., 6.], [7., 8., 9.]]), True)
            self.assertTrue(path.read_text().endswith(boundary))
            MODULE.replace_internal_field(path, np.array([[1., 2., 3.]]), True)
            self.assertTrue(path.read_text().endswith(boundary))
            self.assertIn('1\n(\n(1 2 3)', path.read_text())

    def test_nonfinite_guess_is_rejected(self):
        with self.assertRaises(ValueError):
            MODULE.periodic_nearest_guess([[1., 0., 0.]], [[0., np.nan, 0.]], [0.], [[1., 0., 0.]], 60.)


if __name__ == '__main__':
    unittest.main()
