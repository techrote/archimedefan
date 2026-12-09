#!/usr/bin/env python3
"""Collect immutable finite-end experiments without running or changing them."""
from __future__ import annotations
import argparse
from dataclasses import replace
import csv
import hashlib
import json
import math
from pathlib import Path
import sys
import zipfile
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
import run_openfoam_entrance as entry
from archimedefan.annular_gap import AnnularGapConfig,exact_gap
from archimedefan.foam_io import mesh_flux_balance


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def zip_write(archive,name,data):
    info=zipfile.ZipInfo(name,date_time=(1980,1,1,0,0,0))
    info.compress_type=zipfile.ZIP_DEFLATED;info.external_attr=0o644<<16
    archive.writestr(info,data,compress_type=zipfile.ZIP_DEFLATED,compresslevel=7)


def archive_case(case,study,out,identifier):
    target=out/'raw_cases'/f'{identifier}.zip';target.parent.mkdir(parents=True,exist_ok=True)
    hashes={}
    with zipfile.ZipFile(target,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=7) as archive:
        for path in sorted(case.rglob('*')):
            if not path.is_file() or path.name=='cell_profiles.csv' or '__pycache__' in path.parts:
                continue
            name=path.relative_to(case).as_posix();data=path.read_bytes()
            hashes[name]=hashlib.sha256(data).hexdigest();zip_write(archive,name,data)
        if study!=case and (study/'source_snapshot').exists():
            for path in sorted((study/'source_snapshot').rglob('*')):
                if not path.is_file() or '__pycache__' in path.parts:
                    continue
                name='execution_source/'+path.relative_to(study/'source_snapshot').as_posix();data=path.read_bytes()
                hashes[name]=hashlib.sha256(data).hexdigest();zip_write(archive,name,data)
        report=study/'entry_study.json'
        if report.exists():
            data=report.read_bytes();hashes['execution_study.json']=hashlib.sha256(data).hexdigest();zip_write(archive,'execution_study.json',data)
        zip_write(archive,'archive_content_sha256.json',(json.dumps(hashes,indent=2)+'\n').encode())
    return {'path':str(target.relative_to(out)),'sha256':sha(target),'bytes':target.stat().st_size,
        'file_count':len(hashes),'raw_final_fields_mesh_inputs_logs_preserved':True,
        'omitted_duplicate':'cell_profiles.csv; regenerable from actual archived fields and mesh'}


def source_cases(root):
    selections=[('canonical','finite-end-canonical-n16',None),
        ('short_n8_zero','chambers-two-ended-pilot','L5_G10_rpm0'),
        ('short_n8_rotating','chambers-two-ended-r10-retry','L5_G10_rpm10'),
        ('short_n32_zero','finite-end-refine-short-zero-v2','L5_G10_rpm0'),
        ('long_n8','finite-end-long-lowpressure-n8-v3',None),
        ('upstream20','finite-end-upstream-20-v3',None),
        ('downstream20','finite-end-downstream-20-v4',None),
        ('high_long_downstream20','finite-end-long-highpressure-downstream-20-v4',None),
        ('angle_half','finite-end-angle-halved-v4',None),
        ('long_n32','finite-end-refine-long-lowpressure-v4',None)]
    pending=[]
    for label,directory,only in selections:
        study=root/directory;report=study/'entry_study.json'
        if not report.exists():
            pending.append({'label':label,'path':str(study),'status':'not_completed_or_not_present'});continue
        saved=json.loads(report.read_text());seen=0
        for name,data in saved['cases'].items():
            if only and name!=only:
                continue
            for row in data['rows']:
                cells=row.get('radial_cells',row.get('cells'))
                if cells is None:
                    folders=sorted((study/name).glob('n*'))
                    if len(folders)!=1:
                        raise ValueError(f'Ambiguous failed-case directory: {study/name}')
                    case=folders[0]
                else:
                    case=study/name/f'n{cells}'
                yield label+'_'+name+'_'+case.name,case,study,row,saved
                seen+=1
        if not seen:
            pending.append({'label':label,'path':str(study),'status':'not_completed_or_not_present'})
    resumed=root/'finite-end-refine-short-rotating-resumed'
    if (resumed/'restart_study.json').exists():
        saved=json.loads((resumed/'restart_study.json').read_text())
        yield 'short_n32_rotating_resumed',resumed,resumed,saved.get('row',{'status':saved['status'],'error':saved.get('error')}),saved
    else:
        pending.append({'label':'short_n32_rotating_resumed','path':str(resumed),'status':'not_completed_or_not_present'})
    yield None,None,None,pending,None


