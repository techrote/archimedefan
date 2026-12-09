"""Independently audit already executed annular OpenFOAM wedge evidence.

This reads files only. It does not run a solver or validate a physical fan.
Centroids/volumes use closed annular-prism formulae, independently of the primary
signed-tetrahedron reducer. Every face flux is assembled using mesh ownership.
Run with --case-root PATH containing openfoam_verification.json and full cases.
"""
from pathlib import Path
from collections import Counter
import argparse
import hashlib
import json
import math
import platform
import re
import sys
import numpy as np

THRESHOLDS = {
    'centroid_max_absolute_difference_from_independent_prism_formula_m': 1e-12,
    'cell_volume_max_relative_difference_from_independent_prism_formula': 1e-9,
    'maximum_relative_cell_area_vector_closure': 1e-12,
    'sum_absolute_cell_flux_imbalances_divided_by_axial_wedge_flow': 1e-8,
    'total_boundary_flux_imbalance_divided_by_axial_wedge_flow': 1e-8,
    'difference_from_reported_axial_error': 1e-10,
    'difference_from_reported_swirl_error': 1e-10,
    'difference_from_reported_flow_error': 1e-10,
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def clean(text):
    return re.sub(r'//[^\n]*', '', re.sub(r'/\*.*?\*/', '', text, flags=re.S))


def list_body(path):
    text = clean(path.read_text())
    text = re.sub(r'FoamFile\s*\{[^}]*\}', '', text, count=1, flags=re.S)
    match = re.fullmatch(r'\s*(\d+)\s*\((.*)\)\s*', text, flags=re.S)
    require(match is not None, f'Cannot parse finite ASCII list: {path}')
    return int(match[1]), match[2]


def block(text, key):
    match = re.search(r'(?<!\w)'+re.escape(key)+r'\s*\{', text)
    require(match is not None, f'Absent dictionary block: {key}')
    depth = 1
    for i in range(match.end(), len(text)):
        depth += (text[i] == '{') - (text[i] == '}')
        if depth == 0:
            return text[match.end():i]
    raise ValueError('unclosed block')


def scalar_value(text, key, count):
    match = re.search(key+r'\s+nonuniform\s+List<scalar>\s+(\d+)\s*\((.*?)\)\s*;', text, re.S)
    if match:
        values = np.array([float(x) for x in match[2].split()])
        require(len(values) == int(match[1]) == count and np.all(np.isfinite(values)), 'Scalar field count/finite-value check failed')
        return values
    match = re.search(key+r'\s+uniform\s+([^;]+);', text)
    require(match is not None, 'Expected uniform or nonuniform scalar field')
    value = float(match[1])
    require(math.isfinite(value), 'Nonfinite uniform scalar')
    return np.full(count, value)


def exact_fields(cfg, radius):
    a, b, r = np.longdouble(cfg['inner_radius_m']), np.longdouble(cfg['outer_radius_m']), radius.astype(np.longdouble)
    mu = np.longdouble(cfg['dynamic_viscosity_pa_s'])
    gradient = np.longdouble(cfg['delta_pressure_pa'])/cfg['length_m']
    wi, wo = np.longdouble(cfg['rpm'])*2*np.longdouble(str(math.pi))/60, np.longdouble(cfg['outer_rpm'])*2*np.longdouble(str(math.pi))/60
    linear = (wo*b*b-wi*a*a)/(b*b-a*a)
    inverse = a*a*b*b*(wi-wo)/(b*b-a*a)
    swirl = linear*r+inverse/r
    axial = gradient/(4*mu)*(b*b-r*r-(b*b-a*a)*np.log(b/r)/np.log(b/a))
    flow = np.longdouble(str(math.pi))*gradient/(8*mu)*(b**4-a**4-(b*b-a*a)**2/np.log(b/a))
    return np.asarray(axial, float), np.asarray(swirl, float), float(flow)


def audit_case(case, summary_row, case_root):
    manifest = json.loads((case/'case_manifest.json').read_text())
    cfg = manifest['config']
    mesh = case/'constant'/'polyMesh'
    n, body = list_body(mesh/'points')
    points = np.array([[float(x) for x in row.split()] for row in re.findall(r'\(([^()]+)\)', body)])
    require(points.shape == (n, 3) and np.all(np.isfinite(points)), 'Point count/finite-value check failed')
    nfaces, body = list_body(mesh/'faces')
    faces = [[int(x) for x in row.split()] for _, row in re.findall(r'(\d+)\s*\(([^()]*)\)', body)]
    require(len(faces) == nfaces, 'Face count differs from header')
    _, body = list_body(mesh/'owner'); owner = np.array([int(x) for x in body.split()])
    ni, body = list_body(mesh/'neighbour'); neighbour = np.array([int(x) for x in body.split()])
    nc = max(owner.max(), neighbour.max())+1
    cell_edges = [Counter() for _ in range(nc)]
    vertices = [set() for _ in range(nc)]
    closure = np.zeros((nc, 3)); area_sum = np.zeros(nc)
    face_area_vectors = []
    for i, face in enumerate(faces):
        polygon = points[face]; shifted = polygon-polygon.mean(axis=0)
        area = .5*np.sum(np.cross(shifted, np.roll(shifted, -1, axis=0)), axis=0)
        face_area_vectors.append(area)
        sides = [(owner[i], 1)] + ([(neighbour[i], -1)] if i < ni else [])
        for c, sign in sides:
            vertices[c].update(face)
            for x, y in zip(face, face[1:]+face[:1]):
                cell_edges[c][tuple(sorted((x, y)))] += 1
            closure[c] += sign*area; area_sum[c] += np.linalg.norm(area)
    require(all(all(count == 2 for count in counts.values()) for counts in cell_edges), 'A cell edge is not used by exactly two faces')
    expected_centres = []; expected_volumes = []
    for ids in vertices:
        p = points[list(ids)]
        radii = np.hypot(p[:, 0], p[:, 1]); lo, hi = radii.min(), radii.max()
        angles = np.arctan2(p[:, 1], p[:, 0]); half = (angles.max()-angles.min())/2; mid = (angles.max()+angles.min())/2
        require(len(ids) == 8 and 0 < lo < hi and half > 0, 'Audit supports finite extruded annular-prism cells')
        require(np.all(np.minimum(abs(radii-lo), abs(radii-hi)) < 1e-12), 'Vertices do not lie on two radial levels')
        require(np.all(np.minimum(abs(angles-angles.min()), abs(angles-angles.max())) < 1e-12), 'Vertices do not lie on two wedge-angle planes')
        radius = (2/3)*math.cos(half)*(hi*hi+hi*lo+lo*lo)/(hi+lo)
        z0, z1 = p[:, 2].min(), p[:, 2].max()
        require(z1 > z0 and np.all(np.minimum(abs(p[:, 2]-z0), abs(p[:, 2]-z1)) < 1e-12), 'Vertices do not lie on two axial levels')
        expected_centres.append([radius*math.cos(mid), radius*math.sin(mid), (z0+z1)/2])
        expected_volumes.append(.5*math.sin(2*half)*(hi-lo)*(hi+lo)*(z1-z0))
    expected_centres = np.array(expected_centres); expected_volumes = np.array(expected_volumes)
    for i, face in enumerate(faces):
        centre = points[face].mean(axis=0)
        for cell, orientation in [(owner[i], 1)] + ([(neighbour[i], -1)] if i < ni else []):
            require(orientation*np.dot(face_area_vectors[i], centre-expected_centres[cell]) > 0,
                    'Face orientation does not point outwards of its cell')
    saved_geometry = np.loadtxt(case/'cell_geometry.csv', delimiter=',', skiprows=1)
    centroid_max_error = np.max(np.abs(saved_geometry[:, :3]-expected_centres))
    volume_max_relative_error = np.max(np.abs(saved_geometry[:, 3]/expected_volumes-1))
    final = case/str(int(summary_row['last_iteration']))
    velocity_text = clean((final/'U').read_text())
    match = re.search(r'internalField\s+nonuniform\s+List<vector>\s+(\d+)\s*\((.*?)\)\s*;', velocity_text, re.S)
    require(match is not None, 'Expected actual nonuniform ASCII velocity field')
    velocity = np.array([[float(x) for x in row.split()] for row in re.findall(r'\(([^()]+)\)', match[2])])
    require(velocity.shape == expected_centres.shape and np.all(np.isfinite(velocity)), 'Velocity shape or finite-value check failed')
    radius = np.hypot(expected_centres[:, 0], expected_centres[:, 1])
    swirl = (expected_centres[:, 0]*velocity[:, 1]-expected_centres[:, 1]*velocity[:, 0])/radius
    axial_exact, swirl_exact, flow_exact = exact_fields(cfg, radius)
    require(np.linalg.norm(axial_exact) > 0 and np.linalg.norm(swirl_exact) > 0 and flow_exact > 0,
            'This audit protocol requires nonzero reference swirl and positive reference axial flow')
    axial_error = np.linalg.norm(velocity[:, 2]-axial_exact)/np.linalg.norm(axial_exact)
    swirl_error = np.linalg.norm(swirl-swirl_exact)/np.linalg.norm(swirl_exact)
    # Reassemble every face flux, including both swirl-direction wedge patches.
    phi_text = clean((final/'phi').read_text())
    require(re.search(r'dimensions\s*\[0\s+3\s+-1\s+0\s+0\s+0\s+0\]', phi_text) is not None,
            'phi dimensions must represent volume flux [0 3 -1 0 0 0 0]')
    flux = np.zeros(nfaces); flux[:ni] = scalar_value(phi_text, 'internalField', ni)
    _, boundary_text = list_body(mesh/'boundary')
    patch_info = {name: (int(re.search(r'nFaces\s+(\d+)', content)[1]), int(re.search(r'startFace\s+(\d+)', content)[1])) for name, content in re.findall(r'(\w+)\s*\{([^{}]*)\}', boundary_text)}
    boundary_values = block(phi_text, 'boundaryField')
    patch_fluxes = {}
    for name, (count, start) in patch_info.items():
        values = scalar_value(block(boundary_values, name), 'value', count)
        flux[start:start+count] = values; patch_fluxes[name] = float(values.sum())
    cell_balance = np.bincount(owner, weights=flux, minlength=nc)-np.bincount(neighbour, weights=flux[:ni], minlength=nc)
    raw_axial = .5*(-patch_fluxes['front']+patch_fluxes['back'])
    full_flow = raw_axial*2*math.pi/math.radians(manifest['wedge_angle_deg'])
    require(patch_fluxes['front'] < 0 < patch_fluxes['back'], 'Axial patch signs do not match the positive forcing')
    input_hash_failures = [name for name, digest in manifest['inputs_sha256'].items() if hashlib.sha256((case/name).read_bytes()).hexdigest() != digest]
    require(not input_hash_failures, 'Generated inputs differ from manifest hashes: '+str(input_hash_failures))
    evidence_files = ['case_manifest.json', 'cell_geometry.csv', 'radial_profile.csv']
    evidence_files += ['constant/polyMesh/'+name for name in ('points', 'faces', 'owner', 'neighbour', 'boundary')]
    evidence_files += [str(final.relative_to(case)/name) for name in ('U', 'p', 'phi')]
    evidence_files += [name for name in ('log.blockMesh', 'log.checkMesh', 'log.simpleFoam', 'log.postProcess') if (case/name).is_file()]
    result = {
        'case': str(case.relative_to(case_root)), 'cells': int(nc),
        'all_cell_edges_used_exactly_twice': True,
        'all_owner_neighbour_face_orientations_outward': True,
        'maximum_relative_cell_area_vector_closure': float(np.max(np.linalg.norm(closure, axis=1)/area_sum)),
        'centroid_max_absolute_difference_from_independent_prism_formula_m': float(centroid_max_error),
        'cell_volume_max_relative_difference_from_independent_prism_formula': float(volume_max_relative_error),
        'raw_patch_volume_fluxes_m3_s': patch_fluxes,
        'sum_absolute_cell_flux_imbalances_divided_by_axial_wedge_flow': float(np.sum(np.abs(cell_balance))/abs(raw_axial)),
        'max_cell_flux_imbalance_divided_by_axial_wedge_flow': float(np.max(np.abs(cell_balance))/abs(raw_axial)),
        'total_boundary_flux_imbalance_divided_by_axial_wedge_flow': float(abs(sum(patch_fluxes.values()))/abs(raw_axial)),
        'flow_m3_s_from_raw_phi': float(full_flow),
        'flow_exact_independent_longdouble_formula_m3_s': flow_exact,
        'flow_relative_error': float(abs(full_flow/flow_exact-1)),
        'axial_relative_discrete_l2_error': float(axial_error),
        'swirl_relative_discrete_l2_error': float(swirl_error),
        'difference_from_reported_axial_error': float(axial_error-summary_row['axial_velocity_relative_l2_error']),
        'difference_from_reported_swirl_error': float(swirl_error-summary_row['azimuthal_velocity_relative_l2_error']),
        'difference_from_reported_flow_error': float(abs(full_flow/flow_exact-1)-summary_row['flow_relative_error']),
        'all_generated_input_hashes_match_manifest': True,
        'field_sha256': {name:hashlib.sha256((final/name).read_bytes()).hexdigest() for name in ('U','p','phi')},
        'evidence_inputs_sha256': {name:sha256(case/name) for name in evidence_files},
    }
    result['audit_gate_failures'] = [key for key, limit in THRESHOLDS.items() if abs(result[key]) > limit]
    result['audit_gates_pass'] = not result['audit_gate_failures']
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--case-root', type=Path, required=True)
    parser.add_argument('--output', type=Path, default=Path('results/independent_review/openfoam_audit.json'))
    args = parser.parse_args()
    case_root = args.case_root.resolve()
    summary_path = case_root/'openfoam_verification.json'
    report = {
        'status': 'audit_incomplete',
        'scope': 'Independent read-only mesh, raw-field and conservation audit; no solver execution or physical rotor validation.',
        'audit_script_sha256': sha256(Path(__file__)),
        'runtime': {'python': platform.python_version(), 'numpy': np.__version__,
                    'platform': platform.platform(), 'longdouble_decimal_precision': int(np.finfo(np.longdouble).precision)},
        'numerical_audit_thresholds': THRESHOLDS,
        'threshold_interpretation': 'Floating-point reconstruction/conservation/reproduction checks only, not physical uncertainty or acceptance limits.',
        'rows': [],
    }
    try:
        summary = json.loads(summary_path.read_text())
        require(summary.get('status') == 'executed_verification_pass', 'Primary record does not report executed verification pass')
        report['primary_summary_sha256'] = sha256(summary_path)
        report['reported_openfoam_version'] = summary.get('openfoam_version')
        fine = []
        for name, case in summary['cases'].items():
            for row in case['rows']:
                audited = audit_case(case_root/name/f"n{row['cells']}", row, case_root)
                report['rows'].append(audited)
            fine.append(audited)
        if summary.get('angle_refinement'):
            # The final angle row is the finest base-case row reused by the
            # primary runner, not a ninth independent solver execution.
            for row in summary['angle_refinement']['rows'][:-1]:
                report['rows'].append(audit_case(case_root/'angle_refinement'/f"degrees_{row['wedge_angle_deg']:.6g}", row, case_root))
        primary_gate = float(summary['numerical_relative_error_gate'])
        fine_pass = all(row[key] < primary_gate for row in fine for key in
                        ('axial_relative_discrete_l2_error', 'swirl_relative_discrete_l2_error', 'flow_relative_error'))
        report['primary_finest_grid_gate'] = {'relative_error_limit': primary_gate, 'independently_reproduced': fine_pass,
                                             'applies_to': 'Finest radial row of each base geometry; not all coarse or wedge-angle cases.'}
        report['status'] = 'independent_audit_pass' if fine_pass and all(r['audit_gates_pass'] for r in report['rows']) else 'independent_audit_fail'
    except (OSError, ValueError, KeyError, IndexError, TypeError) as exc:
        report['status'] = 'audit_execution_failed'
        report['error'] = str(exc)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, allow_nan=False)+'\n', encoding='utf-8')
    print(json.dumps({'status': report['status'], 'audited_cases': len(report['rows']), 'output': str(args.output)}, allow_nan=False))
    return 0 if report['status'] == 'independent_audit_pass' else 1


if __name__ == '__main__':
    sys.exit(main())
