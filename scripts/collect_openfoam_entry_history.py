#!/usr/bin/env python3
"""Preserve selected earlier boundary/protocol failures and interrupted run."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from collect_openfoam_entry_evidence import archive_case,sha


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--artifact-root',type=Path,default=Path('artifacts'))
    parser.add_argument('--output',type=Path,default=Path('results/openfoam_entry'))
    args=parser.parse_args();root=args.artifact_root.resolve();args.output.mkdir(parents=True,exist_ok=True)
    definitions=[
        ('original_blanket_residual_failure','entry-pilot','L5_G10_rpm0/n8',
         'Original blanket normalized residual stopping failed on a roundoff-only velocity component; preserved before meaningful-component protocol'),
        ('sharp_inlet_coarse_unresolved','entry-protocol-pilots','L5_G10_rpm0/n8',
         'Iteratively settled sharp uniform inlet, unresolved corner and grid sensitivity; excluded from final continuous-wall chamber study'),
        ('sharp_inlet_refined_unresolved','entry-sweep-n16','L5_G10_rpm0/n16',
         'Refined sharp uniform inlet sensitivity; no calibrated entrance coefficient or accepted spatial convergence claim'),
        ('upstream_chamber_30rpm_failure','chamber-pilot','L5_G10_rpm30/n8',
         'Upstream-only 30RPM pilot failed the declared iterative-state and residual audit; not rescued or included in final accepted count'),
        ('interrupted_n32_rotating_source','finite-end-refine-short-rotating-v2','L5_G10_rpm10/n32',
         'Original process interrupted after completed state3100; immutable predecessor of the explicit fresh-directory3100-to6000 restart')]
    receipt={'status':'preserved_development_history','collector_source_sha256':sha(Path(__file__)),
        'scope':'Historical witnesses, separate from the final22 executed chamber cases and their18 iterative/flux acceptances',
        'rows':[],'reports':[]}
    for identifier,study_name,relative,description in definitions:
        study=root/study_name;case=study/relative
        if not case.is_dir():
            raise ValueError('Missing historical source '+str(case))
        entry={'id':identifier,'description':description,'source_case':str(case),
               'archive':archive_case(case,study,args.output,identifier)}
        for name in ('case_manifest.json','convergence_audit.json'):
            if (case/name).exists():
                entry[name[:-5]]=json.loads((case/name).read_text())
        receipt['rows'].append(entry)
    report_names=['entry-pilot','entry-pilot-rotating','entry-protocol-pilots','entry-sweep-n16',
                  'chamber-pilot','finite-end-mapping-pilot','finite-end-mapping-interpolate']
    for name in report_names:
        path=root/name/'entry_study.json'
        if path.exists():
            target=args.output/'development_reports'/(name+'.json');target.parent.mkdir(parents=True,exist_ok=True)
            target.write_bytes(path.read_bytes())
            receipt['reports'].append({'source':str(path),'path':str(target.relative_to(args.output)),
                'sha256':sha(target),'interpretation':'Original unmodified exploratory receipt; does not override final study or independent spatial review'})
    (args.output/'development_history.json').write_text(json.dumps(receipt,indent=2,allow_nan=False)+'\n')
    print(json.dumps({'archived_cases':len(receipt['rows']),'original_reports':len(receipt['reports'])}))


if __name__=='__main__':
    main()
