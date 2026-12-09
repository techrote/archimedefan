"""Reproduce geometry families, matching contracts and CAD validation evidence."""
from __future__ import annotations
import csv
import hashlib
import json
from pathlib import Path
import platform
import shutil
import subprocess
import sys
from typing import Any
from .geometry import (build_mesh,comparison_family,geometry_metrics,matching_contract,validate_geometry)
from .cad import audit_stl,obj_text,openscad_text,render_openscad
from .conventional_geometry import (build_conventional_mesh,conventional_metrics,
    conventional_openscad_text,conventional_reference_family,validate_conventional)

def _write_json(path:Path,data:Any)->None:
    temp=path.with_name(path.name+".tmp")
    temp.write_text(json.dumps(data,indent=2,sort_keys=True,allow_nan=False)+"\n",encoding="utf-8")
    temp.replace(path)

def run_geometry_campaign(output_dir:str|Path,fused:bool=False,include_previews:bool=False,progress=None)->dict[str,Any]:
    """Run lightweight geometry checks; fused=True additionally requires OpenSCAD.

    No failed, skipped or unavailable CAD export counts as a successful fused
    check. Rotor topology does not imply manufacturability or physical safety.
    """
    if not isinstance(fused,bool) or not isinstance(include_previews,bool):
        raise ValueError("fused and include_previews must be Boolean")
    out=Path(output_dir);out.mkdir(parents=True,exist_ok=True)
    models=out/"models";models.mkdir(exist_ok=True)
    family=comparison_family(); contracts=matching_contract()
    summary={"schema_version":1,"experiment":"parametric_proxy_geometry_campaign",
             "python":platform.python_version(),"fused_requested":fused,"status":"in_progress",
             "source_sha256":{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in [Path(__file__),Path(__file__).with_name("geometry.py"),Path(__file__).with_name("cad.py"),Path(__file__).with_name("conventional_geometry.py")]},
             "relative_volume_and_inertia_tolerance":0.005,
             "interpretation":"Computational geometry and export verification; no physical fan qualification",
             "matched_family":{},"unmatched_conventional_family":{},"mesh_convergence":[],
             "fused_convergence":[],"fused_status":"not_requested"}
    rows=[]
    def make_fused(name,c,scad_path,metrics,group):
        target=models/(name+".fused.stl")
        if progress:progress("Fused geometry: "+name)
        try:
            render=render_openscad(scad_path,target,timeout_seconds=240)
            # Persist only portable relative paths in the report.
            render["path"]=str(target.relative_to(out))
            if render["status"]=="exported":
                render["audit"]=audit_stl(target)
                render["analytic_volume_mm3"]=metrics["rotor_volume_m3"]*1e9
                render["relative_volume_error"]=render["audit"]["signed_volume_mm3"]/render["analytic_volume_mm3"]-1
                render["analytic_polar_volume_moment_mm5"]=metrics["polar_volume_moment_m5"]*1e15
                render["relative_polar_volume_moment_error"]=render["audit"]["polar_volume_moment_mm5"]/render["analytic_polar_volume_moment_mm5"]-1
                render["geometry_accuracy_pass"]=abs(render["relative_volume_error"])<=.005 and abs(render["relative_polar_volume_moment_error"])<=.005
            group["fused_export"]=render
        except (OSError,ValueError,subprocess.TimeoutExpired) as exc:
            group["fused_export"]={"executed":True,"status":"failed","error":str(exc)}
    for name,c in family.items():
        metrics=geometry_metrics(c)
        mesh=build_mesh(c,radial_segments=12,axial_segments=32,circumferential_segments=96)
        _write_json(models/(name+".json"),c.to_dict())
        scad=models/(name+".scad")
        scad.write_text(openscad_text(c,radial_segments=12,axial_segments=32,circumferential_segments=96),encoding="utf-8")
        if include_previews:(models/(name+".preview.obj")).write_text(obj_text(mesh),encoding="utf-8")
        group={"config":c.to_dict(),"validation":validate_geometry(c),"metrics":metrics,
               "matching":contracts[name],"preview_topology_valid":mesh["topology_valid"],
               "fused_resolution":{"radial_segments":12,"axial_segments":32,"circumferential_segments":96},
               "component_audits":{p["name"]:p["audit"] for p in mesh["parts"]},
               "fused_export":{"executed":False,"status":"not_requested"}}
        if fused:make_fused(name,c,scad,metrics,group)
        summary["matched_family"][name]=group
        _write_json(out/"summary.json",summary)
        rows.append({"family":name,"causal_ring_control":not c.banded and c.reference_mode=="equal_blades",
                     "swept_area_m2":metrics["swept_area_m2"],"rotor_volume_m3":metrics["rotor_volume_m3"],
                     "polar_volume_moment_m5":metrics["polar_volume_moment_m5"],
                     "free_tip_gap_m":metrics["free_tip_clearance_m"],"ring_housing_gap_m":metrics["band_housing_clearance_m"]})
    for name,c in conventional_reference_family().items():
        mesh=build_conventional_mesh(c);metrics=conventional_metrics(c)
        _write_json(models/(name+".json"),c.to_dict())
        scad=models/(name+".scad");scad.write_text(conventional_openscad_text(c,radial_segments=12,chord_segments=24,circumferential_segments=128),encoding="utf-8")
        if include_previews:(models/(name+".preview.obj")).write_text(obj_text(mesh),encoding="utf-8")
        group={"config":c.to_dict(),"validation":validate_conventional(c),"metrics":metrics,
               "preview_topology_valid":mesh["topology_valid"],
               "fused_resolution":{"radial_segments":12,"chord_segments":24,"circumferential_segments":128},
               "component_audits":{p["name"]:p["audit"] for p in mesh["parts"]},
               "fused_export":{"executed":False,"status":"not_requested"},
               "aerodynamic_results":"unavailable_for_this_geometry_family"}
        if fused:make_fused(name,c,scad,metrics,group)
        summary["unmatched_conventional_family"][name]=group
        _write_json(out/"summary.json",summary)
        rows.append({"family":name,"causal_ring_control":False,"swept_area_m2":metrics["swept_area_m2"],
                     "rotor_volume_m3":metrics["rotor_volume_m3"],"polar_volume_moment_m5":metrics["polar_volume_moment_m5"],
                     "free_tip_gap_m":metrics["free_tip_clearance_m"],"ring_housing_gap_m":None})
    baseline=family["banded"];exact=geometry_metrics(baseline)["band_volume_m3"]*1e9
    for n in (24,48,96,192):
        mesh=build_mesh(baseline,radial_segments=3,axial_segments=4,circumferential_segments=n)
        ring=next(p for p in mesh["parts"] if p["name"]=="rotating_band")
        summary["mesh_convergence"].append({"circumferential_segments":n,
            "ring_volume_relative_error":ring["audit"]["signed_volume_mm3"]/exact-1,
            "topology_valid":ring["audit"]["valid"]})
    if fused:
        for label,nr,nz,nc in (("coarse",8,16,48),("fine",24,64,128)):
            scad=models/("banded."+label+".scad")
            scad.write_text(openscad_text(baseline,radial_segments=nr,axial_segments=nz,circumferential_segments=nc),encoding="utf-8")
            group={"label":label,"radial_segments":nr,"axial_segments":nz,"circumferential_segments":nc}
            make_fused("banded."+label,baseline,scad,geometry_metrics(baseline),group)
            summary["fused_convergence"].append(group)
        main=summary["matched_family"]["banded"]["fused_export"]
        summary["fused_convergence"].insert(1,{"label":"medium","radial_segments":12,"axial_segments":32,"circumferential_segments":96,"fused_export":main})
    groups=list(summary["matched_family"].values())+list(summary["unmatched_conventional_family"].values())
    geometry_ok=all(g["validation"]["valid"] and g["preview_topology_valid"] for g in groups)
    if fused:
        exports=[g["fused_export"] for g in groups]+[g["fused_export"] for g in summary["fused_convergence"]]
        missing=any(x["status"]=="unavailable" for x in exports)
        topology_ok=all(x["status"]=="exported" and x.get("audit",{}).get("valid_single_solid_surface",False) for x in exports)
        accuracy_ok=all(g["fused_export"].get("geometry_accuracy_pass",False) for g in groups)
        fused_ok=topology_ok and accuracy_ok
        summary["fused_status"]="pass" if fused_ok else "unavailable" if missing else "fail"
    else:fused_ok=True
    summary["status"]="pass" if geometry_ok and fused_ok else "fail"
    with (out/"geometry_family.csv").open("w",newline="",encoding="utf-8") as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    _write_json(out/"matching_contract.json",contracts)
    _write_json(out/"summary.json",summary)
    manifest={str(p.relative_to(out)):{"sha256":hashlib.sha256(p.read_bytes()).hexdigest(),"bytes":p.stat().st_size}
              for p in sorted(out.rglob("*")) if p.is_file() and p.name!="manifest.json"}
    _write_json(out/"manifest.json",manifest)
    return summary

if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",default="artifacts/geometry")
    parser.add_argument("--fused",action="store_true",help="Require executed OpenSCAD fused CAD checks")
    parser.add_argument("--previews",action="store_true")
    args=parser.parse_args()
    result=run_geometry_campaign(args.output,args.fused,args.previews,progress=print)
    print(json.dumps({"status":result["status"],"fused_status":result["fused_status"],"output":args.output}))
    sys.exit(0 if result["status"]=="pass" else 1)
