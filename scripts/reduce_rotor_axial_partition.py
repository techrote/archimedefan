#!/usr/bin/env python3
"""Read actual internal phi on the rotor's aligned axial plane without solving.

Bins follow the actual mesh's vertex rings. This measures axial passage/gap
throughflow and reversal, not pressure-side tip leakage or reingestion.
Cross-bin faces are retained explicitly and fail the partition gate.
"""
from __future__ import annotations
import argparse
import csv
import json
import math
from pathlib import Path
import re
import sys
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
import run_openfoam_rotor as rotor
from archimedefan.foam_io import _foam_list,_labels,_dictionary_block,_strip_comments,read_internal_scalars
from archimedefan.foam_surface import polygon_geometry


def classify_vertex_ring(radii,bins,tolerance):
    """Classify only a face wholly between one pair of vertex rings."""
    low=float(np.min(radii));high=float(np.max(radii))
    matches=[name for name,a,b in bins if low>=a-tolerance and high<=b+tolerance]
    return matches[0] if len(matches)==1 else None


def inspect_plane(case,folder,manifest,plane_z=0.):
    mesh=case/'constant/polyMesh'
    count,body=_foam_list(mesh/'points')
    points=np.asarray([[float(v) for v in row.split()] for row in re.findall(r'\(([^()]*)\)',body)],dtype=float)
    if points.shape!=(count,3) or not np.all(np.isfinite(points)):
        raise ValueError('Invalid actual polyMesh points')
    owner=_labels(mesh/'owner');neighbour=_labels(mesh/'neighbour')
    dimensions=re.search(r'\bdimensions\s*\[([^\]]+)\]',(folder/'phi').read_text())
    if not dimensions or [float(v) for v in dimensions.group(1).split()]!=[0,3,-1,0,0,0,0]:
        raise ValueError('Expected volumetric phi dimensions [0 3 -1 0 0 0 0]')
    frame_text=_strip_comments((case/'constant/MRFProperties').read_text())
    frame=_dictionary_block(frame_text,'rotorFrame')
    if re.findall(r'\bcellZone\s+(\w+)\s*;',frame_text)!=['rotorZone'] or not re.search(r'\bactive\s+true\s*;',frame):
        raise ValueError('Require the single declared active rotorZone frame')
    for name,expected in [('axis',[0.,0.,1.]),('origin',[0.,0.,0.])]:
        match=re.search(r'\b'+name+r'\s*\(([^()]+)\)\s*;',frame)
        if not match or [float(v) for v in match.group(1).split()]!=expected:
            raise ValueError('Actual MRF '+name+' differs from the declared axial-frame proof')
    omega_match=re.search(r'\bomega\s+([^;]+);',frame)
    if not omega_match or not math.isclose(float(omega_match.group(1)),manifest['signed_omega_rad_s'],rel_tol=1e-14,abs_tol=1e-14):
        raise ValueError('Actual MRF speed differs from the manifest')
    phi=read_internal_scalars(folder/'phi',size=len(neighbour))
    if len(phi)!=len(neighbour) or not np.all(np.isfinite(phi)):
        raise ValueError('Invalid actual internal face flux')
    c=manifest['effective_cfd_geometry'];hub=c['hub_diameter_mm']*.0005
    outer=c['outer_diameter_mm']*.0005;tip=outer-c['band_thickness_mm']*.001
    housing=manifest['housing_radius_m'];omega=manifest['signed_omega_rad_s']
    bins=[('blade_passage',hub,tip),('tip_to_ring_outer',tip,outer),('ring_outer_to_housing',outer,housing)]
    tolerance=1e-10;z_tolerance=1e-11
    face_count,body=_foam_list(mesh/'faces');rows=[];crossing=[];seen=0
    for index,match in enumerate(re.finditer(r'(\d+)\s*\(([^()]*)\)',body)):
        seen+=1
        if index>=len(neighbour):
            continue
        ids=np.fromstring(match.group(2),dtype=np.int64,sep=' ')
        if len(ids)!=int(match.group(1)) or len(ids)<3 or np.any(ids<0) or np.any(ids>=len(points)):
            raise ValueError('Invalid internal polygon vertex labels')
        vertices=points[ids]
        if np.max(np.abs(vertices[:,2]-plane_z))>z_tolerance:
            continue
        centre,sf=polygon_geometry(vertices)
        if sf[2]==0 or np.linalg.norm(sf[:2])>1e-10*abs(sf[2]):
            raise ValueError('Selected face is not an axial plane face')
        radii=np.hypot(vertices[:,0],vertices[:,1])
        region=classify_vertex_ring(radii,bins,tolerance)
        orientation=math.copysign(1.,sf[2]);q=float(phi[index]*orientation)
        frame_velocity=np.array([-omega*centre[1],omega*centre[0],0.])
        frame_flux=float(np.dot(frame_velocity,sf)*orientation)
        row={'face_index':index,'owner_cell':int(owner[index]),'neighbour_cell':int(neighbour[index]),
             'region':region or 'crossing_or_unclassified','vertex_radius_min_m':float(np.min(radii)),
             'vertex_radius_max_m':float(np.max(radii)),'centroid_x_m':float(centre[0]),
             'centroid_y_m':float(centre[1]),'centroid_z_m':float(centre[2]),
             'oriented_axial_area_m2':abs(float(sf[2])),'saved_relative_volume_flux_toward_positive_z_m3_s':q,
             'geometric_frame_flux_toward_positive_z_m3_s':frame_flux}
        rows.append(row)
        if region is None:
            crossing.append(row)
    if seen!=face_count or face_count!=len(owner) or not rows:
        raise ValueError('Actual face count mismatch or no mesh-aligned internal axial plane')
    multiplier=manifest['full_annulus_multiplier'];delivered=manifest['full_housing_delivered_flow_m3_s']
    total=float(sum(row['saved_relative_volume_flux_toward_positive_z_m3_s'] for row in rows)*multiplier)
    frame_l1=float(sum(abs(row['geometric_frame_flux_toward_positive_z_m3_s']) for row in rows)*multiplier)
    regions={}
    for name,a,b in bins:
        selected=[row for row in rows if row['region']==name]
        flux=np.asarray([row['saved_relative_volume_flux_toward_positive_z_m3_s'] for row in selected])*multiplier
        area=sum(row['oriented_axial_area_m2'] for row in selected)*multiplier
        net=float(np.sum(flux));forward=float(np.sum(np.maximum(flux,0.)));reverse=float(np.sum(np.maximum(-flux,0.)))
        regions[name]={'vertex_ring_edges_m':[a,b],'face_count':len(selected),'actual_axial_area_m2':area,
            'net_axial_volume_flux_m3_s':net,'forward_axial_volume_flux_m3_s':forward,
            'reverse_axial_volume_flux_m3_s':reverse,'net_fraction_of_delivered_flow':net/delivered,
            'reverse_fraction_of_absolute_flux':reverse/(forward+reverse) if forward+reverse else None,
            'area_mean_phi_normal_speed_m_s':net/area if area else None}
    outside=sum(regions[name]['net_axial_volume_flux_m3_s'] for name in ('tip_to_ring_outer','ring_outer_to_housing'))
    checks={'total_flow_matches_delivered':abs(total/delivered-1)<=1e-6,
            'absolute_relative_flux_equivalence':frame_l1/delivered<=1e-12,
            'no_silently_assigned_crossing_faces':not crossing,
            'band_solid_region_has_no_faces':not c['banded'] or regions['tip_to_ring_outer']['face_count']==0}
    result={'status':'executed_axial_partition_checks_pass' if all(checks.values()) else 'executed_axial_partition_checks_failed',
        'checks':checks,'plane_z_m':plane_z,'selected_internal_faces':len(rows),'radial_bins':regions,
        'full_annulus_multiplier':multiplier,'total_axial_volume_flux_m3_s':total,
        'declared_delivered_flow_m3_s':delivered,'relative_total_flow_difference':total/delivered-1,
        'frame_flux_l1_over_delivered_flow':frame_l1/delivered,
        'actual_frame_and_flux_dimension_checks':{'axis':[0,0,1],'origin':[0,0,0],
            'single_active_cell_zone':'rotorZone','omega_rad_s':float(omega_match.group(1)),
            'phi_dimensions':[0,3,-1,0,0,0,0]},
        'outer_of_blade_tip_net_flow_fraction':outside/delivered,'crossing_or_unclassified_faces':crossing,
        'classification':'Actual face topology between vertex rings; polygonal face area and phi retained without circular-area rescaling',
        'frame_proof':'Selected faces are normal to z; Omega cross Cf has zero z component. The actual geometric frame-flux sum is audited, so saved relative phi equals inertial axial flux here',
        'sign':'Positive toward+z; reverse axial flux is separately accumulated before spatial summation',
        'not_identified':['Pressure-side-to-suction-side tip leakage','Blade-region reingestion','Complete energy or angular-momentum budget'],
        'spatial_solution_qualified':False,'physical_fan_validated':False,'physical_rotor_qualified':False}
    return result,rows


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--case',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--flow-reduction-json',type=Path)
    parser.add_argument('--plane-z',type=float,default=0.)
    args=parser.parse_args();case=args.case.resolve();out=args.output.resolve()
    if out.exists() or out.is_relative_to(case) or not math.isfinite(args.plane_z):
        parser.error('Require a finite plane and a fresh output directory outside the immutable case')
    manifest=json.loads((case/'case_manifest.json').read_text());folder=rotor.base.latest_time(case)
    reduction_path=args.flow_reduction_json or case/'flow_reduction.json'
    reduction=json.loads(reduction_path.read_text())
    if rotor.sha(case/'case_manifest.json')!=reduction['case_manifest_sha256']:
        raise ValueError('Reduction belongs to a different original case')
    for name,value in reduction['field_sha256'].items():
        if rotor.sha(case/name)!=value:
            raise ValueError('Fields differ from the exact original reduction')
    names=['case_manifest.json','mesh_manifest.json',folder.name+'/phi']
    names+=list(manifest['input_sha256'])
    names+=['constant/polyMesh/'+name for name in ('points','faces','owner','neighbour')]
    hashes={name:rotor.sha(case/name) for name in names}
    for name,value in manifest['input_sha256'].items():
        if hashes[name]!=value:
            raise ValueError('Original solver input differs from its recorded hash')
    for name in ('points','faces','owner','neighbour'):
        if hashes['constant/polyMesh/'+name]!=manifest['source_mesh_file_sha256'][name]:
            raise ValueError('Actual mesh differs from its original declared hashes')
    result,rows=inspect_plane(case,folder,manifest,args.plane_z)
    result.update({'model':'actual_rotor_axial_plane_flux_partition_v1','iteration':float(folder.name),
        'original_case':str(case),'original_flow_criteria_pass':reduction['criteria_pass'],
        'flow_reduction_sha256':rotor.sha(reduction_path),'source_sha256':rotor.sha(Path(__file__)),
        'polygon_helper_sha256':rotor.sha(rotor.ROOT/'src/archimedefan/foam_surface.py'),'original_file_sha256':hashes,
        'flow_solver_rerun':False,'original_files_unchanged':all(rotor.sha(case/name)==value for name,value in hashes.items())})
    out.mkdir(parents=True)
    (out/'axial_partition.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
    with (out/'actual_plane_faces.csv').open('w',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    print(json.dumps({'status':result['status'],'outer_of_blade_tip_net_flow_fraction':result['outer_of_blade_tip_net_flow_fraction'],
                      'relative_total_flow_difference':result['relative_total_flow_difference'],'crossing_faces':len(result['crossing_or_unclassified_faces'])}))
    return int(not all(result['checks'].values()) or not result['original_files_unchanged'])


if __name__=='__main__':
    raise SystemExit(main())
