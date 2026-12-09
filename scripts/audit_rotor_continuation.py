#!/usr/bin/env python3
"""Read-only independent review of fixed-budget blade-pilot continuations.

Relocated archive paths are explicit. Raw predecessor and continuation bytes,
original criteria, terminal fields and qualified native replay are all checked.
No solver is called and failed predecessors retain their original status.
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import platform
import re
import numpy as np
from audit_openfoam_evidence import clean, require, sha256
from audit_openfoam_rotor_terminals import audit as audit_terminals
from review_openfoam_rotor_replay import review as audit_replay


def normalize_control(text):
    text = clean(text)
    text = re.sub(r'\b(startFrom|startTime|endTime)\s+[^;]+;', '', text)
    return re.sub(r'\s+', '', text)


def review(root, predecessor_root, qualification, verification, executable):
    case = root/'extracted/artifacts/continuation/flow'
    predecessor = predecessor_root/'extracted/artifacts/rotor/flow'
    receipt = json.loads((root/'download_receipt.json').read_text())
    for name, key in [('outer.zip', 'outer_sha256'), ('rotor-continuation-evidence.zip', 'inner_sha256')]:
        require(sha256(root/name) == receipt[key], 'Downloaded continuation archive digest mismatch')
    ci_path = case.parent/'ci_execution.json'
    ci = json.loads(ci_path.read_text())
    require(sha256(predecessor_root/'outer.zip') == ci['provided_archive_sha256'], 'Predecessor outer archive mismatch')
    require(sha256(predecessor_root/'rotor-evidence.zip') == ci['inner_archive_sha256'], 'Predecessor inner archive mismatch')
    manifest = json.loads((case/'case_manifest.json').read_text())
    old_manifest = json.loads((predecessor/'case_manifest.json').read_text())
    old_study = json.loads((predecessor/'rotor_study.json').read_text())
    study = json.loads((case/'rotor_study.json').read_text())
    provenance = manifest['restart_provenance']
    require(old_study['status'] == ci['original_status'] == provenance['predecessor_status'] == 'executed_criteria_not_met', 'Failed original was relabelled')
    require(study['status'] == 'executed_iterative_criteria_pass', 'Continuation did not pass its original criteria')
    require(manifest['criteria'] == old_manifest['criteria'] == provenance['original_criteria'], 'Criteria changed')
    require(provenance['from_iteration'] == old_manifest['iterations'] == 2000 and provenance['to_iteration'] == manifest['iterations'] == 3000, 'Wrong fixed continuation budget')
    require(provenance['additional_iterations'] == 1000 and not provenance['automatic_further_extension'], 'Wrong extension policy')
    require(normalize_control((predecessor/'system/controlDict').read_text()) == normalize_control((case/'system/controlDict').read_text()), 'Physical controls or output cadence changed')
    for name, expected in [('startFrom','startTime'), ('startTime','2000'), ('endTime','3000')]:
        match = re.search(r'\b'+name+r'\s+([^;]+);', clean((case/'system/controlDict').read_text()))
        require(match is not None and match[1].strip() == expected, 'Continuation start/end control mismatch')
    for name, digest in provenance['predecessor_file_sha256'].items():
        require(sha256(predecessor/name) == digest, 'Immutable predecessor changed: '+name)
        if name.startswith('2000/'):
            require(sha256(case/'predecessor_state'/name) == digest, 'Preserved starting state changed')
        elif name.startswith(('0/', 'constant/')) or name in ('system/fvSchemes', 'system/fvSolution', 'mesh_manifest.json'):
            require(sha256(case/name) == digest, 'Continuation changed model or mesh: '+name)
        elif (case/'predecessor_receipts'/name).is_file():
            require(sha256(case/'predecessor_receipts'/name) == digest, 'Preserved predecessor receipt changed')
    for field in ('U','p','phi'):
        require(sha256(case/'predecessor_state/2000'/field) == sha256(predecessor/'2000'/field), 'Initial state is not exact saved predecessor')
    require(sha256(case/'predecessor_receipts/ci_execution.json') == provenance['predecessor_ci_receipt_sha256'], 'Original CI receipt hash mismatch')
    source_keys = ('source_geometry','effective_cfd_geometry','signed_omega_rad_s','density_kg_m3','dynamic_viscosity_pa_s','full_housing_delivered_flow_m3_s','rotor_wall_patches','inlet_boundary','outlet_boundary','pressure_observable','source_mesh_file_sha256')
    require(all(manifest[key] == old_manifest[key] for key in source_keys), 'Physical metadata differs from original')
    for folder in (case, predecessor):
        solver_receipt = json.loads((folder/'receipt.simpleFoam.json').read_text())
        require(solver_receipt['return_code'] == 0 and not solver_receipt['timed_out'], 'Incomplete solver attempt')
        require(solver_receipt['log_sha256'] == sha256(folder/'log.simpleFoam'), 'Solver log mismatch')
    terminals = audit_terminals(case)
    require(terminals['all_original_iteration_checks_pass'], 'Independent final-field criteria failed')
    native = audit_replay(case.parent/'native_target/native_wall_audit.json', qualification, verification,
                          original_case=case, runtime_executable=executable)
    require(native['selected_saved_iterations'] == [2900,3000], 'Unexpected replay states')
    return {'status':'executed_independent_continuation_audit_pass', 'case':str(case),
            'predecessor_case':str(predecessor), 'predecessor_original_failure_retained':True,
            'predecessor_bytes_unchanged':True, 'exact_starting_state_preserved_outside_purge':True,
            'criteria_model_mesh_unchanged':True, 'original_iterations':2000, 'continuation_final_iteration':3000,
            'additional_iterations':1000, 'automatic_further_extension':False,
            'download_receipt_sha256':sha256(root/'download_receipt.json'), 'ci_receipt_sha256':sha256(ci_path),
            'original_case_manifest_sha256':sha256(predecessor/'case_manifest.json'),
            'continuation_case_manifest_sha256':sha256(case/'case_manifest.json'),
            'terminals':terminals, 'native_replay':native,
            'interpretation':'Positive terminal static pressure and signed shaft input are separate coarse steady-model observables. No spatial qualification, physical validation, closed energy ledger or efficiency claim follows.',
            'spatial_solution_qualified':False, 'physical_fan_validated':False, 'physical_rotor_qualified':False}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--case-roots',type=Path,nargs='+',required=True)
    p.add_argument('--predecessor-roots',type=Path,nargs='+',required=True)
    p.add_argument('--qualification',type=Path,required=True)
    p.add_argument('--saved-field-verification',type=Path,required=True)
    p.add_argument('--runtime-executable',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    if len(a.case_roots)!=len(a.predecessor_roots): p.error('One predecessor root is required per continuation')
    names=('audit_rotor_continuation.py','review_openfoam_rotor_replay.py','audit_openfoam_rotor_terminals.py','audit_openfoam_evidence.py','audit_openfoam_entry_evidence.py')
    result={'data_kind':'executed_independent_blade_continuation_review',
            'runtime':{'python':platform.python_version(),'numpy':np.__version__},
            'source_sha256':{n:sha256(Path(__file__).with_name(n)) for n in names},
            'cases':[review(r.resolve(),o.resolve(),a.qualification.resolve(),a.saved_field_verification.resolve(),a.runtime_executable.resolve()) for r,o in zip(a.case_roots,a.predecessor_roots)]}
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
    print(json.dumps({'reviewed_cases':len(result['cases']),'all_pass':True,'output':str(a.output),'sha256':sha256(a.output)}))


if __name__=='__main__': main()
