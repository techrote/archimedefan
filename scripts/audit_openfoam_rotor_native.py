#!/usr/bin/env python3
"""Audit native rotor geometry/kinematics on a copy, without rerunning flow.

Requires the separately executed native-force/runtime qualification. C and V
come from OpenFOAM on the actual warped mesh. Original solver states remain
unchanged. A passed audit does not qualify spatial accuracy or a physical fan.
"""
from __future__ import annotations
import argparse
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
import run_openfoam_annulus as base
from archimedefan.foam_io import read_internal_scalars,read_patch_scalars,read_patch_vectors,_dictionary_block
from archimedefan.foam_surface import read_wall_geometry


def sha(path):
    digest=hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda:stream.read(1024*1024),b''):
            digest.update(chunk)
    return digest.hexdigest()


def dimensions(path,expected):
    text=Path(path).read_text()
    match=re.search(r'\bdimensions\s*\[([^\]]+)\]',text)
    if not match or [float(v) for v in match.group(1).split()]!=expected:
        raise ValueError(f'Unexpected field dimensions: {path}')


def native_loads(path):
    """Parse total, pressure, viscous and optional porous native vectors."""
    rows=[]
    for line in Path(path).read_text().splitlines():
        if not line.strip() or line.lstrip().startswith('#'):
            continue
        stamp=float(line.split()[0])
        vectors=np.asarray([[float(v) for v in part.split()] for part in re.findall(r'\(([^()]+)\)',line)])
        if vectors.shape not in ((3,3),(4,3)) or not np.all(np.isfinite(vectors)) or not np.isfinite(stamp):
            raise ValueError('Malformed native force/moment row')
        scale=max(float(np.max(np.abs(vectors))),1e-30)
        if np.max(np.abs(vectors[0]-np.sum(vectors[1:],axis=0)))>1e-11*scale:
            raise ValueError('Native total does not equal its components')
        if rows and stamp<=rows[-1][0]:
            raise ValueError('Native force iterations are not strictly increasing')
        rows.append((stamp,vectors))
    if not rows:
        raise ValueError('No native force samples')
    return rows


