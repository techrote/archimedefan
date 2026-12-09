#!/usr/bin/env python3
"""Audit and preserve an actual CI XFOIL archive, with a compact scientific view.

No solver output is relabelled or replaced. The raw archive remains byte-for-byte
identical. This collector checks the recorded source against an explicit Git
revision and every raw per-case hash before deriving figures or summary values.
"""
from __future__ import annotations
import argparse
import csv
import hashlib
import io
import itertools
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import zipfile

import numpy as np

ROOT=Path(__file__).resolve().parents[1]


def digest(data):return hashlib.sha256(data).hexdigest()


def write(path,value):
    Path(path).write_text(json.dumps(value,indent=2,sort_keys=True,allow_nan=False)+"\n",encoding="utf-8")


def collect(archive, output, revision, run_id):
    archive,output=Path(archive),Path(output)
    if not re.fullmatch(r"[0-9a-f]{40}",revision):raise ValueError("An exact40-character Git revision is required")
    if output.exists() and any(output.iterdir()):raise ValueError("Use a new or empty output directory")
    raw=archive.read_bytes();raw_hash=digest(raw)
    expected_sources={"scripts/run_xfoil_sections.py","src/archimedefan/airfoil_sections.py",
                      "src/archimedefan/conventional_geometry.py","configs/xfoil_sections.json"}
    checked_files=0;points=[];counts={"accepted_numerical_point":0,"unavailable":0};max_contract_mismatch=0.
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        prefix="xfoil/campaign/"
        report_bytes=z.read(prefix+"section_study.json")
        report=json.loads(report_bytes)
        if report["verification"]["status"]!="pass":raise ValueError("Inviscid verification did not pass")
        if set(report["source_sha256"])!=expected_sources:raise ValueError("Unexpected source manifest")
        for name,value in report["source_sha256"].items():
            actual=subprocess.check_output(["git","show",revision+":"+name],cwd=ROOT)
            if digest(actual)!=value:raise ValueError("Recorded source differs from exact revision: "+name)
        protocol=report["protocol"]
        expected_curves=set(itertools.product(protocol["profiles"],protocol["reynolds"],protocol["ncrit"],protocol["viscous_panels"],protocol["branches"]))
        curves=set()
        for case in report["cases"]:
            key=tuple(case[k] for k in ("profile","reynolds","ncrit","panels_requested","branch"))
            if key in curves:raise ValueError("Duplicate curve execution")
            curves.add(key)
            directory=PurePosixPath(case["case"])
            if directory.is_absolute() or ".." in directory.parts:raise ValueError("Unexpected case path")
            for name,value in case["files_sha256"].items():
                if PurePosixPath(name).name!=name:raise ValueError("Unexpected raw filename")
                if digest(z.read(prefix+str(directory)+"/"+name))!=value:raise ValueError("Raw case hash mismatch")
                checked_files+=1
            if case["angles_requested_deg"]!=protocol["branches"][case["branch"]]:raise ValueError("Continuation branch changed")
            if len(case["points"])!=len(case["angles_requested_deg"]):raise ValueError("Missing point record")
            for point in case["points"]:
                counts[point["status"]]=counts.get(point["status"],0)+1
                if point["status"]=="accepted_numerical_point":
                    if case["returncode"]!=0 or not all(case["input_checks"].values()) or point["reasons"]:
                        raise ValueError("Accepted point conflicts with execution/input record")
                    contract=point.get("transition_output_contract")
                    if contract is None or contract["status"]!="pass":raise ValueError("Missing current output-schema check")
                    max_contract_mismatch=max(max_contract_mismatch,max(v["absolute_mismatch"] for v in contract["sides"].values()))
                polar=point["polar_row"] or {}
                points.append({"profile":case["profile"],"reynolds":case["reynolds"],"ncrit":case["ncrit"],
                               "panel_nodes":case["panels_requested"],"branch":case["branch"],"alpha_deg":point["alpha_deg"],
                               "status":point["status"],"reasons":";".join(point["reasons"]),"final_rms":point["final_rms"],
                               **{k:polar.get(k) for k in ("CL","CD","CDp","CM","Top_Xtr","Bot_Xtr","Top_Itr","Bot_Itr")}})
        if curves!=expected_curves or counts!=report["point_counts"]:raise ValueError("Executed grid/count mismatch")
        for row in report["verification"]["rows"]:
            member=prefix+row["case"]+"/case_receipt.json"
            case_bytes=z.read(member)
            if digest(case_bytes)!=row["case_receipt_sha256"]:raise ValueError("Inviscid receipt mismatch")
            case=json.loads(case_bytes)
            for name,value in case["files_sha256"].items():
                if digest(z.read(prefix+row["case"]+"/"+name))!=value:raise ValueError("Inviscid raw file mismatch")
                checked_files+=1
        packages=z.read("xfoil/package-versions.txt").decode()
        binary_line=z.read("xfoil/executable-sha256.txt").decode().strip()
        executable_sha=binary_line.split()[0]
        if executable_sha!=report["executable"]["sha256"]:raise ValueError("Executable provenance differs")
    sensitivity=[]
    for profile in protocol["profiles"]:
        rows=[r for r in report["panel_sensitivity"] if r["profile"]==profile]
        supported=[r for r in rows if r["status"]=="computed_sensitivity"]
        sensitivity.append({"profile":profile,"total_groups":len(rows),"supported_groups":len(supported),
                            "maximum_absolute_cl_change":max((r["absolute_cl_change"] for r in supported),default=None),
                            "maximum_relative_cd_change":max((r["relative_cd_change"] for r in supported),default=None)})
    output.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(archive,output/"section_evidence.zip")
    with (output/"section_points.csv").open("w",newline="",encoding="utf-8") as stream:
        writer=csv.DictWriter(stream,fieldnames=list(points[0]));writer.writeheader();writer.writerows(points)
    receipt={"status":"executed_isolated_section_numerical_study","raw_archive":"section_evidence.zip",
             "raw_archive_bytes":len(raw),"raw_archive_sha256":raw_hash,"summary_member":prefix+"section_study.json",
             "summary_sha256":digest(report_bytes),"source_revision":revision,"source_sha256":report["source_sha256"],
             "workflow_run_id":run_id,"workflow_url":f"https://github.com/techrote/archimedefan/actions/runs/{run_id}",
             "checked_case_files":checked_files,"executed_curves":len(curves),"point_counts":counts,
             "maximum_transition_geometry_x_over_c_mismatch":max_contract_mismatch,
             "executable_sha256":executable_sha,"package_versions":packages,"runtime":report["runtime"],
             "collector_source_sha256":digest(Path(__file__).read_bytes()),
             "inviscid_verification_status":report["verification"]["status"],
             "physical_viscous_validation":False,"rotor_performance_prediction":False,
             "scope":report["scope"],"raw_filename_note":"XFOIL generated colon-bearing filenames. They remain unchanged inside the ZIP; extract raw cases on a filesystem that supports them."}
    summary={"receipt":receipt,"protocol":protocol,"sections":report["sections"],
             "inviscid_verification":report["verification"],"panel_sensitivity_summary":sensitivity,
             "scope":"Isolated planar generating sections of the separate axial reference. No helical-rotor calibration, fan ranking or physical qualification.",
             "no_asymptotic_error_bound":True,"panel_sensitivity_note":"Last-two-level differences; zeros can reflect printed coefficient precision. Not physical confidence intervals."}
    write(output/"execution_receipt.json",receipt)
    write(output/"section_summary.json",summary)
    figures(points,summary,output)
    return receipt


