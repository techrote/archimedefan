"""Separate conventional axial reference; never a causal ring-effect control.

Cylindrically wrapped symmetric NACA four-digit thickness profile, with an
explicit blunt trailing edge. There are no calibrated low-Re fan section polars.
"""
from __future__ import annotations
from dataclasses import asdict, dataclass, fields, replace
from math import cos, isfinite, pi, radians, sin
from typing import Any, Mapping
import numpy as np
from .geometry import _orient, _tube, mesh_audit

@dataclass(frozen=True)
class ConventionalConfig:
    outer_diameter_mm: float = 160.0
    hub_diameter_mm: float = 40.0
    bore_diameter_mm: float = 8.0
    axial_envelope_mm: float = 60.0
    housing_clearance_mm: float = 1.0
    housing_wall_mm: float = 3.0
    blade_count: int = 6
    chord_root_mm: float = 20.0
    chord_tip_mm: float = 28.0
    pitch_root_deg: float = 55.0
    pitch_tip_deg: float = 25.0
    sweep_deg: float = 0.0
    thickness_ratio: float = 0.12
    trailing_edge_thickness_mm: float = 0.8
    root_overlap_mm: float = 0.6
    minimum_clearance_mm: float = 0.25
    minimum_wall_mm: float = 0.8

    def to_dict(self)->dict[str,Any]:
        return asdict(self)

    @classmethod
    def from_mapping(cls,value:Mapping[str,Any])->"ConventionalConfig":
        if not isinstance(value,Mapping):raise ValueError("Conventional parameters must be an object")
        unknown=sorted(set(value)-{f.name for f in fields(cls)})
        if unknown:raise ValueError("Unknown conventional parameter(s): "+", ".join(unknown))
        return cls(**dict(value))

def _cfg(c):
    return c if isinstance(c,ConventionalConfig) else ConventionalConfig.from_mapping({} if c is None else c)

def section(c:ConventionalConfig,radius_mm:float)->dict[str,float]:
    h=c.hub_diameter_mm/2; t=c.outer_diameter_mm/2
    q=(radius_mm-h)/(t-h)
    chord=c.chord_root_mm+q*(c.chord_tip_mm-c.chord_root_mm)
    beta=c.pitch_root_deg+q*(c.pitch_tip_deg-c.pitch_root_deg)
    return {"radius_mm":float(radius_mm),"chord_mm":float(chord),"pitch_from_tangent_deg":float(beta),
            "solidity":float(c.blade_count*chord/(2*pi*radius_mm))}

def _half_thickness(c:ConventionalConfig,u:np.ndarray,chord:float)->np.ndarray:
    # NACA-TR-460 finite-TE polynomial. The u^4 correction is a declared change,
    # not part of the original NACA section: it sets the requested blunt TE.
    yt=5*c.thickness_ratio*chord*(.2969*np.sqrt(u)-.1260*u-.3516*u*u+.2843*u**3-.1015*u**4)
    natural_te=5*c.thickness_ratio*chord*(.2969-.1260-.3516+.2843-.1015)
    return yt+(.5*c.trailing_edge_thickness_mm-natural_te)*u**4

