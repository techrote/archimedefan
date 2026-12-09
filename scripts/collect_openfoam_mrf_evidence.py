#!/usr/bin/env python3
"""Collect already executed MRF evidence; never run or modify a solver case."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import zipfile


def main() -> int:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--case-root',type=Path,required=True)
    parser.add_argument('--output',type=Path,default=Path('results/openfoam_mrf'))
    args=parser.parse_args()
    source=args.case_root.resolve()
    summary=json.loads((source/'mrf_verification.json').read_text())
    if summary.get('status')!='executed_verification_pass':
        raise ValueError('This collector requires the completed passing MRF study')
    args.output.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(source/'mrf_verification.json',args.output/'mrf_verification.json')
    archive=args.output/'annular_mrf_evidence.zip'
    hashes={}
    with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=7) as output:
        for path in sorted(source.rglob('*')):
            if not path.is_file() or path.name=='verification_profiles.csv' or '__pycache__' in path.parts:
                continue
            relative=str(path.relative_to(source))
            data=path.read_bytes()
            hashes[relative]=hashlib.sha256(data).hexdigest()
            output.writestr(relative,data)
        output.writestr('archive_content_sha256.json',json.dumps(hashes,indent=2)+'\n')
    receipt={'status':'executed_verification_pass','source_study':str(source),
        'archive':archive.name,'archive_sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),
        'archive_bytes':archive.stat().st_size,'archived_file_count':len(hashes),
        'omitted_derived_duplicate':'verification_profiles.csv can be regenerated from archived actual mesh, fields and source',
        'all_actual_final_fields_and_mesh_retained':True,
        'summary_sha256':hashlib.sha256((args.output/'mrf_verification.json').read_bytes()).hexdigest(),
        'source_sha256':summary['source_sha256'],'not_a_fan_prediction':True,'physical_rotor_qualified':False}
    # Independently usable archives stay below the connector request ceiling.
    receipt['durable_frame_archives']=[]
    for frame in sorted({row['frame_rpm'] for row in summary['rows']}):
        cases={row['case'] for row in summary['rows'] if row['frame_rpm']==frame}
        name=f'annular_mrf_frame{frame:g}_evidence.zip'.replace('-','minus')
        target=args.output/name
        selected={}
        with zipfile.ZipFile(archive) as original,zipfile.ZipFile(target,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=7) as output:
            for relative in original.namelist():
                if relative=='archive_content_sha256.json':
                    continue
                first=Path(relative).parts[0]
                if first.startswith('n') and '_frame' in first and first not in cases:
                    continue
                data=original.read(relative)
                selected[relative]=hashlib.sha256(data).hexdigest()
                output.writestr(relative,data)
            output.writestr('archive_content_sha256.json',json.dumps(selected,indent=2)+'\n')
        receipt['durable_frame_archives'].append({'archive':name,'frame_rpm':frame,
            'sha256':hashlib.sha256(target.read_bytes()).hexdigest(),'bytes':target.stat().st_size,
            'cases':sorted(cases),'complete_case_inputs_mesh_logs_final_fields':True})
    (args.output/'execution_receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
    print(json.dumps(receipt))
    return 0


if __name__=='__main__':
    raise SystemExit(main())
