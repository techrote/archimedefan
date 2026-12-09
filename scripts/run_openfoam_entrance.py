#!/usr/bin/env python3
"""Execute finite-end annular throat scenarios after base-flow verification.

An explicit annular chamber contracts into a stationary housing throat and
expands downstream around a continuous rotating cylinder. Static pressure at
the chamber end planes determines flow. Incoming Couette swirl is specified,
so an RPM contrast also changes supplied inlet angular momentum. The optional
sharp_uniform inlet retains the earlier unresolved corner-sensitivity model.
Neither setup reconstructs rotating ring end faces, blades or reingestion.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict,replace
from datetime import datetime,timezone
import hashlib
import json
import math
from pathlib import Path
import platform
import re
import sys
import time

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
import run_openfoam_annulus as base
from archimedefan.annular_gap import AnnularGapConfig,exact_gap,validate_gap
from archimedefan.foam_io import read_polymesh_geometry,read_patch_geometry,read_patch_vectors,read_patch_scalars,read_internal_scalars,mesh_flux_balance


ROOT=Path(__file__).resolve().parents[1]
CONVERGENCE_CRITERIA={
    "significant_component_initial_residual_max":1e-8,
    "pressure_initial_residual_max":1e-8,
    "velocity_l2_relative_change_max":1e-7,
    "velocity_max_relative_change_max":1e-7,
    "pressure_change_over_imposed_pressure_max":1e-7,
    "axial_flux_relative_change_max":1e-7,
    "minimum_snapshot_iteration_separation":100,
    "roundoff_component_relative_speed_threshold":1e-10,
    "roundoff_component_absolute_speed_threshold_m_s":1e-14,
    "cellwise_flux_l1_relative_max":1e-6,
}


def scenario_configs(path: Path) -> dict[str,AnnularGapConfig]:
    data=json.loads(path.read_text())
    allowed={"model","inner_radius_m","gap_m","density_kg_m3","dynamic_viscosity_pa_s",
             "length_over_gap","pressure_gradient_scale_pa_m","rpm","interpretation"}
    if set(data)-allowed:
        raise ValueError("Unknown finite-entry configuration keys")
    for name in ("inner_radius_m","gap_m","density_kg_m3","dynamic_viscosity_pa_s"):
        value=data[name]
        if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or value<=0:
            raise ValueError(f"{name} must be finite and positive")
    for name in ("length_over_gap","pressure_gradient_scale_pa_m","rpm"):
        values=data[name]
        if not isinstance(values,list) or not 1<=len(values)<=8 or any(isinstance(x,bool) or not isinstance(x,(int,float)) or not math.isfinite(x) for x in values):
            raise ValueError(f"{name} must be a short list of finite numbers")
    if any(not 2<=x<=200 for x in data["length_over_gap"]) or any(x<=0 for x in data["pressure_gradient_scale_pa_m"]):
        raise ValueError("Length/gap must be2..200 and imposed pressure scale must be positive")
    cases={}
    for ratio in data["length_over_gap"]:
        for gradient in data["pressure_gradient_scale_pa_m"]:
            for rpm in data["rpm"]:
                length=ratio*data["gap_m"]
                name=f"L{ratio:g}_G{gradient:g}_rpm{rpm:g}".replace(".","p").replace("-","minus")
                if name in cases:
                    raise ValueError("Duplicate finite-entry scenario")
                c=AnnularGapConfig(inner_radius_m=data["inner_radius_m"],outer_radius_m=data["inner_radius_m"]+data["gap_m"],
                    length_m=length,density_kg_m3=data["density_kg_m3"],dynamic_viscosity_pa_s=data["dynamic_viscosity_pa_s"],
                    rpm=rpm,delta_pressure_pa=gradient*length)
                validate_gap(c)
                cases[name]=c
    if len(cases)>64:
        raise ValueError("At most64 scenarios per explicit campaign")
    return cases


def write_entry_case(path: Path,c: AnnularGapConfig,cells: int,*,angle_deg: float=.125,
                     iterations: int=6000,momentum_relaxation: float=.9,
                     inlet_geometry: str='sharp_uniform',upstream_length_over_gap: float=10.,
                     downstream_length_over_gap: float=10.,chamber_width_ratio: int=5) -> dict:
    validate_gap(replace(c,cells=cells))
    if c.delta_pressure_pa<=0 or c.outer_rpm!=0:
        raise ValueError("Entry study requires positive imposed pressure and stationary outer wall")
    if not math.isfinite(momentum_relaxation) or not .3<=momentum_relaxation<=1:
        raise ValueError("Momentum relaxation must be finite and between0.3 and1")
    if inlet_geometry not in ('sharp_uniform','annular_chamber'):
        raise ValueError('Unknown finite-entry geometry')
    if not 2<=upstream_length_over_gap<=100 or not 0<=downstream_length_over_gap<=100 or not isinstance(chamber_width_ratio,int) or not 2<=chamber_width_ratio<=10:
        raise ValueError('Chamber length/gap or integer chamber width ratio outside declared range')
    base.write_case(path,c,cells,angle_deg=angle_deg,iterations=iterations)
    a,b,length=c.inner_radius_m,c.outer_radius_m,c.length_m
    gap=b-a
    end_length=min(5*gap,.4*length)
    planes=(0.,end_length,length-end_length,length)
    theta=math.radians(angle_deg/2)
    cs,sn=math.cos(theta),math.sin(theta)
    points=[]
    for z in planes:
        points.extend(((a*cs,-a*sn,z),(b*cs,-b*sn,z),(b*cs,b*sn,z),(a*cs,a*sn,z)))
    vertices="\n".join("(%0.16g %0.16g %0.16g)"%point for point in points)
    arcs=[]
    for j,z in enumerate(planes):
        arcs.extend((f"arc {4*j} {4*j+3} ({a:.16g} 0 {z:.16g})",f"arc {4*j+1} {4*j+2} ({b:.16g} 0 {z:.16g})"))
    blocks=[]
    patches={name:[] for name in ("inner","outer","wedgeMinus","wedgePlus")}
    for j,grading in enumerate((4.,1.,.25)):
        o=4*j
        blocks.append("hex ("+" ".join(str(o+i) for i in range(8))+f") ({cells} 1 {2*cells}) simpleGrading (1 1 {grading})")
        for name,indices in (("inner",(0,4,7,3)),("outer",(1,2,6,5)),("wedgeMinus",(0,1,5,4)),("wedgePlus",(3,7,6,2))):
            patches[name].append("("+" ".join(str(o+i) for i in indices)+")")
    boundary="\n".join(f"{name} {{ type {'wedge' if name.startswith('wedge') else 'wall'}; faces ({' '.join(faces)}); }}" for name,faces in patches.items())
    mesh=base.foam_header("blockMeshDict")+f"""
