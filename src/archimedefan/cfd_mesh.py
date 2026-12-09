"""Body-fitted three-dimensional periodic fluid meshes from the helical proxy.

Geometry preparation only: this module does not solve a flow field or establish
physical fan performance. OpenFOAM coordinates are metres.
"""
from __future__ import annotations
from dataclasses import asdict,dataclass,replace
import hashlib,json
from math import pi,radians
from pathlib import Path
from typing import Any,Mapping
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.optimize import brentq
from .geometry import GeometryConfig,blade_thickness_mm,geometry_metrics,radii_mm,require_valid
from ._sector_topology import core_angular_counts,cross_section

@dataclass(frozen=True)
class SectorResolution:
    core_radial:int=4
    blade_radial:int=24
    band_radial:int=8
    gap_radial:int=4
    passage_each_side:int=11
    blade_azimuth:int=2
    rotor_axial:int=34
    upstream_axial:int=24
    downstream_axial:int=48

    @classmethod
    def from_mapping(cls,value):
        if not isinstance(value,Mapping):raise ValueError("Sector resolution must be an object")
        unknown=set(value)-set(asdict(cls()))
        if unknown:raise ValueError("Unknown sector resolution fields: "+", ".join(sorted(unknown)))
        return cls(**value)

    def to_dict(self):return asdict(self)

    @classmethod
    def refined(cls,factor:int=1)->"SectorResolution":
        if isinstance(factor,bool) or not isinstance(factor,int) or not 1<=factor<=4:
            raise ValueError("Refinement factor must be an integer 1..4")
        return cls(**{k:v*factor for k,v in asdict(cls()).items()})

PATCHES=("inlet","outlet","housing","rotorHub","rotorBlade",
         "rotorBandInner","rotorBandOuter","rotorBandEnds","cyclicMinus","cyclicPlus")

def _graded_distances(length:float,n:int,near_size:float)->np.ndarray:
    if n<=2 or n*near_size>=length:return np.linspace(0,length,n+1)
    # Bound farfield stretching and retain a short end cell at inlet/outlet.
    # The latter avoids poorly connected boundary prisms in the graded core.
    step=np.minimum(np.arange(n),np.arange(n)[::-1])
    cap=length/n*max(1.4,n/(n-2)+.01)
    def widths(q):return np.minimum(near_size*np.exp(np.minimum(step*q,700)),cap)
    def total(q):return float(np.sum(widths(q)))-length
    q=brentq(total,0,20/max(int(step.max()),1))
    nodes=np.r_[0,np.cumsum(widths(q))]
    nodes[-1]=length
    return nodes

def _prepare(config,resolution,upstream_diameters,downstream_diameters):
    source=require_valid(config)
    if source.splitter_count_per_passage:
        raise ValueError("Initial CFD sector mesh supports main blades only; splitters require a separate topology")
    if not source.banded and source.reference_mode!="equal_blades":
        raise ValueError("Initial CFD comparison preserves blade surfaces and housing: equal_blades only")
    for k,v in asdict(resolution).items():
        if isinstance(v,bool) or not isinstance(v,int) or not 1<=v<=1024:
            raise ValueError(k+" must be an integer 1..1024")
    if not all(isinstance(v,(int,float)) and not isinstance(v,bool) and np.isfinite(v) and 1<=v<=20 for v in (upstream_diameters,downstream_diameters)):
        raise ValueError("Domain extents must be 1..20 rotor diameters")
    c=replace(source,bore_diameter_mm=0)
    rr={k:v*.001 for k,v in radii_mm(c).items()}
    L=c.axial_length_mm*.001;D=c.outer_diameter_mm*.001;r=resolution
    if upstream_diameters*D<=L/2 or downstream_diameters*D<=L/2:
        raise ValueError("Inlet and outlet locations must lie outside the rotor axial span")
    radial=np.r_[rr["hub"]*np.sqrt(np.linspace(0,1,r.core_radial+1)),
                 np.linspace(rr["hub"],rr["blade_tip"],r.blade_radial+1)[1:],
                 np.linspace(rr["blade_tip"],rr["band_outer"],r.band_radial+1)[1:],
                 np.linspace(rr["band_outer"],rr["housing_inner"],r.gap_radial+1)[1:]]
    upstream=_graded_distances(upstream_diameters*D-L/2,r.upstream_axial,L/r.rotor_axial)
    downstream=_graded_distances(downstream_diameters*D-L/2,r.downstream_axial,L/r.rotor_axial)
    axial=np.r_[-L/2-upstream[:0:-1],np.linspace(-L/2,L/2,r.rotor_axial+1),L/2+downstream[1:]]
    return source,c,rr,radial,axial,2*r.passage_each_side+r.blade_azimuth

