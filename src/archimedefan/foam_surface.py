"""Actual polygon surface geometry and MRF zone ownership, including warped faces.

Area vectors are signed triangle-fan/edge-cross sums. Face centres use the
area-weighted triangle fan about the vertex mean, matching the declared
OpenFOAM polygon discretisation. No planar-face or cell-centroid assumption
is made; native C provides an independent executed face-centre comparison.
"""
from __future__ import annotations
from pathlib import Path
import re
import numpy as np
from .foam_io import _foam_list,_dictionary_block,_labels,_strip_comments


def polygon_geometry(vertices):
    vertices=np.asarray(vertices,dtype=float)
    if vertices.ndim!=2 or vertices.shape[1]!=3 or len(vertices)<3 or not np.all(np.isfinite(vertices)):
        raise ValueError('Require at least three finite polygon vertices')
    anchor=np.mean(vertices,axis=0)
    after=np.roll(vertices,-1,axis=0)
    normals=np.cross(vertices-anchor,after-anchor)
    weights=np.linalg.norm(normals,axis=1)
    if np.sum(weights)<=0:
        raise ValueError('Degenerate polygon')
    area=.5*np.sum(normals,axis=0)
    centre=np.sum(weights[:,None]*(vertices+after+anchor)/3,axis=0)/np.sum(weights)
    return centre,area


def read_wall_geometry(case:Path,patch_names:list[str],*,cell_count:int,zone_name:str='rotorZone') -> dict:
    mesh=Path(case)/'constant/polyMesh'
    point_count,body=_foam_list(mesh/'points')
    points=np.asarray([[float(v) for v in row.split()] for row in re.findall(r'\(([^()]*)\)',body)],dtype=float)
    if points.shape!=(point_count,3) or not np.all(np.isfinite(points)):
        raise ValueError('Invalid executed polyMesh points')
    owner=_labels(mesh/'owner');_,boundary=_foam_list(mesh/'boundary')
    zone=_dictionary_block(_strip_comments((mesh/'cellZones').read_text()),zone_name)
    match=re.search(r'\bcellLabels\s+List<label>\s+(\d+)\s*\((.*?)\)\s*;',zone,re.S)
    if not match:
        raise ValueError('Explicit cell-zone labels are required')
    labels=np.asarray([int(v) for v in match.group(2).split()],dtype=np.int64)
    if len(labels)!=int(match.group(1)) or np.any(labels<0) or np.any(labels>=cell_count) or len(np.unique(labels))!=len(labels):
        raise ValueError('Invalid executed MRF cell-zone membership')
    in_zone=np.zeros(cell_count,dtype=bool);in_zone[labels]=True
    targets={};patches={}
    for name in patch_names:
        block=_dictionary_block(boundary,name)
        count=int(re.search(r'\bnFaces\s+(\d+)\s*;',block).group(1))
        start=int(re.search(r'\bstartFace\s+(\d+)\s*;',block).group(1))
        if start<0 or start+count>len(owner):
            raise ValueError('Boundary face addressing exceeds actual owner list')
        patches[name]={'area_vectors':np.zeros((count,3)),'face_centres':np.zeros((count,3)),
            'owner_labels':owner[start:start+count],'owners_in_rotating_zone':in_zone[owner[start:start+count]],
            'start_face':start,'face_count':count}
        for offset in range(count):
            if start+offset in targets:
                raise ValueError('Requested patches overlap')
            targets[start+offset]=(name,offset)
    face_count,body=_foam_list(mesh/'faces');seen=0;found=0
    for index,match in enumerate(re.finditer(r'(\d+)\s*\(([^()]*)\)',body)):
        seen+=1
        if index not in targets:
            continue
        ids=np.asarray([int(v) for v in match.group(2).split()],dtype=np.int64)
        if len(ids)!=int(match.group(1)) or len(ids)<3 or np.any(ids<0) or np.any(ids>=len(points)):
            raise ValueError('Invalid boundary polygon vertex labels')
        name,offset=targets[index]
        centre,area=polygon_geometry(points[ids])
        patches[name]['face_centres'][offset]=centre;patches[name]['area_vectors'][offset]=area;found+=1
    if seen!=face_count or len(owner)!=face_count or found!=len(targets):
        raise ValueError('Actual face-count/patch reconstruction mismatch')
    return {'patches':patches,'rotating_zone_cells':len(labels),
        'method':'Signed polygon triangle-fan area vectors and area-weighted fan centres; no planarity assumption; actual owner/cellZone addressing'}
