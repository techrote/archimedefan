"""Parametric proxy fan geometry. Coordinates in mm; metrics explicitly SI.

Mesh components are individually closed but overlap at joins. Manufacturing
interchange must use a Boolean union (see cad.py), not the preview assembly.
"""
from __future__ import annotations
from dataclasses import asdict, dataclass, fields, replace
from math import atan2, cos, isfinite, pi, radians, sin, sqrt
from typing import Any, Mapping
import numpy as np

@dataclass(frozen=True)
class GeometryConfig:
    outer_diameter_mm: float = 160.0
    axial_length_mm: float = 60.0
    hub_diameter_mm: float = 40.0
    bore_diameter_mm: float = 8.0
    band_thickness_mm: float = 2.0
    housing_clearance_mm: float = 1.0
    housing_wall_mm: float = 3.0
    blade_count: int = 6
    blade_thickness_mm: float = 2.4
    twist_deg: float = 70.0
    sweep_deg: float = 20.0
    root_flare_mm: float = 0.8
    root_flare_span_mm: float = 4.0
    join_overlap_mm: float = 0.6
    splitter_span_fraction: float = 0.0
    splitter_count_per_passage: int = 0
    banded: bool = True
    reference_mode: str = "equal_blades"
    minimum_wall_mm: float = 0.8
    minimum_clearance_mm: float = 0.25

    @classmethod
    def from_mapping(cls, value: Mapping[str, Any]) -> "GeometryConfig":
        if not isinstance(value, Mapping):
            raise ValueError("Geometry parameters must be a JSON object")
        unknown = sorted(set(value) - {f.name for f in fields(cls)})
        if unknown:
            raise ValueError("Unknown geometry parameter(s): " + ", ".join(unknown))
        return cls(**dict(value))

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _config(c: GeometryConfig | Mapping[str, Any] | None) -> GeometryConfig:
    return c if isinstance(c, GeometryConfig) else GeometryConfig.from_mapping({} if c is None else c)


def radii_mm(config: GeometryConfig | Mapping[str, Any]) -> dict[str, float]:
    c = _config(config)
    ro = c.outer_diameter_mm/2
    ri = ro-c.band_thickness_mm
    tip = ro if not c.banded and c.reference_mode == "equal_envelope" else ri
    h = (tip if not c.banded and c.reference_mode == "equal_clearance" else ro)+c.housing_clearance_mm
    return {"hub":c.hub_diameter_mm/2,"bore":c.bore_diameter_mm/2,
            "band_inner":ri,"band_outer":ro,"blade_tip":tip,
            "housing_inner":h,"housing_outer":h+c.housing_wall_mm}


def blade_thickness_mm(c: GeometryConfig, radius_mm: Any, *, splitter: bool=False) -> Any:
    """Circumferential arc thickness, with smooth collars (not true fillets)."""
    r=np.asarray(radius_mm,dtype=float)
    rr=radii_mm(c)
    def bump(distance:Any)->Any:
        x=np.clip(1-np.maximum(distance,0)/c.root_flare_span_mm,0,1)
        return x*x*(3-2*x)
    inner=0 if splitter else bump(r-rr["hub"])
    outer=bump(rr["blade_tip"]-r)
    return c.blade_thickness_mm+c.root_flare_mm*(inner+outer)


def blade_section(config: GeometryConfig|Mapping[str,Any],radius_mm:float)->dict[str,float]:
    c=_config(config); rr=radii_mm(c); r=float(radius_mm)
    if not isfinite(r) or r<=0:raise ValueError("Section radius must be positive and finite")
    tz=radians(c.twist_deg)/c.axial_length_mm
    tr=radians(c.sweep_deg)/(rr["blade_tip"]-rr["hub"])
    t=float(blade_thickness_mm(c,r))
    chord=sqrt(c.axial_length_mm**2+(r*radians(c.twist_deg))**2)
    return {"radius_mm":r,"tangential_thickness_mm":t,
            "normal_thickness_local_mm":t/sqrt(1+(r*tz)**2+(r*tr)**2),
            "helix_angle_from_tangent_deg":atan2(c.axial_length_mm,r*radians(c.twist_deg))*180/pi,
            "unwrapped_chord_mm":chord,"solidity_main":c.blade_count*chord/(2*pi*r)}


