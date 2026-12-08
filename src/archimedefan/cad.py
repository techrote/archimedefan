"""Portable editable CAD and labelled mesh exports for research proxies.

OBJ/STL preview exports contain overlapping closed components. OpenSCAD performs
an actual Boolean union when rendered. Optional CadQuery exports a fused STEP
solid; it is a different tessellation of the same documented proxy family.
"""
from __future__ import annotations
import json
from math import cos, pi, radians, sin
from pathlib import Path
import shutil
import struct
import subprocess
from typing import Any
import numpy as np
from .geometry import (GeometryConfig, blade_thickness_mm, build_mesh, geometry_metrics,
                       mesh_audit, radii_mm, require_valid)


def obj_text(mesh:dict[str,Any])->str:
    lines=["# Archimedefan research proxy; millimetres", "# Closed components overlap at joins; not a fused manufacturing mesh"]
    lines.extend("v %.10g %.10g %.10g"%tuple(v) for v in mesh["vertices"])
    for part in mesh["parts"]:
        lines.extend(["g "+part["name"],"# role "+part["role"]])
        start=part["face_start"]
        lines.extend("f %d %d %d"%tuple(i+1 for i in f) for f in mesh["faces"][start:start+part["face_count"]])
    return "\n".join(lines)+"\n"


def stl_bytes(mesh:dict[str,Any],include_stationary:bool=False)->bytes:
    """Binary *assembly preview* STL, deliberately not labelled a fused rotor."""
    if not isinstance(include_stationary,bool):raise ValueError("include_stationary must be Boolean")
    faces=[]
    for p in mesh["parts"]:
        if p["role"]=="rotor" or include_stationary:
            start=p["face_start"]; faces.extend(mesh["faces"][start:start+p["face_count"]])
    v=np.asarray(mesh["vertices"],float); tri=v[np.asarray(faces,int)]
    normal=np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0]); norm=np.linalg.norm(normal,axis=1)
    normal=normal/np.where(norm[:,None]>0,norm[:,None],1)
    data=bytearray(b"ARCHIMEDEFAN PROXY PREVIEW; MM; OVERLAPPING COMPONENTS; NOT QUALIFIED".ljust(80,b" "))
    data.extend(struct.pack("<I",len(tri)))
    for n,t in zip(normal,tri):data.extend(struct.pack("<12fH",*n,*t.reshape(-1),0))
    return bytes(data)


def export_obj(mesh:dict[str,Any],path:str|Path)->Path:
    p=Path(path); p.write_text(obj_text(mesh),encoding="utf-8"); return p


def export_stl(mesh:dict[str,Any],path:str|Path,include_stationary:bool=False)->Path:
    p=Path(path); p.write_bytes(stl_bytes(mesh,include_stationary)); return p