def figures(points,summary,output):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    colors=["#135b89","#d37a16","#248b72","#8d5b96"]
    names={"naca0012":"NACA0012","cad_root":"CAD root generator","cad_mid":"CAD midspan generator","cad_tip":"CAD tip generator"}
    profiles=summary["protocol"]["profiles"]
    fig,axes=plt.subplots(2,2,figsize=(12,8))
    for profile,color in zip(profiles,colors):
        selected=[p for p in points if p["profile"]==profile and p["panel_nodes"]==320 and p["reynolds"]==50000 and p["ncrit"]==9 and p["status"]=="accepted_numerical_point"]
        selected=sorted((p for p in selected if p["branch"]=="positive" or p["alpha_deg"]!=0),key=lambda p:p["alpha_deg"])
        for axis,field in zip(axes[0],("CL","CD")):
            axis.plot([p["alpha_deg"] for p in selected],[p[field] for p in selected],"o-",color=color,label=names[profile])
        for axis,ncrit in zip(axes[1],(1,9)):
            selected=sorted((p for p in points if p["profile"]==profile and p["panel_nodes"]==320 and p["ncrit"]==ncrit and p["alpha_deg"]==4 and p["branch"]=="positive" and p["status"]=="accepted_numerical_point"),key=lambda p:p["reynolds"])
            axis.plot([p["reynolds"] for p in selected],[p["CD"] for p in selected],"o-",color=color,label=names[profile])
    axes[0,0].set(title="Lift: Re=50,000; Ncrit=9",xlabel="Incidence [degrees]",ylabel="Section lift coefficient Cl")
    axes[0,1].set(title="Drag: Re=50,000; Ncrit=9",xlabel="Incidence [degrees]",ylabel="Section drag coefficient Cd")
    for axis,ncrit in zip(axes[1],(1,9)):
        axis.set(title=f"Transition assumption Ncrit={ncrit}; incidence=4°",xlabel="Chord Reynolds number",ylabel="Section drag coefficient Cd",xscale="log")
    for axis in axes.flat:axis.grid(alpha=.2);axis.legend(fontsize=8)
    fig.suptitle("Executed XFOIL section sensitivity — 320 panel nodes",fontsize=15)
    fig.text(.5,.012,"Planar generating sections; assumed transition; no rotor prediction or physical viscous validation.",ha="center",fontsize=9)
    fig.tight_layout(rect=(0,.04,1,.95))
    description=json.dumps({"archive_sha256":summary["receipt"]["raw_archive_sha256"],"source_revision":summary["receipt"]["source_revision"],"scope":summary["scope"]})
    fig.savefig(output/"section_sensitivity.svg",metadata={"Date":None,"Description":description})
    fig.savefig(output/"section_sensitivity.png",dpi=160,metadata={"Description":description})
    plt.close(fig)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--archive",type=Path,required=True);p.add_argument("--output",type=Path,required=True)
    p.add_argument("--source-revision",required=True);p.add_argument("--workflow-run",type=int,required=True)
    a=p.parse_args();r=collect(a.archive,a.output,a.source_revision,a.workflow_run)
    print(json.dumps({k:r[k] for k in ("status","checked_case_files","executed_curves","point_counts","raw_archive_sha256")}))


if __name__=="__main__":main()
