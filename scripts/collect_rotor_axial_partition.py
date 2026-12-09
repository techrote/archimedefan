#!/usr/bin/env python3
"""Collect the four exact read-only axial-plane receipts, retaining all bins."""
from __future__ import annotations
import argparse
import csv
import hashlib
import json
from pathlib import Path


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,default=Path('results/openfoam_rotor/axial_partition'))
    args=parser.parse_args();rows=[]
    for name in ('banded_q0006','free_q0006','banded_q0001','free_q0001'):
        path=args.root/name/'axial_partition.json';raw=path.read_bytes();record=json.loads(raw)
        if record['status']!='executed_axial_partition_checks_pass' or not record['original_flow_criteria_pass'] or not record['original_files_unchanged']:
            raise ValueError('Require accepted unchanged original fields and passing partition checks')
        bins=record['radial_bins'];outside=[bins[key] for key in ('tip_to_ring_outer','ring_outer_to_housing')]
        faces=args.root/name/'actual_plane_faces.csv'
        row={'case':name,'delivered_flow_m3_s':record['declared_delivered_flow_m3_s'],
             'outside_tip_net_m3_s':sum(b['net_axial_volume_flux_m3_s'] for b in outside),
             'outside_tip_forward_m3_s':sum(b['forward_axial_volume_flux_m3_s'] for b in outside),
             'outside_tip_reverse_m3_s':sum(b['reverse_axial_volume_flux_m3_s'] for b in outside),
             'outside_tip_net_fraction':record['outer_of_blade_tip_net_flow_fraction'],
             'total_flow_relative_difference':record['relative_total_flow_difference'],
             'frame_flux_l1_over_delivered_flow':record['frame_flux_l1_over_delivered_flow'],
             'receipt_sha256':hashlib.sha256(raw).hexdigest(),
             'actual_plane_faces_sha256':hashlib.sha256(faces.read_bytes()).hexdigest(),
             'radial_bins':bins}
        rows.append(row)
    data={'scope':'Actual axial throughflow and reversal on the z=0 vertex-ring mesh plane; no tip-leakage or reingestion identification',
          'collector_source_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
          'radial_bin_definition':'Actual face vertices between rings at 20, 78, 80 and 81 mm, with unmodified polygonal areas; not exact circular clipping',
          'physical_fan_validated':False,'spatial_solution_qualified':False,'rows':rows}
    (args.root/'summary.json').write_text(json.dumps(data,indent=2,allow_nan=False)+'\n')
    columns=[k for k in rows[0] if k!='radial_bins']
    with (args.root/'summary.csv').open('w',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=columns);writer.writeheader()
        for row in rows:writer.writerow({key:row[key] for key in columns})
    print(json.dumps({'accepted_partition_receipts':len(rows),'all_checks_pass':True}))


if __name__=='__main__':
    main()
