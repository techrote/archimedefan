"""Nominal geometry design-space study, with independent integral and CAD audits.

Accepted means only that the declared geometry rules were met. It does not mean
printable, balanced, structurally qualified, or acceptable at any operating RPM.
"""
from __future__ import annotations
from collections import Counter
from contextlib import contextmanager
import csv
from dataclasses import replace
import hashlib
from html import escape
from itertools import product
import json
from math import pi,radians
from pathlib import Path
import platform
from typing import Any
import numpy as np
from .geometry import (GeometryConfig,blade_thickness_mm,geometry_metrics,
                       radii_mm,require_valid,validate_geometry)


DEFAULT_AXES={
    "band_thickness_mm":[0.4,0.8,1.2,2.0,3.0,4.0],
    "housing_clearance_mm":[0.1,0.25,0.5,1.0,2.0],
    "blade_count":[3,6,12,24],
    "twist_deg":[20.0,50.0,70.0,100.0,140.0,170.0],
    "splitter_pattern":[[0,0.0],[1,0.2],[1,0.4],[1,0.65],[1,0.79],[2,0.4],[3,0.65]],
}


def independent_shell_integrals(config:GeometryConfig|dict[str,Any],samples_per_interval:int=256)->dict[str,float]:
    """Midpoint integration of radial shell occupancy, independently of metrics.

    The analytic implementation integrates blade polynomials with Gaussian
    quadrature and closed-form annuli. Here hub/ring/blade occupancy is sampled
    on non-overlapping radial intervals and integrated by the midpoint rule.
    This checks discretization, units and overlap accounting, not fluid physics.
    """
    c=require_valid(config);rr=radii_mm(c)
    if isinstance(samples_per_interval,bool) or not isinstance(samples_per_interval,int) or not 4<=samples_per_interval<=8192:
        raise ValueError("samples_per_interval must be an integer from 4 to 8192")
    lower=rr["bore"];upper=rr["band_outer"] if c.banded else rr["blade_tip"]
    split_inner=rr["blade_tip"]-(rr["blade_tip"]-rr["hub"])*c.splitter_span_fraction
    marks=[lower,upper,rr["hub"],rr["band_inner"],rr["blade_tip"],
           rr["hub"]+c.root_flare_span_mm,rr["blade_tip"]-c.root_flare_span_mm]
    if c.splitter_count_per_passage:marks.append(split_inner)
    cuts=sorted(set(x for x in marks if lower<=x<=upper))
    volume=polar=0.0
    for a,b in zip(cuts[:-1],cuts[1:]):
        dr=(b-a)/samples_per_interval
        r=a+(np.arange(samples_per_interval)+0.5)*dr
        occupied=np.zeros_like(r)
        exposed=(r>rr["hub"]) & (r<rr["blade_tip"])
        occupied[exposed]=c.blade_count*blade_thickness_mm(c,r[exposed])
        if c.splitter_count_per_passage:
            mask=exposed & (r>split_inner)
            occupied[mask]+=c.blade_count*c.splitter_count_per_passage*blade_thickness_mm(c,r[mask],splitter=True)
        full=(r<rr["hub"])
        if c.banded:full|=(r>rr["band_inner"])
        occupied[full]=2*pi*r[full]
        if np.any(occupied>2*pi*r+1e-10):raise ValueError("Shell occupancy exceeds a complete annulus")
        volume+=float(occupied.sum())*dr*c.axial_length_mm
        polar+=float((occupied*r*r).sum())*dr*c.axial_length_mm
    return {"rotor_volume_m3":volume*1e-9,"polar_volume_moment_m5":polar*1e-15}


def continuous_constraint_minima(config:GeometryConfig|dict[str,Any])->dict[str,float]:
    """Use the continuous extrema engine that also drives live acceptance."""
    from .geometry import _continuous_constraint_minima
    return _continuous_constraint_minima(require_valid(config))


def sampled_constraint_minima(config:GeometryConfig)->dict[str,float]:
    """Historical 129-radius rule, retained only as a sampling-error diagnostic."""
    c=config;rr=radii_mm(c);span=rr["blade_tip"]-rr["hub"]
    r=np.linspace(rr["hub"],rr["blade_tip"],129)
    k2=(radians(c.twist_deg)/c.axial_length_mm)**2+(radians(c.sweep_deg)/span)**2
    normal=float(np.min(blade_thickness_mm(c,r)/np.sqrt(1+k2*r*r)))
    gap=float(np.min(2*pi*r/c.blade_count-blade_thickness_mm(c,r)))
    if c.splitter_count_per_passage:
        r=np.linspace(rr["blade_tip"]-span*c.splitter_span_fraction,rr["blade_tip"],129)
        width=(blade_thickness_mm(c,r)+blade_thickness_mm(c,r,splitter=True))/2
        gap=min(gap,float(np.min(2*pi*r/(c.blade_count*(c.splitter_count_per_passage+1))-width)))
    return {"minimum_normal_thickness_mm":normal,"minimum_circumferential_passage_mm":gap}


