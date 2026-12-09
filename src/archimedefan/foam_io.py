"""Read finite ASCII OpenFOAM data and reconstruct executed convex-cell geometry.

No nominal mesh coordinates or solver predictions are substituted. Centroids
come from signed tetrahedral volume integrals of the actual polyMesh faces.
Only convex cells with planar, consistently oriented faces are supported.
"""
from __future__ import annotations

from pathlib import Path
import re
import numpy as np


def _strip_comments(text: str) -> str:
    return re.sub(r"//[^\n]*", "", re.sub(r"/\*.*?\*/", "", text, flags=re.S))


def _foam_list(path: Path) -> tuple[int,str]:
    text=_strip_comments(Path(path).read_text(encoding="utf-8"))
    if not re.search(r"\bformat\s+ascii\s*;",text):
        raise ValueError(f"Only explicit ASCII OpenFOAM lists are supported: {path}")
    text=re.sub(r"\bFoamFile\s*\{[^{}]*\}","",text,count=1,flags=re.S)
    match=re.fullmatch(r"\s*(\d+)\s*\((.*)\)\s*",text,flags=re.S)
    if not match:
        raise ValueError(f"Cannot parse OpenFOAM list: {path}")
    return int(match.group(1)),match.group(2)


def _labels(path: Path) -> np.ndarray:
    count,body=_foam_list(path)
    result=np.asarray([int(value) for value in body.split()],dtype=np.int64)
    if len(result)!=count:
        raise ValueError(f"OpenFOAM label count differs from header: {path}")
    return result


def polyhedron_centroids(points,faces,owner,neighbour) -> tuple[np.ndarray,np.ndarray]:
    """Return cell centroids/volumes from outward owner-oriented planar faces.

    Internal faces occur first, with neighbour labels aligned to those faces,
    as specified by OpenFOAM polyMesh. Negative tetrahedron volumes, non-planar
    faces, missing cells and nonfinite geometry are rejected rather than hidden
    by taking absolute volumes.
    """
    points=np.asarray(points,dtype=float)
    owner=np.asarray(owner,dtype=np.int64)
    neighbour=np.asarray(neighbour,dtype=np.int64)
    if points.ndim!=2 or points.shape[1]!=3 or not np.all(np.isfinite(points)):
        raise ValueError("points must be a finite n by 3 array")
    if len(owner)!=len(faces) or not len(owner) or len(neighbour)>len(owner):
        raise ValueError("Face ownership counts are inconsistent")
    if np.any(owner<0) or np.any(neighbour<0) or np.any(neighbour==owner[:len(neighbour)]):
        raise ValueError("Invalid owner/neighbour cell labels")
    count=int(max(np.max(owner),np.max(neighbour) if len(neighbour) else 0))+1
    references=np.zeros((count,3))
    face_counts=np.zeros(count,dtype=int)
    area_closure=np.zeros((count,3))
    area_total=np.zeros(count)
    cell_vertices=[set() for _ in range(count)]
    edge_counts={}
    checked=[]
    for fi,face in enumerate(faces):
        index=np.asarray(face,dtype=np.int64)
        if len(index)<3 or np.any(index<0) or np.any(index>=len(points)) or len(set(index.tolist()))!=len(index):
            raise ValueError("Invalid polygon vertex indices")
        p=points[index]
        normal=np.cross(p[1]-p[0],p[2]-p[0])
        norm=np.linalg.norm(normal)
        scale=max(float(np.max(np.linalg.norm(p-p[0],axis=1))),1e-30)
        if norm<=1e-16*scale*scale or np.max(np.abs((p-p[0])@normal))/norm>1e-9*scale:
            raise ValueError("Degenerate/non-planar face outside centroid reconstruction domain")
        checked.append(index)
        centre=p.mean(axis=0)
        area_vector=.5*sum((np.cross(p[j]-p[0],p[j+1]-p[0]) for j in range(1,len(p)-1)),np.zeros(3))
        sides=[(int(owner[fi]),1.)]
        if fi<len(neighbour):
            sides.append((int(neighbour[fi]),-1.))
        for cell,orientation in sides:
            references[cell]+=centre
            face_counts[cell]+=1
            area_closure[cell]+=orientation*area_vector
            area_total[cell]+=np.linalg.norm(area_vector)
            cell_vertices[cell].update(index.tolist())
            for left,right in zip(index,np.roll(index,-1)):
                edge=(cell,min(int(left),int(right)),max(int(left),int(right)))
                edge_counts[edge]=edge_counts.get(edge,0)+1
    if np.any(face_counts<4):
        raise ValueError("Missing or non-polyhedral cell")
    if any(count!=2 for count in edge_counts.values()) or np.any(np.linalg.norm(area_closure,axis=1)>1e-10*area_total):
        raise ValueError("Cell surface is not closed: edge multiplicity or face-area vector balance failed")
    references/=face_counts[:,None]
    volumes=np.zeros(count)
    moments=np.zeros((count,3))
    for fi,face in enumerate(checked):
        p=points[face]
        sides=[(int(owner[fi]),1.)]
        if fi<len(neighbour):
            sides.append((int(neighbour[fi]),-1.))
        for cell,orientation in sides:
            ref=references[cell]
            normal=orientation*np.cross(p[1]-p[0],p[2]-p[0])
            vertices=points[list(cell_vertices[cell])]
            scale=max(float(np.max(np.linalg.norm(vertices-ref,axis=1))),1e-30)
            if np.max((vertices-p[0])@normal)>1e-9*scale*np.linalg.norm(normal):
                raise ValueError("Nonconvex cell: vertices cross an outward face plane")
            for j in range(1,len(p)-1):
                volume=orientation*np.dot(p[0]-ref,np.cross(p[j]-ref,p[j+1]-ref))/6
                if volume<=0:
                    raise ValueError("Nonpositive tetrahedron: cell is not convex and consistently oriented")
                volumes[cell]+=volume
                moments[cell]+=volume*(ref+p[0]+p[j]+p[j+1])/4
    centres=moments/volumes[:,None]
    if not np.all(np.isfinite(centres)) or not np.all(np.isfinite(volumes)) or np.any(volumes<=0):
        raise ValueError("Invalid reconstructed cell volume or centroid")
    return centres,volumes


