#!/usr/bin/env python3
"""Continue one hash-pinned original artifact from iteration2000 to3000.

The supplied archive can be either the exact inner rotor-evidence.zip or
the complete original GitHub artifact ZIP. A verified outer archive fixes
the nested inner bytes cryptographically; both hashes are recorded.
"""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import zipfile


def sha(path):
    digest=hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda:stream.read(1024*1024),b''):
            digest.update(chunk)
    return digest.hexdigest()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input-archive',type=Path,required=True)
    parser.add_argument('--expected-archive-sha256',required=True)
    parser.add_argument('--expected-archive-bytes',type=int)
    parser.add_argument('--outer-archive',action='store_true')
    parser.add_argument('--source-artifact-id',type=int,required=True)
    parser.add_argument('--variant',choices=('banded','same_blade_free_tip'),required=True)
    parser.add_argument('--flow-m3-s',type=float,required=True)
    parser.add_argument('--project-directory',type=Path,required=True)
    parser.add_argument('--qualification-json',type=Path,default=Path('results/cfd_toolchain/ci_48209636657/force_qualification.json'))
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();out=args.output.resolve();root=Path(__file__).resolve().parents[1]
    if out.exists():
        parser.error('Require a fresh continuation artifact directory')
    actual=sha(args.input_archive)
    if actual!=args.expected_archive_sha256 or len(actual)!=64:
        raise ValueError('Original artifact ZIP differs from its recorded exact digest')
    if args.expected_archive_bytes is not None and args.input_archive.stat().st_size!=args.expected_archive_bytes:
        raise ValueError('Original artifact ZIP byte count differs from its receipt')
    out.mkdir(parents=True)
    inner=args.input_archive.resolve()
    if args.outer_archive:
        with zipfile.ZipFile(inner) as archive:
            if archive.namelist()!=['rotor-evidence.zip'] or archive.testzip() is not None:
                raise ValueError('Unexpected outer artifact inventory or CRC')
            inner=out/'original-inner.zip'
            with archive.open('rotor-evidence.zip') as source,inner.open('wb') as destination:
                for chunk in iter(lambda:source.read(1024*1024),b''):
                    destination.write(chunk)
    inner_sha=sha(inner)
    extracted=out/'predecessor'
    with zipfile.ZipFile(inner) as archive:
        if archive.testzip() is not None:
            raise ValueError('Original inner artifact ZIP CRC failed')
        for name in archive.namelist():
            path=Path(name)
            if path.is_absolute() or '..' in path.parts:
                raise ValueError('Unsafe original artifact path')
        archive.extractall(extracted)
    source=extracted/'artifacts/rotor/flow'
    manifest=json.loads((source/'case_manifest.json').read_text())
    if manifest['rpm_magnitude']!=10 or manifest['full_housing_delivered_flow_m3_s']!=args.flow_m3_s:
        raise ValueError('Downloaded experiment does not match the selected original flow/speed')
    if bool(manifest['effective_cfd_geometry']['banded'])!=(args.variant=='banded'):
        raise ValueError('Downloaded geometry variant differs from the selected experiment')
    receipt={'status':'preparing_fixed_continuation','source_workflow_run_id':48214225573,
        'source_head_sha':'bfa12a8abd1c626cfc87b31aea2f501fb786861a',
        'source_artifact_id':args.source_artifact_id,'provided_archive_sha256':actual,
        'provided_archive_bytes':args.input_archive.stat().st_size,'provided_archive_is_outer':args.outer_archive,
        'inner_archive_sha256':inner_sha,
        'original_status':json.loads((source/'rotor_study.json').read_text())['status'],
        'variant':args.variant,'full_housing_flow_m3_s':args.flow_m3_s,'rpm_magnitude':10,
        'from_iteration':2000,'to_iteration':3000,'automatic_further_extension':False,
        'original_failure_retained':True,'physical_fan_validated':False,'physical_rotor_qualified':False,
        'commands':[]}
    (out/'ci_execution.json').write_text(json.dumps(receipt,indent=2)+'\n')
    commands=[
        [sys.executable,str(root/'scripts/resume_openfoam_rotor.py'),
         '--source-case',str(source),'--output',str(out/'flow'),
         '--project-directory',str(args.project_directory.resolve()),
         '--qualification-json',str(args.qualification_json.resolve()),'--timeout','1800'],
        [sys.executable,str(root/'scripts/audit_openfoam_rotor_native.py'),
         '--case',str(out/'flow'),'--output',str(out/'native_target'),
         '--project-directory',str(args.project_directory.resolve()),
         '--qualification-json',str(args.qualification_json.resolve()),'--timeout','300']]
    for index,command in enumerate(commands):
        log=out/f'orchestration-{index}.log'
        with log.open('w') as output:
            result=subprocess.run(command,cwd=root,stdout=output,stderr=subprocess.STDOUT)
        receipt['commands'].append({'command':command,'returncode':result.returncode,
                                    'log':log.name,'log_sha256':sha(log)})
        receipt['status']='completed_flow_and_native_wall_protocol' if index==1 and result.returncode==0 else 'incomplete_or_failed'
        (out/'ci_execution.json').write_text(json.dumps(receipt,indent=2)+'\n')
        print(json.dumps({'variant':args.variant,'flow_m3_s':args.flow_m3_s,'step':index,'returncode':result.returncode}),flush=True)
        if result.returncode:
            return result.returncode
    native=json.loads((out/'native_target/native_wall_audit.json').read_text())
    receipt['native_load_change_screen_pass']=native.get('native_loads',{}).get('load_change_screen_pass')
    if receipt['native_load_change_screen_pass'] is not True:
        receipt['status']='native_load_change_criterion_not_met'
    (out/'ci_execution.json').write_text(json.dumps(receipt,indent=2)+'\n')
    return int(receipt['native_load_change_screen_pass'] is not True)


if __name__=='__main__':
    raise SystemExit(main())