def _write_json(path:Path,data:Any)->None:
    temp=path.with_name(path.name+".tmp")
    temp.write_text(json.dumps(data,indent=2,sort_keys=True,allow_nan=False)+"\n",encoding="utf-8")
    temp.replace(path)


def _reason(error:str)->str:
    if "Band is below" in error:return "band_below_declared_wall"
    if "Housing clearance is below" in error:return "housing_gap_below_declared_clearance"
    if "Join overlap" in error:return "join_overlap_exits_wall"
    if "normal thickness" in error:return "blade_below_declared_normal_wall"
    if "passage clearance" in error:return "insufficient_blade_or_splitter_passage"
    return "other_geometry_rule"


@contextmanager
def _solver_lock(path:str|Path|None):
    if path is None:
        yield
        return
    import fcntl
    p=Path(path);p.parent.mkdir(parents=True,exist_ok=True)
    with p.open("a") as stream:
        fcntl.flock(stream,fcntl.LOCK_EX)
        try:yield
        finally:fcntl.flock(stream,fcntl.LOCK_UN)


def _heatmap(path:Path,rows:list[dict[str,Any]],axes:dict[str,Any])->None:
    bands=axes["band_thickness_mm"];twists=axes["twist_deg"]
    cellw=108;cellh=57;left=140;top=105;width=left+len(twists)*cellw+25;height=top+len(bands)*cellh+90
    out=[f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" role="img" aria-label="Fraction of sampled combinations passing nominal geometry rules">',
         '<rect width="100%" height="100%" fill="#f5f7fa"/>',
         '<g font-family="sans-serif" fill="#142131">',
         '<text x="22" y="31" font-size="20">Geometry validity across the declared parameter grid</text>',
         '<text x="22" y="54" font-size="12">Accepted combinations / all combinations in each cell; this is not a probability of safety.</text>',
         '<text x="22" y="83" font-size="12">Band wall, mm</text>']
    for j,twist in enumerate(twists):out.append(f'<text x="{left+j*cellw+cellw/2}" y="83" text-anchor="middle" font-size="13">{escape(str(twist))}° twist</text>')
    for i,band in enumerate(bands):
        out.append(f'<text x="105" y="{top+i*cellh+32}" text-anchor="end" font-size="14">{escape(str(band))}</text>')
        for j,twist in enumerate(twists):
            selected=[r for r in rows if r["band_thickness_mm"]==band and r["twist_deg"]==twist]
            n=len(selected);accepted=sum(r["geometry_status"]=="accepted" for r in selected);fraction=accepted/n if n else 0
            # Sequential blue scale, not a green/red safety assessment.
            color=f'rgb({round(235-170*fraction)},{round(240-110*fraction)},{round(247-50*fraction)})'
            x=left+j*cellw;y=top+i*cellh
            out.append(f'<rect x="{x}" y="{y}" width="{cellw-3}" height="{cellh-3}" fill="{color}"/>')
            out.append(f'<text x="{x+cellw/2}" y="{y+25}" text-anchor="middle" font-size="16">{100*fraction:.1f}%</text>')
            out.append(f'<text x="{x+cellw/2}" y="{y+43}" text-anchor="middle" font-size="11">{accepted}/{n}</text>')
    out.extend([f'<text x="22" y="{height-42}" font-size="12">Other varied dimensions: housing gap, blade count, splitter count and radial span.</text>',
                f'<text x="22" y="{height-22}" font-size="12">Fixed proxy assumptions and rejection reasons are recorded in summary.json and cases.csv.</text>','</g></svg>'])
    path.write_text("\n".join(out)+"\n",encoding="utf-8")


def cad_subset()->dict[str,GeometryConfig]:
    c=GeometryConfig()
    return {"baseline":c,
            "thin_band_tight_gap":replace(c,band_thickness_mm=.8,housing_clearance_mm=.25),
            "steep_twist":replace(c,twist_deg=100),
            "long_outer_splitters":replace(c,splitter_count_per_passage=1,splitter_span_fraction=.79),
            "many_main_blades":replace(c,blade_count=24),
            "thick_band_dense_splitters":replace(c,band_thickness_mm=4,blade_count=12,splitter_count_per_passage=3,splitter_span_fraction=.65)}


