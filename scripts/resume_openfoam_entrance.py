#!/usr/bin/env python3
"""Fork and resume an interrupted entry case without changing its old evidence."""
from __future__ import annotations
import argparse
from dataclasses import asdict
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import platform
import re
import shutil
import sys
import time
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
import run_openfoam_entrance as entry
from archimedefan.annular_gap import AnnularGapConfig
from archimedefan.foam_io import read_polymesh_geometry,read_internal_scalars,mesh_flux_balance


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-case',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--iterations',type=int,required=True)
    parser.add_argument('--timeout',type=int,default=1200)
    args=parser.parse_args()
    source=args.source_case.resolve(); target=args.output.resolve()
    if target.exists() or not 200<=args.iterations<=20000 or args.iterations%100:
        parser.error('Require a fresh destination and total iteration count multiple of100 in200..20000')
    manifest=json.loads((source/'case_manifest.json').read_text())
    c=AnnularGapConfig(**manifest['config'])
    latest=entry.base.latest_time(source)
    if float(latest.name)>=args.iterations:
        parser.error('Resume target must exceed the latest completed saved state')
    geometry=read_polymesh_geometry(source)
    u=entry.base.read_vector_field(latest/'U')
    p=read_internal_scalars(latest/'p',size=len(u))
    if u.shape!=geometry['centres'].shape or not np.all(np.isfinite(u)) or not np.all(np.isfinite(p)):
        raise ValueError('Source saved state is incomplete or incompatible with actual mesh')
    balance=mesh_flux_balance(source,latest)
    if balance['sum_abs_cell_flux_imbalance_over_axial_flux']>1e-6:
        raise ValueError('Source saved state does not pass the existing cellwise flux criterion')
    for name,expected in manifest['inputs_sha256'].items():
        if sha(source/name)!=expected:
            raise ValueError('Original input hashes changed before restart')
    target.mkdir(parents=True)
    for name in ('0','constant','system'):
        shutil.copytree(source/name,target/name)
    shutil.copytree(latest,target/latest.name)
    shutil.copyfile(source/'log.simpleFoam',target/'log.interrupted.simpleFoam')
    if (source/'log.checkMesh').exists():
        shutil.copyfile(source/'log.checkMesh',target/'log.checkMesh')
    control=target/'system/controlDict'
    text=control.read_text()
    text,count=re.subn(r'\bstartFrom\s+\w+\s*;','startFrom latestTime;',text)
    if count!=1:
        raise ValueError('Ambiguous startFrom setting')
    text,count=re.subn(r'\bendTime\s+[0-9.eE+\-]+\s*;',f'endTime {args.iterations};',text)
    if count!=1:
        raise ValueError('Ambiguous final iteration setting')
    control.write_text(text)
    manifest['restart_provenance']={'method':'Copy the last complete saved state into a fresh case; unchanged physical inputs and mesh; startFrom latestTime',
        'source_case':str(source),'source_iteration':float(latest.name),'total_target_iteration':args.iterations,
        'source_manifest_sha256':sha(source/'case_manifest.json'),
        'source_control_dict_sha256':sha(source/'system/controlDict'),
        'source_interrupted_log_sha256':sha(source/'log.simpleFoam'),
        'source_field_sha256':{name:sha(latest/name) for name in ('U','p','phi')},
        'source_saved_state_cell_flux_audit':balance,
        'prior_case_modified':False,'prior_interruption_is_not_a_completed_solver_result':True}
    manifest['inputs_sha256']={name:sha(target/name) for name in manifest['inputs_sha256']}
    (target/'case_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    sources=[Path(__file__),Path(entry.__file__),Path(entry.base.__file__),entry.ROOT/'src/archimedefan/foam_io.py',entry.ROOT/'src/archimedefan/annular_gap.py']
    for source_file in sources:
        saved=target/'source_snapshot'/source_file.relative_to(entry.ROOT)
        saved.parent.mkdir(parents=True,exist_ok=True);saved.write_bytes(source_file.read_bytes())
    receipt={'status':'executing_restart','started_at_utc':datetime.now(timezone.utc).isoformat(),
        'source_sha256':{str(path.relative_to(entry.ROOT)):sha(path) for path in sources},
        'runtime':{'python':platform.python_version(),'numpy':np.__version__},
        'restart_provenance':manifest['restart_provenance'],'physical_leakage_prediction_validated':False,'physical_rotor_qualification':False}
    started=time.perf_counter(); failed=False
    try:
        env=entry.base.openfoam_environment()
        receipt['runtime']['openfoam_version']=env.get('WM_PROJECT_VERSION')
        log=entry.base.run_command(target,['simpleFoam'],env,timeout=args.timeout)
        if float(entry.base.latest_time(target).name)!=args.iterations:
            raise RuntimeError('Declared final iteration was not reached')
        convergence=entry.convergence_audit(target,c,log)
        row=entry.inspect_entry(target,c,geometry,manifest['wedge_angle_deg'])
        row['convergence_audit']=convergence
        row['input_manifest_sha256']=sha(target/'case_manifest.json')
        receipt['row']=row
        receipt['status']='executed_conditional_entry_study'
    except (OSError,ValueError,RuntimeError,entry.base.subprocess.TimeoutExpired) as error:
        failed=True;receipt['status']='execution_failed';receipt['error']=str(error)
    receipt['elapsed_restart_seconds']=time.perf_counter()-started
    (target/'restart_study.json').write_text(json.dumps(receipt,indent=2,allow_nan=False)+'\n')
    print(json.dumps({'status':receipt['status'],'elapsed_restart_seconds':receipt['elapsed_restart_seconds'],'error':receipt.get('error')}),flush=True)
    return int(failed)


if __name__=='__main__':
    raise SystemExit(main())
