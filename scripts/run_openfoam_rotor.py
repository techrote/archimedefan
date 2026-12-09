#!/usr/bin/env python3
"""Execute a bounded laminar helical-sector MRF research case.

Mesh generation and independent warped-face qualification are provided by
cfd_mesh.py. This runner never substitutes the planar annular cell-centre
reader for the helical mesh. Its initial reduction uses actual planar end
faces and pressure-corrected phi. No physical fan validation is implied.
"""
from __future__ import annotations

import argparse
from datetime import datetime,timezone
import hashlib
import json
import math
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import time

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
import run_openfoam_annulus as base
from archimedefan.foam_io import mesh_flux_balance,read_internal_scalars,read_patch_geometry,read_patch_scalars,read_patch_vectors

ROOT=Path(__file__).resolve().parents[1]
CRITERIA={
    'significant_component_initial_residual_max':1e-7,
    'pressure_initial_residual_max':1e-7,
    'velocity_l2_relative_change_max':1e-5,
    'velocity_linf_relative_change_max':1e-5,
    'pressure_change_over_dynamic_scale_max':1e-4,
    'terminal_pressure_rise_change_over_dynamic_scale_max':1e-4,
    'minimum_snapshot_iteration_separation':100,
    'cellwise_relative_flux_l1_max':1e-6,
    'delivered_flow_relative_error_max':1e-6,
    'outlet_reverse_flow_fraction_max':1e-4,
}