def run_geometry_sweep(output_dir:str|Path,*,fused:bool=False,axes:dict[str,Any]|None=None,
                       solver_lock:str|Path|None=None,progress=None)->dict[str,Any]:
    if not isinstance(fused,bool):raise ValueError("fused must be Boolean")
    selected=json.loads(json.dumps(DEFAULT_AXES if axes is None else axes,allow_nan=False))
    if set(selected)!=set(DEFAULT_AXES):raise ValueError("Supply all and only the documented sweep axes")
    if any(not isinstance(v,list) or not v for v in selected.values()):raise ValueError("Every sweep axis needs a nonempty list")
    if any(not isinstance(p,list) or len(p)!=2 for p in selected["splitter_pattern"]):raise ValueError("Each splitter pattern is [count, span_fraction]")
    out=Path(output_dir);out.mkdir(parents=True,exist_ok=True)
    rows=[];reasons=Counter();cache={};constraint_cache={};base=GeometryConfig();accepted_values=[]
    combinations=product(*(selected[k] for k in DEFAULT_AXES))
    for i,(band,gap,count,twist,pattern) in enumerate(combinations):
        c=replace(base,band_thickness_mm=band,housing_clearance_mm=gap,blade_count=count,twist_deg=twist,
                  splitter_count_per_passage=pattern[0],splitter_span_fraction=pattern[1])
        v=validate_geometry(c)
        row={"case_id":f"g{i:05d}","band_thickness_mm":band,"housing_clearance_mm":gap,
             "blade_count":count,"twist_deg":twist,"splitter_count_per_passage":pattern[0],"splitter_span_fraction":pattern[1],
             "geometry_status":"accepted" if v["valid"] else "rejected","rejection_reasons":" | ".join(v["errors"]),
             "minimum_normal_thickness_mm":v["checks"].get("minimum_normal_thickness_mm"),
             "minimum_circumferential_passage_mm":v["checks"].get("minimum_circumferential_passage_mm"),
             "continuous_minimum_normal_thickness_mm":None,"continuous_minimum_circumferential_passage_mm":None,
             "sampled_minimum_normal_thickness_mm":None,"sampled_minimum_circumferential_passage_mm":None,
             "rotor_volume_m3":None,"polar_volume_moment_m5":None,"swept_area_m2":None,"section_blockage_fraction":None,
             "shell_volume_relative_error":None,"shell_polar_relative_error":None}
        for category in set(_reason(e) for e in v["errors"]):reasons[category]+=1
        if v["valid"]:
            # Gap and common axial twist leave this cylindrical occupancy invariant.
            key=(band,count,pattern[0],pattern[1])
            if key not in cache:
                m=geometry_metrics(c);q=independent_shell_integrals(c)
                cache[key]={k:m[k] for k in ("rotor_volume_m3","polar_volume_moment_m5","swept_area_m2","section_blockage_fraction")}
                cache[key].update(shell_volume_relative_error=q["rotor_volume_m3"]/m["rotor_volume_m3"]-1,
                                  shell_polar_relative_error=q["polar_volume_moment_m5"]/m["polar_volume_moment_m5"]-1)
            row.update(cache[key])
            check_key=key+(twist,)
            if check_key not in constraint_cache:constraint_cache[check_key]=sampled_constraint_minima(c)
            row.update({"continuous_"+k:v["checks"][k] for k in ("minimum_normal_thickness_mm","minimum_circumferential_passage_mm")})
            row.update({"sampled_"+k:value for k,value in constraint_cache[check_key].items()})
            accepted_values.append(row)
        rows.append(row)
        if progress and (i+1)%500==0:progress(f"Geometry sweep: {i+1} combinations evaluated")
    tolerance=1e-5
    audit_ok=all(abs(r[k])<=tolerance for r in accepted_values for k in ("shell_volume_relative_error","shell_polar_relative_error"))
    false_positives=[r["case_id"] for r in accepted_values if r["continuous_minimum_normal_thickness_mm"]<base.minimum_wall_mm-1e-10
                     or r["continuous_minimum_circumferential_passage_mm"]<=base.minimum_clearance_mm-1e-10]
    source_paths=[Path(__file__),Path(__file__).with_name("geometry.py"),Path(__file__).with_name("cad.py")]
    summary={"schema_version":1,"experiment":"nominal_geometry_design_space","python":platform.python_version(),
             "status":"in_progress","physical_rotor_qualified":False,"scope":"geometric_constraints_and_discretization_only",
             "axes":selected,"fixed_base_config":base.to_dict(),"case_count":len(rows),"accepted_count":len(accepted_values),
             "rejected_count":len(rows)-len(accepted_values),"reported_rejection_categories":dict(sorted(reasons.items())),
             "rejection_count_note":"A case may violate several rules. Early validation exits can leave later constraints unevaluated.",
             "source_sha256":{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in source_paths},
             "independent_integral_audit":{"method":"piecewise radial shell occupancy midpoint quadrature",
                "samples_per_interval":256,"distinct_occupancy_geometries":len(cache),"relative_tolerance":tolerance,
                "status":"pass" if audit_ok else "fail",
                "max_absolute_volume_relative_error":max((abs(r["shell_volume_relative_error"]) for r in accepted_values),default=None),
                "max_absolute_polar_relative_error":max((abs(r["shell_polar_relative_error"]) for r in accepted_values),default=None)},
             "continuous_constraint_audit":{"method":"stationary roots of piecewise polynomial thickness and passage functions",
                "note":"This continuous engine drives live acceptance; the historical 129-radius rule is retained only to quantify sampling error.",
                "status":"pass" if not false_positives else "fail","accepted_cases_failing_continuous_check":false_positives,
                "distinct_constraint_geometries":len(constraint_cache),
                "maximum_sampled_normal_overestimate_mm":max((r["sampled_minimum_normal_thickness_mm"]-r["continuous_minimum_normal_thickness_mm"] for r in accepted_values),default=None),
                "maximum_sampled_passage_overestimate_mm":max((r["sampled_minimum_circumferential_passage_mm"]-r["continuous_minimum_circumferential_passage_mm"] for r in accepted_values),default=None)},
             "accepted_ranges":{k:{"min":min(r[k] for r in accepted_values),"max":max(r[k] for r in accepted_values)} for k in
               ("rotor_volume_m3","polar_volume_moment_m5","swept_area_m2","section_blockage_fraction","minimum_normal_thickness_mm","minimum_circumferential_passage_mm",
                "continuous_minimum_normal_thickness_mm","continuous_minimum_circumferential_passage_mm")} if accepted_values else {},
             "cad_requested":fused,"cad_subset":{},
             "limitations":["Sampled finite grid, not an optimized design or a continuous feasible envelope",
                "Minimum wall and gap are explicit editable nominal assumptions, not printing or operating limits",
                "Local normal thickness uses the documented thin-surface approximation with continuous polynomial extrema",
                "Band thickness changes exposed blade radius, so swept area and solid volume change together",
                "No density, strength, speed, rotor balance, dynamic clearance or physical manufacturing qualification is inferred"]}
    with (out/"cases.csv").open("w",newline="",encoding="utf-8") as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    _heatmap(out/"geometry_validity.svg",rows,selected)
    _write_json(out/"summary.json",summary)
    cad_ok=True
    for name,c in cad_subset().items():
        item={"config":c.to_dict(),"validation":validate_geometry(c),"status":"not_requested"}
        if fused:
            from .cad import qualified_stl_export
            if progress:progress("Fused geometry sweep subset: "+name)
            with _solver_lock(solver_lock):
                result=qualified_stl_export(c,out/"cad"/(name+".stl"),radial_segments=24,axial_segments=32,circumferential_segments=128)
            item["status"]=result["geometry_status"]
            item["report"]=result
            cad_ok &= item["status"]=="pass"
        summary["cad_subset"][name]=item
        _write_json(out/"summary.json",summary)
    summary["status"]="pass" if audit_ok and not false_positives and cad_ok else "fail"
    _write_json(out/"summary.json",summary)
    _write_json(out/"manifest.json",{str(p.relative_to(out)):{"sha256":hashlib.sha256(p.read_bytes()).hexdigest(),"bytes":p.stat().st_size}
                for p in sorted(out.rglob("*")) if p.is_file() and p.name!="manifest.json"})
    return summary


if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",default="artifacts/geometry-sweep")
    parser.add_argument("--fused",action="store_true")
    parser.add_argument("--axes",default=None,help="Optional JSON file with all documented sweep axes")
    parser.add_argument("--solver-lock",default=None,help="Optional Unix advisory lock shared with other heavy local solvers")
    args=parser.parse_args()
    axes=json.loads(Path(args.axes).read_text()) if args.axes else None
    r=run_geometry_sweep(args.output,fused=args.fused,axes=axes,solver_lock=args.solver_lock,progress=print)
    print(json.dumps({k:r[k] for k in ("status","case_count","accepted_count","rejected_count","cad_requested")}))
    raise SystemExit(0 if r["status"]=="pass" else 1)