def _continuous_constraint_minima(c:GeometryConfig)->dict[str,float]:
    """Find stationary points of the piecewise cubic thickness constraints.

    Normal thickness still means the local thin-surface estimate, not an exact
    finite-thickness distance. Within that formula, polynomial stationary roots
    drive live validation so extrema between sampled radii are not overlooked.
    """
    rr=radii_mm(c);rh=rr["hub"];rt=rr["blade_tip"]
    P=np.polynomial.Polynomial
    k2=(radians(c.twist_deg)/c.axial_length_mm)**2+(radians(c.sweep_deg)/(rt-rh))**2
    normal=[];passage=[]
    def thickness(a,b,splitter=False):
        r=P([a,b-a]);t=P([c.blade_thickness_mm])
        ramps=[(r-rt+c.root_flare_span_mm)/c.root_flare_span_mm]
        if not splitter:ramps.append((rh+c.root_flare_span_mm-r)/c.root_flare_span_mm)
        for x in ramps:
            mid=float(x(.5))
            t+=c.root_flare_mm*(P([1.]) if mid>=1 else P([0.]) if mid<=0 else 3*x*x-2*x*x*x)
        return r,t
    def stationary(poly):
        return [0.,1.]+[float(z.real) for z in poly.roots() if abs(z.imag)<1e-8 and 0<float(z.real)<1]
    def interval(lo,splitter=False):
        cuts=sorted(set([lo,rt]+[v for v in (rh+c.root_flare_span_mm,rt-c.root_flare_span_mm) if lo<v<rt]))
        for a,b in zip(cuts[:-1],cuts[1:]):
            r,t=thickness(a,b,splitter)
            derivative=t.deriv()*(1+k2*r*r)-k2*r*(b-a)*t
            normal.extend(float(t(u)/np.sqrt(1+k2*r(u)**2)) for u in stationary(derivative))
            effective=(thickness(a,b)[1]+t)/2 if splitter else t
            pitch=2*pi*r/(c.blade_count*(c.splitter_count_per_passage+1 if splitter else 1))
            gap=pitch-effective
            passage.extend(float(gap(u)) for u in stationary(gap.deriv()))
    interval(rh)
    if c.splitter_count_per_passage:interval(rt-(rt-rh)*c.splitter_span_fraction,True)
    return {"minimum_normal_thickness_mm":min(normal),"minimum_circumferential_passage_mm":min(passage)}