def validate_conventional(config:ConventionalConfig|Mapping[str,Any]|None=None)->dict[str,Any]:
    errors=[]; checks={}
    def result():
        return {"valid":not errors,"errors":errors,"checks":checks,
                "warnings":["Separate unmeasured conventional reference; chord, pitch, section and solidity differ from the helical fan",
                            "NACA thickness geometry does not validate low-Reynolds-number fan polars",
                            "Cylinder wrapping and blunt trailing edge modify the original planar NACA profile",
                            "No print, motor mount, structural or operating qualification"]}
    try:c=_cfg(config)
    except (ValueError,TypeError) as exc:errors.append(str(exc));return result()
    for f in fields(c):
        v=getattr(c,f.name)
        if isinstance(v,bool) or not isinstance(v,(float,int)) or not isfinite(v):errors.append(f"{f.name} must be finite")
    if errors:return result()
    if not isinstance(c.blade_count,int) or not 2<=c.blade_count<=24:errors.append("blade_count must be integer 2..24")
    for f in fields(c):
        if f.name.endswith("_mm") and f.name!="bore_diameter_mm" and getattr(c,f.name)<=0:errors.append(f"{f.name} must be positive")
    if c.bore_diameter_mm<0:errors.append("bore cannot be negative")
    if not .04<=c.thickness_ratio<=.24:errors.append("thickness_ratio must be 0.04..0.24")
    if not 5<=c.pitch_root_deg<=80 or not 5<=c.pitch_tip_deg<=80:errors.append("pitch angles must be 5..80 degrees")
    if abs(c.sweep_deg)>60:errors.append("|sweep_deg| must be <=60")
    if c.outer_diameter_mm>2000 or c.axial_envelope_mm>2000:errors.append("Proxy dimensions limited to 2000 mm")
    if errors:return result()
    rh=c.hub_diameter_mm/2; rt=c.outer_diameter_mm/2; rb=c.bore_diameter_mm/2
    if rt<=rh+c.minimum_wall_mm:errors.append("No radial blade span")
    if rb>=rh-c.minimum_wall_mm:errors.append("Hub wall below minimum_wall_mm")
    if c.root_overlap_mm>=rh-rb:errors.append("Root overlap crosses hub bore")
    if c.housing_clearance_mm<c.minimum_clearance_mm:errors.append("Housing gap below geometric input")
    if c.housing_wall_mm<c.minimum_wall_mm:errors.append("Housing wall below geometric input")
    if c.trailing_edge_thickness_mm<c.minimum_wall_mm:errors.append("Blunt trailing edge below geometric minimum wall input")
    if c.trailing_edge_thickness_mm>min(c.chord_root_mm,c.chord_tip_mm)*c.thickness_ratio:
        errors.append("Trailing edge exceeds nominal maximum section thickness")
    if errors:return result()
    u=np.linspace(0,1,129); clearance=float("inf"); extent=0.
    for r in np.linspace(rh-c.root_overlap_mm,rt,65):
        sec=section(c,float(r)); chord=sec["chord_mm"]; beta=radians(sec["pitch_from_tangent_deg"])
        half=_half_thickness(c,u,chord)
        if np.any(half<0):errors.append("Negative section thickness");break
        x=(u-.25)*chord
        tangential=np.r_[x*cos(beta)-half*sin(beta),x*cos(beta)+half*sin(beta)]
        z=np.r_[x*sin(beta)+half*cos(beta),x*sin(beta)-half*cos(beta)]
        clearance=min(clearance,2*pi*r/c.blade_count-float(np.ptp(tangential)))
        extent=max(extent,float(np.abs(z).max()))
    checks.update(minimum_circumferential_passage_mm=clearance,maximum_abs_axial_coordinate_mm=extent,
                  nominal_tip_clearance_mm=c.housing_clearance_mm)
    if clearance<c.minimum_clearance_mm:errors.append("Adjacent airfoil sections overlap or have inadequate passage")
    if 2*extent>c.axial_envelope_mm:errors.append("Airfoil extends outside specified axial envelope")
    return result()

def _valid(config):
    c=_cfg(config); v=validate_conventional(c)
    if not v["valid"]:raise ValueError("Invalid conventional reference: "+"; ".join(v["errors"]))
    return c

