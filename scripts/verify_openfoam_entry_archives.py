#!/usr/bin/env python3
"""Verify every published finite-end ZIP and every archived member hash."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path,PurePosixPath
import zipfile


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,default=Path('results/openfoam_entry'))
    parser.add_argument('--output',type=Path)
    args=parser.parse_args();root=args.root
    evidence=json.loads((root/'finite_end_evidence.json').read_text())
    history=json.loads((root/'development_history.json').read_text())
    sources=[r['raw_archive'] for r in evidence['rows']]+[r['archive'] for r in history['rows']]
    rows=[]
    for source in sources:
        path=root/source['path'];digest=hashlib.sha256(path.read_bytes()).hexdigest()
        if digest!=source['sha256'] or path.stat().st_size!=source['bytes']:
            raise ValueError('Archive digest/size mismatch: '+str(path))
        with zipfile.ZipFile(path) as archive:
            if archive.testzip() is not None:
                raise ValueError('ZIP CRC mismatch: '+str(path))
            expected=json.loads(archive.read('archive_content_sha256.json'))
            if set(archive.namelist())!=set(expected)|{'archive_content_sha256.json'}:
                raise ValueError('Archive members differ from declared inventory')
            for name,value in expected.items():
                member=PurePosixPath(name)
                if member.is_absolute() or '..' in member.parts:
                    raise ValueError('Unsafe archived path')
                if hashlib.sha256(archive.read(name)).hexdigest()!=value:
                    raise ValueError('Member hash mismatch: '+name)
        rows.append({'path':source['path'],'sha256':digest,'bytes':source['bytes'],
                     'member_count':len(expected),'all_member_hashes_pass':True,'crc_pass':True})
    receipt={'status':'all_finite_end_archives_verified','final_study_archives':len(evidence['rows']),
             'development_archives':len(history['rows']),'total_bytes':sum(r['bytes'] for r in rows),'rows':rows,
             'scope':'Integrity and completeness relative to recorded inventories, not numerical or physical validation'}
    if args.output:
        args.output.write_text(json.dumps(receipt,indent=2)+'\n')
    print(json.dumps({k:v for k,v in receipt.items() if k!='rows'}))


if __name__=='__main__':
    main()