def validate_geometry(config:GeometryConfig|Mapping[str,Any]|None=None)->dict[str,Any]:
    errors=[]; warnings=[]; checks={}
    def result():return {"valid":not errors,"errors":errors,"warnings":warnings,"checks":checks}
    try:c=_config(config)
    except (TypeError,ValueError) as exc:
        errors.append(str(exc)); return result()
    for f in fields(c):
        v=getattr(c,f.name)
        if f.name not in ("banded","reference_mode") and (isinstance(v,bool) or not isinstance(v,(int,float)) or not isfinite(v)):
            errors.append(f"{f.name} must be a finite number")
    if not isinstance(c.banded,bool):errors.append("banded must be Boolean")
    if c.reference_mode not in ("equal_blades","equal_envelope","equal_clearance"):
        errors.append("reference_mode must be equal_blades, equal_envelope, or equal_clearance")
    if errors:return result()
    for name in ("outer_diameter_mm","axial_length_mm","hub_diameter_mm","band_thickness_mm",
                 "housing_clearance_mm","housing_wall_mm","blade_thickness_mm","root_flare_span_mm",
                 "join_overlap_mm","minimum_wall_mm","minimum_clearance_mm"):
        if getattr(c,name)<=0:errors.append(f"{name} must be positive")
    if c.bore_diameter_mm<0:errors.append("bore_diameter_mm cannot be negative")
    if c.root_flare_mm<0:errors.append("root_flare_mm cannot be negative")
    if not isinstance(c.blade_count,int) or not 2<=c.blade_count<=24:
        errors.append("blade_count must be an integer from 2 to 24")
    if not isinstance(c.splitter_count_per_passage,int) or not 0<=c.splitter_count_per_passage<=3:
        errors.append("splitter_count_per_passage must be an integer from 0 to 3")
    if not 0<=c.splitter_span_fraction<.8:errors.append("splitter_span_fraction must be at least 0 and below 0.8")
    if (c.splitter_span_fraction==0)!=(c.splitter_count_per_passage==0):
        errors.append("Splitter span and count must both be zero, or both positive")
    if not c.banded and c.splitter_count_per_passage:errors.append("Outer-only splitters require the rotating band")
    if abs(c.twist_deg)>170 or abs(c.sweep_deg)>80:errors.append("Supported |twist| <=170 and |sweep| <=80 degrees")
    if c.outer_diameter_mm>2000 or c.axial_length_mm>2000:errors.append("Proxy dimensions are limited to 2000 mm")
    if errors:return result()
    rr=radii_mm(c); span=rr["blade_tip"]-rr["hub"]
    if rr["bore"]>=rr["hub"]-c.minimum_wall_mm:errors.append("Hub wall is below minimum_wall_mm")
    if rr["band_inner"]<=rr["hub"]+c.minimum_wall_mm:errors.append("Band inner radius must exceed hub radius")
    if c.banded and c.band_thickness_mm<c.minimum_wall_mm:errors.append("Band is below minimum_wall_mm")
    if c.housing_wall_mm<c.minimum_wall_mm:errors.append("Housing is below minimum_wall_mm")
    if c.housing_clearance_mm<c.minimum_clearance_mm:errors.append("Housing clearance is below minimum_clearance_mm")
    if c.join_overlap_mm>=min(c.band_thickness_mm,rr["hub"]-rr["bore"]):errors.append("Join overlap must stay inside band and hub walls")
    if c.root_flare_span_mm>max(span/2,0):errors.append("Root flare spans overlap")
    if errors:return result()
    try:
        with np.errstate(over="raise",invalid="raise",divide="raise"):
            extrema=_continuous_constraint_minima(c)
    except (ValueError,OverflowError,FloatingPointError,np.linalg.LinAlgError) as exc:
        errors.append("Geometry exceeds supported numerical range: "+str(exc))
        return result()
    checks.update(extrema)
    checks["constraint_method"]="continuous_piecewise_polynomial_stationary_points"
    if extrema["minimum_normal_thickness_mm"]<c.minimum_wall_mm:
        errors.append("Main blade normal thickness is below minimum_wall_mm")
    if c.splitter_count_per_passage:
        checks["splitter_inner_radius_mm"]=rr["blade_tip"]-span*c.splitter_span_fraction
        if c.splitter_span_fraction*span<c.root_flare_span_mm:
            warnings.append("Root thickening dominates the short splitter span")
    if extrema["minimum_circumferential_passage_mm"]<=c.minimum_clearance_mm:
        errors.append("Blade/splitter sectors overlap or have inadequate passage clearance")
    checks.update(blade_tip_radius_mm=rr["blade_tip"],rotor_housing_gap_mm=c.housing_clearance_mm,
                  free_tip_gap_mm=None if c.banded else rr["housing_inner"]-rr["blade_tip"],
                  band_housing_gap_mm=c.housing_clearance_mm if c.banded else None)
    warnings.extend(["Unmeasured parametric proxy; only approximate 160 mm diameter and 60 mm depth originate from prototype observations",
                     "Minimum wall and clearance are geometric screening inputs, not certified manufacturing tolerances",
                     "Root collars are radial thickening, not true three-dimensional junction fillets",
                     "Motor mount, print anisotropy, thermal expansion, rotor deflection and containment are not qualified"])
    if not c.banded:
        warnings.append({"equal_blades":"Equal-blade reference retains housing: free-tip gap includes removed band thickness",
                         "equal_envelope":"Equal-envelope reference has larger swept area and longer blades",
                         "equal_clearance":"Equal-clearance reference changes stationary housing bore"}[c.reference_mode])
    return result()