def sector_mesh_plan(config=None,*,resolution=None,upstream_diameters=2,downstream_diameters=5):
    r=resolution or SectorResolution()
    source,c,rr,radial,z,nt=_prepare(config,r,upstream_diameters,downstream_diameters)
    nr=len(radial)-1;nz=len(z)-1;core_counts=core_angular_counts(r)
    # Consecutive angular counts are nested. Each core annular strip has
    # exactly as many polygons as its outer ring, so planning needs no mesh.
    ncore=sum(core_counts);nsection=ncore+(nr-r.core_radial)*nt
    cells=nsection*nz-ncore*r.rotor_axial-r.blade_radial*r.blade_azimuth*r.rotor_axial
    if c.banded:cells-=r.band_radial*nt*r.rotor_axial
    inner=rr["band_outer"] if c.banded else rr["blade_tip"]
    gap=rr["housing_inner"]-inner
    h=(rr["housing_inner"]-rr["band_outer"])/r.gap_radial
    volume=pi*(rr["housing_inner"]**2-inner**2)*c.axial_length_mm*.001
    return {"resolution":asdict(r),"source_config":source.to_dict(),"effective_config":c.to_dict(),
            "units":"m","sector_degrees":360/c.blade_count,"azimuth_cells_per_sector":nt,
            "logical_cells_before_solid_removal":nsection*nz,"fluid_cells":cells,
            "core_cross_section_cells":ncore,"cross_section_cells":nsection,
            "core_angular_cells_by_radial_ring":core_counts,
            "equivalent_full_annulus_fluid_cells":cells*c.blade_count,
            "radial_nodes_m":radial.tolist(),"axial_nodes_m":z.tolist(),
            "nominal_clearance_m":gap,"gap_radial_cell_size_m":h,
            "gap_radial_cells":r.gap_radial if c.banded else r.band_radial+r.gap_radial,
            "isotropic_cells_in_full_outer_gap_alone":volume/h**3,
            "anisotropic_cells_in_sector_outer_gap":nt*r.rotor_axial*(r.gap_radial if c.banded else r.band_radial+r.gap_radial),
            "memory_assumption_kib_per_fluid_cell":[1.5,3.0],
            "solver_memory_estimate_gib":[cells*x/1024**2 for x in (1.5,3.0)],
            "memory_estimate_note":"Unmeasured full-flow-solver planning allowance, excluding fixed process baseline. Executed checkMesh used about 1.29 KiB/cell plus 66 MiB on CI; actual flow-solver RSS must be measured separately. See results/cfd_mesh/refinement_execution_witness.json",
            "bore_treatment":"Sleeve bore sealed with common idealized solid core only within original hub axial span; exterior hub surface unchanged",
            "farfield_grid":"Radial and angular distributions relax to uniform spacing outside rotor over one diameter; physical housing radius and open axis unchanged",
            "periodic_boundary":"One rotational cyclic pair per axial layer, unique maximum-radius face per strip, exact one-to-one congruence and OpenFOAM coupled-point audit required",
            "rotation_convention":"Positive helix uses negative Omega about +z for positive-z throughflow; solver must set signed Omega explicitly",
            "scope":"three_dimensional_geometry_preparation_only","performance_available":False}

def _surface_geometry(points,faces):
    p=points[faces];tri=faces[:,0]==faces[:,3]
    centre=p.mean(axis=1);centre[tri]=p[tri,:3].mean(axis=1)
    vector=np.zeros_like(centre)
    for j in range(4):vector+=np.cross(p[:,j]-centre,p[:,(j+1)%4]-centre)/2
    return p,centre,vector