convertToMeters 1;
vertices ({vertices});
blocks ({' '.join(blocks)});
edges ({' '.join(arcs)});
boundary
(
 {boundary}
 front {{ type patch; faces ((0 3 2 1)); }}
 back {{ type patch; faces ((12 13 14 15)); }}
);
mergePatchPairs ();
"""
    omega=c.rpm*math.tau/60
    velocity=base.foam_header("U","volVectorField")+f"""
dimensions [0 1 -1 0 0 0 0];
internalField uniform (0 0 0);
boundaryField
{{
 inner {{ type rotatingWallVelocity; origin (0 0 0); axis (0 0 1); omega constant {omega:.16g}; value uniform (0 0 0); }}
 outer {{ type fixedValue; value uniform (0 0 0); }}
 wedgeMinus {{ type wedge; }}
 wedgePlus {{ type wedge; }}
 front {{ type pressureInletUniformVelocity; value uniform (0 0 0); }}
 back {{ type pressureInletOutletVelocity; tangentialVelocity uniform (0 0 0); value uniform (0 0 0); }}
}}
"""
    pressure=base.foam_header("p","volScalarField")+f"""
dimensions [0 2 -2 0 0 0 0];
internalField uniform 0;
boundaryField
{{
 inner {{ type fixedFluxPressure; value uniform 0; }}
 outer {{ type fixedFluxPressure; value uniform 0; }}
 wedgeMinus {{ type wedge; }}
 wedgePlus {{ type wedge; }}
 front {{ type fixedValue; value uniform {c.delta_pressure_pa/c.density_kg_m3:.16g}; }}
 back {{ type fixedValue; value uniform 0; }}
}}
"""
    solution=base.foam_header("fvSolution")+f"""
