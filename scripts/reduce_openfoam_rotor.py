#!/usr/bin/env python3
"""Re-reduce an immutable executed rotor case into a fresh evidence directory."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import run_openfoam_rotor as runner


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--case',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();case=args.case.resolve();output=args.output.resolve()
    if output.exists() or output.is_relative_to(case):
        parser.error('Require a fresh output directory outside the immutable case')
    manifest=json.loads((case/'case_manifest.json').read_text())
    paths=list(manifest['input_sha256'])+['case_manifest.json','mesh_manifest.json','log.simpleFoam']
    paths += ['constant/polyMesh/'+name for name in manifest['source_mesh_file_sha256']]
    before={name:runner.sha(case/name) for name in paths}
    for name,value in manifest['input_sha256'].items():
        if before[name]!=value:
            raise ValueError('Recorded original solver input changed')
    for name,value in manifest['source_mesh_file_sha256'].items():
        if before['constant/polyMesh/'+name]!=value:
            raise ValueError('Recorded actual mesh changed')
    output.mkdir(parents=True)
    receipt={'status':'reducing','source_case':str(case),'flow_solver_rerun':False,
        'original_input_sha256':before,'wrapper_source_sha256':runner.sha(Path(__file__))}
    failed=False
    try:
        reduction=runner.inspect_case(case,manifest,(case/'log.simpleFoam').read_text(),write_reduction=False)
        (output/'flow_reduction.json').write_text(json.dumps(reduction,indent=2,allow_nan=False)+'\n')
        receipt['status']=reduction['status'];receipt['reduction_sha256']=runner.sha(output/'flow_reduction.json')
        failed=not reduction['criteria_pass']
    except (OSError,ValueError,RuntimeError) as error:
        failed=True;receipt['status']='reduction_failed';receipt['error']=str(error)
    receipt['original_inputs_unchanged']=all(runner.sha(case/name)==value for name,value in before.items())
    if not receipt['original_inputs_unchanged']:
        failed=True;receipt['status']='reduction_failed';receipt['error']='Original inputs changed'
    (output/'reduction_receipt.json').write_text(json.dumps(receipt,indent=2,allow_nan=False)+'\n')
    print(json.dumps({'status':receipt['status'],'original_inputs_unchanged':receipt['original_inputs_unchanged'],'error':receipt.get('error')}))
    return int(failed)


if __name__=='__main__':
    raise SystemExit(main())