def _blade(c,phase,nr,nc):
    rh=c.hub_diameter_mm/2; rt=c.outer_diameter_mm/2
    radii=np.linspace(rh-c.root_overlap_mm,rt,nr+1)
    u=(1-np.cos(np.linspace(0,pi,nc+1)))/2
    loop_u=np.r_[u,u[:0:-1]]
    signs=np.r_[np.ones(nc+1),-np.ones(nc)]
    n=len(loop_u); points=[]; faces=[]
    for r in radii:
        s=section(c,float(r)); chord=s["chord_mm"]; beta=radians(s["pitch_from_tangent_deg"])
        x=(loop_u-.25)*chord; thick=_half_thickness(c,loop_u,chord)*signs
        theta=phase+radians(c.sweep_deg)*(r-rh)/(rt-rh)+(x*cos(beta)-thick*sin(beta))/r
        z=x*sin(beta)+thick*cos(beta)
        points.extend(np.column_stack([r*np.cos(theta),r*np.sin(theta),z]).tolist())
    for i in range(nr):
        for j in range(n):
            k=(j+1)%n;a=i*n+j;b=(i+1)*n+j;d=(i+1)*n+k;e=i*n+k
            # Symmetric four-triangle fan avoids a directional diagonal bias
            # when section pitch and chord change along the blade span.
            center=len(points)
            points.append(np.mean(np.asarray([points[a],points[b],points[d],points[e]]),axis=0).tolist())
            faces.extend([[a,b,center],[b,d,center],[d,e,center],[e,a,center]])
    for i,tip in ((0,False),(nr,True)):
        r=radii[i]; s=section(c,float(r)); beta=radians(s["pitch_from_tangent_deg"])
        offset=i*n
        def cap_triangle(a,b,d):
            faces.append([d,b,a] if tip else [a,b,d])
        # Chordwise strips follow the cylindrical end surface. A single large
        # fan through the middle of a curved cap would flatten it and bias
        # both material volume and polar inertia even as the outer edge refines.
        cap_triangle(offset,offset+1,offset+2*nc)
        for j in range(1,nc):
            a=offset+j;b=offset+j+1;d=offset+2*nc-j;e=offset+2*nc+1-j
            x=((u[j]+u[j+1])/2-.25)*s["chord_mm"]
            theta=phase+radians(c.sweep_deg)*(r-rh)/(rt-rh)+x*cos(beta)/r
            center=len(points);points.append([r*cos(theta),r*sin(theta),x*sin(beta)])
            for q0,q1 in ((a,b),(b,d),(d,e),(e,a)):
                cap_triangle(q0,q1,center)
    v=np.asarray(points,float);f=np.asarray(faces,int)
    return v,_orient(v,f)

def build_conventional_mesh(config:ConventionalConfig|Mapping[str,Any]|None=None,radial_segments:int=16,
                            chord_segments:int=32,circumferential_segments:int=96,include_housing:bool=True)->dict[str,Any]:
    c=_valid(config)
    for n,v,lo,hi in (("radial_segments",radial_segments,3,96),("chord_segments",chord_segments,8,128),("circumferential_segments",circumferential_segments,12,384)):
        if isinstance(v,bool) or not isinstance(v,int) or not lo<=v<=hi:raise ValueError(f"{n} must be integer {lo}..{hi}")
    if not isinstance(include_housing,bool):raise ValueError("include_housing must be Boolean")
    points=[];faces=[];parts=[]
    def add(name,role,mesh):
        v,f=mesh;start=len(points);fs=len(faces)
        points.extend(v.tolist());faces.extend((f+start).tolist())
        parts.append({"name":name,"role":role,"vertex_start":start,"vertex_count":len(v),"face_start":fs,"face_count":len(f),"audit":mesh_audit(v,f)})
    add("hub","rotor",_tube(c.bore_diameter_mm/2,c.hub_diameter_mm/2,c.axial_envelope_mm,circumferential_segments))
    for i in range(c.blade_count):add(f"axial_blade_{i+1:02d}","rotor",_blade(c,2*pi*i/c.blade_count,radial_segments,chord_segments))
    h=c.outer_diameter_mm/2+c.housing_clearance_mm
    if include_housing:add("stationary_housing","stationary",_tube(h,h+c.housing_wall_mm,c.axial_envelope_mm,circumferential_segments))
    return {"units":"mm","geometry_family":"conventional_axial_unmatched","representation":"closed_overlapping_components_not_boolean_union",
            "vertices":points,"faces":faces,"parts":parts,"config":c.to_dict(),"validation":validate_conventional(c),
            "topology_valid":all(p["audit"]["valid"] for p in parts),
            "aerodynamic_results":"unavailable_for_this_geometry_family"}