def openscad_text(config:GeometryConfig|dict[str,Any]|None=None,*,radial_segments:int=24,axial_segments:int=64,circumferential_segments:int=128)->str:
    c=require_valid(config)
    # Reuse mesh argument validation without producing the larger export mesh.
    build_mesh(c,radial_segments=radial_segments,axial_segments=4,circumferential_segments=circumferential_segments,include_housing=False)
    if isinstance(axial_segments,bool) or not isinstance(axial_segments,int) or not 4<=axial_segments<=192:
        raise ValueError("axial_segments must be an integer from 4 to 192")
    values="\n".join(f"{name} = {json.dumps(value)};" for name,value in c.to_dict().items())
    return """// ARCHIMEDEFAN — editable geometric research proxy, dimensions mm.
// No original prototype CAD, print qualification or operating limit is supplied.
// F6/CLI rendering produces a Boolean union. Preview components overlap at joins.
// Tangential blade thickness is arc width; root collars are NOT true fillets.
// export_part: \"rotor\", \"housing\", or \"assembly\" (separate moving/stationary bodies).
"""+values+f"""
export_part = "rotor";
radial_segments = {radial_segments};
axial_segments = {axial_segments};
$fn = {circumferential_segments};
"""+r'''
ro=outer_diameter_mm/2;
ri=ro-band_thickness_mm;
rh=hub_diameter_mm/2;
rb=bore_diameter_mm/2;
rt=(!banded && reference_mode=="equal_envelope") ? ro : ri;
rhous=(!banded && reference_mode=="equal_clearance" ? rt : ro)+housing_clearance_mm;
span=rt-rh;
function bump(d)=let(x=max(0,min(1,1-max(d,0)/root_flare_span_mm))) x*x*(3-2*x);
function thick(r,splitter=false)=blade_thickness_mm+root_flare_mm*((splitter?0:bump(r-rh))+bump(rt-r));
function pidx(s,i,j)=(s*(radial_segments+1)+i)*(axial_segments+1)+j;
function bpoint(s,i,j,phase,splitter)=
    let(r0=splitter?rt-span*splitter_span_fraction:rh-join_overlap_mm,
        r1=rt+(banded?join_overlap_mm:0),
        r=r0+(r1-r0)*i/radial_segments,
        z=axial_length_mm*(j/axial_segments-.5),
        a=phase+twist_deg*j/axial_segments+sweep_deg*(r-rh)/span
          +(s==0?-1:1)*thick(r,splitter)/(2*r)*180/PI)
    [r*cos(a),r*sin(a),z];
function reverse_triangle(t)=[t[2],t[1],t[0]];
function quad(a,b,c,d)=[[a,b,c],[a,c,d]];
module blade(phase,splitter=false) {
    points=[for(s=[0:1],i=[0:radial_segments],j=[0:axial_segments]) bpoint(s,i,j,phase,splitter)];
    // The Python builder uses right-hand outward normals. OpenSCAD polyhedron
    // requires the opposite vertex winding; reverse each triangle below.
    outward=concat(
       [for(i=[0:radial_segments-1],j=[0:axial_segments-1]) each
          quad(pidx(0,i,j),pidx(0,i+1,j),pidx(0,i+1,j+1),pidx(0,i,j+1))],
       [for(i=[0:radial_segments-1],j=[0:axial_segments-1]) each
          quad(pidx(1,i,j),pidx(1,i,j+1),pidx(1,i+1,j+1),pidx(1,i+1,j))],
       [for(j=[0:axial_segments-1]) each quad(pidx(0,0,j),pidx(0,0,j+1),pidx(1,0,j+1),pidx(1,0,j))],
       [for(j=[0:axial_segments-1]) each quad(pidx(0,radial_segments,j),pidx(1,radial_segments,j),pidx(1,radial_segments,j+1),pidx(0,radial_segments,j+1))],
       [for(i=[0:radial_segments-1]) each quad(pidx(0,i,0),pidx(1,i,0),pidx(1,i+1,0),pidx(0,i+1,0))],
       [for(i=[0:radial_segments-1]) each quad(pidx(0,i,axial_segments),pidx(0,i+1,axial_segments),pidx(1,i+1,axial_segments),pidx(1,i,axial_segments))]);
    polyhedron(points=points,faces=[for(t=outward) reverse_triangle(t)],convexity=12);
}
module tube(inside,outside){
    difference(){cylinder(h=axial_length_mm,r=outside,center=true);
                 if(inside>0)cylinder(h=axial_length_mm+2,r=inside,center=true);}
}
module rotor(){
    union(){
        tube(rb,rh);
        if(banded)tube(ri,ro);
        for(i=[0:blade_count-1]){
            blade(i*360/blade_count);
            if(splitter_count_per_passage>0)
              for(j=[1:splitter_count_per_passage])
                blade(i*360/blade_count+j*360/(blade_count*(splitter_count_per_passage+1)),true);
        }
    }
}
assert(outer_diameter_mm>hub_diameter_mm+2*band_thickness_mm,"No blade span");
assert(bore_diameter_mm<hub_diameter_mm,"Invalid hub bore");
assert(banded || splitter_count_per_passage==0,"Unsupported unattached splitters");
assert(splitter_span_fraction>=0 && splitter_span_fraction<.8,"Invalid splitter span");
assert(housing_clearance_mm>0,"Non-positive housing clearance");
if(export_part=="rotor")rotor();
else if(export_part=="housing")tube(rhous,rhous+housing_wall_mm);
else {rotor();color([.55,.65,.75,.3])tube(rhous,rhous+housing_wall_mm);}
'''