def _minimum_face_radius(points,faces):
    if not len(faces):raise ValueError("Requested clearance surface is absent")
    result=np.inf
    for start in range(0,len(faces),50000):
        p,centre,_=_surface_geometry(points,faces[start:start+50000])
        for j in range(4):
            for a,b in ((p[:,j,:2],p[:,(j+1)%4,:2]),(p[:,j,:2],centre[:,:2])):
                d=b-a;den=np.einsum("ij,ij->i",d,d)
                u=np.clip(-np.einsum("ij,ij->i",a,d)/np.maximum(den,1e-300),0,1)
                result=min(result,float(np.linalg.norm(a+u[:,None]*d,axis=1).min()))
    return float(result)

def _weighted_face_centres(points,faces):
    p,centre,_=_surface_geometry(points,faces)
    weight=np.zeros(len(faces));moment=np.zeros_like(centre)
    for j in range(4):
        w=np.linalg.norm(np.cross(p[:,j]-centre,p[:,(j+1)%4]-centre),axis=1)
        weight+=w;moment+=w[:,None]*(p[:,j]+p[:,(j+1)%4]+centre)/3
    return moment/weight[:,None]

def _cyclic_strip_transform_audit(points,faces,patches,period):
    margin=np.inf;error=0.;all_same=True;pairs=0
    for name,p in patches.items():
        if not name.startswith("cyclicMinus_"):continue
        q=patches[name.replace("Minus","Plus")]
        centres=[];indices=[]
        for patch in (p,q):
            fc=_weighted_face_centres(points,faces[patch["start_face"]:patch["start_face"]+patch["face_count"]])
            radii=np.hypot(fc[:,0],fc[:,1]);order=np.argsort(radii);indices.append(int(order[-1]));centres.append(fc[order[-1]])
            if len(order)>1:margin=min(margin,float(radii[order[-1]]-radii[order[-2]]))
        all_same &= indices[0]==indices[1];pairs+=1
        da=np.arctan2(centres[1][1],centres[1][0])-np.arctan2(centres[0][1],centres[0][0])-period
        error=max(error,abs(float(np.arctan2(np.sin(da),np.cos(da)))))
    return {"cyclic_strip_pairs":pairs,"cyclic_inferred_angle_error_rad":error,
            "cyclic_max_radius_face_selection_margin_m":margin,
            "cyclic_max_radius_face_correspondence":bool(all_same)}

def _cell_determinants(points,faces,owner,neighbour,patches,ncells):
    """OpenFOAM internal/coupled area-tensor diagnostic, independently calculated."""
    count=np.zeros(ncells);area=np.zeros(ncells);tensor=np.zeros((ncells,3,3))
    coupled=np.arange(len(faces))<len(neighbour)
    for name,p in patches.items():
        if name.startswith("cyclic"):coupled[p["start_face"]:p["start_face"]+p["face_count"]]=True
    for start in range(0,len(faces),50000):
        stop=min(start+50000,len(faces));_,_,sf=_surface_geometry(points,faces[start:stop])
        keep=coupled[start:stop];ids=owner[start:stop][keep];s=sf[keep]
        upto=max(0,min(stop,len(neighbour))-start)
        ids=np.r_[ids,neighbour[start:start+upto]];s=np.r_[s,sf[:upto]]
        count+=np.bincount(ids,minlength=ncells)
        area+=np.bincount(ids,weights=np.linalg.norm(s,axis=1),minlength=ncells)
        for a in range(3):
            for b in range(3):tensor[:,a,b]+=np.bincount(ids,weights=s[:,a]*s[:,b],minlength=ncells)
    average=area/np.maximum(count,1)
    return np.abs(np.linalg.det(tensor/np.maximum(average[:,None,None]**2,1e-300)))/8

