"""Infrastructure regressions that do not claim a solver was executed."""
from __future__ import annotations

import importlib.util
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "run_openfoam_annulus.py"
SPEC = importlib.util.spec_from_file_location("openfoam_runner", SCRIPT)
RUNNER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(RUNNER)


class OpenFOAMEnvironmentTests(unittest.TestCase):
    @unittest.skipUnless(os.name=="posix", "POSIX OpenFOAM environment setup")
    def test_sourced_script_receives_no_accidental_filename_argument(self):
        with tempfile.TemporaryDirectory() as temp:
            candidate=Path(temp)/"openfoam path with spaces.sh"
            candidate.write_text('if [ "$#" -ne 0 ]; then return 43; fi\n'
                                 'export ARCHIMEDEFAN_FOAM_FIXTURE="configured"\n')
            env=RUNNER.source_openfoam_environment(candidate)
            self.assertEqual(env.get("ARCHIMEDEFAN_FOAM_FIXTURE"),"configured")

    def test_binaries_alone_are_not_a_configured_environment(self):
        with patch.object(RUNNER.shutil, "which", return_value="/usr/bin/foam"):
            self.assertFalse(RUNNER.openfoam_environment_ready({"PATH": "/usr/bin"}))

    def test_project_directory_or_explicit_etc_file_is_required(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "etc").mkdir()
            env = {"PATH": "/usr/bin", "WM_PROJECT_DIR": str(root)}
            with patch.object(RUNNER.shutil, "which", return_value="/usr/bin/foam"):
                self.assertFalse(RUNNER.openfoam_environment_ready(env))
                (root / "etc" / "controlDict").write_text("// fixture\n")
                self.assertTrue(RUNNER.openfoam_environment_ready(env))
                self.assertTrue(RUNNER.openfoam_environment_ready(
                    {"PATH": "/usr/bin", "FOAM_ETC": str(root / "etc")}))
            with patch.object(RUNNER.shutil, "which", return_value=None):
                self.assertFalse(RUNNER.openfoam_environment_ready(env))


if __name__ == "__main__":
    unittest.main()