def render_openscad(scad_path:str|Path,stl_path:str|Path,*,timeout_seconds:float=180)->dict[str,Any]:
    executable=shutil.which("openscad")
    if not executable:return {"executed":False,"status":"unavailable","reason":"OpenSCAD executable not installed"}
    result=subprocess.run([executable,"-o",str(stl_path),str(scad_path)],capture_output=True,text=True,timeout=timeout_seconds)
    ok=result.returncode==0 and Path(stl_path).exists() and Path(stl_path).stat().st_size>84
    return {"executed":True,"status":"exported" if ok else "failed","returncode":result.returncode,
            "stdout":result.stdout,"stderr":result.stderr,"path":str(stl_path),
            "note":"Boolean-union CAD export only; no structural or manufacturing qualification"}


def _cadquery_shape(config:GeometryConfig,radial_segments:int=24):
    """Construct a fused twisted-extrusion CAD proxy with the optional OCCT kernel."""
    import cadquery as cq
    c=require_valid(config); rr=radii_mm(c); span=rr["blade_tip"]-rr["hub"]
    def tube(inner,outer):
        p=cq.Workplane("XY").workplane(offset=-c.axial_length_mm/2).circle(outer)
        if inner>0:p=p.circle(inner)
        return p.extrude(c.axial_length_mm).val()
    def plate(splitter=False):
        a=rr["blade_tip"]-span*c.splitter_span_fraction if splitter else rr["hub"]-c.join_overlap_mm
        b=rr["blade_tip"]+(c.join_overlap_mm if c.banded else 0)
        marks=[rr["hub"],rr["hub"]+c.root_flare_span_mm,rr["blade_tip"]-c.root_flare_span_mm,rr["blade_tip"]]
        radial=sorted(set(np.linspace(a,b,radial_segments+1).tolist()+[x for x in marks if a<x<b]))
        points=[]
        for side,rs in ((-1,radial),(1,list(reversed(radial)))):
            for r in rs:
                theta=radians(c.sweep_deg)*(r-rr["hub"])/span+side*float(blade_thickness_mm(c,r,splitter=splitter))/(2*r)
                points.append((r*cos(theta),r*sin(theta)))
        return cq.Workplane("XY").workplane(offset=-c.axial_length_mm/2).polyline(points).close().twistExtrude(c.axial_length_mm,c.twist_deg).val()
    rotor=tube(rr["bore"],rr["hub"])
    parts=[tube(rr["band_inner"],rr["band_outer"])] if c.banded else []
    main=plate(); splitter=plate(True) if c.splitter_count_per_passage else None
    for i in range(c.blade_count):
        parts.append(main.rotate((0,0,0),(0,0,1),360*i/c.blade_count))
        for j in range(c.splitter_count_per_passage):
            parts.append(splitter.rotate((0,0,0),(0,0,1),360*(i+(j+1)/(c.splitter_count_per_passage+1))/c.blade_count))
    rotor=rotor.fuse(*parts).clean()
    return rotor,tube(rr["housing_inner"],rr["housing_outer"])