def build_sector_mesh(config=None,*,resolution=None,upstream_diameters=2,downstream_diameters=5,max_logical_cells=2000000):
    if isinstance(max_logical_cells,bool) or not isinstance(max_logical_cells,int) or max_logical_cells<1:
        raise ValueError("max_logical_cells must be a positive integer")
    r=resolution or SectorResolution()
    source,c,rr,radial,z,nt=_prepare(config,r,upstream_diameters,downstream_diameters)
    plan=sector_mesh_plan(source,resolution=r,upstream_diameters=upstream_diameters,downstream_diameters=downstream_diameters)
    if plan["logical_cells_before_solid_removal"]>max_logical_cells:raise ValueError("Mesh exceeds explicit logical-cell budget")
    nr=len(radial)-1;nz=len(z)-1;period=2*pi/c.blade_count;L=c.axial_length_mm*.001
    section=cross_section(radial,r);vertices=section["vertices"];polygons=section["polygons"];tags=section["tags"]
    rv=vertices[:,0];u=vertices[:,1];ring=vertices[:,2].astype(int)
    reval=np.maximum(rv,rr["hub"])
    width=np.asarray(blade_thickness_mm(c,reval*1000))*.001/reval/2
    q=u*nt
    offset=np.where(q<=r.passage_each_side,
                    -.5*period+(.5*period-width)*q/r.passage_each_side,
                    np.where(q<=r.passage_each_side+r.blade_azimuth,
                             -width+2*width*(q-r.passage_each_side)/r.blade_azimuth,
                             width+(.5*period-width)*(q-r.passage_each_side-r.blade_azimuth)/r.passage_each_side))
    relax=np.clip((np.abs(z)-L/2)/(c.outer_diameter_mm*.001),0,1)
    relax=relax**2*(3-2*relax)
    target_radial=np.r_[radial[:r.core_radial],np.linspace(rr["hub"],rr["housing_inner"],nr-r.core_radial+1)]
    radius=(1-relax[:,None])*rv[None,:]+relax[:,None]*target_radial[ring][None,:]
    twist=radians(c.twist_deg)*(np.clip(z,-L/2,L/2)/L+.5)
    local=radians(c.sweep_deg)*(rv-rr["hub"])/(rr["blade_tip"]-rr["hub"])+offset
    theta=twist[:,None]+(1-relax[:,None])*local[None,:]+relax[:,None]*(u[None,:]-.5)*period
    xyz=np.empty((nz+1,len(vertices),3),float)
    xyz[:,:,0]=radius*np.cos(theta);xyz[:,:,1]=radius*np.sin(theta);xyz[:,:,2]=z[:,None]
    a=r.upstream_axial;b=a+r.rotor_axial
    active=np.ones((nz,len(polygons)),bool)
    solid=(tags=="core")|(tags=="blade")|((tags=="band")&c.banded)
    active[a:b,solid]=False
    cell=np.full(active.shape,-1,np.int32);nc=int(active.sum());cell[active]=np.arange(nc,dtype=np.int32)
    used=np.zeros(xyz.shape[:2],bool)
    for k in range(nz):
        touched=np.unique(polygons[active[k]])
        used[k,touched]=True;used[k+1,touched]=True
    point=np.full(used.shape,-1,np.int32);point[used]=np.arange(int(used.sum()),dtype=np.int32)
    points=xyz[used];del xyz,theta,radius
    reference=np.zeros((nc,3),float)
    triangle=polygons[:,0]==polygons[:,3]
    for k in range(nz):
        pp=polygons[active[k]];tt=triangle[active[k]];ids=cell[k,active[k]]
        for layer in (k,k+1):
            v=points[point[layer,pp]];cc=v.mean(axis=1);cc[tt]=v[tt,:3].mean(axis=1)
            reference[ids]+=cc/2
    internal=[];boundary={name:[] for name in PATCHES}
    def add(f,left,right,codes):
        both=(left>=0)&(right>=0);outside=(left>=0)^(right>=0)
        fi=f[both].copy();oi=left[both].copy();ni=right[both].copy()
        flip=oi>ni;fi[flip]=fi[flip,::-1];tmp=oi[flip].copy();oi[flip]=ni[flip];ni[flip]=tmp
        internal.append((fi,oi,ni))
        fb=f[outside].copy();own=np.where(left[outside]>=0,left[outside],right[outside]);flip=left[outside]<0
        fb[flip]=fb[flip,::-1];codes=np.broadcast_to(codes,left.shape)[outside]
        for code,name in enumerate(PATCHES):
            choose=codes==code
            if np.any(choose):boundary[name].append((fb[choose],own[choose]))
    edge=section["edges"];va=edge[:,0];vb=edge[:,1];cl=edge[:,2];cr=edge[:,3]
    edgecode=np.full(len(edge),4)
    same_ring=np.abs(rv[va]-rv[vb])<1e-12
    edgecode[same_ring & (np.abs(rv[va]-rr["hub"])<1e-12)]=3
    edgecode[same_ring & (np.abs(rv[va]-rr["housing_inner"])<1e-12)]=2
    if c.banded:
        edgecode[same_ring & (np.abs(rv[va]-rr["blade_tip"])<1e-12)]=5
        edgecode[same_ring & (np.abs(rv[va]-rr["band_outer"])<1e-12)]=6
    edgecode[(cr<0)&(np.abs(u[va])<1e-12)&(np.abs(u[vb])<1e-12)]=8
    edgecode[(cr<0)&((np.abs(u[va]-1)<1e-12)|(rv[va]==0))&((np.abs(u[vb]-1)<1e-12)|(rv[vb]==0))]=9
    for k in range(nz):
        f=np.stack([point[k,va],point[k,vb],point[k+1,vb],point[k+1,va]],axis=-1)
        right=np.full(len(edge),-1,np.int32);right[cr>=0]=cell[k,cr[cr>=0]]
        add(f,cell[k,cl],right,edgecode)
    axial_code=np.full(len(polygons),4);axial_code[tags=="core"]=3
    if c.banded:axial_code[tags=="band"]=7
    for k in range(nz+1):
        lower=cell[k-1] if k else np.full(len(polygons),-1,np.int32)
        upper=cell[k] if k<nz else np.full(len(polygons),-1,np.int32)
        add(point[k,polygons],lower,upper,0 if k==0 else 1 if k==nz else axial_code)
    ninternal=sum(len(x[0]) for x in internal)
    fi=np.concatenate([x[0] for x in internal]);oi=np.concatenate([x[1] for x in internal]);ni=np.concatenate([x[2] for x in internal])
    order=np.lexsort((ni,oi));fi=fi[order];oi=oi[order];ni=ni[order]
    packed={}
    for name in PATCHES:
        if not boundary[name]:continue
        fs=np.concatenate([v[0] for v in boundary[name]]);ow=np.concatenate([v[1] for v in boundary[name]])
        if name.startswith("cyclic"):
            mean=points[fs].mean(axis=1);order=np.lexsort((np.hypot(mean[:,0],mean[:,1]),mean[:,2]));fs=fs[order];ow=ow[order]
        packed[name]=(fs,ow)
    # A strip has one unique outermost face. This avoids v1912's ambiguous
    # inferred rotation when equal maximum-radius faces occur at different z.
    rotation=np.array([[np.cos(period),-np.sin(period),0],[np.sin(period),np.cos(period),0],[0,0,1.]])
    fm,om=packed.pop("cyclicMinus");fp,op=packed.pop("cyclicPlus")
    target=points[fm[:,[0,3,2,1]]]@rotation.T
    errors=np.stack([np.max(np.linalg.norm(target-points[np.roll(fp,k,axis=1)],axis=-1),axis=1) for k in range(4)])
    roll=np.argmin(errors,axis=0)
    fp=np.take_along_axis(fp,(np.arange(4)[None,:]-roll[:,None])%4,axis=1)
    layers=np.searchsorted(z,points[fm][:,:,2].mean(axis=1))-1
    for k in range(nz):
        select=layers==k
        if np.any(select):
            packed[f"cyclicMinus_{k:03d}"]=(fm[select],om[select])
            packed[f"cyclicPlus_{k:03d}"]=(fp[select],op[select])
    face_arrays=[fi];owners=[oi];patches={};cursor=ninternal
    for name,(fs,ow) in packed.items():
        patches[name]={"start_face":cursor,"face_count":len(fs),"type":"cyclic" if name.startswith("cyclic") else "wall" if name not in ("inlet","outlet") else "patch"}
        face_arrays.append(fs);owners.append(ow);cursor+=len(fs)
    faces=np.concatenate(face_arrays);owner=np.concatenate(owners);neighbour=ni
    del internal,boundary,packed,face_arrays,owners
    if len(neighbour)!=ninternal or np.any(faces<0) or len(owner)!=len(faces):raise ValueError("Face indexing failed")
    if np.any(owner[:ninternal]>=neighbour):raise ValueError("Internal ownership ordering failed")
    volumes=np.zeros(nc);first=np.zeros((nc,3));minimum_pyramid=np.inf;area_closure=np.zeros((nc,3))
    for start in range(0,len(faces),50000):
        stop=min(start+50000,len(faces));pp,fc,sf=_surface_geometry(points,faces[start:stop]);oi=owner[start:stop]
        for ids,sign,local in ((oi,1.,slice(None)),(neighbour[start:min(stop,ninternal)],-1.,slice(0,max(0,min(stop,ninternal)-start)))):
            if not len(ids):continue
            ref=reference[ids];cent=fc[local];p=pp[local];vol=np.zeros(len(ids));moment=np.zeros((len(ids),3))
            for j in range(4):
                va=p[:,j];vb=p[:,(j+1)%4]
                tetra=sign*np.einsum("ij,ij->i",va-ref,np.cross(vb-ref,cent-ref))/6
                minimum_pyramid=min(minimum_pyramid,float(tetra.min()))
                vol+=tetra;moment+=tetra[:,None]*(ref+va+vb+cent)/4
            volumes+=np.bincount(ids,weights=vol,minlength=nc)
            for dim in range(3):
                first[:,dim]+=np.bincount(ids,weights=moment[:,dim],minlength=nc)
                area_closure[:,dim]+=np.bincount(ids,weights=sign*sf[local,dim],minlength=nc)
    centres=first/volumes[:,None]
    determinant=_cell_determinants(points,faces,owner,neighbour,patches,nc)
    graph=coo_matrix((np.ones(ninternal,bool),(owner[:ninternal],neighbour)),shape=(nc,nc)).tocsr()
    ncomponents,components=connected_components(graph,directed=False);del graph
    mid=a+r.rotor_axial//2
    primary_label=int(components[cell[mid,np.flatnonzero(tags=="passage")[0]]])
    gap_label=int(components[cell[mid,np.flatnonzero(tags=="gap")[0]]])
    zone_mask=(reference[:,2]>=-L/2-.02)&(reference[:,2]<=L/2+.02);zone=np.flatnonzero(zone_mask).astype(np.int32)
    def patch_faces(name):
        selected=[p for n,p in patches.items() if n==name or n.startswith(name+"_")]
        if not selected:raise ValueError("Patch not present: "+name)
        return np.concatenate([faces[p["start_face"]:p["start_face"]+p["face_count"]] for p in selected])
    minus=patch_faces("cyclicMinus");plus=patch_faces("cyclicPlus")
    rotation=np.array([[np.cos(period),-np.sin(period),0],[np.sin(period),np.cos(period),0],[0,0,1.]])
    minus_rotated=points[minus[:,::-1]]@rotation.T;plus_points=points[plus]
    cyclic_error=float(np.max(np.min(np.stack([np.max(np.linalg.norm(minus_rotated-np.roll(plus_points,k,axis=1),axis=-1),axis=1) for k in range(4)]),axis=0)))
    transform_audit=_cyclic_strip_transform_audit(points,faces,patches,period)
    housing_faces=patch_faces("housing");centre_z=points[housing_faces][:,:,2].mean(axis=1)
    housing_min=_minimum_face_radius(points,housing_faces[np.abs(centre_z)<=L/2+1e-12])
    if c.banded:tip_faces=patch_faces("rotorBandOuter");tip_radius=rr["band_outer"]
    else:
        blade_faces=patch_faces("rotorBlade");p=points[blade_faces];radii=np.hypot(p[:,:,0],p[:,:,1])
        tip_faces=blade_faces[np.all(np.abs(radii-rr["blade_tip"])<1e-10,axis=1)];tip_radius=rr["blade_tip"]
    tip_min=_minimum_face_radius(points,tip_faces);nominal_gap=rr["housing_inner"]-tip_radius
    bounds=[housing_min-tip_radius,rr["housing_inner"]-tip_min]
    gap_relative=max(abs(x/nominal_gap-1) for x in bounds)
    rotor_faces=np.concatenate([np.arange(p["start_face"],p["start_face"]+p["face_count"]) for name,p in patches.items() if name.startswith("rotor")])
    analytic=(pi*rr["housing_inner"]**2*(z[-1]-z[0])-geometry_metrics(c)["rotor_volume_m3"])/c.blade_count
    audit={"positive_cell_volumes":bool(np.all(volumes>0)),"minimum_cell_volume_m3":float(volumes.min()),
           "maximum_cell_volume_m3":float(volumes.max()),"minimum_signed_subpyramid_volume_m3":float(minimum_pyramid),
           "maximum_cell_area_closure_m2":float(np.linalg.norm(area_closure,axis=1).max()),
           "minimum_internal_coupled_area_tensor_determinant":float(determinant.min()),
           "cells_below_determinant_0p001":int(np.sum(determinant<.001)),
           "fluid_volume_m3":float(volumes.sum()),"continuous_fluid_volume_m3":analytic,
           "relative_fluid_volume_error":float(volumes.sum()/analytic-1),
           "rotational_cyclic_max_point_error_m":cyclic_error,"rotational_cyclic_faces_per_side":len(minus),
           "connected_fluid_components_without_periodic_wrap":int(ncomponents),
           "primary_and_outer_gap_connected_through_end_regions":bool(primary_label==gap_label),
           "band_radial_cells_removed_only_where_solid":bool(not np.any(active[a:b,tags=="band"])) if c.banded else bool(np.all(active[a:b,tags=="band"])),
           "retained_outer_gap_cells_in_rotor_span":int(active[a:b,(tags=="gap")|((tags=="band") & (not c.banded))].sum()),
           "nominal_radial_clearance_m":nominal_gap,"facet_radial_clearance_bounds_m":bounds,
           "maximum_clearance_relative_geometry_deviation_bound":gap_relative,
           "clearance_geometry_tolerance":.01,"clearance_geometry_status":"pass" if gap_relative<=.01 else "refinement_required",
           "all_rotor_wall_owners_in_rotor_zone":bool(np.all(zone_mask[owner[rotor_faces]])),
           "source_surface":"analytic_parameter_surfaces_no_preview_STL_import",
           "face_volume_method":"shared_face_centroid_fan_and_signed_cell_reference_pyramids",
           "numerical_mesh_screen_status":"pass" if np.all(determinant>=.001) else "fail",
           "performance_available":False,"checkMesh_status":"not_executed_at_export"}
    audit.update(transform_audit)
    audit["mesh_geometry_status"]="pass" if (audit["positive_cell_volumes"] and minimum_pyramid>=-1e-19 and cyclic_error<1e-10 and ncomponents==1
                                    and audit["primary_and_outer_gap_connected_through_end_regions"] and audit["all_rotor_wall_owners_in_rotor_zone"]
                                    and transform_audit["cyclic_max_radius_face_correspondence"] and transform_audit["cyclic_inferred_angle_error_rad"]<1e-10
                                    and transform_audit["cyclic_max_radius_face_selection_margin_m"]>1e-12) else "fail"
    return {"points":points,"faces":faces,"owner":owner,"neighbour":neighbour,"patches":patches,
            "cell_centres":centres,"cell_volumes":volumes,"cell_determinants":determinant,"rotor_zone":zone,"plan":plan,"audit":audit}

