#!/usr/bin/env python3
"""Independently audit saved XFOIL side columns against actual panel geometry.

Reads immutable campaign outputs; never changes a polar or its acceptance.
The alternate layout is an explicit diagnostic of the inspected 6.996 writer,
not a parser fallback. No XFOIL solve or physical validation is performed.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import platform
import re
import tarfile


COLUMNS = ["alpha", "CL", "CD", "CDp", "CM", "Top_Xtr", "Bot_Xtr", "Top_Itr", "Bot_Itr"]
LAYOUTS = {
    "literal_header": {"x_columns": [5, 6], "index_columns": [7, 8]},
    "inspected_6996_side_major_diagnostic": {"x_columns": [5, 7], "index_columns": [6, 8]},
}


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def coordinates(path):
    rows = []
    for line in Path(path).read_text().splitlines():
        values = line.split()
        if len(values) != 2:
            continue
        try:
            xy = [float(value.replace("D", "E")) for value in values]
        except ValueError:
            continue
        if not all(math.isfinite(value) for value in xy):
            raise ValueError(f"Nonfinite geometry: {path}")
        rows.append(xy)
    if len(rows) < 4:
        raise ValueError(f"Insufficient panel geometry: {path}")
    return rows


def raw_polar(path):
    lines = Path(path).read_text().splitlines()
    headers = [i for i, line in enumerate(lines) if line.split()[:2] == ["alpha", "CL"]]
    if len(headers) != 1:
        raise ValueError(f"Expected exactly one polar header: {path}")
    start = headers[0]
    columns = lines[start].split()
    if columns != COLUMNS:
        raise ValueError(f"Uninspected polar schema: {columns}")
    parsed, rejected = [], []
    for i, line in enumerate(lines[start+2:], start+3):
        if not line.strip():
            continue
        try:
            values = [float(value.replace("D", "E")) for value in line.split()]
        except ValueError:
            rejected.append({"line": i, "reason": "nonnumeric"})
            continue
        if len(values) != len(columns) or not all(math.isfinite(value) for value in values):
            rejected.append({"line": i, "reason": "wrong_width_or_nonfinite"})
            continue
        parsed.append({"line": i, "values": values})
    return {"columns": columns, "rows": parsed, "rejected": rejected,
            "version_line": next((line.strip() for line in lines if "Version" in line), None)}


def _layout_check(rows, xy, layout, threshold):
    result = {"rows": len(rows), "side_coordinates": 2*len(rows),
              "x_out_of_range_sides": 0, "invalid_index_sides": 0,
              "geometry_mismatch_sides": 0, "rows_passing_all_side_checks": 0,
              "maximum_linear_x_discrepancy": 0.0, "worst": None}
    for row in rows:
        values, row_ok = row["values"], True
        for side in range(2):
            x = values[layout["x_columns"][side]]
            index = values[layout["index_columns"][side]]
            if not 0 <= x <= 1:
                result["x_out_of_range_sides"] += 1
                row_ok = False
            if not 1 <= index <= len(xy):
                result["invalid_index_sides"] += 1
                row_ok = False
                continue
            # TINDEX is 1-based and fractional between contour nodes. At N,
            # use the last interval with fraction one. This is only a linear
            # geometry consistency diagnostic; XFOIL uses an arc-length spline.
            lower = min(int(index-1), len(xy)-2)
            fraction = index-1-lower
            predicted = (1-fraction)*xy[lower][0]+fraction*xy[lower+1][0]
            error = abs(predicted-x)
            if error > result["maximum_linear_x_discrepancy"]:
                result["maximum_linear_x_discrepancy"] = error
                result["worst"] = {"line": row["line"], "alpha_deg": values[0],
                                   "side": "top" if side == 0 else "bottom",
                                   "x_reported": x, "fractional_contour_index": index,
                                   "linear_geometry_x": predicted, "absolute_difference": error}
            if error > threshold:
                result["geometry_mismatch_sides"] += 1
                row_ok = False
        result["rows_passing_all_side_checks"] += int(row_ok)
    return result


def campaign_audit(root, threshold):
    root = Path(root)
    study_path = root/"section_study.json"
    study = json.loads(study_path.read_text())
    reports = []
    for item in study["cases"]:
        case = root/item["case"]
        if case.resolve().parent != (root/"viscous").resolve():
            raise ValueError("Audit is restricted to the declared viscous case directories")
        xy = coordinates(case/"panelled.dat")
        section = coordinates(case/"section.dat")
        # These specific campaign profiles are symmetric, unit-chord and
        # unrotated, with LE=(0,0), TE midpoint=(1,0). Refuse a generic chord
        # convention instead of silently comparing raw x with XFOIL x/c.
        chord_contract = (abs(section[0][0]-1) < 1e-7 and abs(section[-1][0]-1) < 1e-7
                          and abs(section[0][1]+section[-1][1]) < 1e-7
                          and min(abs(x)+abs(y) for x, y in section) < 1e-7
                          and abs(xy[0][0]-1) < 1e-7 and abs(xy[-1][0]-1) < 1e-7)
        if not chord_contract:
            raise ValueError(f"This independent check requires the declared unit-chord profiles: {case}")
        polar = raw_polar(case/"polar.dat")
        files = ["polar.dat", "panelled.dat", "section.dat", "case_receipt.json"]
        hashes = {name: digest(case/name) for name in files}
        expected = item["files_sha256"]
        hash_match = {name: hashes[name] == expected[name] for name in files if name in expected}
        if not all(hash_match.values()):
            raise ValueError(f"Raw output differs from recorded campaign hash: {case}")
        reports.append({"case": item["case"], "actual_contour_nodes": len(xy),
                        "unit_chord_contract": chord_contract, "input_sha256": hashes,
                        "campaign_hash_checks": hash_match,
                        "written_rows": len(polar["rows"]), "rejected_lines": polar["rejected"],
                        "requested_points": len(item["points"]), "version_line": polar["version_line"],
                        "original_point_statuses": dict(Counter(p["status"] for p in item["points"])),
                        "layouts": {name: _layout_check(polar["rows"], xy, layout, threshold)
                                    for name, layout in LAYOUTS.items()}})
    totals = {}
    for name in LAYOUTS:
        rows = [report["layouts"][name] for report in reports]
        totals[name] = {key: sum(row[key] for row in rows) for key in rows[0]
                        if key not in ("maximum_linear_x_discrepancy", "worst")}
        totals[name]["maximum_linear_x_discrepancy"] = max(row["maximum_linear_x_discrepancy"] for row in rows)
    example_name = "viscous/naca0012_re10000_ncrit1_n80_positive"
    example_polar = raw_polar(root/example_name/"polar.dat")
    example_row = example_polar["rows"][0]
    return {"root": str(root.resolve()), "section_study_sha256": digest(study_path),
            "executable": study["executable"], "original_point_counts": study["point_counts"],
            "curve_count": len(reports), "summaries": totals,
            "example": {"case": example_name, "columns": example_polar["columns"], **example_row},
            "cases": reports}


def source_audit(source_dir, archive):
    source_dir, archive = Path(source_dir), Path(archive)
    names = ["iopol.f", "xpol.f", "xbl.f", "xpanel.f", "PINDEX.INC", "xfoil.f"]
    evidence = {}
    with tarfile.open(archive) as bundle:
        for name in names:
            path = source_dir/name
            raw = path.read_bytes()
            members = [item for item in bundle.getmembers() if item.name.endswith("/src/"+name)]
            if len(members) != 1:
                raise ValueError("Ambiguous/missing archived source: "+name)
            archived = bundle.extractfile(members[0]).read()
            if raw != archived:
                raise ValueError("Inspected source differs from immutable archive: "+name)
            evidence[name] = {"sha256": hashlib.sha256(raw).hexdigest(), "matches_archive": True}
    source = {name: (source_dir/name).read_text() for name in names}
    signatures = {
        "writer_side_major": "((CPOLSD(IA,IS,JPOL(J)), J=1, NJPOL), IS=1, 2*NBL)" in source["iopol.f"],
        "header_parameter_major": bool(re.search(r"DO 32 J = 1, NJPOL[\s\S]*?Top_[\s\S]*?Bot_[\s\S]*?32    CONTINUE", source["iopol.f"])),
        "selected_parameters_xtr_then_itr": "JPOL(1) = JTN" in source["xfoil.f"] and "JPOL(2) = JTI" in source["xfoil.f"],
        "stores_xtr_and_fractional_index": "CPOLSD(IA,IS,JTN,IP) = XOCT" in source["xpol.f"] and "CPOLSD(IA,IS,JTI,IP) = TINDEX(IS)" in source["xpol.f"],
        "top_index_decreases_downstream": "TINDEX(IS) = FLOAT(IST-ITRAN(IS)+3) - (XT-X1)/(X2-X1)" in source["xbl.f"],
        "bottom_index_increases_downstream": "TINDEX(IS) = FLOAT(IST+ITRAN(IS)-2) + (XT-X1)/(X2-X1)" in source["xbl.f"],
        "bl_to_contour_mapping": "DO 10 I=IST, 1, -1" in source["xpanel.f"] and "DO 20 I=IST+1, N" in source["xpanel.f"],
    }
    if not all(signatures.values()):
        raise ValueError("Source differs from the specifically inspected writer/index formulas")
    return {"directory": str(source_dir.resolve()), "archive": str(archive.resolve()),
            "archive_sha256": digest(archive), "files": evidence, "source_contract_checks": signatures,
            "fractional_index_meaning": "1-based contour-node index interpolated by arc-length fraction across the transition interval. It is not the integer BL index ITRAN or x/c.",
            "written_side_column_order": ["Top_Xtr", "Top_Itr", "Bot_Xtr", "Bot_Itr"],
            "header_side_column_order": ["Top_Xtr", "Bot_Xtr", "Top_Itr", "Bot_Itr"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--campaign6996", required=True, type=Path)
    parser.add_argument("--campaign699", required=True, type=Path)
    parser.add_argument("--source-dir", required=True, type=Path)
    parser.add_argument("--source-archive", required=True, type=Path)
    parser.add_argument("--geometry-tolerance", type=float, default=.002)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if not math.isfinite(args.geometry_tolerance) or not 0 < args.geometry_tolerance < .01:
        raise ValueError("Declare a finite geometric diagnostic tolerance between 0 and 0.01 chord")
    result = {
        "data_kind": "independent_saved_polar_output_contract_audit",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "runtime": {"python": platform.python_version()}, "auditor_sha256": digest(__file__),
        "geometry_tolerance_chord": args.geometry_tolerance,
        "geometry_check_scope": "Linear interpolation at the fractional contour index on the saved normalized symmetric profile. XFOIL reports chordwise position from an arc-length spline; the tolerance covers output rounding and this geometric approximation, not aerodynamic accuracy.",
        "no_mutation_or_reclassification": True,
        "source6996": source_audit(args.source_dir, args.source_archive),
        "campaign6996": campaign_audit(args.campaign6996, args.geometry_tolerance),
        "campaign699": campaign_audit(args.campaign699, args.geometry_tolerance),
        "interpretation": [
            "The inspected 6.996 source/header contract is inconsistent; the full viscous campaign remains withheld, including rows that accidentally satisfy a range gate.",
            "The alternate side-major diagnostic explains that source's saved data but does not repair, overwrite or accept those polars.",
            "The separate 6.99 raw campaign is checked against its literal header and actual panel geometry. This audit does not assert that its executable is byte-identical to the 6.996 source.",
            "A successful output contract check is not evidence of physical transition accuracy, separated-flow validity, panel independence or fan performance.",
        ],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False)+"\n")
    print(json.dumps({key: result[key]["summaries"] for key in ("campaign6996", "campaign699")}, indent=2))


if __name__ == "__main__":
    main()
