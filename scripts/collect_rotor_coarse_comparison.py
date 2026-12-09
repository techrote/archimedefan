#!/usr/bin/env python3
"""Collect six accepted coarse rotor states and retain four rejected predecessors.

Reads exact immutable field/reduction/native receipts. It reports terminal
static pressure and signed native shaft input, without efficiency, fitted
fan curves, spatial error bars or physical-fan validation.
"""
from __future__ import annotations
import argparse
import csv
import hashlib
import json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt


def sha(path):
    digest=hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda:stream.read(1024*1024),b''):
            digest.update(chunk)
    return digest.hexdigest()


def collect(spec,root,accepted):
    case=root/spec['case'];manifest=json.loads((case/'case_manifest.json').read_text())
    reduction_path=root/spec['reduction'];reduction=json.loads(reduction_path.read_text())
    if sha(case/'case_manifest.json')!=reduction['case_manifest_sha256']:
        raise ValueError('Case and reduction manifest hashes differ')
    for name,value in reduction['field_sha256'].items():
        if sha(case/name)!=value:
            raise ValueError('Actual field differs from saved reduction')
    if bool(reduction['criteria_pass'])!=accepted:
        raise ValueError('Original accepted/rejected status differs from the declared collection')
    for name,value in manifest['input_sha256'].items():
        if sha(case/name)!=value:
            raise ValueError('Actual solver input differs from its manifest')
    for name,value in manifest['source_mesh_file_sha256'].items():
        if sha(case/'constant/polyMesh'/name)!=value:
            raise ValueError('Actual mesh differs from its manifest')
    study=json.loads((case/'rotor_study.json').read_text())
    row={'id':spec['id'],'stage':spec['stage'],'case_directory':str(case.resolve()),
        'variant':'banded' if manifest['effective_cfd_geometry']['banded'] else 'same_blade_free_tip',
        'full_housing_flow_m3_s':manifest['full_housing_delivered_flow_m3_s'],
        'rpm_magnitude':manifest['rpm_magnitude'],'signed_omega_rad_s':manifest['signed_omega_rad_s'],
        'snapshot_iterations':reduction['snapshot_iterations'],'flow_criteria_pass':reduction['criteria_pass'],
        'checks':reduction['checks'],'metrics':reduction['metrics'],
        'last20_initial_residual_maxima':reduction['last20_initial_residual_maxima'],
        'original_execution_status':study['status'],'solver_execution':study.get('solver_execution'),
        'terminal_static_pressure_rise_pa':reduction['terminal_fluxes']['static_to_static_pressure_rise_pa'],
        'pressure_definition':reduction['terminal_fluxes']['pressure_definition'],
        'terminal_pressure_and_kinetic_fluxes':reduction['terminal_fluxes'],
        'native_replay_shaft_input_w':None,'native_replay_axial_torque_nm':None,
        'native_wall_audit_pass':False,'native_load_change_screen_pass':None,
        'case_manifest_sha256':sha(case/'case_manifest.json'),'flow_reduction_sha256':sha(reduction_path),
        'actual_field_sha256':reduction['field_sha256'],'mesh_manifest_sha256':sha(case/'mesh_manifest.json'),
        'actual_mesh_file_sha256':manifest['source_mesh_file_sha256'],
        'effective_cfd_geometry':manifest['effective_cfd_geometry'],
        'mesh_cells':manifest['mesh_cells'],'gap_geometry_gate_pass':manifest['gap_geometry_gate_pass'],
        'restart_provenance':manifest.get('restart_provenance'),
        'predecessor_files_unchanged':study.get('predecessor_files_unchanged'),
        'preserved_starting_state_unchanged':study.get('preserved_starting_state_unchanged'),
        'original_rejected_attempt_id':spec.get('original_rejected_attempt_id'),
        'native_spatial_accuracy_qualified':False,'physical_fan_validated':False,
        'physical_rotor_qualified':False,'efficiency_reported':False,
        'value_scope':'Accepted conditional coarse steady model state' if accepted else 'Rejected original final-state diagnostics; excluded from accepted comparison'}
    if accepted:
        native_path=root/spec['native'];native=json.loads(native_path.read_text());loads=native['native_loads']
        if native['status']!='executed_native_wall_audit_pass' or not native['original_flow_criteria_pass'] or loads.get('load_change_screen_pass') is not True:
            raise ValueError('Native wall/force/iteration gates do not pass')
        if native['original_file_sha256']['case_manifest.json']!=row['case_manifest_sha256']:
            raise ValueError('Native audit belongs to a different actual case')
        for name,value in reduction['field_sha256'].items():
            if native['original_file_sha256'][name]!=value:
                raise ValueError('Native replay and flow reduction use different actual fields')
        row.update({'native_replay_shaft_input_w':loads['signed_shaft_input_power_w'],
            'native_replay_axial_torque_nm':loads['full_annulus_torque_z_nm'],
            'native_pressure_torque_z_nm':loads['full_annulus_pressure_torque_z_nm'],
            'native_viscous_torque_z_nm':loads['full_annulus_viscous_torque_z_nm'],
            'native_wall_audit_pass':True,'native_load_change_screen_pass':True,
            'native_axial_moment_component_relative_change':loads['last_moment_component_z_relative_change'],
            'native_load_iterations':loads['last_two_load_iterations'],'native_audit_sha256':sha(native_path),
            'native_force_file_sha256':loads['force_file_sha256'],'native_moment_file_sha256':loads['moment_file_sha256'],
            'native_runtime_sha256':native['runtime'],'native_qualification_sha256':native['qualification_sha256']})
    return row