def _header(kind,name):
    return f'FoamFile\n{{\n version 2.0;\n format ascii;\n class {kind};\n location "constant/polyMesh";\n object {name};\n}}\n'

def write_sector_mesh(output_dir,config=None,*,resolution=None,upstream_diameters=2,downstream_diameters=5,max_logical_cells=2000000):
    mesh=build_sector_mesh(config,resolution=resolution,upstream_diameters=upstream_diameters,downstream_diameters=downstream_diameters,max_logical_cells=max_logical_cells)
    out=Path(output_dir);poly=out/"constant"/"polyMesh";poly.mkdir(parents=True,exist_ok=True);(out/"system").mkdir(exist_ok=True)
    with (poly/"points").open("w") as f:
        f.write(_header("vectorField","points")+str(len(mesh["points"]))+"\n(\n")
        for p in mesh["points"]:f.write("(%.16g %.16g %.16g)\n"%tuple(p))
        f.write(")\n")
    with (poly/"faces").open("w") as f:
        f.write(_header("faceList","faces")+str(len(mesh["faces"]))+"\n(\n")
        for face in mesh["faces"]:
            row=face[:3] if face[0]==face[3] else face
            f.write(str(len(row))+"("+" ".join(str(int(v)) for v in row)+")\n")
        f.write(")\n")
    for name in ("owner","neighbour"):
        with (poly/name).open("w") as f:
            f.write(_header("labelList",name)+str(len(mesh[name]))+"\n(\n")
            for v in mesh[name]:f.write(str(int(v))+"\n")
            f.write(")\n")
    with (poly/"boundary").open("w") as f:
        f.write(_header("polyBoundaryMesh","boundary")+str(len(mesh["patches"]))+"\n(\n")
        for name,p in mesh["patches"].items():
            f.write(name+"\n{\n type "+p["type"]+";\n nFaces "+str(p["face_count"])+";\n startFace "+str(p["start_face"])+";\n")
            if p["type"]=="cyclic":
                other=name.replace("cyclicMinus","cyclicPlus") if name.startswith("cyclicMinus") else name.replace("cyclicPlus","cyclicMinus")
                f.write(" neighbourPatch "+other+";\n transform rotational;\n rotationAxis (0 0 1);\n rotationCentre (0 0 0);\n matchTolerance 1e-7;\n")
            f.write("}\n")
        f.write(")\n")
    with (poly/"cellZones").open("w") as f:
        f.write(_header("regIOobject","cellZones")+"1\n(\nrotorZone\n{\n type cellZone;\n cellLabels List<label>\n"+str(len(mesh["rotor_zone"]))+"\n(\n")
        for v in mesh["rotor_zone"]:f.write(str(int(v))+"\n")
        f.write(");\n}\n)\n")
    for name in ("faceZones","pointZones"):(poly/name).write_text(_header("regIOobject",name)+"0()\n")
    (out/"system"/"controlDict").write_text('FoamFile {version 2.0; format ascii; class dictionary; object controlDict;}\napplication checkMesh;\nstartFrom startTime;\nstartTime 0;\nstopAt endTime;\nendTime 1;\ndeltaT 1;\nwriteControl timeStep;\nwriteInterval 1;\nwriteFormat ascii;\nwritePrecision 12;\nrunTimeModifiable false;\n')
    (out/"system"/"fvSchemes").write_text('FoamFile {version 2.0; format ascii; class dictionary; object fvSchemes;}\nddtSchemes {default steadyState;}\ngradSchemes {default Gauss linear;}\ndivSchemes {default none;}\nlaplacianSchemes {default Gauss linear corrected;}\ninterpolationSchemes {default linear;}\nsnGradSchemes {default corrected;}\nwallDist {method meshWave;}\n')
    (out/"system"/"fvSolution").write_text('FoamFile {version 2.0; format ascii; class dictionary; object fvSolution;}\nsolvers {}\n')
    report={"schema_version":1,"status":mesh["audit"]["mesh_geometry_status"],"plan":mesh["plan"],"audit":mesh["audit"],
            "counts":{"points":len(mesh["points"]),"faces":len(mesh["faces"]),"internal_faces":len(mesh["neighbour"]),"cells":len(mesh["cell_volumes"])},
            "patches":mesh["patches"],"physical_rotor_qualified":False,"performance_available":False,
            "source_sha256":{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (Path(__file__),Path(__file__).with_name("geometry.py"),Path(__file__).with_name("_sector_topology.py"))},
            "mesh_files_sha256":{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in poly.iterdir() if p.is_file()}}
    (out/"mesh_manifest.json").write_text(json.dumps(report,indent=2,sort_keys=True,allow_nan=False)+"\n")
    return report

