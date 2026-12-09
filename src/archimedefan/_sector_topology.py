"""Conformal cross-section connectivity for the periodic-sector fluid mesher.

The annular structured grid is joined to a graded triangular core. Angular
coarsening towards the axis avoids a large number of needle-shaped prisms.
No physical solid or artificial shaft is introduced by this grid topology.
"""
from __future__ import annotations
import numpy as np


def core_angular_counts(resolution):
    r=resolution;nt=2*r.passage_each_side+r.blade_azimuth
    divisors=[n for n in range(1,nt+1) if nt%n==0]
    counts=[0];previous=1
    for i in range(1,r.core_radial+1):
        if i<r.core_radial:
            target=max(3.,nt*(i/r.core_radial)**2)
            count=max(n for n in divisors if n<=target and n%previous==0)
        else:count=nt
        counts.append(count);previous=count
    return counts


def cross_section(radial, resolution):
    r=resolution;nt=2*r.passage_each_side+r.blade_azimuth
    core=r.core_radial;nr=len(radial)-1
    rings=[];vertices=[];counts=core_angular_counts(r)+[nt]*(nr-core)
    for i,radius in enumerate(radial):
        if i==0:
            rings.append([len(vertices)]);vertices.append((0.,0.,i));continue
        count=counts[i];ids=[]
        for j in range(count+1):
            ids.append(len(vertices));vertices.append((radius,j/count,i))
        rings.append(ids)
    polygons=[];tags=[]
    def put(v,tag):
        polygons.append(v+[v[0]] if len(v)==3 else v);tags.append(tag)
    for j in range(counts[1]):put([rings[0][0],rings[1][j],rings[1][j+1]],"core")
    for i in range(1,core):
        inner,outer=rings[i],rings[i+1];ni,no=counts[i],counts[i+1]
        a=b=0
        while a<ni or b<no:
            ai=(a+1)*no if a<ni else nt*nt*2
            bi=(b+1)*ni if b<no else nt*nt*2
            if ai==bi:
                put([inner[a],outer[b],outer[b+1],inner[a+1]],"core");a+=1;b+=1
            elif bi<ai:
                put([inner[a],outer[b],outer[b+1]],"core");b+=1
            else:
                put([inner[a],outer[b],inner[a+1]],"core");a+=1
    for i in range(core,nr):
        for j in range(nt):
            tag="passage"
            if i<core+r.blade_radial and r.passage_each_side<=j<r.passage_each_side+r.blade_azimuth:tag="blade"
            elif core+r.blade_radial<=i<core+r.blade_radial+r.band_radial:tag="band"
            elif i>=core+r.blade_radial+r.band_radial:tag="gap"
            put([rings[i][j],rings[i+1][j],rings[i+1][j+1],rings[i][j+1]],tag)
    vertices=np.array(vertices,float);polygons=np.array(polygons,np.int32);tags=np.array(tags)
    edges=[];lookup={}
    for cell,p in enumerate(polygons):
        p=p[:3] if p[0]==p[3] else p
        for a,b in zip(p,np.roll(p,-1)):
            key=(min(a,b),max(a,b))
            if key not in lookup:
                lookup[key]=len(edges);edges.append([a,b,cell,-1])
            else:
                e=edges[lookup[key]]
                if e[3]>=0 or (a,b)!=(e[1],e[0]):raise ValueError("Nonmanifold or inconsistently oriented cross-section edge")
                e[3]=cell
    return {"vertices":vertices,"polygons":polygons,"tags":tags,"edges":np.array(edges,np.int32),"angular_cells_by_radial_ring":counts}