def require_valid(config:GeometryConfig|Mapping[str,Any]|None=None)->GeometryConfig:
    c=_config(config); v=validate_geometry(c)
    if not v["valid"]:raise ValueError("Invalid geometry: "+"; ".join(v["errors"]))
    return c


def _orient(v:np.ndarray,f:np.ndarray)->np.ndarray:
    t=v[f]
    volume=np.einsum("ij,ij->i",t[:,0],np.cross(t[:,1],t[:,2])).sum()/6
    return f[:,::-1] if volume<0 else f


def _tube(inner:float,outer:float,length:float,n:int)->tuple[np.ndarray,np.ndarray]:
    points=[]; faces=[]
    if inner==0:
        for z in (-length/2,length/2):
            points.extend([[outer*cos(2*pi*j/n),outer*sin(2*pi*j/n),z] for j in range(n)])
        points.extend([[0,0,-length/2],[0,0,length/2]])
        for j in range(n):
            k=(j+1)%n
            faces.extend([[j,k,n+k],[j,n+k,n+j],[2*n,k,j],[2*n+1,n+j,n+k]])
    else:
        for z in (-length/2,length/2):
            for r in (inner,outer):points.extend([[r*cos(2*pi*j/n),r*sin(2*pi*j/n),z] for j in range(n)])
        for j in range(n):
            k=(j+1)%n
            faces.extend([[j,2*n+j,2*n+k],[j,2*n+k,k],
                          [n+j,n+k,3*n+k],[n+j,3*n+k,3*n+j],
                          [j,k,n+k],[j,n+k,n+j],
                          [2*n+j,3*n+j,3*n+k],[2*n+j,3*n+k,2*n+k]])
    v=np.asarray(points,float); f=np.asarray(faces,np.int64)
    return v,_orient(v,f)


def blade_component(c:GeometryConfig,phase:float,nr:int,nz:int,*,splitter:bool=False)->tuple[np.ndarray,np.ndarray]:
    rr=radii_mm(c); span=rr["blade_tip"]-rr["hub"]
    inner=rr["blade_tip"]-span*c.splitter_span_fraction if splitter else rr["hub"]-c.join_overlap_mm
    outer=rr["blade_tip"]+(c.join_overlap_mm if c.banded else 0)
    landmarks=[rr["hub"],rr["hub"]+c.root_flare_span_mm,rr["blade_tip"]-c.root_flare_span_mm,rr["blade_tip"]]
    radial=np.unique(np.r_[np.linspace(inner,outer,nr+1),[r for r in landmarks if inner<r<outer]])
    nr=len(radial)-1; zs=np.linspace(-c.axial_length_mm/2,c.axial_length_mm/2,nz+1)
    points=[]; faces=[]
    def idx(s,i,j):return (s*(nr+1)+i)*(nz+1)+j
    def quad(a,b,d,e):faces.extend([[a,b,d],[a,d,e]])
    for side in (-1,1):
        for r in radial:
            t=float(blade_thickness_mm(c,r,splitter=splitter))
            for z in zs:
                theta=phase+radians(c.twist_deg)*(z/c.axial_length_mm+.5)+radians(c.sweep_deg)*(r-rr["hub"])/span+side*t/(2*r)
                points.append([r*cos(theta),r*sin(theta),z])
    for i in range(nr):
        for j in range(nz):
            quad(idx(0,i,j),idx(0,i+1,j),idx(0,i+1,j+1),idx(0,i,j+1))
            quad(idx(1,i,j),idx(1,i,j+1),idx(1,i+1,j+1),idx(1,i+1,j))
    for j in range(nz):
        quad(idx(0,0,j),idx(0,0,j+1),idx(1,0,j+1),idx(1,0,j))
        quad(idx(0,nr,j),idx(1,nr,j),idx(1,nr,j+1),idx(0,nr,j+1))
    for i in range(nr):
        quad(idx(0,i,0),idx(1,i,0),idx(1,i+1,0),idx(0,i+1,0))
        quad(idx(0,i,nz),idx(0,i+1,nz),idx(1,i+1,nz),idx(1,i,nz))
    v=np.asarray(points,float); f=np.asarray(faces,np.int64)
    return v,_orient(v,f)