if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",default="artifacts/cfd-sector")
    parser.add_argument("--refinement",type=int,default=1)
    parser.add_argument("--unbanded",action="store_true")
    parser.add_argument("--geometry-config",help="Bare GeometryConfig JSON; source parameters are copied into the manifest")
    parser.add_argument("--resolution-config",help="SectorResolution JSON, replacing the refinement preset")
    parser.add_argument("--max-logical-cells",type=int,default=2000000,help="Explicit allocation budget; fine factor3 requires at least3000000")
    args=parser.parse_args()
    config=GeometryConfig.from_mapping(json.loads(Path(args.geometry_config).read_text())) if args.geometry_config else GeometryConfig()
    if args.unbanded:config=replace(config,banded=False,reference_mode="equal_blades")
    resolution=SectorResolution.from_mapping(json.loads(Path(args.resolution_config).read_text())) if args.resolution_config else SectorResolution.refined(args.refinement)
    report=write_sector_mesh(args.output,config,resolution=resolution,max_logical_cells=args.max_logical_cells)
    print(json.dumps({"status":report["status"],"cells":report["counts"]["cells"],"clearance_geometry_status":report["audit"]["clearance_geometry_status"],"output":args.output}))
    raise SystemExit(0 if report["status"]=="pass" else 1)
