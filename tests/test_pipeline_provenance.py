"""A completed-stage list cannot certify a campaign whose code changed mid-run."""
from contextlib import ExitStack
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from archimedefan.pipeline import run_campaign


class CampaignProvenance(unittest.TestCase):
    def test_source_mutation_leaves_failure_not_success_record(self):
        task_paths = (
            "geometry_experiments.run_geometry_campaign", "geometry_sweep.run_geometry_sweep",
            "aerodynamics.run_aero_campaign", "duty_matching.duty_matching_campaign",
            "structure.structural_campaign", "measurements.measurement_demo",
            "experimental_design.experimental_design_study", "tip_coupling.tip_coupling_campaign", "figures.campaign_figures",
        )
        with tempfile.TemporaryDirectory() as temp, ExitStack() as stack:
            for name in task_paths:
                stack.enter_context(patch("archimedefan."+name, return_value={}))
            stack.enter_context(patch("archimedefan.pipeline.provenance", side_effect=[
                {"source_sha256": {"model.py": "before"}}, {"source_sha256": {"model.py": "after"}},
            ]))
            with self.assertRaisesRegex(RuntimeError, "source changed"):
                run_campaign(temp, samples=8)
            root = Path(temp)
            self.assertFalse((root / "summary.json").exists())
            self.assertEqual(json.loads((root / "failure.json").read_text())["status"], "incomplete")
            self.assertEqual(json.loads((root / "source_change.json").read_text())["changed_files"], ["model.py"])
            self.assertTrue((root / "manifest.json").exists())


if __name__ == "__main__":
    unittest.main()