def mesh_audit(vertices:Any,faces:Any)->dict[str,Any]:
    v=np.asarray(vertices,float); f=np.asarray(faces,np.int64)
    if v.ndim!=2 or v.shape[1]!=3 or f.ndim!=2 or f.shape[1]!=3 or not np.isfinite(v).all():
        return {"valid":False,"error":"Expected finite Nx3 vertices and Mx3 triangle indices"}
    if len(f)==0 or f.min()<0 or f.max()>=len(v):return {"valid":False,"error":"Invalid face indices"}
    t=v[f]; area=np.linalg.norm(np.cross(t[:,1]-t[:,0],t[:,2]-t[:,0]),axis=1)/2
    tetra=np.einsum("ij,ij->i",t[:,0],np.cross(t[:,1],t[:,2]))/6
    volume=float(tetra.sum())
    first=(tetra[:,None]*np.sum(t,axis=1)/4).sum(axis=0)
    centroid=(first/volume).tolist() if abs(volume)>1e-20 else None
    second=tetra[:,None]*(np.sum(t*t,axis=1)+t[:,0]*t[:,1]+t[:,0]*t[:,2]+t[:,1]*t[:,2])/10
    polar=float(second[:,:2].sum())
    edges=np.vstack([f[:,[0,1]],f[:,[1,2]],f[:,[2,0]]]); ordered=np.sort(edges,axis=1)
    _,inverse,counts=np.unique(ordered,axis=0,return_inverse=True,return_counts=True)
    sums=np.bincount(inverse,weights=np.where(edges[:,0]<edges[:,1],1,-1))
    b=int(np.count_nonzero(counts==1)); n=int(np.count_nonzero(counts>2))
    d=int(np.count_nonzero(area<1e-10)); wrong=int(np.count_nonzero(sums))
    return {"valid":bool(b==0 and n==0 and d==0 and wrong==0 and volume>0),"vertices":len(v),"triangles":len(f),
            "boundary_edges":b,"nonmanifold_edges":n,"degenerate_triangles":d,"inconsistent_edges":wrong,
            "signed_volume_mm3":volume,"surface_area_mm2":float(area.sum()),
            "centroid_mm":centroid,"polar_volume_moment_mm5":polar,
            "euler_characteristic":int(len(v)-len(counts)+len(f))}


def build_mesh(config:GeometryConfig|Mapping[str,Any]|None=None,radial_segments:int=12,axial_segments:int=32,
               circumferential_segments:int=96,include_housing:bool=True)->dict[str,Any]:
    c=require_valid(config)
    if not isinstance(include_housing,bool):raise ValueError("include_housing must be Boolean")
    for name,value,lo,hi in [("radial_segments",radial_segments,3,96),("axial_segments",axial_segments,4,192),("circumferential_segments",circumferential_segments,12,384)]:
        if isinstance(value,bool) or not isinstance(value,int) or not lo<=value<=hi:raise ValueError(f"{name} must be an integer from {lo} to {hi}")
    rr=radii_mm(c); vertices=[]; faces=[]; parts=[]
    def add(name,role,mesh):
        v,f=mesh; start=len(vertices); fs=len(faces)
        vertices.extend(v.tolist()); faces.extend((f+start).tolist())
        parts.append({"name":name,"role":role,"vertex_start":start,"vertex_count":len(v),"face_start":fs,
                      "face_count":len(f),"audit":mesh_audit(v,f)})
    add("hub","rotor",_tube(rr["bore"],rr["hub"],c.axial_length_mm,circumferential_segments))
    if c.banded:add("rotating_band","rotor",_tube(rr["band_inner"],rr["band_outer"],c.axial_length_mm,circumferential_segments))
    for i in range(c.blade_count):
        phase=2*pi*i/c.blade_count
        add(f"blade_{i+1:02d}","rotor",blade_component(c,phase,radial_segments,axial_segments))
        for j in range(c.splitter_count_per_passage):
            p=phase+2*pi*(j+1)/(c.blade_count*(c.splitter_count_per_passage+1))
            add(f"splitter_{i+1:02d}_{j+1}","rotor",blade_component(c,p,radial_segments,axial_segments,splitter=True))
    if include_housing:add("stationary_housing","stationary",_tube(rr["housing_inner"],rr["housing_outer"],c.axial_length_mm,circumferential_segments))
    return {"units":"mm","representation":"closed_overlapping_components_not_boolean_union","vertices":vertices,
            "faces":faces,"parts":parts,"config":c.to_dict(),"validation":validate_geometry(c),
            "topology_valid":all(p["audit"]["valid"] for p in parts)}


