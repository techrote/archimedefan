import importlib.util
from pathlib import Path
import unittest

SPEC=importlib.util.spec_from_file_location('rotor_axial_partition',Path(__file__).resolve().parents[1]/'scripts/reduce_rotor_axial_partition.py')
MODULE=importlib.util.module_from_spec(SPEC);SPEC.loader.exec_module(MODULE)


class PlaneBinsTests(unittest.TestCase):
    def test_a_face_crossing_a_material_ring_is_not_silently_binned(self):
        bins=[('inside',.02,.078),('outer',.078,.081)]
        self.assertEqual(MODULE.classify_vertex_ring([.04,.078,.078,.04],bins,1e-10),'inside')
        self.assertEqual(MODULE.classify_vertex_ring([.078,.081,.081,.078],bins,1e-10),'outer')
        self.assertIsNone(MODULE.classify_vertex_ring([.077,.079,.079,.077],bins,1e-10))


if __name__=='__main__':
    unittest.main()