def enrich(case,row):
    manifest=json.loads((case/'case_manifest.json').read_text());c=AnnularGapConfig(**manifest['config'])
    final=entry.base.latest_time(case);audit_path=case/'convergence_audit.json'
    saved_audit=json.loads(audit_path.read_text()) if audit_path.exists() else None
    data=dict(row);data.update({'config':manifest['config'],'wedge_angle_deg':manifest['wedge_angle_deg'],
        'upstream_chamber':manifest.get('upstream_chamber'),'downstream_chamber':manifest.get('downstream_chamber'),
        'last_saved_iteration':float(final.name),'saved_convergence_audit':saved_audit,
        'pressure_definition':'Difference between fixed static pressures at the two specified end planes; not an imposed total-head difference',
        'inlet_swirl_condition':'Incoming circular Couette profile changes with RPM; prescribed static pressure is radially uniform',
        'rpm_contrast_scope':'Changes both wall speed and supplied angular momentum/kinetic flux; not an isolated ring effect',
        'end_boundary_fluxes':entry.end_boundary_fluxes(case,final,c,manifest['wedge_angle_deg'])})
    balance=mesh_flux_balance(case,final);scale=math.tau/math.radians(manifest['wedge_angle_deg'])
    qout=balance['patches']['back']['outward_volume_flux_m3_s']*scale
    qin=-balance['patches']['front']['outward_volume_flux_m3_s']*scale;q=.5*(qin+qout)
    data['recomputed_actual_phi_diagnostic']={'inlet_flow_m3_s':qin,'outlet_flow_m3_s':qout,'mean_flow_m3_s':q,
        'outlet_reverse_fraction':-balance['patches']['back']['negative_volume_flux_m3_s']*scale/q if q>0 else None,
        'mass_conservation':balance,
        'accepted_for_study':row.get('status')=='executed_conditional_finite_entry' and bool(saved_audit and saved_audit.get('pass')),
        'acceptance_scope':'Iterative-state and actual-flux criteria only; spatial error and the separate long-domain recovery screen remain explicit',
        'failed_cases_remain_rejected':True}
    qfd=exact_gap(c)['flow_m3_s']
    area=math.pi*(c.outer_radius_m**2-c.inner_radius_m**2)
    excess=c.delta_pressure_pa*(1-qout/qfd)
    data['conditional_excess_pressure_diagnostic']={
        'throat_only_fully_developed_flow_m3_s':qfd,
        'actual_outlet_flow_over_throat_only_developed_flow':qout/qfd,
        'end_static_difference_minus_developed_throat_drop_pa':excess,
        'dimensionless_coefficient_on_actual_throat_mean_speed':excess/(.5*c.density_kg_m3*(qout/area)**2),
        'interpretation':'Includes chamber viscous resistance, contraction/expansion, chosen inlet state and discretization; Reynolds dependent, not a calibrated prototype entrance coefficient',
        'negative_value_caveat':'A coarse numerical excess can be negative; it is not physical pressure recovery or a fan benefit',
        'used_to_calibrate_fan_model':False}
    chamber=manifest.get('upstream_chamber')
    if chamber:
        nodes,weights=np.polynomial.legendre.leggauss(32);width=chamber['outer_radius_m']-c.inner_radius_m
        radius=c.inner_radius_m+.5*(nodes+1)*width
        swirl=exact_gap(replace(c,outer_radius_m=chamber['outer_radius_m']),radius)['azimuthal_velocity_m_s']
        data['inlet_Couette_radial_equilibrium_pressure_span_pa']=float(.5*width*c.density_kg_m3*np.dot(weights,swirl**2/radius))
    data['provenance']={'case_manifest_sha256':sha(case/'case_manifest.json'),
        'mesh_sha256':{p.name:sha(p) for p in (case/'constant/polyMesh').iterdir() if p.is_file()},
        'final_field_sha256':{name:sha(final/name) for name in ('U','p','phi')},'solver_log_sha256':sha(case/'log.simpleFoam'),
        'convergence_audit_sha256':sha(audit_path) if audit_path.exists() else None,
        'restart_provenance':manifest.get('restart_provenance')}
    return data