def geometry_metrics(config:GeometryConfig|Mapping[str,Any]|None=None,density_kg_m3:float|None=None)->dict[str,Any]:
    c=require_valid(config)
    if density_kg_m3 is not None and (isinstance(density_kg_m3,bool) or not isinstance(density_kg_m3,(int,float)) or not isfinite(density_kg_m3) or density_kg_m3<=0):
        raise ValueError("Density must be a supplied positive finite number, or None")
    rr=radii_mm(c); L=c.axial_length_mm
    hv=pi*(rr["hub"]**2-rr["bore"]**2)*L; hj=pi/2*(rr["hub"]**4-rr["bore"]**4)*L
    bv=pi*(rr["band_outer"]**2-rr["band_inner"]**2)*L if c.banded else 0.
    bj=pi/2*(rr["band_outer"]**4-rr["band_inner"]**4)*L if c.banded else 0.
    def integrate(a,b,splitter=False):
        cuts=sorted(set([a,b]+[x for x in (rr["hub"]+c.root_flare_span_mm,rr["blade_tip"]-c.root_flare_span_mm) if a<x<b]))
        vol=pol=0.; xi,wi=np.polynomial.legendre.leggauss(8)
        for a1,b1 in zip(cuts[:-1],cuts[1:]):
            r=(xi+1)*(b1-a1)/2+a1; t=blade_thickness_mm(c,r,splitter=splitter)
            vol+=float(np.dot(wi,t)*(b1-a1)/2*L); pol+=float(np.dot(wi,t*r*r)*(b1-a1)/2*L)
        return vol,pol
    pv,pj=integrate(rr["hub"],rr["blade_tip"]); sv=sj=0.
    if c.splitter_count_per_passage:
        sv,sj=integrate(rr["blade_tip"]-(rr["blade_tip"]-rr["hub"])*c.splitter_span_fraction,rr["blade_tip"],True)
    plate=c.blade_count*(pv+c.splitter_count_per_passage*sv)
    volume=hv+bv+plate; polar=hj+bj+c.blade_count*(pj+c.splitter_count_per_passage*sj)
    area=pi*(rr["blade_tip"]**2-rr["hub"]**2); blocked=plate/L
    gap_inner=rr["band_outer"] if c.banded else rr["blade_tip"]
    outer_gap=pi*(rr["housing_inner"]**2-gap_inner**2)
    mass=lambda v:None if density_kg_m3 is None else v*density_kg_m3
    return {"geometry_provenance":"unmeasured_parametric_proxy","rotor_volume_m3":volume*1e-9,
            "polar_volume_moment_m5":polar*1e-15,"density_kg_m3":density_kg_m3,
            "rotor_mass_kg":mass(volume*1e-9),"polar_inertia_kg_m2":mass(polar*1e-15),
            "band_volume_m3":bv*1e-9,"band_polar_volume_moment_m5":bj*1e-15,"band_mass_kg":mass(bv*1e-9),
            "hub_volume_m3":hv*1e-9,"main_blade_volume_m3":c.blade_count*pv*1e-9,
            "splitter_volume_m3":c.blade_count*c.splitter_count_per_passage*sv*1e-9,
            "swept_area_m2":area*1e-6,"blade_section_blockage_m2":blocked*1e-6,
            "open_section_area_m2":(area-blocked)*1e-6,"section_blockage_fraction":blocked/area,
            "outer_gap_area_m2":outer_gap*1e-6,
            "total_housing_open_section_area_m2":(area-blocked+outer_gap)*1e-6,
            "section_area_definition":"Geometric axial section through rotor. Blade-passage open area excludes its blade/splitter sectors; outer gap is outside band or free tips; total adds both and excludes the entire hub footprint including bore. These are not effective aerodynamic areas or a flow-allocation model.",
            "hub_radius_m":rr["hub"]*.001,"blade_tip_radius_m":rr["blade_tip"]*.001,
            "band_inner_radius_m":rr["band_inner"]*.001,"band_outer_radius_m":rr["band_outer"]*.001,
            "housing_inner_radius_m":rr["housing_inner"]*.001,"axial_length_m":L*.001,
            "free_tip_clearance_m":None if c.banded else (rr["housing_inner"]-rr["blade_tip"])*.001,
            "band_housing_clearance_m":c.housing_clearance_mm*.001 if c.banded else None,
            "min_normal_thickness_m":validate_geometry(c)["checks"]["minimum_normal_thickness_mm"]*.001,
            "blade_profiles":[blade_section(c,float(x)) for x in np.linspace(rr["hub"],rr["blade_tip"],9)],
            "volume_method":"analytic_union_occupancy_polynomial_quadrature_no_overlap_double_count",
            "mass_note":"Supplied density assumed uniform; print void fraction is unmodelled",
            "limitations":["Unmeasured geometry","No physical qualification or operating limit","Section blockage is geometric, not effective aerodynamic area"]}


