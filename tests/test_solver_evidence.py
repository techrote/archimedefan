"""Archived curves must originate in actual immutable solver evidence."""
import json
from pathlib import Path
import tempfile
import unittest

from archimedefan.io import native
from archimedefan.solver_evidence import archived_annular_evidence


class ArchivedSolverEvidence(unittest.TestCase):
    def test_actual_archive_keeps_eight_cases_and_saved_refinement_errors(self):
        result = native(archived_annular_evidence())
        self.assertEqual(result["status"], "archived_executed_verification")
        self.assertEqual(len(result["cases"]), 8)
        fine = next(c for c in result["cases"] if c["id"] == "narrow_n64")
        self.assertEqual(len(fine["profiles"]["radius_m"]), 64)
        self.assertAlmostEqual(fine["verification"]["flow_relative_error"], .00048623348032839075, places=14)
        self.assertNotEqual(fine["profiles"]["openfoam_axial_m_s"], fine["profiles"]["analytic_axial_m_s"])
        self.assertFalse(result["physical_rotor_validation"])
        self.assertEqual(result["independent_audit"]["status"], "independent_audit_pass")

    def test_missing_evidence_is_unavailable_not_a_synthetic_solver_run(self):
        with tempfile.TemporaryDirectory() as temp:
            result = archived_annular_evidence(temp)
        self.assertEqual(result["status"], "archived_evidence_unavailable")
        self.assertEqual(result["cases"], [])

    def test_changed_archive_is_rejected_before_reading_profiles(self):
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp) / "results/openfoam"
            directory.mkdir(parents=True)
            (directory / "annular_base_flow_evidence.zip").write_bytes(b"changed bytes")
            (directory / "execution_receipt.json").write_text(json.dumps({"raw_archive_sha256": "wrong", "raw_archive_bytes": 13}))
            with self.assertRaisesRegex(ValueError, "do not match"):
                archived_annular_evidence(temp)


if __name__ == "__main__":
    unittest.main()
