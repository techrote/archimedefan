#!/usr/bin/env python3
"""Run an unchanged rotor protocol from a declared periodic nearest-cell guess.

The initial guess uses actual native OpenFOAM cell centres and rotates both
coordinates and absolute velocity across periodic images. It is deliberately
not a conservative transfer and does not establish grid convergence. Target
boundary fields are retained byte-for-byte; all final acceptance gates are
the same as the independently started rotor protocol.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

import numpy as np
from scipy.spatial import cKDTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_openfoam_rotor as rotor
from archimedefan.foam_io import read_internal_scalars, read_patch_geometry


def rotate_z(values, angle):
    """Rotate Cartesian coordinates or absolute vectors through signed angle."""
    values = np.asarray(values, dtype=float)
    c, s = math.cos(angle), math.sin(angle)
    answer = values.copy()
    answer[:, 0] = c * values[:, 0] - s * values[:, 1]
    answer[:, 1] = s * values[:, 0] + c * values[:, 1]
    return answer


def periodic_nearest_guess(source_c, source_u, source_p, target_c, angle_deg):
    source_c = np.asarray(source_c, dtype=float)
    source_u = np.asarray(source_u, dtype=float)
    source_p = np.asarray(source_p, dtype=float)
    target_c = np.asarray(target_c, dtype=float)
    if source_c.ndim != 2 or source_c.shape[1] != 3 or source_u.shape != source_c.shape:
        raise ValueError('Source coordinates and velocity must have matching Nx3 shapes')
    if source_p.shape != (len(source_c),) or target_c.ndim != 2 or target_c.shape[1] != 3:
        raise ValueError('Source pressure or target coordinate shape is invalid')
    if not len(source_c) or not len(target_c) or not 0 < angle_deg <= 180:
        raise ValueError('Empty source/target or unsupported sector angle')
    if not all(np.all(np.isfinite(v)) for v in (source_c, source_u, source_p, target_c)):
        raise ValueError('Initial-guess fields and coordinates must be finite')
    angles = np.radians(np.array([-angle_deg, 0., angle_deg]))
    images = np.concatenate([rotate_z(source_c, angle) for angle in angles])
    tree = cKDTree(images)
    velocity = np.empty_like(target_c)
    pressure = np.empty(len(target_c))
    distances = np.empty(len(target_c))
    selected_images = np.zeros(3, dtype=int)
    for start in range(0, len(target_c), 50000):
        stop = min(start + 50000, len(target_c))
        distance, index = tree.query(target_c[start:stop], workers=1)
        image_index, cell_index = np.divmod(index, len(source_c))
        selected_images += np.bincount(image_index, minlength=3)
        values = source_u[cell_index].copy()
        for image in range(3):
            selected = image_index == image
            if np.any(selected):
                values[selected] = rotate_z(values[selected], angles[image])
        velocity[start:stop] = values
        pressure[start:stop] = source_p[cell_index]
        distances[start:stop] = distance
    return velocity, pressure, {
        'method': 'Nearest actual source cell among -sector, identity and +sector rotational images',
        'absolute_velocity_rotates_with_coordinates': True,
        'conservative_transfer': False,
        'interpretation': 'Initial guess only; independent target equations, pressure correction and unchanged final gates must converge',
        'periodic_image_angles_deg': [-angle_deg, 0., angle_deg],
        'selected_image_counts': selected_images.tolist(),
        'source_cells': len(source_c), 'target_cells': len(target_c),
        'nearest_distance_quantiles_m': dict(zip(('minimum', 'median', 'p95', 'p99', 'maximum'),
            map(float, np.quantile(distances, [0., .5, .95, .99, 1.])))),
    }


def replace_internal_field(path, values, vector):
    """Change only internalField, preserving the original boundary bytes."""
    original = Path(path).read_text()
    pattern = r'\binternalField\s+(?:uniform\s+[^;]+|nonuniform\s+List<(?:vector|scalar)>\s+\d+\s*\([\s\S]*?\))\s*;'
    matches = list(re.finditer(pattern, original))
    if len(matches) != 1:
        raise ValueError('Expected exactly one explicit internal field')
    match = matches[0]
    values = np.asarray(values, dtype=float)
    if not np.all(np.isfinite(values)) or (vector and (values.ndim != 2 or values.shape[1] != 3)) or (not vector and values.ndim != 1):
        raise ValueError('Invalid replacement field')
    suffix = original[match.end():]
    with Path(path).open('w') as stream:
        stream.write(original[:match.start()])
        stream.write('internalField nonuniform List<' + ('vector' if vector else 'scalar') + '>\n')
        stream.write(str(len(values)) + '\n(\n')
        for value in values:
            stream.write(('(%.16g %.16g %.16g)\n' % tuple(value)) if vector else '%.16g\n' % value)
        stream.write(');')
        stream.write(suffix)
    rewritten = Path(path).read_text()
    if rewritten[re.search(pattern, rewritten).end():] != suffix:
        raise RuntimeError('Target boundary text changed during initialisation')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mesh-case', type=Path, required=True)
    parser.add_argument('--source-case', type=Path, required=True)
    parser.add_argument('--source-native-audit', type=Path, required=True,
                        help='Directory containing native_wall_audit.json and postprocess_case')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--project-directory', type=Path, required=True)
    parser.add_argument('--qualification-json', type=Path, required=True)
    parser.add_argument('--iterations', type=int, default=600)
    parser.add_argument('--timeout', type=float, default=2400.)
    parser.add_argument('--generate-only', action='store_true',
                        help='Execute geometry postprocessing and prepare mapped guess, without solving flow')
    parser.add_argument('--allow-coarse-preparation-check', action='store_true',
                        help='Only with --generate-only: exercise preparation on a preserved coarse mesh; no spatial qualification')
    args = parser.parse_args()
    if not math.isfinite(args.timeout) or not 10 <= args.timeout <= 14400:
        parser.error('Timeout must be finite in 10..14400 seconds')
    if args.allow_coarse_preparation_check and not args.generate_only:
        parser.error('A coarse preparation check cannot execute a refinement flow solve')
    started = time.perf_counter()
    source, native, case = args.source_case.resolve(), args.source_native_audit.resolve(), args.output.resolve()
    if case.exists() or case.is_relative_to(source) or case.is_relative_to(native):
        parser.error('Use a fresh output directory outside the immutable source evidence')
    audit = json.loads((native / 'native_wall_audit.json').read_text())
    if audit.get('status') != 'executed_native_wall_audit_pass' or not audit.get('original_flow_criteria_pass'):
        raise ValueError('Source requires passing flow and native wall/geometry audits')
    qualification = json.loads(args.qualification_json.read_text())
    if qualification.get('status') != 'executed_qualification_pass':
        raise ValueError('Native runtime requires the completed exact qualification')
    env = rotor.base.source_openfoam_environment(args.project_directory.resolve() / 'etc/bashrc')
    executable = Path(shutil.which('simpleFoam', path=env['PATH'])).resolve()
    postprocess = Path(shutil.which('postProcess', path=env['PATH'])).resolve()
    library = executable.parent.parent / 'lib'
    runtime = {'simpleFoam_sha256': rotor.sha(executable), 'postProcess_sha256': rotor.sha(postprocess),
        'libOpenFOAM_sha256': rotor.sha(library / 'libOpenFOAM.so'),
        'libforces_sha256': rotor.sha(library / 'libforces.so')}
    for key in ('simpleFoam_sha256', 'libOpenFOAM_sha256', 'libforces_sha256'):
        if runtime[key] != qualification['runtime'][key] or runtime[key] != audit['runtime'][key]:
            raise ValueError('Target native runtime differs from the passing exact/source qualifications')
    source_manifest = json.loads((source / 'case_manifest.json').read_text())
    if rotor.sha(source / 'case_manifest.json') != audit['original_file_sha256']['case_manifest.json']:
        raise ValueError('Source case differs from the audited physical experiment')
    final = rotor.base.latest_time(source)
    source_centres = native / 'postprocess_case' / final.name / 'C'
    if rotor.sha(source_centres) != audit['geometry']['C_sha256']:
        raise ValueError('Source actual native cell centres differ from the audited values')
    for name in ('U', 'p', 'phi'):
        if rotor.sha(final / name) != audit['original_file_sha256'][final.name + '/' + name]:
            raise ValueError('Source final fields differ from the audited state')
    target_mesh = json.loads((args.mesh_case / 'mesh_manifest.json').read_text())
    if target_mesh['plan']['effective_config'] != source_manifest['effective_cfd_geometry']:
        raise ValueError('Grid study requires identical effective physical geometry')
    manifest = rotor.write_case(args.mesh_case.resolve(), case,
        rpm=source_manifest['rpm_magnitude'], flow=source_manifest['full_housing_delivered_flow_m3_s'],
        iterations=args.iterations, density=source_manifest['density_kg_m3'],
        viscosity=source_manifest['dynamic_viscosity_pa_s'],
        allow_coarse=args.allow_coarse_preparation_check, forces=True)
    receipt = {'status': 'preparing_native_periodic_initial_guess',
        'started_at_utc': datetime.now(timezone.utc).isoformat(), 'runtime': runtime,
        'source_case': str(source), 'source_native_audit': str(native),
        'source_native_audit_sha256': rotor.sha(native / 'native_wall_audit.json'),
        'qualification_sha256': rotor.sha(args.qualification_json),
        'source_fields_sha256': {name: rotor.sha(final / name) for name in ('U', 'p', 'phi')},
        'source_native_C_sha256': rotor.sha(source_centres),
        'initializer_source_sha256': rotor.sha(Path(__file__)),
        'physical_fan_validated': False, 'physical_rotor_qualified': False,
        'spatial_convergence_established': False, 'unchanged_acceptance_criteria': rotor.CRITERIA}
    failed = False
    try:
        for name in ('constant/transportProperties', 'constant/turbulenceProperties',
                     'constant/MRFProperties', 'system/fvSchemes', 'system/fvSolution'):
            if rotor.sha(source / name) != rotor.sha(case / name):
                raise ValueError('Target physical or numerical scheme dictionary differs from source')
        for patch in ('inlet', 'outlet'):
            old = read_patch_geometry(source, patch)['centres'][:, 2]
            new = read_patch_geometry(case, patch)['centres'][:, 2]
            if max(np.ptp(old), np.ptp(new), abs(float(np.mean(old) - np.mean(new)))) > 1e-11:
                raise ValueError('Refinement source and target use different terminal planes')
        log, receipt['check_mesh'] = rotor.run_measured(case, ['checkMesh', '-allGeometry', '-allTopology'], env, min(args.timeout, 300.))
        if 'Mesh OK' not in log:
            raise RuntimeError('Target actual mesh check failed')
        logfile = case / 'log.native_initial_centres'
        command = [str(postprocess), '-case', str(case), '-func', 'writeCellCentres', '-time', '0']
        with logfile.open('w') as output:
            process = subprocess.run(command, env=env, stdout=output, stderr=subprocess.STDOUT, timeout=min(args.timeout, 300.))
        if process.returncode:
            raise RuntimeError('Native target cell-centre output failed')
        target_c = rotor.base.read_vector_field(case / '0/C')
        if len(target_c) != manifest['mesh_cells']:
            raise ValueError('Native target centres do not match the actual mesh')
        source_c = rotor.base.read_vector_field(source_centres)
        source_u = rotor.base.read_vector_field(final / 'U')
        source_p = read_internal_scalars(final / 'p', size=len(source_c))
        u, p, mapping = periodic_nearest_guess(source_c, source_u, source_p, target_c, manifest['sector_angle_deg'])
        replace_internal_field(case / '0/U', u, True)
        replace_internal_field(case / '0/p', p, False)
        mapping['target_C_sha256'] = rotor.sha(case / '0/C')
        mapping['source_C_sha256'] = rotor.sha(source_centres)
        mapping['boundary_values_retained_byte_for_byte'] = True
        mapping['phi_not_mapped'] = True
        manifest['initial_guess'] = mapping
        manifest['initial_guess_source_case_manifest_sha256'] = rotor.sha(source / 'case_manifest.json')
        manifest['initial_guess_source_native_audit_sha256'] = rotor.sha(native / 'native_wall_audit.json')
        manifest['input_sha256'] = {name: rotor.sha(case / name) for name in manifest['input_sha256']}
        (case / 'case_manifest.json').write_text(json.dumps(manifest, indent=2, allow_nan=False) + '\n')
        receipt['mapping'] = mapping
        sources = [Path(__file__), Path(rotor.__file__), Path(rotor.base.__file__),
                   rotor.ROOT / 'src/archimedefan/foam_io.py']
        for path in sources:
            target = case / 'source_snapshot' / path.relative_to(rotor.ROOT)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(path.read_bytes())
        receipt['source_sha256'] = {str(path.relative_to(rotor.ROOT)): rotor.sha(path) for path in sources}
        receipt['manifest'] = manifest
        receipt['status'] = 'prepared_initial_guess_no_flow_solve'
        if not args.generate_only:
            log, receipt['solver_execution'] = rotor.run_measured(case, ['simpleFoam'], env, args.timeout)
            receipt['reduction'] = rotor.inspect_case(case, manifest, log)
            receipt['status'] = receipt['reduction']['status']
            failed = not receipt['reduction']['criteria_pass']
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as error:
        failed = True
        receipt['status'] = 'execution_failed'
        receipt['error'] = str(error)
    receipt['elapsed_seconds'] = time.perf_counter() - started
    (case / 'rotor_study.json').write_text(json.dumps(receipt, indent=2, allow_nan=False) + '\n')
    print(json.dumps({'status': receipt['status'], 'elapsed_seconds': receipt['elapsed_seconds'], 'error': receipt.get('error')}))
    return int(failed)


if __name__ == '__main__':
    raise SystemExit(main())