def comparison_family(config:GeometryConfig|Mapping[str,Any]|None=None)->dict[str,GeometryConfig]:
    c=require_valid(config)
    b=replace(c,banded=True,reference_mode="equal_blades",splitter_count_per_passage=0,splitter_span_fraction=0.)
    return {"banded":b,"banded_small_splitters":replace(b,splitter_count_per_passage=1,splitter_span_fraction=.2),
            "banded_large_splitters":replace(b,splitter_count_per_passage=1,splitter_span_fraction=.4),
            "conventional_equal_blades":replace(b,banded=False,reference_mode="equal_blades"),
            "conventional_equal_envelope":replace(b,banded=False,reference_mode="equal_envelope"),
            "conventional_equal_clearance":replace(b,banded=False,reference_mode="equal_clearance")}


def matching_contract(config:GeometryConfig|Mapping[str,Any]|None=None)->dict[str,Any]:
    out={}
    for name,c in comparison_family(config).items():
        v=validate_geometry(c)["checks"]; rr=radii_mm(c); metrics=geometry_metrics(c)
        changed=("rotating band" if name=="banded" else "outer splitter solidity and blockage" if c.banded else
                 "band removed; same housing and exposed blade surface; larger free-tip gap" if c.reference_mode=="equal_blades" else
                 "band removed; same outer rotor envelope and running gap; larger blade span/area" if c.reference_mode=="equal_envelope" else
                 "band removed; same blade span and running gap; smaller housing bore")
        out[name]={"config":c.to_dict(),"swept_area_m2":metrics["swept_area_m2"],
                   "open_section_area_m2":metrics["open_section_area_m2"],
                   "outer_gap_area_m2":metrics["outer_gap_area_m2"],
                   "total_housing_open_section_area_m2":metrics["total_housing_open_section_area_m2"],
                   "section_area_definition":metrics["section_area_definition"],
                   "blade_tip_radius_mm":rr["blade_tip"],"housing_inner_radius_mm":rr["housing_inner"],
                   "free_tip_gap_mm":v["free_tip_gap_mm"],"band_housing_gap_mm":v["band_housing_gap_mm"],"changed":changed}
    return out
