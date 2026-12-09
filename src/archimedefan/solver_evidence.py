"""Read archived OpenFOAM results without rerunning or replacing solver fields."""
from __future__ import annotations

from dataclasses import replace
import csv
import hashlib
import io
from pathlib import Path
import zipfile

import numpy as np

from . import annular_gap
from .annular_gap import AnnularGapConfig, exact_gap
from .io import configure, loads, read_json, sha256_file, source_root


def archived_annular_evidence(root=None) -> dict:
    root = Path(root) if root is not None else source_root()
    directory = root / "results/openfoam"
    archive = directory / "annular_base_flow_evidence.zip"
    receipt_path = directory / "execution_receipt.json"
    if not archive.is_file() or not receipt_path.is_file():
        return {"status": "archived_evidence_unavailable", "cases": [],
                "notice": "The source checkout's committed OpenFOAM archive and receipt are not installed here. No solver result has been synthesized."}
    receipt = read_json(receipt_path)
    archive_hash = sha256_file(archive)
    if archive_hash != receipt["raw_archive_sha256"] or archive.stat().st_size != receipt["raw_archive_bytes"]:
        raise ValueError("Archived OpenFOAM bytes do not match the execution receipt")
    equation_hash = sha256_file(annular_gap.__file__)
    if equation_hash != receipt["source_sha256"]["src/archimedefan/annular_gap.py"]:
        raise ValueError("Analytic equation source differs from the archived verification; refresh the evidence before overlaying equations")
    cases = []
    with zipfile.ZipFile(archive) as z:
        summary_member = "passed_smaller_angle/openfoam_verification.json"
        summary_bytes = z.read(summary_member)
        summary = loads(summary_bytes)
        descriptors = []
        for name, group in summary["cases"].items():
            for row in group["rows"]:
                descriptors.append((f"{name}_n{row['cells']}", name, group["config"], row,
                                    f"passed_smaller_angle/{name}/n{row['cells']}/radial_profile.csv"))
        for row in summary.get("angle_refinement", {}).get("rows", []):
            if row["wedge_angle_deg"] == .125:
                continue  # Reused fine narrow case; not a ninth solver execution.
            angle = row["wedge_angle_deg"]
            descriptors.append((f"narrow_angle_{angle:g}", "narrow", summary["cases"]["narrow"]["config"], row,
                                f"passed_smaller_angle/angle_refinement/degrees_{angle:g}/radial_profile.csv"))
        for key, name, settings, verification, member in descriptors:
            info = z.getinfo(member)
            if info.file_size > 1_000_000:
                raise ValueError("Archived radial profile exceeds the declared read bound")
            data = z.read(member)
            reader = csv.DictReader(io.StringIO(data.decode("utf-8")))
            expected = ["radius_m", "axial_m_s", "azimuthal_m_s", "radial_m_s"]
            if reader.fieldnames != expected:
                raise ValueError("Unexpected archived radial profile columns")
            rows = list(reader)
            values = np.asarray([[float(row[k]) for k in expected] for row in rows])
            if values.shape != (verification["cells"], 4) or not np.isfinite(values).all():
                raise ValueError("Archived profile dimensions or finite-value checks failed")
            if not np.all(np.diff(values[:, 0]) > 0):
                raise ValueError("Archived radial levels are not strictly increasing")
            config = replace(configure(AnnularGapConfig, settings), cells=verification["cells"])
            reference = exact_gap(config, values[:, 0])
            cases.append({"id": key, "annulus": name, "config": config,
                          "verification": verification,
                          "profiles": {"radius_m": values[:, 0], "openfoam_axial_m_s": values[:, 1],
                                       "openfoam_azimuthal_m_s": values[:, 2], "openfoam_radial_m_s": values[:, 3],
                                       "analytic_axial_m_s": reference["axial_velocity_m_s"],
                                       "analytic_azimuthal_m_s": reference["azimuthal_velocity_m_s"]},
                          "archive_member": member, "member_sha256": hashlib.sha256(data).hexdigest()})
    audit_path = root / "results/independent_review/openfoam_audit.json"
    audit = read_json(audit_path) if audit_path.is_file() else None
    if audit is not None and audit.get("primary_summary_sha256") != hashlib.sha256(summary_bytes).hexdigest():
        raise ValueError("Independent audit refers to a different archived primary summary")
    return {"status": "archived_executed_verification", "cases": cases, "receipt": receipt,
            "solver": summary["solver"], "openfoam_version": summary.get("openfoam_version"),
            "independent_audit": audit, "source_files": {
                "archive": {"path": "results/openfoam/annular_base_flow_evidence.zip", "sha256": archive_hash},
                "archive_summary": {"member": summary_member, "sha256": hashlib.sha256(summary_bytes).hexdigest()},
                "receipt": {"path": "results/openfoam/execution_receipt.json", "sha256": sha256_file(receipt_path)},
                "independent_audit_sha256": sha256_file(audit_path) if audit is not None else None,
                "analytic_equations_sha256": equation_hash},
            "profile_definition": "Saved actual OpenFOAM velocities averaged over cells at each common radial level. The archived verification L2 norms use every cell, not these averages; flow is from actual phi, not profile quadrature.",
            "analytic_overlay": "Closed-form equations evaluated now at saved mesh-derived radii; equation source hash matches the execution receipt. Solver fields are read unchanged from the archive.",
            "notice": "Archived low-Reynolds-number annular base-flow executions. Loading this record does not run a new CFD simulation, and Geometry-tab edits do not alter these fixed cases. No blade-resolved performance, physical flow validation or structural qualification.",
            "integrity_scope": "Hash checks establish consistency with the supplied receipt, not an authenticated signature or physical validation.",
            "physical_rotor_validation": False}