def conventional_metrics(config:ConventionalConfig|Mapping[str,Any]|None=None,density_kg_m3:float|None=None)->dict[str,Any]:
    c=_valid(config)
    if density_kg_m3 is not None and (isinstance(density_kg_m3,bool) or not isinstance(density_kg_m3,(int,float)) or not isfinite(density_kg_m3) or density_kg_m3<=0):
        raise ValueError("Density must be a supplied positive finite value")
    rh=c.hub_diameter_mm/2;rt=c.outer_diameter_mm/2;rb=c.bore_diameter_mm/2
    xi,wi=np.polynomial.legendre.leggauss(8); radii=(xi+1)*(rt-rh)/2+rh
    coefficient=.2969*2/3-.1260/2-.3516/3+.2843/4-.1015/5
    areas=[]
    for r in radii:
        chord=section(c,float(r))["chord_mm"]
        natural_te=5*c.thickness_ratio*chord*(.2969-.1260-.3516+.2843-.1015)
        areas.append(10*c.thickness_ratio*chord*chord*coefficient+2*(.5*c.trailing_edge_thickness_mm-natural_te)*chord/5)
    areas=np.asarray(areas)
    bv=c.blade_count*float(np.dot(wi,areas))*(rt-rh)/2
    bj=c.blade_count*float(np.dot(wi,areas*radii*radii))*(rt-rh)/2
    hv=pi*(rh*rh-rb*rb)*c.axial_envelope_mm
    hj=pi/2*(rh**4-rb**4)*c.axial_envelope_mm
    volume=(hv+bv)*1e-9;polar=(hj+bj)*1e-15
    return {"geometry_family":"conventional_axial_unmatched","rotor_volume_m3":volume,"polar_volume_moment_m5":polar,
            "density_kg_m3":density_kg_m3,"rotor_mass_kg":None if density_kg_m3 is None else density_kg_m3*volume,
            "polar_inertia_kg_m2":None if density_kg_m3 is None else density_kg_m3*polar,
            "hub_volume_m3":hv*1e-9,"main_blade_volume_m3":bv*1e-9,
            "hub_polar_volume_moment_m5":hj*1e-15,"main_blade_polar_volume_moment_m5":bj*1e-15,
            "swept_area_m2":pi*(rt*rt-rh*rh)*1e-6,"blade_tip_radius_m":rt*.001,"hub_radius_m":rh*.001,
            "free_tip_clearance_m":c.housing_clearance_mm*.001,"axial_envelope_m":c.axial_envelope_mm*.001,
            "blade_profiles":[section(c,float(r)) for r in np.linspace(rh,rt,9)],
            "volume_method":"analytic_cylindrical_section_area_integral_excluding_hub_overlap",
            "aerodynamic_results":"unavailable_for_this_geometry_family",
            "comparison_note":"Same rotor envelope and housing gap; blade chord, section, pitch, radial extent and solidity differ. Not an isolated ring-benefit test.",
            "section_source":"https://ntrs.nasa.gov/citations/19930091108"}

def conventional_reference_family(config:ConventionalConfig|Mapping[str,Any]|None=None)->dict[str,ConventionalConfig]:
    c=_valid(config)
    return {"axial_straight":replace(c,sweep_deg=0.),"axial_swept":replace(c,sweep_deg=15.)}

def conventional_openscad_text(config:ConventionalConfig|Mapping[str,Any]|None=None,radial_segments:int=16,chord_segments:int=32,circumferential_segments:int=128)->str:
    """Union of generated component polyhedra; edit source JSON and regenerate."""
    import json
    mesh=build_conventional_mesh(config,radial_segments=radial_segments,chord_segments=chord_segments,circumferential_segments=circumferential_segments,include_housing=False)
    lines=["// Conventional axial research proxy, mm; unmatched geometry, no operating qualification.",
           "// Edit the accompanying JSON and regenerate; supplied coordinates are tessellated.",
           "// Original NACA-type thickness is modified by cylinder wrapping and blunt trailing edge.",
           "union() {"]
    for part in mesh["parts"]:
        vs=part["vertex_start"];fs=part["face_start"]
        points=mesh["vertices"][vs:vs+part["vertex_count"]]
        faces=[[i-vs for i in f[::-1]] for f in mesh["faces"][fs:fs+part["face_count"]]]
        lines.append("  // "+part["name"])
        lines.append("  polyhedron(points="+json.dumps(points,separators=(',',':'))+",faces="+json.dumps(faces,separators=(',',':'))+",convexity=12);")
    lines.append("}")
    return "\n".join(lines)+"\n"