def wall_velocity_check(centres,velocity,omega):
    centres=np.asarray(centres,dtype=float); velocity=np.asarray(velocity,dtype=float)
    if centres.shape!=velocity.shape or centres.ndim!=2 or centres.shape[1]!=3 or not len(centres):
        raise ValueError('Native boundary centre/velocity shapes differ')
    expected=np.column_stack((-omega*centres[:,1],omega*centres[:,0],np.zeros(len(centres))))
    error=np.linalg.norm(velocity-expected,axis=1)
    scale=max(float(np.max(np.linalg.norm(expected,axis=1))),1e-12)
    return {'max_absolute_mismatch_m_s':float(np.max(error)),
        'max_mismatch_over_wall_speed':float(np.max(error)/scale),
        'wall_speed_normalization_m_s':scale,
        'expected_velocity':'Full absolute Omega cross native boundary face centroid, without projection',
        'pass':bool(np.max(error)<=max(1e-12,1e-10*scale))}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--case',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--project-directory',type=Path,required=True)
    parser.add_argument('--qualification-json',type=Path,required=True)
    parser.add_argument('--flow-reduction-json',type=Path,help='Optional separately re-reduced immutable case result, checked against its manifest and final-field hashes')
    parser.add_argument('--timeout',type=int,default=180)
    args=parser.parse_args()
    original=args.case.resolve(); output=args.output.resolve(); project=args.project_directory.resolve()
    if output.exists() or output.is_relative_to(original):
        parser.error('Use a fresh output directory outside the immutable original case')
    qualification=json.loads(args.qualification_json.read_text())
    if qualification.get('status')!='executed_qualification_pass':
        raise ValueError('Require the completed passing exact flow/force/frame qualification')
    env=base.source_openfoam_environment(project/'etc/bashrc')
    if not base.openfoam_environment_ready(env):
        raise ValueError('Selected official runtime is unavailable')
    executable=Path(shutil.which('simpleFoam',path=env['PATH'])).resolve()
    postprocessor=Path(shutil.which('postProcess',path=env['PATH'])).resolve()
    if not executable.is_relative_to(project) or not postprocessor.is_relative_to(project):
        raise ValueError('Executable resolves outside the selected isolated project')
    library=executable.parent.parent/'lib'
    runtime={'simpleFoam_sha256':sha(executable),'postProcess_sha256':sha(postprocessor),
        'libOpenFOAM_sha256':sha(library/'libOpenFOAM.so'),'libforces_sha256':sha(library/'libforces.so'),
        'libfieldFunctionObjects_sha256':sha(library/'libfieldFunctionObjects.so')}
    for name in ('simpleFoam_sha256','libOpenFOAM_sha256','libforces_sha256'):
        if runtime[name]!=qualification['runtime'][name]:
            raise ValueError('Native audit runtime differs from the independently qualified binaries')
    manifest=json.loads((original/'case_manifest.json').read_text())
    mesh_manifest=json.loads((original/'mesh_manifest.json').read_text())
    flow_study=json.loads((original/'rotor_study.json').read_text()) if (original/'rotor_study.json').exists() else {}
    original_study_status=flow_study.get('status')
    if args.flow_reduction_json:
        reduction=json.loads(args.flow_reduction_json.read_text())
        if reduction['case_manifest_sha256']!=sha(original/'case_manifest.json'):
            raise ValueError('Separate flow reduction belongs to a different original case')
        for name,value in reduction['field_sha256'].items():
            if sha(original/name)!=value:
                raise ValueError('Separate flow reduction fields differ from the original case')
        flow_study['reduction']=reduction
    final=base.latest_time(original)
    saved_times=sorted((p for p in original.iterdir() if p.is_dir() and re.fullmatch(r'\d+(?:\.\d+)?',p.name)
        and 0<float(p.name)<=float(final.name) and all((p/name).is_file() for name in ('U','p','phi'))),key=lambda p:float(p.name))
    selected_times=[final]
    older=[p for p in saved_times if float(final.name)-float(p.name)>=100]
    if older:
        selected_times=[older[-1],final]
    source_names=list(manifest['input_sha256'])+['case_manifest.json','mesh_manifest.json','log.simpleFoam']
    source_names += ['constant/polyMesh/'+name for name in manifest['source_mesh_file_sha256']]
    source_names += [folder.name+'/'+name for folder in selected_times for name in ('U','p','phi')]
    source_hashes={name:sha(original/name) for name in source_names}
    for name,expected in manifest['input_sha256'].items():
        if source_hashes[name]!=expected:
            raise ValueError('Original flow input differs from its recorded manifest')
    for name,expected in manifest['source_mesh_file_sha256'].items():
        if source_hashes['constant/polyMesh/'+name]!=expected:
            raise ValueError('Original actual mesh differs from its recorded manifest')
    output.mkdir(parents=True)
    copied=output/'postprocess_case';copied.mkdir()
    for name in ['0','constant','system']+[folder.name for folder in selected_times]:
        if not (copied/name).exists():
            shutil.copytree(original/name,copied/name)
    receipt={'model':'native_warped_rotor_wall_audit_v1','status':'executing_native_postprocessing',
        'started_at_utc':datetime.now(timezone.utc).isoformat(),'original_case':str(original),
        'original_final_iteration':float(final.name),'qualification_sha256':sha(args.qualification_json),
        'selected_saved_iterations':[float(folder.name) for folder in selected_times],
        'runtime':runtime,'source_sha256':sha(Path(__file__)),'original_file_sha256':source_hashes,
        'flow_solver_rerun':False,'physical_fan_validated':False,'physical_rotor_qualified':False,
        'original_flow_criteria_pass':flow_study.get('reduction',{}).get('criteria_pass',False),
        'original_execution_receipt_status':original_study_status,
        'separate_flow_reduction_sha256':sha(args.flow_reduction_json) if args.flow_reduction_json else None,
        'original_gap_geometry_gate_pass':manifest.get('gap_geometry_gate_pass',False),
        'original_solver_runtime_binary_hash_recorded':bool(flow_study.get('runtime',{}).get('simpleFoam_sha256')),
        'runtime_provenance_scope':'C, V and replayed native loads use exact binaries from the passing qualification; original load files are only a separately labeled comparison',
        'criteria':{'wall_velocity_absolute_floor_m_s':1e-12,'wall_velocity_relative_max':1e-10,
            'impermeable_wall_flux_sum_over_delivered_flow_max':1e-8,
            'native_volume_sum_relative_to_independent_mesh_max':1e-10,
            'native_axial_moment_component_change_max':1e-5},
        'status_scope':'Wall kinematics, geometry, runtime and replay provenance; native load-change screen is reported separately and must also pass before treating a load as iteratively settled'}
    failed=False
    try:
        for function in ('writeCellCentres','writeCellVolumes'):
            logfile=output/('log.'+function)
            command=[str(postprocessor),'-case',str(copied),'-func',function,'-latestTime']
            with logfile.open('w') as stream:
                process=subprocess.run(command,env=env,stdout=stream,stderr=subprocess.STDOUT,timeout=args.timeout)
            if process.returncode:
                raise RuntimeError(f'Native {function} failed; original flow case remains unchanged')
        saved=copied/final.name
        dimensions(saved/'C',[0,1,0,0,0,0,0])
        dimensions(saved/'V',[0,3,0,0,0,0,0])
        centres=base.read_vector_field(saved/'C')
        volumes=read_internal_scalars(saved/'V',size=len(centres))
        if len(centres)!=manifest['mesh_cells'] or np.any(volumes<=0) or not np.all(np.isfinite(centres)):
            raise ValueError('Native geometric fields fail shape, finite-value or positive-volume checks')
        independent_volume=mesh_manifest['audit']['fluid_volume_m3']
        volume_error=abs(float(np.sum(volumes))/independent_volume-1)
        if volume_error>1e-10:
            raise ValueError('Native cell volumes disagree with independent warped-face signed-pyramid volume')
        omega=manifest['signed_omega_rad_s']
        qsector=manifest['full_housing_delivered_flow_m3_s']/manifest['full_annulus_multiplier']
        wall_geometry=read_wall_geometry(copied,manifest['rotor_wall_patches']+['housing'],cell_count=manifest['mesh_cells'])
        patches={};impermeable_wall_flux=0.
        for name in manifest['rotor_wall_patches']+['housing']:
            count=mesh_manifest['patches'][name]['face_count']
            cf=read_patch_vectors(saved/'C',name,size=count)
            velocity=read_patch_vectors(saved/'U',name,size=count)
            flux=read_patch_scalars(saved/'phi',name,size=count)
            expected_omega=omega if name!='housing' else 0.
            check=wall_velocity_check(cf,velocity,expected_omega)
            check['faces']=count
            check['relative_wall_flux_l1_over_delivered_flow']=float(np.sum(np.abs(flux))/qsector)
            polygon=wall_geometry['patches'][name]
            discrepancy=float(np.max(np.linalg.norm(cf-polygon['face_centres'],axis=1)))
            check['native_Cf_vs_independent_warped_polygon_max_difference_m']=discrepancy
            if discrepancy>1e-10:
                raise ValueError('Native wall C differs from independently integrated actual polygon centroids')
            frame_velocity=np.column_stack((-omega*cf[:,1],omega*cf[:,0],np.zeros(len(cf))))
            frame_flux=np.einsum('ij,ij->i',frame_velocity,polygon['area_vectors'])*polygon['owners_in_rotating_zone']
            check['wall_faces_owned_by_rotating_zone']=int(np.sum(polygon['owners_in_rotating_zone']))
            check['geometric_frame_flux_l1_over_delivered_flow']=float(np.sum(np.abs(frame_flux))/qsector)
            if name=='housing':
                checked_flux=flux+frame_flux
                check['impermeability_frame']='Absolute inertial flux for stationary housing: phi_relative plus (Omega cross native Cf) dot actual Sf on zone-owned faces'
            else:
                if not np.all(polygon['owners_in_rotating_zone']):
                    raise ValueError('Some moving rotor-wall owners lie outside the actual MRF zone')
                checked_flux=flux
                check['impermeability_frame']='Relative flux for a rotor wall moving with the local MRF frame'
            check['impermeable_wall_flux_l1_over_delivered_flow']=float(np.sum(np.abs(checked_flux))/qsector)
            impermeable_wall_flux+=check['impermeable_wall_flux_l1_over_delivered_flow']
            patches[name]=check
        receipt['wall_kinematics']=patches
        receipt['sum_impermeable_wall_flux_l1_over_delivered_flow']=impermeable_wall_flux
        receipt['wall_flux_gate_definition']='Moving rotor walls use relative impermeability; stationary housing uses inertial impermeability. A blanket zero-relative-flux test on faceted stationary housing is invalid and its earlier failed audit is retained.'
        if not all(item['pass'] for item in patches.values()) or impermeable_wall_flux>1e-8:
            raise ValueError('Native full-wall-velocity or frame-specific impermeability criterion failed')
        receipt['geometry']={'cell_count':len(volumes),'native_volume_m3':float(np.sum(volumes)),
            'independent_warped_face_volume_m3':independent_volume,'volume_relative_difference':volume_error,
            'minimum_native_cell_volume_m3':float(np.min(volumes)),
            'geometry_source':'Executed native C and V on exact copied polyMesh; no planar/convex annular reconstruction',
            'C_sha256':sha(saved/'C'),'V_sha256':sha(saved/'V'),
            'wall_C_semantics':'Native volVectorField C has cell centres internally and actual face centres on uncoupled wall patches'}
        receipt['wall_geometry_method']=wall_geometry['method']
        receipt['native_loads']=None
        if manifest.get('forces_function_object_requested'):
            control=copied/'system/controlDict'
            original_control=control.read_text()
            block=_dictionary_block(original_control,'rotorForces')
            changed=re.sub(r'\bwriteControl\s+\w+\s*;','writeControl timeStep;',block)
            changed=re.sub(r'\bwriteInterval\s+[0-9.eE+\-]+\s*;','writeInterval 1;',changed)
            if changed==block and 'writeInterval 1;' not in block:
                raise ValueError('Cannot set replay output cadence without changing force physics')
            control.write_text(original_control.replace(block,changed,1))
            selector=','.join(folder.name for folder in selected_times)
            command=[str(executable),'-case',str(copied),'-postProcess','-time',selector]
            logfile=output/'log.force_replay'
            with logfile.open('w') as stream:
                process=subprocess.run(command,env=env,stdout=stream,stderr=subprocess.STDOUT,timeout=args.timeout)
            replay_log=logfile.read_text(errors='replace')
            if process.returncode or re.search(r'Solving for (?:Ux|Uy|Uz|p), Initial residual',replay_log):
                raise RuntimeError('Qualified saved-field force replay failed or unexpectedly entered a flow solve')
            receipt['force_replay']={'command':command,'log_sha256':sha(logfile),
                'copied_control_dict_sha256':sha(control),'original_control_dict_sha256':source_hashes['system/controlDict'],
                'dictionary_change':'Force-object output cadence only: writeControl timeStep, writeInterval1, to write each selected saved state; all physical force parameters unchanged',
                'flow_equations_solved':False,'runtime_matches_exact_qualification':True}
        files=list((copied/'postProcessing/rotorForces').glob('*/moment.dat'))
        if manifest.get('forces_function_object_requested') and len(files)!=1:
            raise ValueError('Expected one newly generated native moment table from qualified replay')
        if len(files)==1:
            moment_rows=native_loads(files[0]);force_file=files[0].with_name('force.dat');force_rows=native_loads(force_file)
            stamp,moment=moment_rows[-1]; force_stamp,force=force_rows[-1]
            if stamp!=float(final.name) or force_stamp!=stamp:
                raise ValueError('Native loads do not reach the saved final flow state')
            multiplier=manifest['full_annulus_multiplier']
            z_scale=max(float(np.max(np.abs(moment[:,2]))),1e-30)
            change=float(np.max(np.abs(moment[:,2]-moment_rows[-2][1][:,2]))/z_scale) if len(moment_rows)>1 else None
            if [row[0] for row in moment_rows]!=[float(folder.name) for folder in selected_times]:
                raise ValueError('Qualified replay did not write exactly the selected saved states')
            receipt['native_loads']={'sector_force_vectors_n':force.tolist(),'sector_moment_vectors_nm':moment.tolist(),
                'component_order':['total','pressure','viscous']+(['porous'] if len(moment)==4 else []),
                'full_annulus_axial_force_n':float(force[0,2]*multiplier),
                'full_annulus_torque_z_nm':float(moment[0,2]*multiplier),
                'full_annulus_pressure_torque_z_nm':float(moment[1,2]*multiplier),
                'full_annulus_viscous_torque_z_nm':float(moment[2,2]*multiplier),
                'signed_shaft_input_power_w':float(-omega*moment[0,2]*multiplier),
                'sign_convention':'Native force/moment acts from fluid on solid; required shaft input is negative signed Omega dot fluid moment',
                'symmetry_scaling':'Only axial force and axial torque multiply by passage count; lateral Cartesian vectors do not multiply directly',
                'last_moment_component_z_relative_change':change,
                'last_two_load_iterations':[moment_rows[-2][0],stamp] if len(moment_rows)>1 else [stamp],
                'force_file_sha256':sha(force_file),'moment_file_sha256':sha(files[0]),
                'qualified_runtime_replay':True,
                'load_change_screen_pass':bool(change<=receipt['criteria']['native_axial_moment_component_change_max']) if change is not None else None,
                'efficiency_reported':False,'spatial_accuracy_qualified':False,
                'interpretation':'Native conditional steady-model loads, separate from physical performance or a completed energy balance'}
            original_files=list((original/'postProcessing/rotorForces').glob('*/moment.dat'))
            if len(original_files)==1:
                original_rows=native_loads(original_files[0])
                original_stamp,original_moment=original_rows[-1]
                if original_stamp==stamp and original_moment.shape==moment.shape:
                    comparison=float(np.max(np.abs(moment-original_moment))/max(float(np.max(np.abs(moment))),1e-30))
                    receipt['original_native_load_comparison']={'original_file_sha256':sha(original_files[0]),
                        'max_component_difference_over_max_moment_component':comparison,
                        'original_runtime_link':'Not assumed by this comparison; interpreted loads come from new qualified-runtime replay',
                        'agreement_within1e_minus8':comparison<=1e-8}
                    if comparison>1e-8:
                        raise ValueError('Original and qualified replayed final native moments differ; retain for investigation')
        receipt['status']='executed_native_wall_audit_pass'
    except (OSError,ValueError,RuntimeError,subprocess.TimeoutExpired) as error:
        failed=True;receipt['status']='executed_native_wall_audit_failed';receipt['error']=str(error)
    untouched={name:sha(original/name)==value for name,value in source_hashes.items()}
    receipt['original_files_unchanged']=all(untouched.values())
    receipt['copied_flow_fields_unchanged']={folder.name+'/'+name:sha(copied/folder.name/name)==source_hashes[folder.name+'/'+name]
        for folder in selected_times for name in ('U','p','phi')}
    if not all(untouched.values()) or not all(receipt['copied_flow_fields_unchanged'].values()):
        failed=True;receipt['status']='executed_native_wall_audit_failed';receipt['error']='Immutable source or copied flow fields changed during native postprocessing'
    (output/'native_wall_audit.json').write_text(json.dumps(receipt,indent=2,allow_nan=False)+'\n')
    print(json.dumps({'status':receipt['status'],'original_files_unchanged':receipt['original_files_unchanged'],'error':receipt.get('error')}))
    return int(failed)


if __name__=='__main__':
    raise SystemExit(main())