def export_step(config:GeometryConfig|dict[str,Any],path:str|Path,*,include_housing:bool=False,radial_segments:int=24)->dict[str,Any]:
    import cadquery as cq
    c=require_valid(config)
    rotor,housing=_cadquery_shape(c,radial_segments)
    valid=rotor.isValid(); solids=len(rotor.Solids())
    if not valid or solids!=1:raise RuntimeError(f"CAD rotor failed validity/connected-solid gate: valid={valid}, solids={solids}")
    shape=cq.Compound.makeCompound([rotor,housing]) if include_housing else rotor
    cq.exporters.export(shape,str(path))
    box=rotor.BoundingBox(); analytic=geometry_metrics(c)["rotor_volume_m3"]*1e9
    return {"status":"exported","kernel":"CadQuery/OCCT","cad_valid":bool(valid),"rotor_solids":solids,
            "rotor_volume_mm3":float(rotor.Volume()),"analytic_volume_mm3":analytic,
            "volume_relative_error":float(rotor.Volume()/analytic-1),
            "bounds_mm":[box.xlen,box.ylen,box.zlen],"path":str(path),
            "radial_segments":radial_segments,"include_housing":include_housing,
            "note":"Radially polygonal profile with continuous twisted extrusion; no real-prototype or structural qualification"}


def export_geometry(config:GeometryConfig|dict[str,Any]|None,directory:str|Path,formats:tuple[str,...]=("json","obj","scad"),*,name:str="geometry")->dict[str,Any]:
    if not name or Path(name).name!=name or name in (".",".."):
        raise ValueError("Export name must be a plain filename stem")
    allowed={"json","obj","stl","scad","step"}
    if set(formats)-allowed:raise ValueError("Unsupported export format")
    c=require_valid(config); root=Path(directory); root.mkdir(parents=True,exist_ok=True)
    mesh=None; paths={}; cad_status=None
    for fmt in formats:
        p=root/(name+"."+fmt)
        if fmt=="json":p.write_text(json.dumps(c.to_dict(),indent=2,allow_nan=False)+"\n")
        elif fmt=="scad":p.write_text(openscad_text(c),encoding="utf-8")
        elif fmt=="step":cad_status=export_step(c,p)
        else:
            if mesh is None:mesh=build_mesh(c)
            if fmt=="obj":export_obj(mesh,p)
            else:export_stl(mesh,p)
        paths[fmt]=str(p)
    return {"paths":paths,"cad_status":cad_status,"geometry_metrics":geometry_metrics(c)}


def read_stl(path:str|Path)->tuple[np.ndarray,np.ndarray]:
    """Read standard binary or ASCII STL and weld exactly equal stored vertices."""
    raw=Path(path).read_bytes()
    if len(raw)>=84 and 84+50*struct.unpack_from('<I',raw,80)[0]==len(raw):
        n=struct.unpack_from('<I',raw,80)[0]
        dtype=np.dtype([('normal','<f4',(3,)),('points','<f4',(3,3)),('attribute','<u2')])
        vertices=np.frombuffer(raw,offset=84,count=n,dtype=dtype)['points'].reshape(-1,3).astype(float)
    else:
        lines=raw.decode('ascii').splitlines()
        vertices=np.asarray([[float(x) for x in line.split()[1:4]] for line in lines if line.lstrip().startswith('vertex ')],float)
    if vertices.ndim!=2 or vertices.shape[1]!=3 or len(vertices)%3:
        raise ValueError('Malformed STL triangle vertex data')
    points,index=np.unique(vertices,axis=0,return_inverse=True)
    return points,index.reshape(-1,3)


def audit_stl(path:str|Path)->dict[str,Any]:
    v,f=read_stl(path); result=mesh_audit(v,f)
    parent=np.arange(len(v))
    def root(i):
        while parent[i]!=i:
            parent[i]=parent[parent[i]];i=parent[i]
        return i
    for triangle in f:
        a=root(int(triangle[0]))
        for i in triangle[1:]:parent[root(int(i))]=a
    components=len({root(i) for i in range(len(v))})
    result.update(connected_components=components,bounds_mm=(v.max(axis=0)-v.min(axis=0)).tolist(),
                  filename=Path(path).name,interpretation='Mesh validity only; no manufacturing or rotor qualification')
    result['valid_single_solid_surface']=bool(result['valid'] and components==1)
    return result
