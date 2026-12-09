"""The fixed blade card must preserve actual values, integrity and scope."""
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from archimedefan import solver_evidence as evidence
from archimedefan.io import source_root
from archimedefan.laboratory import dispatch
from archimedefan.webserver import LaboratoryServer


def copy_fixture(root):
    original = source_root()
    index = json.loads((original/evidence.PILOT_INDEX_PATH).read_text())
    paths = [evidence.PILOT_INDEX_PATH, index["qualification"]["path"]]
    paths += [descriptor["path"] for case in index["cases"] for descriptor in case["files"].values()]
    for relative in paths:
        target = root/relative; target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(original/relative, target)
    return index


def replace_indexed_audit(root, index, edit):
    """Exercise schema/cross-link checks after a deliberately re-pinned fixture."""
    descriptor = index["cases"][0]["files"]["native_audit"]
    target = root/descriptor["path"]
    record = json.loads(target.read_text()); edit(record)
    data = (json.dumps(record, indent=2)+"\n").encode()
    target.write_bytes(data)
    descriptor.update(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
    data = (json.dumps(index, indent=2)+"\n").encode()
    (root/evidence.PILOT_INDEX_PATH).write_bytes(data)
    return hashlib.sha256(data).hexdigest()


class FixedBladePilotEvidence(unittest.TestCase):
    def test_actual_pair_retains_signed_observables_and_false_qualifications(self):
        report = evidence.archived_blade_pilot_evidence()
        self.assertEqual(report["status"], "archived_executed_blade_pilot")
        self.assertTrue(report["fixed_inputs"])
        self.assertFalse(report["editable_geometry_applied"])
        self.assertFalse(report["efficiency_reported"])
        rows = report["cases"]
        self.assertEqual([row["id"] for row in rows], ["banded", "same_blade_free_tip"])
        for row in rows:
            self.assertEqual(row["conditions"]["rpm_magnitude"], 10)
            self.assertEqual(row["conditions"]["full_housing_delivered_flow_m3_s"], .0006)
            self.assertTrue(row["qualification"]["native_audit_pass"])
            self.assertFalse(row["qualification"]["spatial_solution_qualified"])
            self.assertFalse(row["qualification"]["physical_fan_validated"])
            self.assertFalse(row["qualification"]["physical_rotor_qualified"])
            self.assertEqual(row["observables"]["terminal_static_to_static_pressure_rise_pa"],
                             row["records"]["flow_reduction"]["terminal_fluxes"]["static_to_static_pressure_rise_pa"])
            self.assertLess(row["observables"]["terminal_static_to_static_pressure_rise_pa"], 0)
        self.assertAlmostEqual(rows[0]["observables"]["signed_shaft_input_power_w"], 4.60171161185837e-6, places=17)
        self.assertAlmostEqual(rows[1]["observables"]["signed_shaft_input_power_w"], 1.1191515170658805e-6, places=17)
        self.assertIn("duct losses", report["pressure_scope"])
        json.dumps(report, allow_nan=False)

    def test_missing_installation_returns_no_fabricated_values(self):
        with tempfile.TemporaryDirectory() as temp:
            report = evidence.archived_blade_pilot_evidence(temp)
        self.assertEqual(report["status"], "archived_evidence_unavailable")
        self.assertEqual(report["cases"], [])

    def test_tampered_index_cannot_select_new_results(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); copy_fixture(root)
            path = root/evidence.PILOT_INDEX_PATH
            path.write_bytes(path.read_bytes().replace(b'"Banded"', b'"Altered"'))
            with self.assertRaisesRegex(ValueError, "index hash differs"):
                evidence.archived_blade_pilot_evidence(root)

    def test_same_length_tampered_evidence_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); index = copy_fixture(root)
            path = root/index["cases"][0]["files"]["flow_reduction"]["path"]
            data = path.read_bytes(); changed = data.replace(b"0.002249570", b"0.002249670", 1)
            self.assertNotEqual(data, changed); self.assertEqual(len(data), len(changed)); path.write_bytes(changed)
            with self.assertRaisesRegex(ValueError, "evidence hash differs"):
                evidence.archived_blade_pilot_evidence(root)

    def test_partial_installation_is_explicitly_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); index = copy_fixture(root)
            (root/index["cases"][1]["files"]["native_audit"]["path"]).unlink()
            with self.assertRaisesRegex(ValueError, "missing"):
                evidence.archived_blade_pilot_evidence(root)

    def test_nonnumeric_output_is_rejected_even_under_an_updated_fixture_index(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); index = copy_fixture(root)
            digest = replace_indexed_audit(root, index, lambda r: r["native_loads"].update(signed_shaft_input_power_w="4.6e-6"))
            with patch.object(evidence, "PILOT_INDEX_SHA256", digest), self.assertRaisesRegex(ValueError, "invalid numeric"):
                evidence.archived_blade_pilot_evidence(root)

    def test_cross_case_reduction_link_and_scope_are_not_accepted_as_verified(self):
        for edit, message in ((lambda r: r.update(separate_flow_reduction_sha256="0"*64), "reduction link differs"),
                              (lambda r: r.update(physical_fan_validated=True), "qualification scope changed")):
            with self.subTest(message=message), tempfile.TemporaryDirectory() as temp:
                root = Path(temp); index = copy_fixture(root)
                digest = replace_indexed_audit(root, index, edit)
                with patch.object(evidence, "PILOT_INDEX_SHA256", digest), self.assertRaisesRegex(ValueError, message):
                    evidence.archived_blade_pilot_evidence(root)

    def test_existing_annular_api_keeps_eight_cases_and_rejects_input_overrides(self):
        report = dispatch("solver_evidence", {})
        self.assertEqual(len(report["cases"]), 8)
        self.assertEqual(len(report["blade_pilot"]["cases"]), 2)
        self.assertIn("provenance", report)
        for payload in ({"geometry": {"outer_diameter_mm": 180}}, {"rpm": 1200}, {"path": "/tmp/example"}):
            with self.assertRaisesRegex(ValueError, "fixed inputs"):
                dispatch("solver_evidence", payload)


class BladePilotHTTPContract(unittest.TestCase):
    def test_http_serves_fixed_records_and_refuses_geometry_payload(self):
        server = LaboratoryServer(("127.0.0.1", 0))
        thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
        url = "http://127.0.0.1:"+str(server.server_port)+"/api/solver_evidence"
        try:
            request = Request(url, data=b"{}", headers={"Content-Type": "application/json"})
            with urlopen(request) as response:
                report = json.load(response)
            self.assertEqual(report["blade_pilot"]["source_files"]["index"]["sha256"], evidence.PILOT_INDEX_SHA256)
            self.assertEqual(len(report["cases"]), 8)
            request = Request(url, data=b'{"geometry": {}}', headers={"Content-Type": "application/json"})
            with self.assertRaises(HTTPError) as error:
                urlopen(request)
            self.assertEqual(error.exception.code, 400)
        finally:
            server.shutdown(); server.server_close(); thread.join(timeout=5)


if __name__ == "__main__":
    unittest.main()