def grid_description(rows):
    ordered=sorted(rows,key=lambda r:r['config']['cells']);values=[r['recomputed_actual_phi_diagnostic']['outlet_flow_m3_s'] for r in ordered]
    counts=[r['config']['cells'] for r in ordered]
    result={'radial_counts':counts,'outlet_volume_flow_m3_s':values,
        'refinement':'Radial and axial counts refined together; angle and physical boundary dimensions fixed',
        'uncertainty_kind':'Conditional numerical sensitivity, not a measurement confidence interval'}
    if len(values)>=2:
        result['last_relative_flow_shift']=abs(values[-1]-values[-2])/abs(values[-1])
    if len(values)==3 and counts==[8,16,32]:
        first,second=values[0]-values[1],values[1]-values[2]
        if first*second>0 and abs(second)>1e-14*max(map(abs,values)):
            order=math.log(abs(first/second))/math.log(2);result['descriptive_observed_order']=order
            if order>0:
                result['conditional_Richardson_extrapolated_flow_m3_s']=values[-1]+(values[-1]-values[-2])/(2**order-1)
                result['conditional_fine_GCI_1p25_fraction']=1.25*abs(values[-1]-values[-2])/abs(values[-1])/(2**order-1)
                result['extrapolation_caveat']='Assumes the last three coupled refinements represent one asymptotic error law; not independently established and not a guaranteed bound'
        else:
            result['descriptive_observed_order']=None
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--artifact-root',type=Path,default=Path('artifacts'))
    parser.add_argument('--output',type=Path,default=Path('results/openfoam_entry'))
    parser.add_argument('--archive',action='store_true')
    args=parser.parse_args();args.output.mkdir(parents=True,exist_ok=True)
    result={'model':'finite_end_annular_throat_evidence_v1','status':'collected_actual_experiments',
        'collector_source_sha256':sha(Path(__file__)),'rows':[],'pending':[],
        'physical_fan_validated':False,'physical_rotor_qualified':False,
        'scope':'Continuous rotating cylinder and stationary housing throat with explicit annular chambers; no blades or rotating ring end faces',
        'pressure_and_energy_caveat':'Static-pressure boundary condition; supplied Couette swirl changes with RPM; wall work and dissipation absent from the terminal energy terms'}
    for identifier,case,study,row,execution in source_cases(args.artifact_root.resolve()):
        if identifier is None:
            result['pending']=row;continue
        data=enrich(case,row);data['id']=identifier;data['case_path']=str(case)
        data['execution_source_sha256']=execution.get('source_sha256')
        if args.archive:
            data['raw_archive']=archive_case(case,study,args.output,identifier)
        result['rows'].append(data)
    accepted=[r for r in result['rows'] if r['recomputed_actual_phi_diagnostic']['accepted_for_study']]
    grids={}
    for label,length,rpm in [('short_zero',.005,0),('short_rotating',.005,10),('long_rotating',.060,10)]:
        chosen=[r for r in accepted if abs(r['config']['length_m']-length)<1e-10 and r['config']['rpm']==rpm
            and abs(r['config']['delta_pressure_pa']/length-10)<1e-8 and r['wedge_angle_deg']==.125
            and r.get('upstream_chamber',{}).get('length_over_gap')==10 and r.get('downstream_chamber',{}).get('length_over_gap')==10]
        grids[label]=grid_description(chosen)
    result['grid_sensitivity']=grids;paired=[]
    for cells in (8,16,32):
        common=[r for r in accepted if r['config']['cells']==cells and abs(r['config']['length_m']-.005)<1e-10
            and abs(r['config']['delta_pressure_pa']-.05)<1e-10 and r['wedge_angle_deg']==.125]
        zero=[r for r in common if r['config']['rpm']==0];rotating=[r for r in common if r['config']['rpm']==10]
        if len(zero)==len(rotating)==1:
            q0=zero[0]['recomputed_actual_phi_diagnostic']['outlet_flow_m3_s'];q1=rotating[0]['recomputed_actual_phi_diagnostic']['outlet_flow_m3_s']
            paired.append({'radial_cells':cells,'zero_id':zero[0]['id'],'rotating_id':rotating[0]['id'],
                'flow0_m3_s':q0,'flow10_m3_s':q1,'relative_rotation_contrast':q1/q0-1})
    result['paired_short_rotation_contrast']=paired
    result['paired_contrast_caveat']='Examine the contrast sequence itself; do not infer its error/order from the absolute-flow grid shift. A nonmonotonic contrast has no ordinary monotonic Richardson order.'
    by_id={row['id']:row for row in result['rows']}
    comparisons=[]
    for label,baseline,changed in [
        ('upstream_chamber_10g_to20g','canonical_L5_G100_rpm10_n16','upstream20_L5_G100_rpm10_n16'),
        ('downstream_chamber_10g_to20g','canonical_L5_G100_rpm10_n16','downstream20_L5_G100_rpm10_n16'),
        ('long_high_pressure_downstream_10g_to20g','canonical_L60_G100_rpm10_n16','high_long_downstream20_L60_G100_rpm10_n16'),
        ('angular_wedge_0p125_to0p0625deg','canonical_L5_G10_rpm10_n16','angle_half_L5_G10_rpm10_n16')]:
        if baseline not in by_id or changed not in by_id:
            continue
        a=by_id[baseline]['recomputed_actual_phi_diagnostic'];b=by_id[changed]['recomputed_actual_phi_diagnostic']
        comparisons.append({'label':label,'baseline_id':baseline,'changed_id':changed,
            'baseline_iterative_and_flux_accepted':a['accepted_for_study'],
            'changed_iterative_and_flux_accepted':b['accepted_for_study'],
            'relative_outlet_flow_change':b['outlet_flow_m3_s']/a['outlet_flow_m3_s']-1,
            'interpretation':'Conditional domain/boundary sensitivity: chamber length, physical viscous resistance and chamber cell spacing change together; not an isolated boundary-error estimate' if 'chamber' in label or 'downstream' in label else 'Selected angular-faceting sensitivity with physical dimensions and radial/axial counts fixed',
            'rejected_baseline_remains_rejected':not a['accepted_for_study']})
    result['selected_boundary_and_angle_comparisons']=comparisons
    result['counts']={'executed_rows':len(result['rows']),'accepted_iterative_and_flux_rows':len(accepted),
        'rejected_rows':len(result['rows'])-len(accepted),'pending_studies':len(result['pending'])}
    (args.output/'finite_end_evidence.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
    columns=['id','accepted','cells','length_over_gap','rpm','pressure_pa','actual_outlet_flow_m3_s','flow_to_developed_ratio','outlet_reverse_fraction']
    with (args.output/'finite_end_rows.csv').open('w',newline='') as output:
        writer=csv.DictWriter(output,fieldnames=columns);writer.writeheader()
        for row in result['rows']:
            c=row['config'];d=row['recomputed_actual_phi_diagnostic']
            writer.writerow({'id':row['id'],'accepted':d['accepted_for_study'],'cells':c['cells'],
                'length_over_gap':c['length_m']/(c['outer_radius_m']-c['inner_radius_m']),'rpm':c['rpm'],
                'pressure_pa':c['delta_pressure_pa'],'actual_outlet_flow_m3_s':d['outlet_flow_m3_s'],
                'flow_to_developed_ratio':row.get('flow_to_fully_developed_ratio'),'outlet_reverse_fraction':d['outlet_reverse_fraction']})
    print(json.dumps({'counts':result['counts'],'grid_sensitivity':grids,'paired_short_rotation_contrast':paired}),flush=True)
    return 0


if __name__=='__main__':
    raise SystemExit(main())
