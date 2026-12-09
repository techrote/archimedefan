"""Frame-change invariants; numerical qualification is an executed solver job."""
from dataclasses import replace
import importlib.util
from pathlib import Path
import tempfile
import unittest

SCRIPT=Path(__file__).resolve().parents[1]/'scripts/run_openfoam_mrf_annulus.py'
SPEC=importlib.util.spec_from_file_location('mrf_runner',SCRIPT)
RUNNER=importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(RUNNER)


class MRFDefinitionTests(unittest.TestCase):
    def test_frame_change_preserves_physical_wall_and_forcing_fields(self):
        c=replace(RUNNER.AnnularGapConfig(),rpm=10,delta_pressure_pa=.01,length_m=.006,cells=8)
        with tempfile.TemporaryDirectory() as temp:
            zero,rotating=Path(temp)/'frame0',Path(temp)/'frame10'
            RUNNER.write_case(zero,c,64,0,forces=False)
            manifest=RUNNER.write_case(rotating,c,64,10,forces=False)
            for relative in ('0/U','0/p','constant/fvOptions','system/blockMeshDict'):
                self.assertEqual((zero/relative).read_bytes(),(rotating/relative).read_bytes())
            self.assertNotEqual((zero/'constant/MRFProperties').read_bytes(),(rotating/'constant/MRFProperties').read_bytes())
            self.assertIn('nonRotatingPatches (inner outer)',(rotating/'constant/MRFProperties').read_text())
            self.assertEqual(manifest['physical_wall_rpm'],10)
            self.assertIn('rotatingZone (8 64 4)',(rotating/'system/blockMeshDict').read_text())

    def test_physical_zero_swirl_is_outside_this_relative_error_reference(self):
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaises(ValueError):
                RUNNER.write_case(Path(temp),replace(RUNNER.AnnularGapConfig(),rpm=0,cells=8),64,10)


if __name__=='__main__':
    unittest.main()