def sha(path:Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run_measured(case:Path,command:list[str],env:dict,timeout:float) -> tuple[str,dict]:
    """Keep complete logs and measure this process without altering resources."""
    started=time.perf_counter()
    peak=0
    timed_out=False
    logfile=case/('log.'+command[0])
    with logfile.open('w') as output:
        process=subprocess.Popen(command+['-case',str(case)],env=env,stdout=output,stderr=subprocess.STDOUT)
        while process.poll() is None:
            try:
                status=Path(f'/proc/{process.pid}/status').read_text()
                match=re.search(r'^VmRSS:\s*(\d+)',status,re.M)
                if match:
                    peak=max(peak,int(match.group(1)))
            except OSError:
                pass
            if time.perf_counter()-started>timeout:
                timed_out=True
                process.kill()
                process.wait()
                break
            time.sleep(.05)
    receipt={'command':command,'return_code':process.returncode,'timed_out':timed_out,
        'elapsed_seconds':time.perf_counter()-started,'peak_sampled_rss_kib':peak or None,
        'rss_sampling_interval_seconds':.05,'log_sha256':sha(logfile)}
    (case/('receipt.'+command[0]+'.json')).write_text(json.dumps(receipt,indent=2)+'\n')
    log=logfile.read_text(errors='replace')
    if process.returncode!=0 or timed_out:
        raise RuntimeError(f'{command[0]} failed or exceeded its declared wall-time budget; retained {logfile.name}')
    return log,receipt


def pipe_inlet(patch:dict,radius:float,sector_flow:float) -> tuple[np.ndarray,dict]:
    """Sample a no-slip parabolic inlet and normalize its actual face flux."""
    centres=patch['centres']
    sf=patch['area_vectors']
    r2=centres[:,0]**2+centres[:,1]**2
    shape=np.maximum(1-r2/radius**2,0.)
    if np.any(sf[:,2]>=0) or np.max(np.linalg.norm(sf[:,:2],axis=1))>1e-10*np.max(np.abs(sf[:,2])):
        raise ValueError('Expected a planar inlet normal to negative z')
    denominator=-float(np.dot(shape,sf[:,2]))
    if not math.isfinite(denominator) or denominator<=0:
        raise ValueError('Invalid inlet normalization')
    velocity=np.zeros_like(centres)
    velocity[:,2]=shape*sector_flow/denominator
    measured=-float(np.einsum('ij,ij->',velocity,sf))
    if abs(measured/sector_flow-1)>1e-12:
        raise ValueError('Discrete inlet volume-flow normalization failed')
    return velocity,{'profile':'Parabolic full-pipe axial velocity, zero swirl, sampled at actual planar face centroids',
        'normalization':'Rescaled so sum(-U dot Sf) equals requested full-housing flow divided by blade count',
        'sector_volume_flow_m3_s':measured,'face_count':len(centres),
        'max_axial_inlet_speed_m_s':float(np.max(velocity[:,2])),
        'actual_inlet_area_m2':-float(np.sum(sf[:,2]))}


def write_case(mesh_case:Path,case:Path,*,rpm:float,flow:float,iterations:int,
               density:float=1.2,viscosity:float=1.81e-5,allow_coarse:bool=False,forces:bool=False) -> dict:
    if any(not math.isfinite(x) or x<=0 for x in (flow,density,viscosity)) or not math.isfinite(rpm) or rpm<0:
        raise ValueError('Require finite positive flow/material properties and nonnegative RPM magnitude')
    if not 200<=iterations<=20000 or iterations%100:
        raise ValueError('Iteration budget must be a multiple of100 in200..20000')
    if case.exists():
        raise ValueError('Use a fresh output directory')
    source_manifest=json.loads((mesh_case/'mesh_manifest.json').read_text())
    audit=source_manifest['audit']
    if source_manifest['status']!='pass' or not audit.get('all_rotor_wall_owners_in_rotor_zone'):
        raise ValueError('Mesh geometry and rotor-wall zone-owner audits must pass')
    gap_pass=audit['maximum_clearance_relative_geometry_deviation_bound']<=audit['clearance_geometry_tolerance']
    if not gap_pass and not allow_coarse:
        raise ValueError('Narrow-gap geometry criterion failed; --allow-coarse-geometry is only an explicit exploratory pilot designation')
    physical=source_manifest['plan']['effective_config']
    if physical.get('splitter_count_per_passage') or physical.get('reference_mode')!='equal_blades':
        raise ValueError('This first solver contract supports only the matched main-blade pair')
    blade_count=int(physical['blade_count'])
    angle=source_manifest['plan']['sector_degrees']
    if abs(angle*blade_count-360)>1e-10 or physical['twist_deg']==0:
        raise ValueError('Nonzero helical twist and exactly one blade passage required')
    omega=-math.copysign(rpm*math.tau/60,physical['twist_deg'])
    radius=(physical['outer_diameter_mm']/2+physical['housing_clearance_mm'])*1e-3
    tip=(physical['outer_diameter_mm']/2-physical['band_thickness_mm'])*1e-3
    mean=flow/(math.pi*radius**2)
    sector_flow=flow/blade_count
    case.mkdir(parents=True)
    shutil.copytree(mesh_case/'constant/polyMesh',case/'constant/polyMesh')
    shutil.copyfile(mesh_case/'mesh_manifest.json',case/'mesh_manifest.json')
    for name,value in source_manifest['mesh_files_sha256'].items():
        if sha(case/'constant/polyMesh'/name)!=value:
            raise ValueError('Copied executed mesh differs from its source manifest')
    (case/'0').mkdir()
    (case/'system').mkdir()
    patch=read_patch_geometry(case,'inlet')
    inlet,initial=pipe_inlet(patch,radius,sector_flow)
    vectors='nonuniform List<vector>\n'+str(len(inlet))+'\n(\n'+'\n'.join('(%0.16g %0.16g %0.16g)'%tuple(v) for v in inlet)+'\n)'
    walls=[name for name in source_manifest['patches'] if name.startswith('rotor')]
    if not walls or 'rotorBlade' not in walls:
        raise ValueError('Missing rotor wall patches')
    velocity=base.foam_header('U','volVectorField')+f'''
dimensions [0 1 -1 0 0 0 0];
internalField uniform (0 0 {mean:.16g});
boundaryField
{{
 inlet {{ type fixedValue; value {vectors}; }}
 outlet {{ type pressureInletOutletVelocity; value uniform (0 0 0); }}
 housing {{ type fixedValue; value uniform (0 0 0); }}
 "rotor.*" {{ type fixedValue; value uniform (0 0 0); }}
 "cyclic.*" {{ type cyclic; }}
}}
'''
    pressure=base.foam_header('p','volScalarField')+'''
dimensions [0 2 -2 0 0 0 0];
internalField uniform 0;
boundaryField
{
 inlet { type zeroGradient; }
 outlet { type fixedValue; value uniform 0; }
 housing { type zeroGradient; }
 "rotor.*" { type zeroGradient; }
 "cyclic.*" { type cyclic; }
}
'''
    (case/'0/U').write_text(velocity)
    (case/'0/p').write_text(pressure)
    (case/'constant/transportProperties').write_text(base.foam_header('transportProperties')+f'transportModel Newtonian;\nnu [0 2 -1 0 0 0 0] {viscosity/density:.16g};\n')
    (case/'constant/turbulenceProperties').write_text(base.foam_header('turbulenceProperties')+'simulationType laminar;\n')
    (case/'constant/MRFProperties').write_text(base.foam_header('MRFProperties')+f'''
rotorFrame
{{
 active true;
 cellZone rotorZone;
 nonRotatingPatches (housing inlet outlet);
 origin (0 0 0);
 axis (0 0 1);
 omega {omega:.16g};
}}
''')
    (case/'system/fvSchemes').write_text(base.foam_header('fvSchemes')+'''
ddtSchemes { default steadyState; }
gradSchemes { default Gauss linear; }
divSchemes { default none; div(phi,U) bounded Gauss linearUpwind grad(U); div((nuEff*dev2(T(grad(U))))) Gauss linear; }
laplacianSchemes { default Gauss linear corrected; }
interpolationSchemes { default linear; }
snGradSchemes { default corrected; }
wallDist { method meshWave; }
fluxRequired { default no; p; }
''')
    (case/'system/fvSolution').write_text(base.foam_header('fvSolution')+'''
solvers
{
 p { solver GAMG; tolerance 1e-11; relTol 0.01; smoother DICGaussSeidel; cacheAgglomeration true; agglomerator faceAreaPair; nCellsInCoarsestLevel 10; mergeLevels 1; }
 U { solver smoothSolver; smoother symGaussSeidel; tolerance 1e-11; relTol 0; }
}
SIMPLE { nNonOrthogonalCorrectors 2; }
relaxationFactors { fields { p 0.3; } equations { U 0.7; } }
''')
    functions='functions { }'
    if forces:
        functions=f'''functions
{{
 rotorForces
 {{ type forces; libs ("libforces.so"); patches ("rotor.*"); rho rhoInf; rhoInf {density:.16g}; CofR (0 0 0); log false; executeControl timeStep; executeInterval 1; writeControl timeStep; writeInterval 100; }}
}}
'''
    (case/'system/controlDict').write_text(base.foam_header('controlDict')+f'''
application simpleFoam;
startFrom startTime;
startTime 0;
stopAt endTime;
endTime {iterations};
deltaT 1;
writeControl timeStep;
writeInterval 100;
purgeWrite 2;
writeFormat ascii;
writePrecision 16;
writeCompression off;
timeFormat general;
timePrecision 12;
runTimeModifiable false;
{functions}
''')
    nu=viscosity/density
    manifest={'schema_version':1,'model':'steady_laminar_helical_sector_MRF_v1',
        'status':'prepared_not_executed','source_mesh_case':str(mesh_case.resolve()),
        'source_mesh_manifest_sha256':sha(case/'mesh_manifest.json'),
        'source_mesh_file_sha256':source_manifest['mesh_files_sha256'],
        'source_geometry':source_manifest['plan']['source_config'],'effective_cfd_geometry':physical,
        'mesh_cells':source_manifest['counts']['cells'],'sector_angle_deg':angle,'full_annulus_multiplier':blade_count,
        'rpm_magnitude':rpm,'signed_omega_rad_s':omega,'positive_flow_direction':'+z',
        'kinematic_convention':'Positive CAD twist uses negative Omega about+z for positive-z flow; MRF correctBoundaryVelocity sets full absolute Omega cross face-centre on all rotor walls',
        'rotor_wall_patches':walls,'all_rotor_wall_owners_in_rotor_zone':True,
        'density_kg_m3':density,'dynamic_viscosity_pa_s':viscosity,'full_housing_delivered_flow_m3_s':flow,
        'housing_radius_m':radius,'blade_tip_radius_m':tip,'inlet_boundary':initial,
        'outlet_boundary':'Static pressure0, pressureInletOutletVelocity with zero incoming tangential value if reverse flow occurs',
        'pressure_observable':'Outlet minus inlet area-mean static pressure at the specified far boundary planes, including duct losses; also report actual pressure-work flux',
        'pipe_reynolds_bulk_diameter':mean*2*radius/nu,
        'rotational_reynolds_tip_radius_squared':abs(omega)*tip**2/nu,
        'mach_scale_at_343m_s':max(abs(omega)*tip,initial['max_axial_inlet_speed_m_s'])/343,
        'laminar_closure':'Declared numerical assumption; low Reynolds inputs do not establish uniqueness or transient stability',
        'iterations':iterations,'criteria':CRITERIA,'forces_function_object_requested':forces,
        'gap_geometry_gate_pass':gap_pass,'coarse_geometry_explicitly_allowed':allow_coarse,
        'gap_geometry_relative_bound':audit['maximum_clearance_relative_geometry_deviation_bound'],
        'spatial_solution_qualified':False,'physical_fan_validated':False,'physical_rotor_qualified':False,
        'periodicity_limitation':'One geometric blade passage excludes all modes that break the imposed sixfold symmetry',
        'geometry_reduction':'Uses geometry specialist signed-pyramid/shared-warped-face audit plus executed checkMesh; planar annular cell-centre reader is not applied',
        'initial_guess':'Uniform bulk absolute axial internal velocity; exact sampled no-slip parabolic inlet; zero internal gauge pressure',
        'mesh_check_pending':True}
    files=['0/U','0/p','constant/transportProperties','constant/turbulenceProperties','constant/MRFProperties',
        'system/controlDict','system/fvSchemes','system/fvSolution']
    manifest['input_sha256']={name:sha(case/name) for name in files}
    (case/'case_manifest.json').write_text(json.dumps(manifest,indent=2,allow_nan=False)+'\n')
    return manifest


def terminal_fluxes(case:Path,folder:Path,manifest:dict) -> dict:
    multiplier=manifest['full_annulus_multiplier']
    density=manifest['density_kg_m3']
    patches={}
    for name in ('inlet','outlet'):
        geometry=read_patch_geometry(case,name)
        centres=geometry['centres']; sf=geometry['area_vectors']
        areas=np.linalg.norm(sf,axis=1)
        p=read_patch_scalars(folder/'p',name,size=len(centres),zero_gradient_case=case)*density
        u=read_patch_vectors(folder/'U',name,size=len(centres))
        phi=read_patch_scalars(folder/'phi',name,size=len(centres))
        radii=np.hypot(centres[:,0],centres[:,1])
        if np.any(radii==0):
            raise ValueError('Terminal face centre on axis requires a separately defined polar velocity limit')
        ut=(-u[:,0]*centres[:,1]+u[:,1]*centres[:,0])/radii
        ur=(u[:,0]*centres[:,0]+u[:,1]*centres[:,1])/radii
        scale=max(float(np.sum(np.abs(phi))),1e-30)
        patches[name]={'area_mean_static_pressure_pa':float(np.dot(p,areas)/np.sum(areas)),
            'pressure_boundary_evaluation':'Explicit native boundary values when written; an omitted declared zeroGradient value is evaluated from actual adjacent owner-cell p, matching patchInternalField()',
            'outward_volume_flux_m3_s':float(np.sum(phi)*multiplier),
            'outward_pressure_work_w':float(np.dot(p,phi)*multiplier),
            'outward_total_kinetic_power_w':float(.5*density*multiplier*np.dot(np.sum(u*u,axis=1),phi)),
            'outward_axial_kinetic_power_w':float(.5*density*multiplier*np.dot(u[:,2]**2,phi)),
            'outward_swirl_kinetic_power_w':float(.5*density*multiplier*np.dot(ut**2,phi)),
            'outward_radial_kinetic_power_w':float(.5*density*multiplier*np.dot(ur**2,phi)),
            'outward_angular_momentum_flux_nm':float(density*multiplier*np.dot(radii*ut,phi)),
            'boundary_U_dot_Sf_minus_phi_l1_over_flux':float(np.sum(np.abs(np.einsum('ij,ij->i',u,sf)-phi))/scale),
            'reverse_fraction':float(np.sum(np.maximum(-phi if name=='outlet' else phi,0.))/scale),
            'actual_area_m2':float(np.sum(areas)*multiplier),
            'plane_z_m':float(np.mean(centres[:,2]))}
    return {'patches':patches,'static_to_static_pressure_rise_pa':patches['outlet']['area_mean_static_pressure_pa']-patches['inlet']['area_mean_static_pressure_pa'],
        'sign':'Transport positive outward from the domain; incoming terms normally negative',
        'advecting_flux':'Actual pressure-corrected solver phi; terminal planes are outside MRF zone',
        'pressure_definition':manifest['pressure_observable'],'energy_ledger_complete':False,
        'unavailable_terms':'Wall work, internal dissipation and end-plane viscous stress work are not reconstructed by this terminal reduction',
        'efficiency_reported':False}


def inspect_case(case:Path,manifest:dict,log:str,*,write_reduction:bool=True) -> dict:
    folders=sorted((p for p in case.iterdir() if p.is_dir() and re.fullmatch(r'\d+(?:\.\d+)?',p.name) and float(p.name)>0),key=lambda p:float(p.name))
    if len(folders)<2 or float(folders[-1].name)!=manifest['iterations'] or float(folders[-1].name)-float(folders[-2].name)<100:
        raise RuntimeError('The declared budget and two complete separated final states are required')
    previous,final=folders[-2:]
    old_u,new_u=(base.read_vector_field(p/'U') for p in (previous,final))
    if old_u.shape!=new_u.shape or len(new_u)!=manifest['mesh_cells'] or not np.all(np.isfinite(new_u)):
        raise RuntimeError('Final velocity does not match the actual mesh or is nonfinite')
    old_p,new_p=(read_internal_scalars(p/'p',size=len(new_u)) for p in (previous,final))
    density=manifest['density_kg_m3']
    speed=max(float(np.max(np.linalg.norm(new_u,axis=1))),1e-30)
    pscale=.5*density*max((abs(manifest['signed_omega_rad_s'])*manifest['blade_tip_radius_m'])**2,
        (manifest['full_housing_delivered_flow_m3_s']/(math.pi*manifest['housing_radius_m']**2))**2,1e-20)
    old_end=terminal_fluxes(case,previous,manifest)
    end=terminal_fluxes(case,final,manifest)
    balance=mesh_flux_balance(case,final,axial_patches=('inlet','outlet'))
    residuals={}
    for name in ('Ux','Uy','Uz','p'):
        values=[float(v) for v in re.findall(r'Solving for '+name+r', Initial residual = ([0-9.eE+\-]+)',log)]
        if len(values)<20:
            raise RuntimeError('Insufficient final solver residual history')
        residuals[name]=max(values[-20:])
    component_max=np.max(np.abs(new_u),axis=0)
    roundoff=max(1e-14,1e-10*speed)
    significant={name:bool(component_max[i]>roundoff) for i,name in enumerate(('Ux','Uy','Uz'))}
    metrics={'velocity_l2_relative_change':float(np.linalg.norm(new_u-old_u)/max(np.linalg.norm(new_u),1e-30)),
        'velocity_linf_relative_change':float(np.max(np.linalg.norm(new_u-old_u,axis=1))/speed),
        'pressure_change_over_dynamic_scale':float(np.max(np.abs(new_p-old_p))*density/pscale),
        'terminal_pressure_rise_change_over_dynamic_scale':abs(end['static_to_static_pressure_rise_pa']-old_end['static_to_static_pressure_rise_pa'])/pscale,
        'delivered_flow_relative_error':abs(end['patches']['outlet']['outward_volume_flux_m3_s']/manifest['full_housing_delivered_flow_m3_s']-1),
        'outlet_reverse_flow_fraction':end['patches']['outlet']['reverse_fraction'],
        'cellwise_relative_flux_l1':balance['sum_abs_cell_flux_imbalance_over_axial_flux']}
    checks={key:metrics[key]<=CRITERIA[key+'_max'] for key in metrics}
    checks['pressure_residual']=residuals['p']<=CRITERIA['pressure_initial_residual_max']
    checks['significant_velocity_residuals']=all(residuals[name]<=CRITERIA['significant_component_initial_residual_max'] for name in significant if significant[name])
    accepted=all(checks.values())
    row={'status':'executed_iterative_criteria_pass' if accepted else 'executed_criteria_not_met',
        'criteria_pass':accepted,'checks':checks,'metrics':metrics,'last20_initial_residual_maxima':residuals,
        'significant_velocity_components':significant,'component_maxima_m_s':component_max.tolist(),
        'roundoff_component_threshold_m_s':roundoff,'dynamic_pressure_normalization_pa':pscale,
        'snapshot_iterations':[float(previous.name),float(final.name)],
        'terminal_fluxes':end,'mass_conservation':balance,
        'field_sha256':{folder.name+'/'+name:sha(folder/name) for folder in (previous,final) for name in ('U','p','phi')},
        'mesh_manifest_sha256':sha(case/'mesh_manifest.json'),'case_manifest_sha256':sha(case/'case_manifest.json'),
        'reduction_source_sha256':sha(Path(__file__)),
        'field_reader_source_sha256':sha(ROOT/'src/archimedefan/foam_io.py'),
        'gap_geometry_gate_pass':manifest['gap_geometry_gate_pass'],
        'spatial_solution_qualified':False,'physical_fan_validated':False,'physical_rotor_qualified':False,
        'shaft_power_reported':False,'force_output_files':[str(p.relative_to(case)) for p in (case/'postProcessing').rglob('*.dat')] if (case/'postProcessing').exists() else [],
        'interpretation':'A converged steady laminar periodic branch is a conditional model result; no physical ring benefit, stability, noise or safety conclusion follows'}
    if write_reduction:
        (case/'flow_reduction.json').write_text(json.dumps(row,indent=2,allow_nan=False)+'\n')
    return row


def main() -> int:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mesh-case',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--rpm',type=float,default=10.)
    parser.add_argument('--flow-m3-s',type=float,default=.0006)
    parser.add_argument('--iterations',type=int,default=2000)
    parser.add_argument('--timeout',type=float,default=2400.)
    parser.add_argument('--allow-coarse-geometry',action='store_true')
    parser.add_argument('--with-forces',action='store_true')
    parser.add_argument('--generate-only',action='store_true')
    args=parser.parse_args()
    if not math.isfinite(args.timeout) or not 10<=args.timeout<=14400:
        parser.error('Timeout must be finite in10..14400seconds')
    case=args.output.resolve()
    start=time.perf_counter()
    manifest=write_case(args.mesh_case.resolve(),case,rpm=args.rpm,flow=args.flow_m3_s,
        iterations=args.iterations,allow_coarse=args.allow_coarse_geometry,forces=args.with_forces)
    sources=[Path(__file__),Path(base.__file__),ROOT/'src/archimedefan/foam_io.py']
    for source in sources:
        target=case/'source_snapshot'/source.relative_to(ROOT)
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes(source.read_bytes())
    receipt={'status':'prepared_not_executed','started_at_utc':datetime.now(timezone.utc).isoformat(),
        'source_sha256':{str(p.relative_to(ROOT)):sha(p) for p in sources},
        'runtime':{'python':platform.python_version(),'numpy':np.__version__},
        'manifest':manifest,'physical_fan_validated':False,'physical_rotor_qualified':False}
    failed=False
    if not args.generate_only:
        try:
            env=base.openfoam_environment()
            receipt['runtime']['openfoam_version']=env.get('WM_PROJECT_VERSION','see log')
            log,check=run_measured(case,['checkMesh','-allGeometry','-allTopology'],env,min(args.timeout,300.))
            receipt['check_mesh']=check
            if 'Mesh OK' not in log:
                raise RuntimeError('Executed complete topology/geometry check failed')
            log,execution=run_measured(case,['simpleFoam'],env,args.timeout)
            receipt['solver_execution']=execution
            receipt['reduction']=inspect_case(case,manifest,log)
            failed=not receipt['reduction']['criteria_pass']
            receipt['status']=receipt['reduction']['status']
        except (OSError,ValueError,RuntimeError) as error:
            receipt['status']='execution_failed'
            receipt['error']=str(error)
            failed=True
    receipt['elapsed_seconds']=time.perf_counter()-start
    (case/'rotor_study.json').write_text(json.dumps(receipt,indent=2,allow_nan=False)+'\n')
    print(json.dumps({'status':receipt['status'],'elapsed_seconds':receipt['elapsed_seconds'],'error':receipt.get('error')}))
    return int(failed)


if __name__=='__main__':
    raise SystemExit(main())