solvers
{{
 p {{ solver GAMG; tolerance 1e-11; relTol 0.01; smoother DICGaussSeidel; cacheAgglomeration true; agglomerator faceAreaPair; nCellsInCoarsestLevel 10; mergeLevels 1; }}
 U {{ solver smoothSolver; smoother symGaussSeidel; tolerance 1e-11; relTol 0; }}
}}
SIMPLE
{{
 nNonOrthogonalCorrectors 1;
 // A prescribed iteration budget is audited using saved fields and component
 // residuals. Relative residuals of a roundoff-only zero component are excluded.
}}
relaxationFactors
{{
 fields {{ p 0.3; }}
 equations {{ U {momentum_relaxation:.16g}; }}
}}
"""
    overrides={"system/blockMeshDict":mesh,"0/U":velocity,"0/p":pressure,
        "constant/fvOptions":base.foam_header("fvOptions")+"// No body force: end pressures drive this finite domain.\n",
        "system/fvSolution":solution}
    for name,text in overrides.items():
        (path/name).write_text(text,encoding="utf-8")
    inputs=("system/blockMeshDict","0/U","0/p","constant/fvOptions","constant/transportProperties",
            "constant/turbulenceProperties","system/fvSolution","system/fvSchemes","system/controlDict")
    manifest={"model":"finite_annular_entry_conditional_study_v1","entry_geometry":inlet_geometry,"config":asdict(replace(c,cells=cells)),
        "radial_cells":cells,"axial_cells":6*cells,"circumferential_cells":1,
        "wedge_angle_deg":angle_deg,"axial_block_planes_m":planes,"axial_grading":[4,1,.25],
        "momentum_relaxation":momentum_relaxation,"pressure_relaxation":.3,
        "convergence_protocol":"prescribed_iterations_then_residual_and_field_stability_audit",
        "input_preparation_state":"generated_before_actual_mesh_initialization",
        "convergence_criteria":CONVERGENCE_CRITERIA,"iteration_budget":iterations,
        "boundary_conditions":{"front_static_pressure_pa":c.delta_pressure_pa,"back_static_pressure_pa":0,
            "front_velocity":"uniform axial profile determined from pressure-driven flux; zero incoming swirl",
            "back_velocity":"zero gradient for outflow, zero tangential velocity for any reverse inflow",
            "inner_wall":"rotating no slip","outer_wall":"stationary no slip","axial_periodicity":False,"body_force":False},
        "scope":"Idealized laminar finite entry, not a reservoir/plenum, blade-resolved rotor or physical leakage validation.",
        "corner_limit":"Sharp incompatible inlet/no-slip wall data create a corner singularity; total wall torque and physical entrance-loss coefficient are not qualified.",
        "inputs_sha256":{name:hashlib.sha256((path/name).read_bytes()).hexdigest() for name in inputs}}
    (path/"case_manifest.json").write_text(json.dumps(manifest,indent=2)+"\n")
    if inlet_geometry=='annular_chamber':
        extend_with_annular_chamber(path,c,cells,angle_deg,manifest,upstream_length_over_gap,
                                   downstream_length_over_gap,chamber_width_ratio)
    return manifest


def extend_with_annular_chamber(path: Path,c: AnnularGapConfig,cells: int,angle_deg: float,manifest: dict,
                               upstream_length_over_gap: float,downstream_length_over_gap: float,
                               chamber_width_ratio: int) -> None:
    """Replace the discontinuous plug inlet with an explicit upstream chamber.

    Explicit upstream/downstream annular chambers bracket the gap. A stationary
    outer shoulder contracts/expands at each end; the inner cylinder is continuous.
    Pressure-driven normal inlet speed remains free. Incoming swirl is the
    upstream Couette profile, continuous with both wall speeds at the corners.
    """
    a,b,length=c.inner_radius_m,c.outer_radius_m,c.length_m
    gap=b-a
    upstream_length=upstream_length_over_gap*gap
    downstream_length=downstream_length_over_gap*gap
    upstream_radius=a+chamber_width_ratio*gap
    end_length=min(5*gap,.4*length)
    planes=[-upstream_length,0.,end_length,length-end_length,length]
    grading=[.25,4.,1.,.25]
    if downstream_length>0:
        planes.append(length+downstream_length)
        grading.append(4.)
    half=math.radians(angle_deg/2)
    cs,sn=math.cos(half),math.sin(half)
    points,index=[],{}
    radii=(a,b,upstream_radius)
    def node(j,i,side):
        key=(j,i,side)
        if key not in index:
            index[key]=len(points)
            points.append((radii[i]*cs,radii[i]*sn*side,planes[j]))
        return index[key]
    blocks=[]
    patches={name:[] for name in ('inner','outer','lip','wedgeMinus','wedgePlus','front','back')}
    for j,zgrading in enumerate(grading):
        in_chamber=j==0 or (downstream_length>0 and j==len(grading)-1)
        for i in range(2 if in_chamber else 1):
            labels=[node(j,i,-1),node(j,i+1,-1),node(j,i+1,1),node(j,i,1),
                    node(j+1,i,-1),node(j+1,i+1,-1),node(j+1,i+1,1),node(j+1,i,1)]
            nr=cells if i==0 else (chamber_width_ratio-1)*cells
            blocks.append('hex ('+' '.join(map(str,labels))+f') ({nr} 1 {2*cells}) simpleGrading (1 1 {zgrading})')
            faces=[('wedgeMinus',(0,1,5,4)),('wedgePlus',(3,7,6,2))]
            if i==0:
                faces.append(('inner',(0,4,7,3)))
            if i==1 or not in_chamber:
                faces.append(('outer',(1,2,6,5)))
            if j==0:
                faces.append(('front',(0,3,2,1)))
                if i==1:
                    faces.append(('lip',(4,5,6,7)))
            if j==len(grading)-1:
                faces.append(('back',(4,5,6,7)))
                if i==1:
                    faces.append(('lip',(0,3,2,1)))
            for name,indices in faces:
                patches[name].append('('+' '.join(str(labels[k]) for k in indices)+')')
    vertices='\n'.join('(%0.16g %0.16g %0.16g)'%p for p in points)
    arcs=[f'arc {index[j,i,-1]} {index[j,i,1]} ({radii[i]:.16g} 0 {planes[j]:.16g})'
          for j,i,side in index if side==-1]
    boundary='\n'.join(f"{name} {{ type {'wedge' if name.startswith('wedge') else 'patch' if name in ('front','back') else 'wall'}; faces ({' '.join(faces)}); }}" for name,faces in patches.items())
    mesh=base.foam_header('blockMeshDict')+f'''
convertToMeters 1;
vertices ({vertices});
blocks ({' '.join(blocks)});
edges ({' '.join(arcs)});
boundary
(
 {boundary}
);
mergePatchPairs ();
'''
    (path/'system/blockMeshDict').write_text(mesh)
    velocity=(path/'0/U').read_text()
    velocity=velocity.replace('front { type pressureInletUniformVelocity; value uniform (0 0 0); }',
        'front { type pressureInletOutletVelocity; tangentialVelocity uniform (0 0 0); value uniform (0 0 0); }')
    velocity=velocity.replace(' outer {',' lip { type fixedValue; value uniform (0 0 0); }\n outer {')
    (path/'0/U').write_text(velocity)
    pressure=(path/'0/p').read_text().replace(' outer {',' lip { type fixedFluxPressure; value uniform 0; }\n outer {')
    (path/'0/p').write_text(pressure)
    manifest.update(upstream_chamber={'length_m':upstream_length,'outer_radius_m':upstream_radius,
        'inner_radius_m':a,'gap_width_ratio':chamber_width_ratio,'length_over_gap':upstream_length_over_gap},
        downstream_chamber={'length_m':downstream_length,'outer_radius_m':upstream_radius,
        'inner_radius_m':a,'gap_width_ratio':chamber_width_ratio,'length_over_gap':downstream_length_over_gap} if downstream_length>0 else None,
        mesh_cells=(6+2*chamber_width_ratio*(1+(downstream_length>0)))*cells*cells,
        axial_block_planes_m=planes,axial_grading=grading,axial_cells=2*cells*len(grading),
        gap_axial_cells=6*cells,
        scope='Specified finite annular upstream/downstream chambers and sharp contraction/expansion; not an actual rotor/plenum reconstruction.',
        corner_limit='Continuous prescribed wall velocities at the inlet. The sharp stationary shoulder is a geometric corner requiring mesh refinement; no wall torque is qualified.')
    manifest['boundary_conditions']['front_velocity']='Pressure-driven natural normal inflow; incoming tangential velocity equals the upstream circular Couette profile evaluated at actual mesh face centres.'
    manifest['boundary_conditions']['inner_wall']='Rotating no-slip cylinder continuous through chamber and gap'
    manifest['boundary_conditions']['outer_wall_and_shoulder']='Stationary no slip'
    for name in manifest['inputs_sha256']:
        manifest['inputs_sha256'][name]=hashlib.sha256((path/name).read_bytes()).hexdigest()
    (path/'case_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')


def convergence_audit(case: Path,c: AnnularGapConfig,solver_log: str) -> dict:
    """Do not let a normalized residual of a zero vector component set accuracy.

    Every significant component must retain the original1e-8 residual target.
    Independent field/pressure/flux stability and cellwise flux closure are also
    required. This protocol was declared after the preserved zero-swirl pilot.
    """
    times=sorted((p for p in case.iterdir() if p.is_dir() and p.name.replace('.','',1).isdigit()),
                 key=lambda p:float(p.name))
    latest=times[-1]
    previous=[p for p in times[:-1] if float(latest.name)-float(p.name)>=100-1e-9]
    if not previous:
        raise RuntimeError("Need two saved solver states separated by at least100 iterations")
    earlier=previous[-1]
    u0,u1=base.read_vector_field(earlier/"U"),base.read_vector_field(latest/"U")
    p0,p1=(read_internal_scalars(p/"p",size=len(u1)) for p in (earlier,latest))
    maximum_speed=float(np.max(np.linalg.norm(u1,axis=1)))
    if maximum_speed<=0 or not math.isfinite(maximum_speed):
        raise RuntimeError("Positive finite velocity scale required for convergence audit")
    threshold=max(CONVERGENCE_CRITERIA["roundoff_component_absolute_speed_threshold_m_s"],
                  CONVERGENCE_CRITERIA["roundoff_component_relative_speed_threshold"]*maximum_speed)
    magnitudes=np.max(np.abs(u1),axis=0)
    residuals={}
    for component in ("Ux","Uy","Uz","p"):
        matches=re.findall(r"Solving for "+component+r", Initial residual = ([^,\s]+)",solver_log)
        if len(matches)<20:
            raise RuntimeError("Missing final solver residual history")
        residuals[component]=max(float(x) for x in matches[-20:])
    negligible=[name for name,magnitude in zip(("Ux","Uy","Uz"),magnitudes) if magnitude<threshold]
    significant={name:residuals[name] for name in ("Ux","Uy","Uz") if name not in negligible}
    b0,b1=(mesh_flux_balance(case,p) for p in (earlier,latest))
    q0,q1=(b["patches"]["back"]["outward_volume_flux_m3_s"] for b in (b0,b1))
    pressure_scale=c.delta_pressure_pa/c.density_kg_m3
    metrics={"velocity_l2_relative_change":float(np.linalg.norm(u1-u0)/np.linalg.norm(u1)),
        "velocity_max_relative_change":float(np.max(np.linalg.norm(u1-u0,axis=1))/maximum_speed),
        "pressure_change_over_imposed_pressure":float(np.max(np.abs(p1-p0))/pressure_scale),
        "axial_flux_relative_change":float(abs(q1-q0)/max(abs(q1),1e-30))}
    tests={key:metrics[key]<=CONVERGENCE_CRITERIA[key+"_max"] for key in metrics}
    tests["significant_component_initial_residual"]=max(significant.values())<=CONVERGENCE_CRITERIA["significant_component_initial_residual_max"]
    tests["pressure_initial_residual"]=residuals["p"]<=CONVERGENCE_CRITERIA["pressure_initial_residual_max"]
    tests["cellwise_flux_l1_relative"]=b1["sum_abs_cell_flux_imbalance_over_axial_flux"]<=CONVERGENCE_CRITERIA["cellwise_flux_l1_relative_max"]
    result={"pass":all(tests.values()),"tests":tests,"criteria":CONVERGENCE_CRITERIA,
        "snapshot_iterations":[float(earlier.name),float(latest.name)],"metrics":metrics,
        "maximum_velocity_component_m_s":dict(zip(("Ux","Uy","Uz"),map(float,magnitudes))),
        "zero_component_exclusion_threshold_m_s":threshold,"excluded_roundoff_components":negligible,
        "maximum_initial_residual_over_last20_solves":residuals,
        "solver_blanket_convergence_message_present":"SIMPLE solution converged" in solver_log}
    (case/"convergence_audit.json").write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    if not result["pass"]:
        raise RuntimeError("Post-solve convergence audit failed: "+", ".join(k for k,v in tests.items() if not v))
    return result


def initialise_fields(case: Path,c: AnnularGapConfig,geometry: dict,manifest: dict) -> None:
    centres=geometry["centres"]
    radius=np.hypot(centres[:,0],centres[:,1])
    chamber=manifest.get('upstream_chamber')
    outlet_chamber=manifest.get('downstream_chamber')
    in_chamber=centres[:,2]<0 if chamber else np.zeros(len(centres),dtype=bool)
    if outlet_chamber:
        in_chamber|=centres[:,2]>c.length_m
    core=~in_chamber
    reference=exact_gap(c,radius[core])
    factor=c.length_m/(c.length_m+2*(c.outer_radius_m-c.inner_radius_m))
    swirl=np.zeros(len(centres))
    axial=np.zeros(len(centres))
    swirl[core]=reference['azimuthal_velocity_m_s']
    axial[core]=factor*reference['axial_velocity_m_s']
    if chamber:
        cu=replace(c,outer_radius_m=chamber['outer_radius_m'],length_m=chamber['length_m'])
        uref=exact_gap(cu,radius[in_chamber])
        swirl[in_chamber]=uref['azimuthal_velocity_m_s']
        axial[in_chamber]=factor*uref['axial_velocity_m_s']*reference['flow_m3_s']/uref['flow_m3_s']
        front=read_patch_geometry(case,'front')['centres']
        fr=np.hypot(front[:,0],front[:,1])
        fs=exact_gap(cu,fr)['azimuthal_velocity_m_s']
        tangent=np.column_stack((-fs*front[:,1]/fr,fs*front[:,0]/fr,np.zeros(len(fr))))
        values='nonuniform List<vector>\n'+str(len(fr))+'\n(\n'+'\n'.join('(%0.16g %0.16g %0.16g)'%tuple(v) for v in tangent)+'\n)'
        path=case/'0/U'
        text=path.read_text()
        old='front { type pressureInletOutletVelocity; tangentialVelocity uniform (0 0 0);'
        if old not in text:
            raise ValueError('Unexpected chamber inlet field')
        path.write_text(text.replace(old,'front { type pressureInletOutletVelocity; tangentialVelocity '+values+';'))
    velocity=np.column_stack((-swirl*centres[:,1]/radius,swirl*centres[:,0]/radius,axial))
    inlet_z=-chamber['length_m'] if chamber else 0.
    outlet_z=c.length_m+(outlet_chamber['length_m'] if outlet_chamber else 0.)
    pressure=c.delta_pressure_pa/c.density_kg_m3*(outlet_z-centres[:,2])/(outlet_z-inlet_z)
    vector_text="nonuniform List<vector>\n"+str(len(centres))+"\n(\n"+"\n".join("(%0.16g %0.16g %0.16g)"%tuple(v) for v in velocity)+"\n)"
    scalar_text="nonuniform List<scalar>\n"+str(len(centres))+"\n(\n"+"\n".join(f"{p:.16g}" for p in pressure)+"\n)"
    for name,old,new in (("0/U","internalField uniform (0 0 0)","internalField "+vector_text),
                         ("0/p","internalField uniform 0","internalField "+scalar_text)):
        path=case/name
        text=path.read_text()
        if old not in text:
            raise ValueError("Unexpected initial field template")
        path.write_text(text.replace(old,new))
    manifest["initial_guess"]={"axial_profile":"fully developed reference scaled only for initialization", "scale":factor,
        "swirl":"fully developed Couette initial field in each region; boundary profile is specified separately", "pressure":"linear axial initial field"}
    manifest['input_preparation_state']='actual_mesh_initialization_complete'
    for name in manifest["inputs_sha256"]:
        manifest["inputs_sha256"][name]=hashlib.sha256((case/name).read_bytes()).hexdigest()
    manifest["executed_mesh_sha256"]={name:hashlib.sha256((case/"constant/polyMesh"/name).read_bytes()).hexdigest()
        for name in ("points","faces","owner","neighbour","boundary")}
    (case/"case_manifest.json").write_text(json.dumps(manifest,indent=2)+"\n")


def end_boundary_fluxes(case: Path,folder: Path,c: AnnularGapConfig,angle_deg: float) -> dict:
    """Actual signed pressure, convective energy and angular-momentum fluxes.

    These terms do not form a closed mechanical-energy ledger: rotating-wall
    work, dissipation and viscous stress work at the end planes are not added.
    """
    scale=math.tau/math.radians(angle_deg)
    rows={}
    for name in ('front','back'):
        patch=read_patch_geometry(case,name)
        centres=patch['centres']
        size=len(centres)
        phi=read_patch_scalars(folder/'phi',name,size=size)
        velocity=read_patch_vectors(folder/'U',name,size=size)
        pressure=read_patch_scalars(folder/'p',name,size=size)*c.density_kg_m3
        r=np.hypot(centres[:,0],centres[:,1])
        swirl=(-velocity[:,0]*centres[:,1]+velocity[:,1]*centres[:,0])/r
        radial=(velocity[:,0]*centres[:,0]+velocity[:,1]*centres[:,1])/r
        area_vectors=patch['area_vectors']
        areas=np.linalg.norm(area_vectors,axis=1)
        normal=area_vectors/areas[:,None]
        normal_velocity=np.einsum('ij,ij->i',velocity,normal)
        velocity_flux=normal_velocity*areas
        flux_scale=max(float(np.sum(np.abs(phi))),1e-30)
        reconstructed=velocity+(phi/areas-normal_velocity)[:,None]*normal
        factor=.5*c.density_kg_m3*scale
        rows[name]={
            'outward_volume_flux_m3_s':float(np.sum(phi)*scale),
            'outward_pressure_work_w':float(np.dot(pressure,phi)*scale),
            'outward_convective_kinetic_power_w':float(factor*np.dot(np.sum(velocity**2,axis=1),phi)),
            'outward_axial_kinetic_power_w':float(factor*np.dot(velocity[:,2]**2,phi)),
            'outward_swirl_kinetic_power_w':float(factor*np.dot(swirl**2,phi)),
            'outward_radial_kinetic_power_w':float(factor*np.dot(radial**2,phi)),
            'boundary_U_dot_Sf_minus_phi_l1_over_flux':float(np.sum(np.abs(velocity_flux-phi))/flux_scale),
            'boundary_U_dot_Sf_minus_phi_net_over_flux':float(np.sum(velocity_flux-phi)/flux_scale),
            'outward_kinetic_power_with_phi_normal_velocity_w':float(factor*np.dot(np.sum(reconstructed**2,axis=1),phi)),
            'outward_angular_momentum_flux_nm':float(c.density_kg_m3*scale*np.dot(r*swirl,phi))}
    return {'sign_convention':'Outward from the computational domain; inlet transport is normally negative',
        'full_annulus_scaling':'Actual wedge face fluxes multiplied by2pi/wedge_angle',
        'patches':rows,'net_outward_pressure_work_w':sum(row['outward_pressure_work_w'] for row in rows.values()),
        'net_outward_convective_kinetic_power_w':sum(row['outward_convective_kinetic_power_w'] for row in rows.values()),
        'energy_balance_complete':False,
        'advecting_flux':'Actual pressure-corrected solver phi; the written boundary U normal component need not reproduce phi exactly on a collocated mesh',
        'velocity_basis':'Written boundary U; an alternate normal velocity reconstructed from phi/face_area is supplied only as a postprocessing consistency diagnostic',
        'not_included':'Rotating-wall work, viscous dissipation and viscous stress work at open end planes; no efficiency or windage is inferred from these flux terms'}


def initialise_from_coarse(case: Path,c: AnnularGapConfig,manifest: dict,source: Path,env: dict,timeout: int) -> None:
    """Use official mapFields for startup only, preserving exact target BCs."""
    source=source.resolve()
    source_manifest=json.loads((source/'case_manifest.json').read_text())
    source_audit=json.loads((source/'convergence_audit.json').read_text())
    if not source_audit.get('pass'):
        raise ValueError('Coarse initialization requires a completed passing convergence audit')
    source_config=dict(source_manifest['config'])
    target_config=asdict(c)
    source_config.pop('cells',None)
    target_config.pop('cells',None)
    if source_config!=target_config or any(source_manifest.get(key)!=manifest.get(key)
        for key in ('entry_geometry','upstream_chamber','downstream_chamber','wedge_angle_deg')):
        raise ValueError('Coarse initialization must have identical physical inputs and domain/BC contract')
    source_time=base.latest_time(source)
    if float(source_time.name)!=source_audit['snapshot_iterations'][-1]:
        raise ValueError('Latest coarse fields do not match the accepted audit')
    originals={name:(case/'0'/name).read_text() for name in ('U','p')}
    base.run_command(case,['mapFields',str(source),'-consistent','-sourceTime',source_time.name,
                           '-mapMethod','interpolate'],env,timeout=timeout)
    expression=r'\binternalField\s+.*?;\s*(?=boundaryField\s*\{)'
    for name in ('U','p'):
        mapped=(case/'0'/name).read_text()
        old=re.search(expression,originals[name],re.S)
        new=re.search(expression,mapped,re.S)
        if not old or not new:
            raise ValueError('Cannot isolate mapped internal fields while preserving exact target boundary data')
        restored=originals[name][:old.start()]+new.group(0)+originals[name][old.end():]
        (case/'0'/name).write_text(restored)
    manifest['initial_guess']={'method':'OpenFOAM1912 mapFields interpolate from a converged coarser case; no volume-conservative interpolation claim',
        'startup_only':True,'target_boundary_data':'Original target BCs restored; only mapped internal U and p are retained',
        'source_case':str(source),'source_time':source_time.name,
        'source_manifest_sha256':hashlib.sha256((source/'case_manifest.json').read_bytes()).hexdigest(),
        'source_convergence_audit_sha256':hashlib.sha256((source/'convergence_audit.json').read_bytes()).hexdigest(),
        'source_field_sha256':{name:hashlib.sha256((source_time/name).read_bytes()).hexdigest() for name in ('U','p')}}
    for name in manifest['inputs_sha256']:
        manifest['inputs_sha256'][name]=hashlib.sha256((case/name).read_bytes()).hexdigest()
    (case/'case_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')


def inspect_entry(case: Path,c: AnnularGapConfig,geometry: dict,angle_deg: float,*,write_profiles: bool=True) -> dict:
    folder=base.latest_time(case)
    centres,volumes=geometry["centres"],geometry["volumes"]
    velocity=base.read_vector_field(folder/"U")
    pressure=read_internal_scalars(folder/"p",size=len(centres))*c.density_kg_m3
    if velocity.shape!=centres.shape:
        raise ValueError("Executed velocity/mesh cell counts differ")
    balance=mesh_flux_balance(case,folder)
    scale=math.tau/math.radians(angle_deg)
    inlet=-balance["patches"]["front"]["outward_volume_flux_m3_s"]*scale
    outlet=balance["patches"]["back"]["outward_volume_flux_m3_s"]*scale
    flow=.5*(inlet+outlet)
    if flow<=0 or balance["sum_abs_cell_flux_imbalance_over_axial_flux"]>1e-6:
        raise RuntimeError("Positive-flow or cellwise mass-conservation criterion failed")
    reverse=-balance["patches"]["back"]["negative_volume_flux_m3_s"]*scale/flow
    if reverse>1e-4:
        raise RuntimeError("Outlet reverse flow exceeds this entry model's declared numerical domain")
    r=np.hypot(centres[:,0],centres[:,1])
    radial=(velocity[:,0]*centres[:,0]+velocity[:,1]*centres[:,1])/r
    swirl=(-velocity[:,0]*centres[:,1]+velocity[:,1]*centres[:,0])/r
    manifest=json.loads((case/'case_manifest.json').read_text())
    chamber=manifest.get('upstream_chamber')
    outlet_chamber=manifest.get('downstream_chamber')
    in_chamber=centres[:,2]<0 if chamber else np.zeros(len(centres),dtype=bool)
    if outlet_chamber:
        in_chamber|=centres[:,2]>c.length_m
    core=~in_chamber
    reference=exact_gap(c,r[core])
    qfd=reference["flow_m3_s"]
    axial_reference=np.zeros(len(r))
    swirl_reference=np.zeros(len(r))
    axial_reference[core]=reference["axial_velocity_m_s"]*flow/qfd
    swirl_reference[core]=reference["azimuthal_velocity_m_s"]
    if chamber:
        uref=exact_gap(replace(c,outer_radius_m=chamber['outer_radius_m'],length_m=chamber['length_m']),r[in_chamber])
        axial_reference[in_chamber]=uref['axial_velocity_m_s']*flow/uref['flow_m3_s']
        swirl_reference[in_chamber]=uref['azimuthal_velocity_m_s']
    section_rows=[]
    for z in sorted(set(np.round(centres[:,2],13))):
        selected=np.abs(centres[:,2]-z)<2e-13
        aznorm=np.linalg.norm(swirl_reference[selected])
        section_rows.append([float(np.mean(centres[selected,2])),
            float(np.average(pressure[selected],weights=volumes[selected])),
            float(np.linalg.norm(velocity[selected,2]-axial_reference[selected])/np.linalg.norm(axial_reference[selected])),
            float(np.linalg.norm(swirl[selected]-swirl_reference[selected])/aznorm) if aznorm>0 else 0.,
            float(np.max(np.abs(radial[selected])))])
    sections=np.asarray(section_rows)
    tail=(sections[:,0]>=.6*c.length_m)&(sections[:,0]<=.8*c.length_m)
    gradient=-float(np.polyfit(sections[tail,0],sections[tail,1],1)[0])
    reference_gradient=c.delta_pressure_pa/c.length_m*flow/qfd
    tail_error=float(np.max(sections[tail,2]))
    gradient_ratio=gradient/reference_gradient
    ratio=c.length_m/(c.outer_radius_m-c.inner_radius_m)
    long_recovery=(tail_error<.01 and abs(gradient_ratio-1)<.01) if ratio>=50 else None
    if write_profiles:
        np.savetxt(case/"section_development.csv",sections,delimiter=",",comments="",
            header="z_m,area_weighted_static_pressure_pa,axial_L2_vs_matched_flow_developed_profile,swirl_L2_vs_Couette,max_radial_speed_m_s")
        order=np.lexsort((r,centres[:,2]))
        np.savetxt(case/"cell_profiles.csv",np.column_stack((centres[:,2],r,velocity[:,2],swirl,radial,pressure,volumes))[order],
            delimiter=",",comments="",header="z_m,radius_m,axial_m_s,azimuthal_m_s,radial_m_s,static_pressure_pa,cell_volume_m3")
    area=math.pi*(c.outer_radius_m**2-c.inner_radius_m**2)
    reynolds=c.density_kg_m3*flow/area*2*(c.outer_radius_m-c.inner_radius_m)/c.dynamic_viscosity_pa_s
    inlet_radial_equilibrium_span=0.
    if chamber:
        nodes,weights=np.polynomial.legendre.leggauss(32)
        width=chamber['outer_radius_m']-c.inner_radius_m
        sample=c.inner_radius_m+.5*(nodes+1)*width
        utheta=exact_gap(replace(c,outer_radius_m=chamber['outer_radius_m']),sample)['azimuthal_velocity_m_s']
        inlet_radial_equilibrium_span=float(.5*width*c.density_kg_m3*np.dot(weights,utheta**2/sample))
    return {"status":"executed_conditional_finite_entry","config":asdict(c),"radial_cells":c.cells,
        "entry_geometry":manifest['entry_geometry'],"upstream_chamber":chamber,"downstream_chamber":outlet_chamber,
        "mesh_cells":len(centres),"last_iteration":float(folder.name),"wedge_angle_deg":angle_deg,
        "inlet_flow_m3_s":inlet,"outlet_flow_m3_s":outlet,"flow_m3_s":flow,"fully_developed_flow_m3_s":qfd,
        "flow_to_fully_developed_ratio":flow/qfd,"axial_reynolds_hydraulic_diameter":reynolds,
        "length_over_gap":ratio,"imposed_static_pressure_pa":c.delta_pressure_pa,"rpm":c.rpm,
        "pressure_definition":"Difference between prescribed static pressures at the two end planes; not an imposed total-head difference",
        "inlet_swirl_condition":"Upstream circular Couette profile proportional to imposed wall RPM" if chamber else "Zero",
        "rpm_contrast_caveat":"With chambers, changing RPM changes both wall rotation and imposed incoming angular momentum/kinetic flux. The contrast does not isolate ring windage or entrance relief.",
        "inlet_static_pressure_radially_uniform":True,
        "couette_radial_equilibrium_pressure_span_pa":inlet_radial_equilibrium_span,
        "inlet_radial_equilibrium_caveat":"Incoming Couette swirl with prescribed radially uniform static pressure is not a fully developed radial-equilibrium inlet; radial adjustment is part of this chosen boundary-value problem.",
        "fully_developed_reference_basis":"Apply the entire imposed end-plane static-pressure difference over the throat length alone; chamber resistance and end effects are omitted from that analytic reference",
        "end_boundary_fluxes":end_boundary_fluxes(case,folder,c,angle_deg),
        "tail_max_axial_profile_relative_l2":tail_error,"tail_pressure_gradient_pa_m":gradient,
        "tail_gradient_to_fully_developed_ratio":gradient_ratio,"long_domain_recovery_screen_pass":long_recovery,
        "outlet_reverse_flow_fraction":reverse,"mass_conservation":balance,"cell_centroid_method":geometry["method"],
        "profile_norm":"Unweighted discrete cell-sample L2; developed reference scaled to actual delivered volume flux.",
        "physical_leakage_prediction_validated":False,"physical_rotor_qualification":False,
        "wall_torque_reported":False,"corner_caveat":manifest['corner_limit']}


def execute_entry(case: Path,c: AnnularGapConfig,*,angle_deg: float,iterations: int,timeout: int,
                  relaxation: float,env: dict|None,inlet_geometry: str='annular_chamber',
                  upstream_length_over_gap: float=10.,downstream_length_over_gap: float=10.,
                  chamber_width_ratio: int=5,initial_source: Path|None=None) -> dict:
    if case.exists() and any(p.is_dir() and p.name.replace('.','',1).isdigit() and float(p.name)>0 for p in case.iterdir()):
        raise ValueError('Refusing to overwrite prior executed states; choose a new output directory')
    manifest=write_entry_case(case,c,c.cells,angle_deg=angle_deg,iterations=iterations,momentum_relaxation=relaxation,
        inlet_geometry=inlet_geometry,upstream_length_over_gap=upstream_length_over_gap,
        downstream_length_over_gap=downstream_length_over_gap,chamber_width_ratio=chamber_width_ratio)
    if env is None:
        return {"status":"prepared_not_executed","manifest":manifest}
    base.run_command(case,["blockMesh"],env,timeout=timeout)
    mesh_log=base.run_command(case,["checkMesh"],env,timeout=timeout)
    if "Mesh OK" not in mesh_log:
        raise RuntimeError("Mesh quality check did not pass")
    geometry=read_polymesh_geometry(case)
    expected=.5*math.sin(math.radians(angle_deg))*(c.outer_radius_m**2-c.inner_radius_m**2)*c.length_m
    for key in ('upstream_chamber','downstream_chamber'):
        if manifest.get(key):
            chamber=manifest[key]
            expected+=.5*math.sin(math.radians(angle_deg))*(chamber['outer_radius_m']**2-c.inner_radius_m**2)*chamber['length_m']
    if abs(float(np.sum(geometry["volumes"]))/expected-1)>1e-9:
        raise RuntimeError("Executed mesh-volume integral failed independent wedge check")
    initialise_fields(case,c,geometry,manifest)
    if initial_source is not None:
        initialise_from_coarse(case,c,manifest,initial_source,env,timeout)
    solver_log=base.run_command(case,["simpleFoam"],env,timeout=timeout)
    convergence=convergence_audit(case,c,solver_log)
    row=inspect_entry(case,c,geometry,angle_deg)
    row["convergence_audit"]=convergence
    row["input_manifest_sha256"]=hashlib.sha256((case/"case_manifest.json").read_bytes()).hexdigest()
    return row


def main() -> int:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config",type=Path,default=ROOT/"configs/openfoam_entrance.json")
    parser.add_argument("--output",type=Path,default=Path("results/openfoam_entrance"))
    parser.add_argument("--case",nargs="+",dest="selected_cases")
    parser.add_argument("--cells",type=int,nargs="+",default=[16])
    parser.add_argument("--iterations",type=int,default=2000)
    parser.add_argument("--timeout",type=int,default=600)
    parser.add_argument("--momentum-relaxation",type=float,default=.9)
    parser.add_argument("--wedge-angle-deg",type=float,default=.125)
    parser.add_argument('--entry-geometry',choices=('sharp_uniform','annular_chamber'),default='annular_chamber')
    parser.add_argument('--upstream-length-over-gap',type=float,default=10.)
    parser.add_argument('--downstream-length-over-gap',type=float,default=10.)
    parser.add_argument('--chamber-width-ratio',type=int,default=5)
    parser.add_argument('--initial-from-study',type=Path)
    parser.add_argument('--initial-source-cells',type=int,default=16)
    parser.add_argument("--generate-only",action="store_true")
    args=parser.parse_args()
    if any(n<8 or n>64 for n in args.cells) or len(args.cells)>3 or any(b<=a for a,b in zip(args.cells,args.cells[1:])):
        parser.error("provide1..3 increasing radial counts in8..64")
    if not 100<=args.iterations<=20000 or not 10<=args.timeout<=3600 or not .3<=args.momentum_relaxation<=1 or not .02<=args.wedge_angle_deg<=.5:
        parser.error("numerical controls outside declared resource/domain ranges")
    cases=scenario_configs(args.config)
    selected=list(cases) if args.selected_cases is None else args.selected_cases
    if any(name not in cases for name in selected):
        parser.error("Unknown case; choose from "+", ".join(cases))
    if (args.output/'entry_study.json').exists() or (args.output/'source_snapshot').exists():
        parser.error('Use a fresh output directory; existing study/source receipts are immutable')
    args.output.mkdir(parents=True,exist_ok=True)
    sources=[Path(__file__),Path(base.__file__),ROOT/"src/archimedefan/foam_io.py",ROOT/"src/archimedefan/annular_gap.py"]
    for source in sources:
        target=args.output/'source_snapshot'/source.relative_to(ROOT)
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes(source.read_bytes())
    (args.output/'source_snapshot'/'configuration.json').write_bytes(args.config.read_bytes())
    summary={"status":"prepared_not_executed" if args.generate_only else "executing",
        "started_at_utc":datetime.now(timezone.utc).isoformat(),"runtime":{"python":platform.python_version(),"numpy":np.__version__},
        "source_sha256":{str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sources},
        "configuration_file_sha256":hashlib.sha256(args.config.read_bytes()).hexdigest(),"cases":{},
        "run_controls":{"cases":selected,"radial_counts":args.cells,"iterations":args.iterations,
            "momentum_relaxation":args.momentum_relaxation,"wedge_angle_deg":args.wedge_angle_deg,
            "entry_geometry":args.entry_geometry,"upstream_length_over_gap":args.upstream_length_over_gap,
            "downstream_length_over_gap":args.downstream_length_over_gap,"chamber_width_ratio":args.chamber_width_ratio},
        "physical_leakage_prediction_validated":False,"physical_rotor_qualification":False}
    start=time.perf_counter()
    env=None if args.generate_only else base.openfoam_environment()
    if env is not None:
        summary["runtime"]["openfoam_version"]=env.get("WM_PROJECT_VERSION","see solver log")
    failed=False
    for name in selected:
        rows=[]
        summary["cases"][name]={"config":asdict(cases[name]),"rows":rows}
        for cells in args.cells:
            case=(args.output/name/f"n{cells}").resolve()
            try:
                row=execute_entry(case,replace(cases[name],cells=cells),angle_deg=args.wedge_angle_deg,
                    iterations=args.iterations,timeout=args.timeout,relaxation=args.momentum_relaxation,env=env,inlet_geometry=args.entry_geometry,
                    upstream_length_over_gap=args.upstream_length_over_gap,downstream_length_over_gap=args.downstream_length_over_gap,
                    chamber_width_ratio=args.chamber_width_ratio,
                    initial_source=args.initial_from_study/name/f'n{args.initial_source_cells}' if args.initial_from_study else None)
            except (OSError,RuntimeError,ValueError,base.subprocess.TimeoutExpired) as error:
                failed=True
                row={"status":"execution_failed","radial_cells":cells,"error":str(error)}
            rows.append(row)
            print(json.dumps({"case":name,**row},allow_nan=False),flush=True)
            summary["elapsed_seconds"]=time.perf_counter()-start
            (args.output/"entry_study.json").write_text(json.dumps(summary,indent=2,allow_nan=False)+"\n")
    summary["status"]="prepared_not_executed" if args.generate_only else "executed_with_failures" if failed else "executed_conditional_entry_study"
    summary["elapsed_seconds"]=time.perf_counter()-start
    (args.output/"entry_study.json").write_text(json.dumps(summary,indent=2,allow_nan=False)+"\n")
    print(json.dumps({"status":summary["status"],"elapsed_seconds":summary["elapsed_seconds"]}),flush=True)
    return 1 if failed else 0


if __name__=="__main__":
    raise SystemExit(main())
