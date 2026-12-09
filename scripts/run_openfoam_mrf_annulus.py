#!/usr/bin/env python3
"""Verify MRF frame invariance for an exact annular base flow, without blades.

Physical wall rotation and axial forcing are unchanged between MRF frame
settings. The solved velocity is absolute, while phi is frame relative in
the rotating zone. Axial end-face flux is unchanged by that transformation.
This checks solver/frame/cyclic machinery, not a fan or rotor stability.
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
from archimedefan.foam_io import read_polymesh_geometry,read_internal_scalars,mesh_flux_balance

ROOT=Path(__file__).resolve().parents[1]


def exact_kinematic_pressure(c:AnnularGapConfig,r:np.ndarray) -> np.ndarray:
    a,b=c.inner_radius_m,c.outer_radius_m
    wi,wo=c.rpm*math.tau/60,c.outer_rpm*math.tau/60
    aa=(wo*b*b-wi*a*a)/(b*b-a*a)
    bb=(wi-wo)*a*a*b*b/(b*b-a*a)
    return .5*aa*aa*(r*r-a*a)+2*aa*bb*np.log(r/a)+.5*bb*bb*(1/(a*a)-1/(r*r))


def write_case(path:Path,c:AnnularGapConfig,angular_cells:int,frame_rpm:float,
               *,iterations:int=4000,sector_angle_deg:float=60.,forces:bool=False) -> dict:
    validate_gap(c)
    if c.rpm==0 or c.outer_rpm!=0 or c.delta_pressure_pa<=0:
        raise ValueError('This verification requires nonzero physical inner rotation, stationary outer wall and positive axial forcing')
    if not 8<=c.cells<=128 or not isinstance(angular_cells,int) or not 16<=angular_cells<=512:
        raise ValueError('Declared benchmark grid range exceeded')
    if not math.isfinite(frame_rpm) or abs(frame_rpm)>1000 or not 1<=sector_angle_deg<=120:
        raise ValueError('Finite frame speed and bounded sector angle required')
    if path.exists() and any(p.is_dir() and p.name.replace('.','',1).isdigit() and float(p.name)>0 for p in path.iterdir()):
        raise ValueError('Use a fresh case directory')
    base.write_case(path,c,c.cells,angle_deg=sector_angle_deg,iterations=iterations)
    mesh=(path/'system/blockMeshDict').read_text()
    mesh=mesh.replace(f'hex (0 1 2 3 4 5 6 7) ({c.cells} 1 4)',
                      f'hex (0 1 2 3 4 5 6 7) rotatingZone ({c.cells} {angular_cells} 4)')
    for name,other,face in (('wedgeMinus','wedgePlus','(0 1 5 4)'),('wedgePlus','wedgeMinus','(3 7 6 2)')):
        old=f'{name} {{ type wedge; faces ({face}); }}'
        new=f'{name} {{ type cyclic; neighbourPatch {other}; transform rotational; rotationAxis (0 0 1); rotationCentre (0 0 0); matchTolerance 1e-7; faces ({face}); }}'
        if old not in mesh:
            raise ValueError('Unexpected benchmark mesh template')
        mesh=mesh.replace(old,new)
    (path/'system/blockMeshDict').write_text(mesh)
    for name in ('U','p'):
        target=path/'0'/name
        target.write_text(target.read_text().replace('type wedge;','type cyclic;'))
    mrf=base.foam_header('MRFProperties')+f'''
annularFrame
{{
 active true;
 cellZone rotatingZone;
 nonRotatingPatches (inner outer);
 origin (0 0 0);
 axis (0 0 1);
 omega {frame_rpm*math.tau/60:.16g};
}}
'''
    (path/'constant/MRFProperties').write_text(mrf)
    solution=base.foam_header('fvSolution')+'''
solvers
{
 p { solver GAMG; tolerance 1e-12; relTol 0.01; smoother DICGaussSeidel; cacheAgglomeration true; agglomerator faceAreaPair; nCellsInCoarsestLevel 10; mergeLevels 1; }
 U { solver smoothSolver; smoother symGaussSeidel; tolerance 1e-12; relTol 0; }
}
SIMPLE
{
 nNonOrthogonalCorrectors 1;
 pRefCell 0;
 pRefValue 0;
 residualControl { p 1e-9; U 1e-9; }
}
relaxationFactors
{
 fields { p 0.3; }
 equations { U 0.8; }
}
'''
    (path/'system/fvSolution').write_text(solution)
    if forces:
        control=(path/'system/controlDict').read_text()
        object_text=f'''
functions
{{
 innerForces
 {{
  type forces;
  libs ("libforces.so");
  patches (inner);
  rho rhoInf;
  rhoInf {c.density_kg_m3:.16g};
  CofR (0 0 0);
  log false;
  executeControl timeStep;
  executeInterval 1;
  writeControl timeStep;
  writeInterval 1;
 }}
}}
'''
        if 'functions { }' not in control:
            raise ValueError('Unexpected control dictionary')
        (path/'system/controlDict').write_text(control.replace('functions { }',object_text))
    manifest={'model':'MRF_annular_frame_verification_v1','physical_config':asdict(c),
        'frame_rpm':frame_rpm,'physical_wall_rpm':c.rpm,'sector_angle_deg':sector_angle_deg,
        'radial_cells':c.cells,'angular_cells':angular_cells,'axial_cells':4,
        'all_cells_in_rotating_zone':True,'physical_wall_boundary_overwrite_excluded':['inner','outer'],
        'velocity_output':'absolute Cartesian velocity','phi_output':'MRF-relative volume flux; axial normal flux equals inertial volume flux',
        'pressure_output':'kinematic physical static pressure with arbitrary additive gauge; axial gradient represented by uniform body acceleration',
        'physical_inputs_identical_across_frame_cases':True,'solver_residual_controls':{'p':1e-9,'U':1e-9},
        'iterations_cap':iterations,'forces_function_object_requested':forces,
        'not_a_blade_or_rotor_simulation':True,'not_a_stability_or_safety_qualification':True}
    (path/'case_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    return manifest


def initialize_actual_mesh(case:Path,c:AnnularGapConfig,geometry:dict,manifest:dict) -> None:
    centres=geometry['centres']
    radius=np.hypot(centres[:,0],centres[:,1])
    ref=exact_gap(c,radius)
    swirl=ref['azimuthal_velocity_m_s']
    velocity=np.column_stack((-swirl*centres[:,1]/radius,swirl*centres[:,0]/radius,ref['axial_velocity_m_s']))
    pressure=exact_kinematic_pressure(c,radius)
    pressure-=pressure[0]
    vector='nonuniform List<vector>\n'+str(len(radius))+'\n(\n'+'\n'.join('(%0.16g %0.16g %0.16g)'%tuple(v) for v in velocity)+'\n)'
    scalar='nonuniform List<scalar>\n'+str(len(radius))+'\n(\n'+'\n'.join(f'{v:.16g}' for v in pressure)+'\n)'
    for name,old,new in (('U','internalField uniform (0 0 0)','internalField '+vector),
                         ('p','internalField uniform 0','internalField '+scalar)):
        target=case/'0'/name
        text=target.read_text()
        if old not in text:
            raise ValueError('Unexpected initial field')
        target.write_text(text.replace(old,new))
    inputs=['0/U','0/p','constant/MRFProperties','constant/transportProperties','constant/turbulenceProperties',
        'constant/fvOptions','system/blockMeshDict','system/controlDict','system/fvSolution','system/fvSchemes']
    manifest['initialization']='Exact physical reference evaluated at audited executed mesh centroids; final fields come from actual solver execution'
    manifest['input_sha256']={name:hashlib.sha256((case/name).read_bytes()).hexdigest() for name in inputs}
    manifest['mesh_sha256']={name:hashlib.sha256((case/'constant/polyMesh'/name).read_bytes()).hexdigest()
        for name in ('points','faces','owner','neighbour','boundary','cellZones')}
    (case/'case_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')


def inspect_case(case:Path,c:AnnularGapConfig,geometry:dict,manifest:dict) -> dict:
    folder=base.latest_time(case)
    centres=geometry['centres']
    radius=np.hypot(centres[:,0],centres[:,1])
    velocity=base.read_vector_field(folder/'U')
    if velocity.shape!=centres.shape:
        raise ValueError('Velocity and geometry cell counts differ')
    pressure=read_internal_scalars(folder/'p',size=len(radius))
    swirl=(-velocity[:,0]*centres[:,1]+velocity[:,1]*centres[:,0])/radius
    radial=(velocity[:,0]*centres[:,0]+velocity[:,1]*centres[:,1])/radius
    ref=exact_gap(c,radius)
    pref=exact_kinematic_pressure(c,radius)
    pdiff=(pressure-np.mean(pressure))-(pref-np.mean(pref))
    pnorm=np.linalg.norm(pref-np.mean(pref))
    balance=mesh_flux_balance(case,folder)
    scale=360/manifest['sector_angle_deg']
    front=-balance['patches']['front']['outward_volume_flux_m3_s']*scale
    back=balance['patches']['back']['outward_volume_flux_m3_s']*scale
    if balance['sum_abs_cell_flux_imbalance_over_axial_flux']>1e-8:
        raise RuntimeError('Cellwise MRF-relative volume flux balance failed')
    q=.5*(front+back)
    row={'status':'executed_exact_reference_comparison','physical_config':asdict(c),
        'frame_rpm':manifest['frame_rpm'],'physical_wall_rpm':c.rpm,
        'radial_cells':c.cells,'angular_cells':manifest['angular_cells'],'axial_cells':4,
        'mesh_cells':len(radius),'last_iteration':float(folder.name),
        'flow_m3_s':q,'exact_flow_m3_s':ref['flow_m3_s'],
        'flow_relative_error':abs(q/ref['flow_m3_s']-1),
        'axial_velocity_relative_l2':float(np.linalg.norm(velocity[:,2]-ref['axial_velocity_m_s'])/np.linalg.norm(ref['axial_velocity_m_s'])),
        'swirl_velocity_relative_l2':float(np.linalg.norm(swirl-ref['azimuthal_velocity_m_s'])/np.linalg.norm(ref['azimuthal_velocity_m_s'])),
        'radial_velocity_linf_m_s':float(np.max(np.abs(radial))),
        'radial_pressure_shape_relative_l2':float(np.linalg.norm(pdiff)/pnorm) if pnorm else None,
        'mass_conservation':balance,'norm_definition':'Unweighted cell-sample L2; pressure gauge offset removed',
        'input_manifest_sha256':hashlib.sha256((case/'case_manifest.json').read_bytes()).hexdigest(),
        'force_output_files':[str(p.relative_to(case)) for p in sorted((case/'postProcessing').rglob('*.dat'))] if (case/'postProcessing').exists() else [],
        'not_a_fan_prediction':True,'not_a_rotor_safety_assessment':True}
    np.savetxt(case/'verification_profiles.csv',np.column_stack((centres,radius,velocity[:,2],ref['axial_velocity_m_s'],swirl,
        ref['azimuthal_velocity_m_s'],radial,pressure,pref)),delimiter=',',comments='',
        header='x_m,y_m,z_m,radius_m,axial_m_s,axial_exact_m_s,swirl_m_s,swirl_exact_m_s,radial_m_s,kinematic_pressure,exact_kinematic_pressure')
    return row


def execute_case(case:Path,c:AnnularGapConfig,angular_cells:int,frame_rpm:float,*,iterations:int,timeout:int,forces:bool,env:dict|None) -> dict:
    manifest=write_case(case,c,angular_cells,frame_rpm,iterations=iterations,forces=forces)
    if env is None:
        return {'status':'prepared_not_executed','manifest':manifest}
    base.run_command(case,['blockMesh'],env,timeout=timeout)
    log=base.run_command(case,['checkMesh','-allGeometry','-allTopology'],env,timeout=timeout)
    if 'Mesh OK' not in log:
        raise RuntimeError('Full mesh quality/topology check did not pass')
    geometry=read_polymesh_geometry(case)
    dtheta=math.radians(manifest['sector_angle_deg'])/angular_cells
    expected=.5*angular_cells*math.sin(dtheta)*(c.outer_radius_m**2-c.inner_radius_m**2)*c.length_m
    if abs(float(np.sum(geometry['volumes']))/expected-1)>1e-9:
        raise RuntimeError('Executed polygonal sector volume differs from independent integral')
    initialize_actual_mesh(case,c,geometry,manifest)
    log=base.run_command(case,['simpleFoam'],env,timeout=timeout)
    if 'SIMPLE solution converged' not in log:
        raise RuntimeError('Strict significant-component residual controls were not reached')
    return inspect_case(case,c,geometry,manifest)


def main() -> int:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,default=Path('artifacts/mrf-annulus-new-study'))
    parser.add_argument('--levels',nargs='+',default=['8:64','16:128','32:256'])
    parser.add_argument('--frames',type=float,nargs='+',default=[0.,10.])
    parser.add_argument('--iterations',type=int,default=4000)
    parser.add_argument('--timeout',type=int,default=1200)
    parser.add_argument('--with-forces',action='store_true',help='Optional direct force function object; tested Debian package has a preserved SHA1-stream failure with function objects')
    parser.add_argument('--generate-only',action='store_true')
    args=parser.parse_args()
    try:
        levels=[tuple(map(int,item.split(':'))) for item in args.levels]
        if any(len(item)!=2 for item in levels) or not 1<=len(levels)<=4:
            raise ValueError()
    except ValueError:
        parser.error('Levels must be radial:angular integer pairs')
    if not 1<=len(args.frames)<=4 or any(not math.isfinite(x) or abs(x)>1000 for x in args.frames):
        parser.error('Declare one to four finite frame speeds')
    if len(set(args.frames))!=len(args.frames) or not 100<=args.iterations<=20000 or not 10<=args.timeout<=3600:
        parser.error('Duplicate frames or controls outside bounds')
    if args.output.exists():
        parser.error('Use a fresh output directory')
    args.output.mkdir(parents=True)
    sources=[Path(__file__),Path(base.__file__),ROOT/'src/archimedefan/foam_io.py',ROOT/'src/archimedefan/annular_gap.py']
    for source in sources:
        target=args.output/'source_snapshot'/source.relative_to(ROOT)
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes(source.read_bytes())
    summary={'model':'MRF_annular_frame_verification_v1','status':'executing',
        'started_at_utc':datetime.now(timezone.utc).isoformat(),'runtime':{'python':platform.python_version(),'numpy':np.__version__},
        'source_sha256':{str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sources},
        'criteria':{'finest_velocity_and_flow_relative_error_max':.002,'finest_pressure_shape_relative_error_max':.01,
            'finest_frame_velocity_and_flow_difference_relative_max':.002,'cellwise_relative_flux_l1_max':1e-8},
        'rows':[],'frame_comparisons':[],'not_a_fan_or_stability_prediction':True}
    env=None if args.generate_only else base.openfoam_environment()
    if env:
        summary['runtime']['openfoam_version']=env.get('WM_PROJECT_VERSION','see solver log')
    start=time.perf_counter()
    failed=False
    for radial,angular in levels:
        c=AnnularGapConfig(inner_radius_m=.08,outer_radius_m=.081,length_m=.006,rpm=10,delta_pressure_pa=.01,cells=radial)
        completed={}
        for frame in args.frames:
            name=f'n{radial}_a{angular}_frame{frame:g}'.replace('.','p').replace('-','minus')
            case=(args.output/name).resolve()
            try:
                row=execute_case(case,c,angular,frame,iterations=args.iterations,timeout=args.timeout,
                    forces=args.with_forces,env=env)
                completed[frame]=case
            except (OSError,ValueError,RuntimeError,base.subprocess.TimeoutExpired) as error:
                failed=True
                row={'status':'execution_failed','radial_cells':radial,'angular_cells':angular,'frame_rpm':frame,'error':str(error)}
            row['case']=name
            summary['rows'].append(row)
            summary['elapsed_seconds']=time.perf_counter()-start
            (args.output/'mrf_verification.json').write_text(json.dumps(summary,indent=2,allow_nan=False)+'\n')
            print(json.dumps(row,allow_nan=False),flush=True)
        if env and 0. in completed:
            reference=completed[0.]
            u0=base.read_vector_field(base.latest_time(reference)/'U')
            q0=mesh_flux_balance(reference,base.latest_time(reference))['patches']['back']['outward_volume_flux_m3_s']
            for frame,case in completed.items():
                if frame==0.:
                    continue
                u=base.read_vector_field(base.latest_time(case)/'U')
                q=mesh_flux_balance(case,base.latest_time(case))['patches']['back']['outward_volume_flux_m3_s']
                summary['frame_comparisons'].append({'radial_cells':radial,'angular_cells':angular,'reference_frame_rpm':0.,
                    'compared_frame_rpm':frame,'absolute_velocity_relative_l2_difference':float(np.linalg.norm(u-u0)/np.linalg.norm(u0)),
                    'axial_flow_relative_difference':abs(q/q0-1)})
    if args.generate_only:
        summary['status']='prepared_not_executed'
    else:
        finest=[r for r in summary['rows'] if r.get('radial_cells')==levels[-1][0] and r.get('angular_cells')==levels[-1][1]]
        comparison=[r for r in summary['frame_comparisons'] if (r['radial_cells'],r['angular_cells'])==levels[-1]]
        reference_pass=len(finest)==len(args.frames) and all(r.get('status')=='executed_exact_reference_comparison'
            and max(r['flow_relative_error'],r['axial_velocity_relative_l2'],r['swirl_velocity_relative_l2'])<=.002
            and r['radial_pressure_shape_relative_l2']<=.01 for r in finest)
        frame_pass=len(args.frames)>1 and 0. in args.frames and len(comparison)==len(args.frames)-1 and all(
            max(r['absolute_velocity_relative_l2_difference'],r['axial_flow_relative_difference'])<=.002 for r in comparison)
        summary['finest_reference_gate_pass']=reference_pass
        summary['finest_frame_gate_pass']=frame_pass
        summary['status']='executed_verification_pass' if not failed and reference_pass and frame_pass else 'executed_criteria_not_met'
        failed=failed or not reference_pass or not frame_pass
    summary['elapsed_seconds']=time.perf_counter()-start
    (args.output/'mrf_verification.json').write_text(json.dumps(summary,indent=2,allow_nan=False)+'\n')
    print(json.dumps({'status':summary['status'],'elapsed_seconds':summary['elapsed_seconds']}),flush=True)
    return int(failed)


if __name__=='__main__':
    raise SystemExit(main())
