#!/usr/bin/env python3
"""Fork a complete original 2000-iteration rotor state for one fixed continuation.

The endpoint is 3000, with no threshold, model, mesh or boundary changes.
The original failed attempt remains immutable. This is a separately recorded
experiment, not a retroactive change to its original convergence verdict.
"""
from __future__ import annotations
import argparse
from datetime import datetime,timezone
import json
import math
from pathlib import Path
import re
import shutil
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parent))
import run_openfoam_rotor as rotor


def continuation_control(text):
    """Change only the declared start/end controls; retain all other bytes."""
    replacements={'startFrom':'startTime','startTime':'2000','endTime':'3000'}
    original={}
    for name,value in replacements.items():
        pattern=r'(?m)^(\s*'+name+r'\s+)([^;\n]+)(;)'
        matches=list(re.finditer(pattern,text))
        if len(matches)!=1:
            raise ValueError('Expected exactly one top-level '+name+' control')
        original[name]=matches[0].group(2).strip()
        text=re.sub(pattern,lambda match:match.group(1)+value+match.group(3),text)
    if original!={'startFrom':'startTime','startTime':'0','endTime':'2000'}:
        raise ValueError('Only the original0-to2000 protocol can receive this one fixed continuation')
    return text,original


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-case',type=Path,required=True)
    parser.add_argument('--source-ci-receipt',type=Path)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--project-directory',type=Path,required=True)
    parser.add_argument('--qualification-json',type=Path,required=True)
    parser.add_argument('--timeout',type=float,default=1800.)
    parser.add_argument('--generate-only',action='store_true')
    args=parser.parse_args()
    if not math.isfinite(args.timeout) or not 10<=args.timeout<=2400:
        parser.error('Continuation timeout must be finite in10..2400seconds')
    source=args.source_case.resolve();case=args.output.resolve();project=args.project_directory.resolve()
    if case.exists() or case.is_relative_to(source):
        parser.error('Use a fresh continuation directory outside the immutable predecessor')
    started=time.perf_counter()
    manifest=json.loads((source/'case_manifest.json').read_text())
    study=json.loads((source/'rotor_study.json').read_text())
    if manifest['iterations']!=2000 or manifest['criteria']!=rotor.CRITERIA:
        raise ValueError('Require the original2000-iteration case and unchanged predeclared criteria')
    if study.get('solver_execution',{}).get('return_code')!=0 or study['solver_execution'].get('timed_out'):
        raise ValueError('The predecessor solver must complete its declared budget normally')
    if study.get('reduction',{}).get('snapshot_iterations')!=[1900.,2000.]:
        raise ValueError('Require the original complete1900/2000 reduction, even if its gates failed')
    final=rotor.base.latest_time(source)
    if final.name!='2000' or not all((final/name).is_file() for name in ('U','p','phi')):
        raise ValueError('Require the exact complete2000 checkpoint')
    source_names=list(manifest['input_sha256'])+['case_manifest.json','mesh_manifest.json','rotor_study.json','flow_reduction.json','log.simpleFoam']
    source_names+=['constant/polyMesh/'+name for name in manifest['source_mesh_file_sha256']]
    source_names+=['2000/'+name for name in ('U','p','phi')]
    source_hashes={name:rotor.sha(source/name) for name in source_names}
    for name,value in manifest['input_sha256'].items():
        if source_hashes[name]!=value:
            raise ValueError('Predecessor input differs from its original manifest')
    for name,value in manifest['source_mesh_file_sha256'].items():
        if source_hashes['constant/polyMesh/'+name]!=value:
            raise ValueError('Predecessor mesh differs from its original manifest')
    for name,value in study['reduction']['field_sha256'].items():
        if rotor.sha(source/name)!=value:
            raise ValueError('Predecessor field differs from its original reduction')
    ci_path=args.source_ci_receipt or source.parent/'ci_execution.json'
    ci=json.loads(ci_path.read_text())
    qualification=json.loads(args.qualification_json.read_text())
    if qualification.get('status')!='executed_qualification_pass':
        raise ValueError('Require the completed exact force/frame/flow qualification')
    env=rotor.base.source_openfoam_environment(project/'etc/bashrc')
    executable=Path(shutil.which('simpleFoam',path=env['PATH'])).resolve()
    lib=executable.parent.parent/'lib'
    runtime={'simpleFoam_sha256':rotor.sha(executable),'libOpenFOAM_sha256':rotor.sha(lib/'libOpenFOAM.so'),
             'libforces_sha256':rotor.sha(lib/'libforces.so')}
    if runtime['simpleFoam_sha256']!=ci['executables']['simpleFoam']['sha256']:
        raise ValueError('Continuation executable differs from the original actual solver')
    for key,value in runtime.items():
        if value!=qualification['runtime'][key]:
            raise ValueError('Continuation runtime differs from the passing exact qualification')
    case.mkdir(parents=True)
    for name in ('0','constant','system','2000'):
        shutil.copytree(source/name,case/name)
    shutil.copyfile(source/'mesh_manifest.json',case/'mesh_manifest.json')
    preserved=case/'predecessor_state/2000';preserved.mkdir(parents=True)
    for name in ('U','p','phi'):
        shutil.copyfile(source/'2000'/name,preserved/name)
    previous=case/'predecessor_receipts';previous.mkdir()
    for name in ('case_manifest.json','rotor_study.json','flow_reduction.json','receipt.simpleFoam.json'):
        shutil.copyfile(source/name,previous/name)
    shutil.copyfile(ci_path,previous/'ci_execution.json')
    original_control=(case/'system/controlDict').read_text()
    updated,old_controls=continuation_control(original_control)
    (case/'system/controlDict').write_text(updated)
    restart={'predecessor_case':str(source),'predecessor_status':study['status'],
        'predecessor_file_sha256':source_hashes,'predecessor_ci_receipt_sha256':rotor.sha(ci_path),
        'from_iteration':2000,'to_iteration':3000,'additional_iterations':1000,
        'automatic_further_extension':False,'original_criteria':manifest['criteria'],
        'control_changes':{'original':old_controls,'new':{'startFrom':'startTime','startTime':'2000','endTime':'3000'}},
        'original_control_sha256':source_hashes['system/controlDict'],'continuation_control_sha256':rotor.sha(case/'system/controlDict'),
        'all_other_solver_inputs_and_mesh_unchanged':True,
        'preserved_starting_state':'predecessor_state/2000; the working numeric-time copy may be removed by unchanged purgeWrite2',
        'interpretation':'Separately budgeted continuation; the original2000-iteration failure remains a failure'}
    for name in manifest['input_sha256']:
        if name!='system/controlDict' and rotor.sha(case/name)!=source_hashes[name]:
            raise RuntimeError('An input other than the explicitly declared controls changed')
    manifest['iterations']=3000;manifest['restart_provenance']=restart
    manifest['initial_guess']='Exact saved predecessor2000 U,p,phi, byte-verified; no interpolation, rescaling or boundary modification'
    manifest['input_sha256']={name:rotor.sha(case/name) for name in manifest['input_sha256']}
    (case/'case_manifest.json').write_text(json.dumps(manifest,indent=2,allow_nan=False)+'\n')
    sources=[Path(__file__),Path(rotor.__file__),Path(rotor.base.__file__),rotor.ROOT/'src/archimedefan/foam_io.py']
    for path in sources:
        destination=case/'source_snapshot'/path.relative_to(rotor.ROOT)
        destination.parent.mkdir(parents=True,exist_ok=True);destination.write_bytes(path.read_bytes())
    receipt={'status':'prepared_continuation_not_executed','started_at_utc':datetime.now(timezone.utc).isoformat(),
        'runtime':runtime,'qualification_sha256':rotor.sha(args.qualification_json),'manifest':manifest,
        'source_sha256':{str(path.relative_to(rotor.ROOT)):rotor.sha(path) for path in sources},
        'restart_provenance':restart,'physical_fan_validated':False,'physical_rotor_qualified':False}
    failed=False
    if not args.generate_only:
        try:
            log,receipt['check_mesh']=rotor.run_measured(case,['checkMesh','-allGeometry','-allTopology'],env,min(args.timeout,300.))
            if 'Mesh OK' not in log:
                raise RuntimeError('Unchanged copied actual mesh failed checkMesh')
            log,receipt['solver_execution']=rotor.run_measured(case,['simpleFoam'],env,args.timeout)
            receipt['reduction']=rotor.inspect_case(case,manifest,log)
            receipt['status']=receipt['reduction']['status']
            failed=not receipt['reduction']['criteria_pass']
        except (OSError,ValueError,RuntimeError) as error:
            failed=True;receipt['status']='execution_failed';receipt['error']=str(error)
    receipt['predecessor_files_unchanged']=all(rotor.sha(source/name)==value for name,value in source_hashes.items())
    receipt['preserved_starting_state_unchanged']=all(rotor.sha(preserved/name)==source_hashes['2000/'+name] for name in ('U','p','phi'))
    if not receipt['predecessor_files_unchanged'] or not receipt['preserved_starting_state_unchanged']:
        failed=True;receipt['status']='execution_failed';receipt['error']='Immutable predecessor or retained restart state changed'
    receipt['elapsed_seconds']=time.perf_counter()-started
    (case/'rotor_study.json').write_text(json.dumps(receipt,indent=2,allow_nan=False)+'\n')
    print(json.dumps({'status':receipt['status'],'elapsed_seconds':receipt['elapsed_seconds'],'error':receipt.get('error')}))
    return int(failed)


if __name__=='__main__':
    raise SystemExit(main())
