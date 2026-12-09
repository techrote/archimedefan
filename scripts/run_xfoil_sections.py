#!/usr/bin/env python3
"""Verify XFOIL against exact potential flow, then retain section sensitivities.

Use an unmodified external XFOIL executable. Some 6.99 builds require a working
display even when graphics is disabled; CI uses xvfb-run and --graphics. Missing
or failed points stay unavailable. This script never predicts rotor performance.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import itertools
import json
import math
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import time

import numpy as np

from archimedefan.airfoil_sections import (
    completed_viscous_iterations, joukowski_coordinates, joukowski_lift,
    joukowski_pressure, planar_section, pressure_force, read_polar, transition_geometry_check,
)
from archimedefan.io import native, sha256_file


ROOT = Path(__file__).resolve().parents[1]
VERIFICATION_GATES = {"finest_lift_relative_error": .002, "finest_cp_relative_l2": .01,
                      "finest_pressure_integrated_lift_relative_error": .002,
                      "finest_pressure_drag_absolute": .0002,
                      "zero_lift_absolute": .0001, "odd_lift_absolute": .0001}
VISCOUS_GATES = {"final_rms_max": .0001, "drag_positive": True,
                 "transition_coordinates_range": [0.,1.0001],
                 "transition_index_geometry_absolute_x_over_c": .002}


def save(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(native(value),indent=2,sort_keys=True,allow_nan=False)+"\n",encoding="utf-8")


def validate_protocol(d):
    expected = {"schema_version","profiles","reynolds","ncrit","viscous_panels","branches",
                "iteration_limit","per_case_timeout_s","inviscid_verification_panels",
                "inviscid_verification_angles_deg","joukowski_epsilon","interpretation"}
    if set(d) != expected or d["schema_version"] != 1:
        raise ValueError("Unexpected section protocol schema")
    if not 1 <= len(d["profiles"]) <= 4 or len(set(d["profiles"])) != len(d["profiles"]):
        raise ValueError("One to four distinct section profiles required")
    for p in d["profiles"]: planar_section(p)
    for key, low, high in (("reynolds",1000,1e7),("ncrit",.1,14),("viscous_panels",40,360),
                           ("inviscid_verification_panels",40,360),("inviscid_verification_angles_deg",-10,10)):
        a = d[key]
        if not isinstance(a,list) or not 1 <= len(a) <= 8 or len(set(a)) != len(a):
            raise ValueError(key+" must be a short distinct list")
        if any(isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) or not low<=v<=high for v in a):
            raise ValueError(key+" outside the declared numerical range")
    for key in ("viscous_panels","inviscid_verification_panels"):
        if any(not isinstance(n,int) for n in d[key]) or sorted(d[key]) != d[key]:
            raise ValueError("Panel counts must be increasing integers")
    if len(d["inviscid_verification_panels"]) < 3:
        raise ValueError("At least three inviscid panel levels are required")
    if set(d["branches"]) != {"positive","negative"}:
        raise ValueError("Both explicit continuation branches are required")
    for branch, values in d["branches"].items():
        if not isinstance(values,list) or not 1<=len(values)<=8 or values[0] != 0:
            raise ValueError("Each branch must start from zero incidence")
        if any(isinstance(x,bool) or not isinstance(x,(int,float)) or not math.isfinite(x) or abs(x)>10 for x in values):
            raise ValueError("Branch incidence outside the declared numerical range")
        if any((x < 0 if branch == "positive" else x > 0) for x in values):
            raise ValueError("Branch sign mismatch")
    if not isinstance(d["iteration_limit"],int) or isinstance(d["iteration_limit"],bool) or not 20<=d["iteration_limit"]<=500:
        raise ValueError("Iteration limit must be an integer20..500")
    if not isinstance(d["per_case_timeout_s"],(int,float)) or not math.isfinite(d["per_case_timeout_s"]) or not 1<=d["per_case_timeout_s"]<=120:
        raise ValueError("Per-case timeout outside1..120seconds")
    count = math.prod(len(d[k]) for k in ("profiles","reynolds","ncrit","viscous_panels"))*2
    if count > 256: raise ValueError("At most256 declared viscous curve executions per campaign")
    joukowski_coordinates(d["joukowski_epsilon"],101)


def execute_case(binary, root, coordinates, name, panels, angles, protocol, graphics=False, reynolds=None, ncrit=None):
    root.mkdir(parents=True,exist_ok=False)
    np.savetxt(root/"section.dat",coordinates,header=name,comments="",fmt="%.15g")
    commands = "" if graphics else "PLOP\nG\n\n"
    commands += f"LOAD section.dat\nPPAR\nN {panels}\n\n\nPANE\nSAVE panelled.dat\nOPER\n"
    if reynolds is not None:
        commands += f"VISC {reynolds:g}\nITER {protocol['iteration_limit']}\nVPAR\nN {ncrit:g}\n\n"
    commands += "PACC\npolar.dat\n\n"
    for angle in angles:
        commands += f"ALFA {angle:g}\n"
    commands += "CPWR pressure.dat\n\nQUIT\n"
    (root/"commands.in").write_text(commands,encoding="ascii")
    started = time.perf_counter(); timed_out = False
    with (root/"xfoil.log").open("w",encoding="utf-8") as log:
        try:
            process = subprocess.run([str(binary)],input=commands,text=True,cwd=root,
                                     stdout=log,stderr=subprocess.STDOUT,timeout=protocol["per_case_timeout_s"])
            returncode = process.returncode
        except subprocess.TimeoutExpired:
            returncode = None; timed_out = True
    text = (root/"xfoil.log").read_text(errors="replace")
    polar = read_polar(root/"polar.dat")
    actual_panels = None; panelled = None
    if (root/"panelled.dat").is_file():
        try:
            panelled=np.loadtxt(root/"panelled.dat",skiprows=1)
            if panelled.ndim==2 and panelled.shape[1]==2 and np.isfinite(panelled).all(): actual_panels=len(panelled)
        except ValueError:
            pass
    applied=polar.get("applied_conditions",{})
    input_checks={"panel_count":actual_panels==panels,"mach_zero":applied.get("mach")==0.}
    if reynolds is not None:
        input_checks.update(reynolds=("reynolds" in applied and abs(applied["reynolds"]-reynolds)<=applied["reynolds_header_rounding_half_unit"]+1e-9),
                            ncrit=(bool(applied.get("ncrit")) and all(abs(x-ncrit)<=.00051 for x in applied["ncrit"])))
    iteration_records = completed_viscous_iterations(text) if reynolds is not None else []
    records = []
    for angle in angles:
        matching = [r for r in polar["rows"] if abs(r["alpha"]-angle)<1e-6]
        reasons = []
        if returncode != 0: reasons.append("solver_process_failed_or_timed_out")
        if not all(input_checks.values()): reasons.append("applied_panel_or_flow_inputs_unverified")
        if len(matching) != 1: reasons.append("requested_point_missing_or_duplicate_in_saved_polar")
        row = matching[0] if len(matching)==1 else None
        residual = None; transition_contract = None
        if row is not None and reynolds is not None:
            iterations = [r for r in iteration_records if r["alpha"] is not None and abs(r["alpha"]-angle)<1e-6]
            if len(iterations)==1: residual = iterations[0]["final_rms"]
            if residual is None or not math.isfinite(residual) or residual>VISCOUS_GATES["final_rms_max"]:
                reasons.append("saved_point_residual_missing_or_above_gate")
            if row["CD"] <= 0: reasons.append("nonpositive_viscous_drag")
            if any(k not in row or not 0<=row[k]<=1.0001 for k in ("Top_Xtr","Bot_Xtr")):
                reasons.append("transition_coordinate_missing_or_outside_airfoil")
            if actual_panels is not None:
                transition_contract = transition_geometry_check(row,panelled,VISCOUS_GATES["transition_index_geometry_absolute_x_over_c"])
            if transition_contract is None or transition_contract["status"] != "pass":
                reasons.append("transition_columns_inconsistent_with_saved_panel_geometry")
        records.append({"alpha_deg":angle,"status":"accepted_numerical_point" if not reasons else "unavailable",
                        "reasons":reasons,"polar_row":row,"final_rms":residual,
                        "transition_output_contract":transition_contract})
    receipt = {"name":name,"panels_requested":panels,"reynolds":reynolds,"ncrit":ncrit,
               "angles_requested_deg":angles,"returncode":returncode,"timed_out":timed_out,
               "elapsed_s":time.perf_counter()-started,"graphics_enabled":graphics,"points":records,
               "actual_panels":actual_panels,"applied_conditions":applied,"input_checks":input_checks,
               "polar_parse":polar,"iteration_records":iteration_records,
               "files_sha256":{p.name:sha256_file(p) for p in root.iterdir() if p.is_file()}}
    save(root/"case_receipt.json",receipt)
    return receipt


def inviscid_verification(binary, root, protocol, graphics):
    xy, mapping = joukowski_coordinates(protocol["joukowski_epsilon"],801)
    rows = []
    angles = protocol["inviscid_verification_angles_deg"]
    if angles[-1] == 0 or not all(a in angles for a in (-4,-2,0,2,4)):
        raise ValueError("Verification must include paired0,±2,±4deg and end at nonzero incidence")
    for panels in protocol["inviscid_verification_panels"]:
        path = root/f"panels{panels}"
        case = execute_case(binary,path,xy,"Exact symmetric Joukowski",panels,angles,protocol,graphics)
        row = {"panels":panels,"case":str(path.relative_to(root.parent)),"case_receipt_sha256":sha256_file(path/"case_receipt.json"),
               "status":"fail","point_records":case["points"]}
        if all(p["status"]=="accepted_numerical_point" for p in case["points"]):
            panelled = np.loadtxt(path/"panelled.dat",skiprows=1)
            pressure = np.loadtxt(path/"pressure.dat",comments="#")
            if len(panelled)!=panels or len(pressure)!=panels or not np.isfinite(pressure).all():
                raise ValueError("Executed panel count or pressure field mismatch")
            if np.max(np.abs(panelled[:,0]-pressure[:,0]))>2e-5:
                raise ValueError("Saved pressure abscissae do not match saved panels")
            cp = pressure[:,-1]
            exact = joukowski_pressure(panelled,angles[-1],protocol["joukowski_epsilon"])
            forces = pressure_force(panelled,cp,angles[-1])
            lift_reference = joukowski_lift(angles[-1],protocol["joukowski_epsilon"])
            cl = {p["alpha_deg"]:p["polar_row"]["CL"] for p in case["points"]}
            row.update(lift_relative_error=max(abs(cl[a]/joukowski_lift(a,protocol["joukowski_epsilon"])-1) for a in angles if a),
                       cp_relative_l2=float(np.linalg.norm(cp-exact["cp"])/np.linalg.norm(exact["cp"])),
                       pressure_integrated_lift_relative_error=abs(forces["cl"]/lift_reference-1),
                       pressure_drag_absolute=abs(forces["cd_pressure"]),
                       zero_lift_absolute=abs(cl[0]),odd_lift_absolute=max(abs(cl[a]+cl[-a]) for a in angles if a>0),
                       pressure_force=forces,maximum_generating_circle_mismatch=exact["maximum_generating_circle_mismatch"],
                       status="executed")
            np.savetxt(path/"pressure_comparison.csv",np.column_stack((panelled,cp,exact["cp"])),delimiter=",",
                       header="x_over_c,y_over_c,xfoil_cp,exact_cp",comments="")
        rows.append(row)
    fine = rows[-1]
    checks = {k: fine.get(k.removeprefix("finest_"),float("inf")) <= limit for k,limit in VERIFICATION_GATES.items()}
    status = "pass" if fine["status"]=="executed" and all(checks.values()) else "fail"
    result = {"status":status,"gates":VERIFICATION_GATES,"checks":checks,"mapping":mapping,"rows":rows,
              "reference_source":"https://ocw.mit.edu/courses/18-354j-nonlinear-dynamics-ii-continuum-systems-spring-2015/62405b4d167552f452b8df52513a0ef8_MIT18_354JS15_Ch20.pdf",
              "drag_warning":"XFOIL writes inviscid CD as zero by construction. This audit instead integrates its actual saved Cp on its actual panel polygon; the hard-coded CD column is not treated as verification.",
              "scope":"Inviscid numerical verification only; not validation of viscous transition, separation, 3D blades or a rotating fan."}
    save(root/"verification.json",result)
    return result


def panel_sensitivity(cases):
    groups = {}
    for c in cases:
        for p in c["points"]:
            key = (c["profile"],c["reynolds"],c["ncrit"],c["branch"],p["alpha_deg"])
            groups.setdefault(key,{})[c["panels_requested"]] = p
    result = []
    for key, levels in groups.items():
        levels = dict(sorted(levels.items()))
        row = dict(zip(("profile","reynolds","ncrit","branch","alpha_deg"),key))
        row.update(panel_counts=list(levels),status="unavailable",absolute_cl_change=None,relative_cd_change=None)
        if len(levels)>=3 and all(v["status"]=="accepted_numerical_point" for v in levels.values()):
            values=list(levels.values()); a=values[-2]["polar_row"]; b=values[-1]["polar_row"]
            row.update(status="computed_sensitivity",absolute_cl_change=abs(a["CL"]-b["CL"]),
                       relative_cd_change=abs(a["CD"]/b["CD"]-1))
        result.append(row)
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--xfoil",default="xfoil")
    p.add_argument("--config",type=Path,default=ROOT/"configs/xfoil_sections.json")
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--graphics",action="store_true",help="Use when running an older XFOIL build inside xvfb-run")
    p.add_argument("--verification-only",action="store_true")
    a=p.parse_args(); root=a.output.resolve()
    if root.exists() and any(root.iterdir()):raise ValueError("Use a new or empty evidence directory")
    root.mkdir(parents=True,exist_ok=True)
    protocol=json.loads(a.config.read_text());validate_protocol(protocol)
    found=shutil.which(a.xfoil)
    if found is None:raise FileNotFoundError("The external XFOIL executable is unavailable")
    binary=Path(found).resolve()
    sources=[Path(__file__),ROOT/"src/archimedefan/airfoil_sections.py",ROOT/"src/archimedefan/conventional_geometry.py",a.config]
    source_hashes={str(s.relative_to(ROOT)) if s.is_relative_to(ROOT) else str(s):sha256_file(s) for s in sources}
    started=time.perf_counter()
    save(root/"declared_protocol.json",{"protocol":protocol,"inviscid_gates":VERIFICATION_GATES,"viscous_gates":VISCOUS_GATES,
                                       "source_sha256":source_hashes,"declared_utc":datetime.now(timezone.utc).isoformat()})
    verification=inviscid_verification(binary,root/"verification",protocol,a.graphics)
    if verification["status"]!="pass":
        save(root/"failure.json",{"reason":"inviscid_verification_failed","verification":verification,"viscous_cases_executed":0})
        return 1
    cases=[]; sections={}
    if not a.verification_only:
        grid=itertools.product(protocol["profiles"],protocol["reynolds"],protocol["ncrit"],protocol["viscous_panels"],protocol["branches"])
        for index,(profile,reynolds,ncrit,panels,branch) in enumerate(grid):
            xy,metadata=planar_section(profile)
            sections[profile]=metadata
            name=f"{profile}_re{reynolds:g}_ncrit{ncrit:g}_n{panels}_{branch}"
            path=root/"viscous"/name
            case=execute_case(binary,path,xy,profile,panels,protocol["branches"][branch],protocol,a.graphics,reynolds,ncrit)
            case.update(profile=profile,branch=branch,case=str(path.relative_to(root)))
            cases.append(case)
            if index%12==0:print(json.dumps({"completed_curves":index+1,"last":name}),flush=True)
    after={str(s.relative_to(ROOT)) if s.is_relative_to(ROOT) else str(s):sha256_file(s) for s in sources}
    if source_hashes!=after:
        save(root/"failure.json",{"reason":"source_changed_during_execution","before":source_hashes,"after":after})
        return 1
    counts={s:sum(p["status"]==s for c in cases for p in c["points"]) for s in ("accepted_numerical_point","unavailable")}
    report={"data_kind":"executed_XFOIL_isolated_section_study","protocol":protocol,"verification":verification,
            "sections":sections,"cases":cases,"point_counts":counts,"panel_sensitivity":panel_sensitivity(cases),
            "runtime":{"python":platform.python_version(),"numpy":np.__version__,"platform":platform.platform(),
                       "elapsed_s":time.perf_counter()-started,"git_commit":os.environ.get("GITHUB_SHA")},
            "executable":{"path":str(binary),"sha256":sha256_file(binary)},"source_sha256":source_hashes,
            "scope":"Conditional isolated-section numerical results. Inviscid verification does not validate the viscous closure. Transition assumptions, failed points, panel sensitivity, blunt-edge separation and planar/CAD mismatch remain material. No rotor efficiency, blade-element polar calibration, structural qualification or physical operating limits are supplied."}
    save(root/"section_study.json",report)
    print(json.dumps({"verification":verification["status"],"curves":len(cases),"point_counts":counts,"elapsed_s":report["runtime"]["elapsed_s"]}))
    return 0


if __name__=="__main__":raise SystemExit(main())