def read_polymesh_geometry(case: Path) -> dict:
    mesh=Path(case)/"constant"/"polyMesh"
    count,body=_foam_list(mesh/"points")
    points=np.asarray([[float(x) for x in row.split()] for row in re.findall(r"\(([^()]+)\)",body)],dtype=float)
    if points.shape!=(count,3):
        raise ValueError("Point count differs from OpenFOAM header")
    count,body=_foam_list(mesh/"faces")
    entries=re.findall(r"(\d+)\s*\(([^()]*)\)",body)
    faces=[]
    for n,row in entries:
        face=[int(x) for x in row.split()]
        if len(face)!=int(n):
            raise ValueError("Face size differs from OpenFOAM header")
        faces.append(face)
    if len(faces)!=count:
        raise ValueError("Face count differs from OpenFOAM header")
    owner,neighbour=_labels(mesh/"owner"),_labels(mesh/"neighbour")
    centres,volumes=polyhedron_centroids(points,faces,owner,neighbour)
    return {"centres":centres,"volumes":volumes,"cells":len(volumes),"faces":len(faces),
        "method":"signed_tetrahedral_volume_integrals_from_executed_convex_planar_polyMesh"}


def _dictionary_block(text: str,key: str) -> str:
    match=re.search(r"(?<![\w])"+re.escape(key)+r"\s*\{",text)
    if not match:
        raise ValueError(f"Dictionary block absent: {key}")
    depth,start=1,match.end()
    for i in range(start,len(text)):
        depth+=(text[i]=="{")-(text[i]=="}")
        if depth==0:
            return text[start:i]
    raise ValueError(f"Unclosed dictionary block: {key}")


def read_patch_scalars(path: Path,patch: str,*,size: int|None=None) -> np.ndarray:
    text=_strip_comments(Path(path).read_text(encoding="utf-8"))
    block=_dictionary_block(_dictionary_block(text,"boundaryField"),patch)
    match=re.search(r"\bvalue\s+nonuniform\s+List<scalar>\s+(\d+)\s*\((.*?)\)\s*;",block,re.S)
    if match:
        result=np.asarray([float(x) for x in match.group(2).split()])
        if len(result)!=int(match.group(1)) or (size is not None and len(result)!=size):
            raise ValueError("Patch scalar count mismatch")
    else:
        match=re.search(r"\bvalue\s+uniform\s+([^\s;]+)\s*;",block)
        if not match or size is None:
            raise ValueError("Expected scalar patch values (uniform values need explicit size)")
        result=np.full(size,float(match.group(1)))
    if not np.all(np.isfinite(result)):
        raise ValueError("Nonfinite patch scalar data")
    return result
