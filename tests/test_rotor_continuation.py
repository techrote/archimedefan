"""The explicit one-off extension must not change numerical/physical controls."""
import importlib.util
from pathlib import Path
import unittest

SPEC=importlib.util.spec_from_file_location('rotor_continuation',Path(__file__).resolve().parents[1]/'scripts/resume_openfoam_rotor.py')
MODULE=importlib.util.module_from_spec(SPEC);SPEC.loader.exec_module(MODULE)


class ContinuationTests(unittest.TestCase):
    def test_only_declared_start_and_end_values_change(self):
        original='application simpleFoam;\nstartFrom startTime;\nstartTime 0;\nendTime 2000;\nwriteInterval 100;\npurgeWrite 2;\nfunctions { rotorForces { writeInterval 100; } }\n'
        changed,old=MODULE.continuation_control(original)
        self.assertEqual(changed,original.replace('startTime 0;','startTime 2000;').replace('endTime 2000;','endTime 3000;'))
        self.assertEqual(old['endTime'],'2000')

    def test_no_automatic_second_extension(self):
        with self.assertRaises(ValueError):
            MODULE.continuation_control('startFrom startTime;\nstartTime 2000;\nendTime 3000;\n')


if __name__=='__main__':
    unittest.main()