def plot(data,path):
    plt.rcParams.update({'font.size':10,'axes.spines.top':False,'axes.spines.right':False,'svg.fonttype':'none'})
    fig,axes=plt.subplots(1,2,figsize=(11.5,5),constrained_layout=True)
    for variant,color,label,marker in [('banded','#176989','Banded proxy','o'),
                                       ('same_blade_free_tip','#bb6118','Same blades, free tip','s')]:
        rows=sorted((r for r in data['accepted_states'] if r['variant']==variant),key=lambda r:r['full_housing_flow_m3_s'])
        q=[r['full_housing_flow_m3_s']*1000 for r in rows]
        for ax,key,scale in [(axes[0],'terminal_static_pressure_rise_pa',1000),(axes[1],'native_replay_shaft_input_w',1e6)]:
            ax.plot(q,[r[key]*scale for r in rows],marker=marker,color=color,ls=':',lw=1.1,ms=7,label=label)
    axes[0].axhline(0,color='.5',lw=.8)
    axes[0].set(title='Terminal static-to-static pressure',ylabel='Outlet − inlet area-mean static pressure [mPa]')
    axes[1].set(title='Signed native shaft input',ylabel='−Omega × fluid-on-solid axial torque [µW]')
    for ax in axes:
        ax.set_xlabel('Total housing volume flow [L/s]');ax.set_xticks([.1,.3,.6]);ax.grid(alpha=.18);ax.legend(frameon=False)
    fig.suptitle('Six executed, accepted coarse states at 10 RPM\nSteady laminar 60° periodic proxy; same exposed blades and housing',fontsize=13)
    fig.supxlabel('Markers: actual accepted states. Dotted lines: visual guides only. No spatial error interval, efficiency or physical-fan validation.',fontsize=9)
    fig.savefig(path.with_suffix('.svg'));fig.savefig(path.with_suffix('.png'),dpi=180);plt.close(fig)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--case-root',type=Path)
    parser.add_argument('--specification',type=Path,default=Path('configs/cfd_coarse_comparison_sources.json'))
    parser.add_argument('--output',type=Path,default=Path('results/openfoam_rotor/coarse_comparison'))
    parser.add_argument('--plot-only',action='store_true',help='Redraw the figure from the already verified comparison JSON')
    args=parser.parse_args();args.output.mkdir(parents=True,exist_ok=True)
    if args.plot_only:
        plot(json.loads((args.output/'comparison.json').read_text()),args.output/'coarse_comparison');return
    if args.case_root is None:
        parser.error('--case-root is required unless --plot-only is selected')
    specs=json.loads(args.specification.read_text())
    accepted=[collect(item,args.case_root,True) for item in specs['accepted']]
    rejected=[collect(item,args.case_root,False) for item in specs['rejected_originals']]
    if len(accepted)!=6 or len(rejected)!=4:
        raise ValueError('This declared collection requires six accepted states and four original failures')
    first=accepted[0]['effective_cfd_geometry'].copy();first.pop('banded')
    for row in accepted:
        c=row['effective_cfd_geometry'].copy();c.pop('banded')
        if c!=first or row['rpm_magnitude']!=10:
            raise ValueError('Physical geometry matching or fixed-speed contract changed')
    for variant in ('banded','same_blade_free_tip'):
        rows=[r for r in accepted if r['variant']==variant]
        if sorted(r['full_housing_flow_m3_s'] for r in rows)!=[.0001,.0003,.0006]:
            raise ValueError('Missing exact declared flow point')
        if any(r['actual_mesh_file_sha256']!=rows[0]['actual_mesh_file_sha256'] for r in rows):
            raise ValueError('Actual per-variant mesh bytes differ across operating points')
    data={'model':'accepted_coarse_laminar_rotor_comparison_v1','collector_source_sha256':sha(Path(__file__)),
        'source_specification_sha256':sha(args.specification),'accepted_states':accepted,'rejected_original_attempts':rejected,
        'accepted_count':len(accepted),'original_rejected_count':len(rejected),
        'matching':'Same exposed blade geometry, hub, housing, computational domain, material properties and 10 RPM; removing the ring opens 78–81 mm fluid instead of 80–81 mm outer clearance',
        'criteria':'Every plotted state passes unchanged flow, native wall/runtime replay and native axial-moment change gates',
        'plot_scope':'Discrete conditional coarse model states; guides only, no fitted or standardized fan curve',
        'spatial_error_interval_available':False,'physical_fan_validated':False,'physical_rotor_qualified':False,
        'efficiency_reported':False,'ranking_scope':'Differences belong to this low-Re laminar periodic proxy and selected duct boundaries; no prototype performance ranking is established'}
    (args.output/'comparison.json').write_text(json.dumps(data,indent=2,allow_nan=False)+'\n')
    columns=['id','variant','stage','full_housing_flow_m3_s','rpm_magnitude','terminal_static_pressure_rise_pa',
             'native_replay_shaft_input_w','native_replay_axial_torque_nm','flow_criteria_pass','native_wall_audit_pass',
             'native_load_change_screen_pass','case_manifest_sha256','flow_reduction_sha256','native_audit_sha256']
    with (args.output/'comparison.csv').open('w',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=columns);writer.writeheader()
        for row in accepted:writer.writerow({key:row.get(key) for key in columns})
    plot(data,args.output/'coarse_comparison')
    print(json.dumps({'accepted_states':len(accepted),'retained_original_failures':len(rejected),'all_matching_and_provenance_checks_pass':True}))


if __name__=='__main__':
    main()
