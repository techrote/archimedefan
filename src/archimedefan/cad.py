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
    """Editable 2D Boolean union followed by a common axial twist.

    All rotor parts share the same constant twist; hub and band are axisymmetric.
    Unioning the section first avoids expensive repeated 3D mesh intersections.
    """
    c=require_valid(config)
    build_mesh(c,radial_segments=radial_segments,axial_segments=4,circumferential_segments=circumferential_segments,include_housing=False)
    if isinstance(axial_segments,bool) or not isinstance(axial_segments,int) or not 4<=axial_segments<=192:
        raise ValueError("axial_segments must be an integer from 4 to 192")
    values="\n".join(f"{name} = {json.dumps(value)};" for name,value in c.to_dict().items())
    return """// ARCHIMEDEFAN — editable geometric research proxy, dimensions mm.
// No original prototype CAD, print qualification or operating limit is supplied.
// Direct F6/CLI rendering has its own twist tessellation; it is NOT the audited export.
// For the symmetric audited mesh: python -m archimedefan.cad config.json --output rotor.fused.stl
// The audited path requires volume and polar moment within 0.5% of the continuous proxy.
// This is numerical geometry verification, not manufacturing or operating qualification.
// Tangential blade thickness is arc width; root collars are NOT true fillets.
// export_part: \"rotor\", \"housing\", or \"assembly\".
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
function profile_point(side,i,phase,splitter)=
    let(r0=splitter?rt-span*splitter_span_fraction:rh-join_overlap_mm,
        r1=rt+(banded?join_overlap_mm:0),
        r=r0+(r1-r0)*i/radial_segments,
        a=phase+sweep_deg*(r-rh)/span+side*thick(r,splitter)/(2*r)*180/PI)
    [r*cos(a),r*sin(a)];
module blade_profile(phase,splitter=false){
    polygon(points=concat(
        [for(i=[0:radial_segments]) profile_point(-1,i,phase,splitter)],
        [for(i=[radial_segments:-1:0]) profile_point(1,i,phase,splitter)]));
}
module annulus(inside,outside){
    difference(){circle(r=outside);if(inside>0)circle(r=inside);}
}
module rotor_profile(){
    union(){
        annulus(rb,rh);
        if(banded)annulus(ri,ro);
        for(i=[0:blade_count-1]){
            blade_profile(i*360/blade_count);
            if(splitter_count_per_passage>0)
              for(j=[1:splitter_count_per_passage])
                blade_profile(i*360/blade_count+j*360/(blade_count*(splitter_count_per_passage+1)),true);
        }
    }
}
module rotor(){
    // OpenSCAD's positive linear_extrude twist is clockwise seen from +z.
    // Our cylindrical theta increases counter-clockwise, hence the minus sign.
    translate([0,0,-axial_length_mm/2])
      linear_extrude(height=axial_length_mm,twist=-twist_deg,slices=axial_segments,convexity=20)
        rotor_profile();
}
module housing(){
    difference(){cylinder(h=axial_length_mm,r=rhous+housing_wall_mm,center=true);
                 cylinder(h=axial_length_mm+2,r=rhous,center=true);}
}
assert(outer_diameter_mm>hub_diameter_mm+2*band_thickness_mm,"No blade span");
assert(bore_diameter_mm>=0 && bore_diameter_mm<hub_diameter_mm,"Invalid hub bore");
assert(blade_count>=2 && blade_count<=24 && floor(blade_count)==blade_count,"Invalid blade count");
assert(banded || splitter_count_per_passage==0,"Unsupported unattached splitters");
assert(splitter_span_fraction>=0 && splitter_span_fraction<.8,"Invalid splitter span");
assert((splitter_span_fraction==0)==(splitter_count_per_passage==0),"Splitter span/count mismatch");
assert(root_flare_span_mm>0 && blade_thickness_mm>0,"Non-positive thickness input");
assert(join_overlap_mm>0 && join_overlap_mm<band_thickness_mm,"Invalid join overlap");
assert(housing_clearance_mm>=minimum_clearance_mm && minimum_clearance_mm>0,"Invalid housing clearance");
if(export_part=="rotor")rotor();
else if(export_part=="housing")housing();
else {rotor();color([.55,.65,.75,.3])housing();}
'''


def _twist_prismatic_mesh(vertices:np.ndarray,faces:np.ndarray,twist_deg:float,segments:int)->tuple[np.ndarray,np.ndarray,dict[str,Any]]:
    """Twist a verified prismatic section with symmetric side triangulation.

    Ordinary diagonal loft triangles can add a first-order signed-volume bias
    to thin blades. Four triangles about a midpoint rotated at the half-step
    remove that directional bias while retaining the exact cap triangulation.
    """
    if isinstance(segments,bool) or not isinstance(segments,int) or not 4<=segments<=192:
        raise ValueError("Twist segments must be an integer 4..192")
    if not np.isfinite(twist_deg):raise ValueError("Twist must be finite")
    zmin=float(vertices[:,2].min());zmax=float(vertices[:,2].max());length=zmax-zmin
    if length<=0:raise ValueError("Prismatic source has zero axial extent")
    tolerance=max(length,1.)*2e-6
    bottom=faces[np.all(np.abs(vertices[faces,2]-zmin)<tolerance,axis=1)]
    if not len(bottom):raise ValueError("Prismatic source has no bottom-cap triangles")
    selected=np.unique(bottom.reshape(-1))
    lookup={int(old):i for i,old in enumerate(selected)}
    cap=np.array([[lookup[int(i)] for i in tri] for tri in bottom],int)
    xy=vertices[selected,:2]
    d1=xy[cap[:,1]]-xy[cap[:,0]];d2=xy[cap[:,2]]-xy[cap[:,0]]
    area=-float(np.sum(d1[:,0]*d2[:,1]-d1[:,1]*d2[:,0]))/2
    if area<=0:raise ValueError("Bottom cap is not consistently outward-oriented")
    edges=np.vstack([cap[:,[0,1]],cap[:,[1,2]],cap[:,[2,0]]])
    _,inverse,counts=np.unique(np.sort(edges,axis=1),axis=0,return_inverse=True,return_counts=True)
    boundary=edges[counts[inverse]==1]
    count=len(xy);points=[];triangles=[]
    for level in range(segments+1):
        angle=radians(float(twist_deg))*level/segments
        rot=np.array([[cos(angle),-sin(angle)],[sin(angle),cos(angle)]])
        coords=xy@rot.T;z=zmin+length*level/segments
        points.extend(np.column_stack([coords,np.full(count,z)]).tolist())
    triangles.extend(cap.tolist())
    triangles.extend((cap[:,::-1]+segments*count).tolist())
    for level in range(segments):
        angle=radians(float(twist_deg))*(level+.5)/segments
        rot=np.array([[cos(angle),-sin(angle)],[sin(angle),cos(angle)]])
        z=zmin+length*(level+.5)/segments
        for a,b in boundary:
            midpoint=((xy[a]+xy[b])/2)@rot.T
            center=len(points);points.append([float(midpoint[0]),float(midpoint[1]),z])
            quad=[level*count+int(a),(level+1)*count+int(a),(level+1)*count+int(b),level*count+int(b)]
            triangles.extend([[quad[j],quad[(j+1)%4],center] for j in range(4)])
    v=np.asarray(points,float);f=np.asarray(triangles,int)
    # A cap triangulator may add interior vertices; intermediate unused copies
    # must be pruned so connected-component auditing remains meaningful.
    used,indices=np.unique(f,return_inverse=True);v=v[used];f=indices.reshape(-1,3)
    audit=mesh_audit(v,f)
    if not audit["valid"]:raise ValueError("Symmetric twist failed closed-mesh audit")
    analytic=area*length
    return v,f,{"twist_deg":float(twist_deg),"axial_segments":segments,"profile_area_mm2":area,
                "exact_profile_twist_volume_mm3":analytic,
                "relative_volume_error_against_profile":audit["signed_volume_mm3"]/analytic-1,
                "construction":"four_side_triangles_about_rotated_half_step_midpoint"}


def _fused_stl_bytes(vertices:np.ndarray,faces:np.ndarray)->bytes:
    t=vertices[faces];n=np.cross(t[:,1]-t[:,0],t[:,2]-t[:,0]);length=np.linalg.norm(n,axis=1)
    if np.any(length<=0):raise ValueError("Degenerate triangle in fused mesh")
    n=n/length[:,None]
    data=bytearray(b"ARCHIMEDEFAN BOOLEAN SECTION + SYMMETRIC TWIST; MM; RESEARCH PROXY".ljust(80,b" "))
    data.extend(struct.pack("<I",len(t)))
    for normal,triangle in zip(n,t):data.extend(struct.pack("<12fH",*normal,*triangle.reshape(-1),0))
    return bytes(data)


def render_openscad(scad_path:str|Path,stl_path:str|Path,*,timeout_seconds:float=180)->dict[str,Any]:
    """Execute CAD union; generated helical rotors receive a conservative twist mesh.

    Conventional and other supplied SCAD files use direct OpenSCAD 3D rendering.
    The helical generator shares one twist across the complete rotor section,
    permitting an untwisted Boolean solve followed by explicit symmetric lofting.
    """
    import re
    import tempfile
    executable=shutil.which("openscad")
    if not executable:return {"executed":False,"status":"unavailable","reason":"OpenSCAD executable not installed"}
    source=Path(scad_path).read_text(encoding="utf-8")
    def parameter(name):
        match=re.search(r"^"+re.escape(name)+r"\s*=\s*([^;]+);",source,re.MULTILINE)
        return json.loads(match.group(1)) if match else None
    conservative=False;twist=None;segments=None
    if "module rotor_profile()" in source:
        try:
            twist=parameter("twist_deg");segments=parameter("axial_segments")
            conservative=parameter("export_part")=="rotor" and isinstance(twist,(int,float)) and isinstance(segments,int)
        except (TypeError,ValueError):pass
    target=Path(stl_path);target.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="archimedefan-cad-",dir=target.parent) as temp:
        temporary=Path(temp)/"boolean.stl"
        command=[executable,"--export-format","binstl","-o",str(temporary)]
        if conservative:command.extend(["-D","twist_deg=0"])
        command.append(str(scad_path))
        process=subprocess.run(command,capture_output=True,text=True,timeout=timeout_seconds)
        ok=process.returncode==0 and temporary.exists() and temporary.stat().st_size>84
        report={"executed":True,"status":"exported" if ok else "failed","returncode":process.returncode,
                "stdout":process.stdout,"stderr":process.stderr,"path":str(stl_path),
                "construction":"direct_openscad_boolean",
                "note":"Computational geometry only; no structural or manufacturing qualification"}
        if ok:
            if conservative:
                v,f=read_stl(temporary)
                v,f,detail=_twist_prismatic_mesh(v,f,float(twist),segments)
                temporary.write_bytes(_fused_stl_bytes(v,f))
                report["construction"]="openscad_planar_boolean_then_symmetric_twist"
                report["twist_mesh"]=detail
            temporary.replace(target)
        return report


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


def qualified_stl_export(config:dict[str,Any]|GeometryConfig,destination:str|Path,*,family:str|None=None,
                         radial_segments:int|None=None,axial_segments:int=64,chord_segments:int=24,
                         circumferential_segments:int=128)->dict[str,Any]:
    """Export and audit a fused research mesh from an edited configuration.

    The 0.5% gate concerns geometric discretization of volume and polar moment.
    It does not establish a manufacturing tolerance or a safe physical rotor.
    """
    import hashlib
    if isinstance(config,dict) and "geometry_family" in config:
        if config["geometry_family"]!="conventional_axial_unmatched" or not isinstance(config.get("config"),dict):
            raise ValueError("Unsupported geometry-family wrapper")
        if family not in (None,"conventional"):
            raise ValueError("Explicit family conflicts with the conventional geometry wrapper")
        config=config["config"];family="conventional"
    family=family or "helical"
    if radial_segments is None:radial_segments=12 if family=="conventional" else 24
    target=Path(destination)
    if target.suffix.lower()!=".stl":raise ValueError("Destination must have an .stl extension")
    target.parent.mkdir(parents=True,exist_ok=True)
    if family=="helical":
        c=require_valid(config);metrics=geometry_metrics(c)
        source=openscad_text(c,radial_segments=radial_segments,axial_segments=axial_segments,
                             circumferential_segments=circumferential_segments)
    elif family=="conventional":
        from .conventional_geometry import ConventionalConfig,conventional_metrics,conventional_openscad_text
        c=config if isinstance(config,ConventionalConfig) else ConventionalConfig.from_mapping(config)
        metrics=conventional_metrics(c)
        source=conventional_openscad_text(c,radial_segments=radial_segments,chord_segments=chord_segments,
                                         circumferential_segments=circumferential_segments)
    else:raise ValueError("family must be helical or conventional")
    scad=target.with_suffix(".scad");parameters=target.with_suffix(".parameters.json")
    scad.write_text(source,encoding="utf-8")
    parameter_document=({"geometry_family":"conventional_axial_unmatched","config":c.to_dict()}
                        if family=="conventional" else c.to_dict())
    parameters.write_text(json.dumps(parameter_document,indent=2,sort_keys=True,allow_nan=False)+"\n",encoding="utf-8")
    try:
        result=render_openscad(scad,target,timeout_seconds=300)
    except (OSError,ValueError,subprocess.TimeoutExpired) as exc:
        result={"executed":True,"status":"failed","error":str(exc)}
    result["render_status"]=result["status"]
    result["scope"]="geometric_discretization_only"
    result["physical_rotor_qualified"]=False
    result["relative_volume_and_inertia_tolerance"]=.005
    result["config"]=c.to_dict()
    result["family"]=family
    result["tessellation"]={"radial_segments":radial_segments,"axial_segments":axial_segments,"chord_segments":chord_segments,"circumferential_segments":circumferential_segments}
    result["metrics"]=metrics
    result["source_sha256"]=hashlib.sha256(source.encode("utf-8")).hexdigest()
    result["geometry_status"]="fail"
    if result["render_status"]=="exported":
        try:
            audit=audit_stl(target)
            result["audit"]=audit
            result["relative_volume_error"]=audit["signed_volume_mm3"]/(metrics["rotor_volume_m3"]*1e9)-1
            result["relative_polar_volume_moment_error"]=audit["polar_volume_moment_mm5"]/(metrics["polar_volume_moment_m5"]*1e15)-1
            valid=(audit["valid_single_solid_surface"] and abs(result["relative_volume_error"])<=.005
                   and abs(result["relative_polar_volume_moment_error"])<=.005)
            result["geometry_status"]="pass" if valid else "fail"
            result["stl_sha256"]=hashlib.sha256(target.read_bytes()).hexdigest()
        except (OSError,ValueError,KeyError,struct.error) as exc:
            result.update(status="failed",audit_status="failed",error=str(exc))
    report=target.with_suffix(".audit.json")
    result["files"]={"stl":str(target),"editable_scad":str(scad),"parameters":str(parameters),"audit":str(report)}
    report.write_text(json.dumps(result,indent=2,sort_keys=True,allow_nan=False)+"\n",encoding="utf-8")
    return result


def _main()->int:
    import argparse
    parser=argparse.ArgumentParser(description="Export an independently audited fused research mesh; no physical qualification.")
    parser.add_argument("config",help="Edited parameter JSON")
    parser.add_argument("--output",required=True,help="Destination .stl; also writes SCAD, parameters and audit JSON")
    parser.add_argument("--family",choices=["helical","conventional"],default=None,help="Bare JSON defaults to helical; exported conventional wrapper is detected automatically")
    parser.add_argument("--radial-segments",type=int,default=None,help="Default24 for helical,12 for conventional")
    parser.add_argument("--axial-segments",type=int,default=64)
    parser.add_argument("--chord-segments",type=int,default=24)
    parser.add_argument("--circumferential-segments",type=int,default=128)
    args=parser.parse_args()
    try:
        config=json.loads(Path(args.config).read_text(encoding="utf-8"))
        result=qualified_stl_export(config,args.output,family=args.family,radial_segments=args.radial_segments,
                                    axial_segments=args.axial_segments,chord_segments=args.chord_segments,
                                    circumferential_segments=args.circumferential_segments)
        print(json.dumps({"geometry_status":result["geometry_status"],"scope":result["scope"],
                          "volume_error":result.get("relative_volume_error"),
                          "polar_moment_error":result.get("relative_polar_volume_moment_error"),
                          "files":result["files"]},allow_nan=False))
        return 0 if result["geometry_status"]=="pass" else 1
    except (ValueError,OSError,subprocess.TimeoutExpired) as exc:
        print(json.dumps({"geometry_status":"fail","error":str(exc)}))
        return 1

if __name__=="__main__":
    raise SystemExit(_main())
