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
    """Exact signed-tetrahedron integrals with bounded cell-local topology work.

    Internal faces occur first. Owner orientation is outward and neighbour
    orientation is reversed. Every cell is checked for closed edges, face-area
    closure, planarity, convexity and positive tetrahedra. Topology checks are
    performed one cell at a time to avoid a global Python edge dictionary whose
    peak allocation grows much faster than the raw finite-volume arrays.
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
    checked=[]
    face_centres=np.empty((len(faces),3))
    area_vectors=np.empty((len(faces),3))
    for fi,face in enumerate(faces):
        index=np.asarray(face,dtype=np.int64)
        if len(index)<3 or np.any(index<0) or np.any(index>=len(points)) or len(np.unique(index))!=len(index):
            raise ValueError("Invalid polygon vertex indices")
        p=points[index]
        normal=np.cross(p[1]-p[0],p[2]-p[0])
        norm=np.linalg.norm(normal)
        scale=max(float(np.max(np.linalg.norm(p-p[0],axis=1))),1e-30)
        if norm<=1e-16*scale*scale or np.max(np.abs((p-p[0])@normal))/norm>1e-9*scale:
            raise ValueError("Degenerate/non-planar face outside centroid reconstruction domain")
        checked.append(index)
        face_centres[fi]=p.mean(axis=0)
        area_vectors[fi]=.5*np.sum(np.cross(p[1:-1]-p[0],p[2:]-p[0]),axis=0)
    # Compact face adjacency replaces global per-edge/per-vertex Python sets.
    cell_labels=np.r_[owner,neighbour]
    face_ids=np.r_[np.arange(len(owner)),np.arange(len(neighbour))]
    orientations=np.r_[np.ones(len(owner),dtype=np.int8),-np.ones(len(neighbour),dtype=np.int8)]
    order=np.argsort(cell_labels,kind='stable')
    offsets=np.r_[0,np.cumsum(np.bincount(cell_labels,minlength=count))]
    adjacency=face_ids[order]
    signs=orientations[order]
    del cell_labels,face_ids,orientations,order
    centres=np.empty((count,3))
    volumes=np.empty(count)
    for cell in range(count):
        ids=adjacency[offsets[cell]:offsets[cell+1]]
        orientation=signs[offsets[cell]:offsets[cell+1]]
        if len(ids)<4:
            raise ValueError("Missing or non-polyhedral cell")
        local_order=np.argsort(ids)
        ids,orientation=ids[local_order],orientation[local_order]
        polygons=[checked[int(fi)] for fi in ids]
        edges=np.concatenate([np.column_stack((face,np.roll(face,-1))) for face in polygons])
        edges.sort(axis=1)
        _,multiplicity=np.unique(edges,axis=0,return_counts=True)
        total_area=float(np.sum(np.linalg.norm(area_vectors[ids],axis=1)))
        closure=np.sum(orientation[:,None]*area_vectors[ids],axis=0)
        if np.any(multiplicity!=2) or np.linalg.norm(closure)>1e-10*total_area:
            raise ValueError("Cell surface is not closed: edge multiplicity or face-area vector balance failed")
        vertices=points[np.unique(np.concatenate(polygons))]
        ref=np.mean(face_centres[ids],axis=0)
        scale=max(float(np.max(np.linalg.norm(vertices-ref,axis=1))),1e-30)
        volume=0.
        moment=np.zeros(3)
        for fi,side,face in zip(ids,orientation,polygons):
            p=points[face]
            normal=float(side)*area_vectors[int(fi)]
            if np.max((vertices-p[0])@normal)>1e-9*scale*np.linalg.norm(normal):
                raise ValueError("Nonconvex cell: vertices cross an outward face plane")
            tetra=float(side)*(np.cross(p[1:-1]-ref,p[2:]-ref)@(p[0]-ref))/6
            if np.any(tetra<=0):
                raise ValueError("Nonpositive tetrahedron: cell is not convex and consistently oriented")
            volume+=float(np.sum(tetra))
            moment+=np.sum(tetra[:,None]*(ref+p[0]+p[1:-1]+p[2:])/4,axis=0)
        volumes[cell]=volume
        centres[cell]=moment/volume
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
        face=np.asarray([int(x) for x in row.split()],dtype=np.int64)
        if len(face)!=int(n):
            raise ValueError("Face size differs from OpenFOAM header")
        faces.append(face)
    if len(faces)!=count:
        raise ValueError("Face count differs from OpenFOAM header")
    del body,entries
    owner,neighbour=_labels(mesh/"owner"),_labels(mesh/"neighbour")
    centres,volumes=polyhedron_centroids(points,faces,owner,neighbour)
    return {"centres":centres,"volumes":volumes,"cells":len(volumes),"faces":len(faces),
        "method":"signed_tetrahedral_volume_integrals_from_executed_convex_planar_polyMesh"}


def read_patch_geometry(case: Path,patch: str) -> dict:
    """Area centroids and oriented area vectors of actual planar patch faces."""
    mesh=Path(case)/'constant/polyMesh'
    count,body=_foam_list(mesh/'points')
    points=np.asarray([[float(x) for x in row.split()] for row in re.findall(r'\(([^()]+)\)',body)])
    if points.shape!=(count,3) or not np.all(np.isfinite(points)):
        raise ValueError('Invalid mesh points')
    count,body=_foam_list(mesh/'faces')
    faces=[]
    for n,row in re.findall(r'(\d+)\s*\(([^()]*)\)',body):
        face=[int(x) for x in row.split()]
        if len(face)!=int(n):
            raise ValueError('Face size differs from header')
        faces.append(face)
    if len(faces)!=count:
        raise ValueError('Face count differs from header')
    _,body=_foam_list(mesh/'boundary')
    block=_dictionary_block(body,patch)
    start=int(re.search(r'\bstartFace\s+(\d+)\s*;',block).group(1))
    size=int(re.search(r'\bnFaces\s+(\d+)\s*;',block).group(1))
    if start+size>len(faces):
        raise ValueError('Patch addressing outside faces')
    centres,areas=[],[]
    for face in faces[start:start+size]:
        p=points[face]
        triangles=np.asarray([np.cross(p[j]-p[0],p[j+1]-p[0])/2 for j in range(1,len(p)-1)])
        area=np.sum(triangles,axis=0)
        norm=np.linalg.norm(area)
        scale=max(float(np.max(np.linalg.norm(p-p[0],axis=1))),1e-30)
        if norm<=0 or np.max(np.abs((p-p[0])@area))/norm>1e-9*scale:
            raise ValueError('Patch face is degenerate or nonplanar')
        weights=triangles@area/norm
        if np.any(weights<=0):
            raise ValueError('Patch face is not a consistently oriented convex polygon')
        centroid=sum((w*(p[0]+p[j]+p[j+1])/3 for j,w in enumerate(weights,1)),np.zeros(3))/norm
        centres.append(centroid)
        areas.append(area)
    return {'centres':np.asarray(centres),'area_vectors':np.asarray(areas),'face_count':size}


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


def _explicit_patch_scalars(block: str,size: int|None) -> np.ndarray|None:
    """Parse one already isolated patch without re-reading the complete field."""
    match=re.search(r"\bvalue\s+nonuniform\s+List<scalar>\s+(\d+)\s*\((.*?)\)\s*;",block,re.S)
    if match:
        result=np.asarray([float(x) for x in match.group(2).split()])
        if len(result)!=int(match.group(1)) or (size is not None and len(result)!=size):
            raise ValueError("Patch scalar count mismatch")
    else:
        match=re.search(r"\bvalue\s+uniform\s+([^\s;]+)\s*;",block)
        if match and size is not None:
            result=np.full(size,float(match.group(1)))
        else:
            return None
    if not np.all(np.isfinite(result)):
        raise ValueError("Nonfinite patch scalar data")
    return result


def read_patch_scalars(path: Path,patch: str,*,size: int|None=None,zero_gradient_case: Path|None=None) -> np.ndarray:
    text=_strip_comments(Path(path).read_text(encoding="utf-8"))
    block=_dictionary_block(_dictionary_block(text,"boundaryField"),patch)
    result=_explicit_patch_scalars(block,size)
    if result is not None:
        return result
    if zero_gradient_case is None or not re.search(r'\btype\s+zeroGradient\s*;',block):
        raise ValueError("Expected scalar patch values; uniform needs explicit size and omitted zeroGradient needs matching case addressing")
    # zeroGradient::write omits a value entry. Its evaluated value is exactly
    # patchInternalField(), not an invented face interpolation.
    case=Path(zero_gradient_case).resolve()
    if Path(path).resolve().parent.parent!=case:
        raise ValueError('Zero-gradient reconstruction requires the matching single-region case')
    mesh=case/'constant/polyMesh'
    _,boundary=_foam_list(mesh/'boundary')
    addressing=_dictionary_block(boundary,patch)
    count=int(re.search(r'\bnFaces\s+(\d+)\s*;',addressing).group(1))
    start=int(re.search(r'\bstartFace\s+(\d+)\s*;',addressing).group(1))
    if size is not None and size!=count:
        raise ValueError('Zero-gradient patch count mismatch')
    owner,neighbour=_labels(mesh/'owner'),_labels(mesh/'neighbour')
    if start<len(neighbour) or start+count>len(owner):
        raise ValueError('Zero-gradient patch addressing is outside boundary faces')
    cells=int(max(np.max(owner),np.max(neighbour) if len(neighbour) else 0))+1
    internal=read_internal_scalars(path,size=cells)
    return internal[owner[start:start+count]]


def read_internal_scalars(path: Path,*,size: int|None=None) -> np.ndarray:
    text=_strip_comments(Path(path).read_text(encoding="utf-8"))
    match=re.search(r"\binternalField\s+nonuniform\s+List<scalar>\s+(\d+)\s*\((.*?)\)\s*;",text,re.S)
    if match:
        result=np.asarray([float(x) for x in match.group(2).split()])
        if len(result)!=int(match.group(1)) or (size is not None and len(result)!=size):
            raise ValueError("Internal scalar count mismatch")
    else:
        match=re.search(r"\binternalField\s+uniform\s+([^\s;]+)\s*;",text)
        if not match or size is None:
            raise ValueError("Expected internal scalar values (uniform values need explicit size)")
        result=np.full(size,float(match.group(1)))
    if not np.all(np.isfinite(result)):
        raise ValueError("Nonfinite internal scalar data")
    return result


def read_patch_vectors(path: Path,patch: str,*,size: int|None=None) -> np.ndarray:
    text=_strip_comments(Path(path).read_text(encoding='utf-8'))
    block=_dictionary_block(_dictionary_block(text,'boundaryField'),patch)
    match=re.search(r'\bvalue\s+nonuniform\s+List<vector>\s+(\d+)\s*\((.*?)\)\s*;',block,re.S)
    if match:
        rows=re.findall(r'\(([^()]+)\)',match.group(2))
        result=np.asarray([[float(x) for x in row.split()] for row in rows])
        if result.shape!=(int(match.group(1)),3) or (size is not None and len(result)!=size):
            raise ValueError('Patch vector count mismatch')
    else:
        match=re.search(r'\bvalue\s+uniform\s*\(([^()]+)\)\s*;',block)
        if not match or size is None:
            raise ValueError('Expected patch vector values; uniform requires explicit size')
        vector=[float(x) for x in match.group(1).split()]
        if len(vector)!=3:
            raise ValueError('Vector requires three components')
        result=np.tile(vector,(size,1))
    if not np.all(np.isfinite(result)):
        raise ValueError('Nonfinite patch vector data')
    return result


def mesh_flux_balance(case: Path,time_directory: Path,*,axial_patches: tuple[str,str]=("front","back")) -> dict:
    """Assemble all face volume fluxes using owner/neighbour orientation."""
    mesh=Path(case)/"constant/polyMesh"
    phi_path=Path(time_directory)/"phi"
    text=_strip_comments(phi_path.read_text(encoding="utf-8"))
    dimensions=re.search(r"\bdimensions\s*\[([^\]]+)\]",text)
    if not dimensions or [float(x) for x in dimensions.group(1).split()]!=[0,3,-1,0,0,0,0]:
        raise ValueError("Expected incompressible volumetric phi in cubic metres per second")
    owner,neighbour=_labels(mesh/"owner"),_labels(mesh/"neighbour")
    if len(owner)==0 or len(neighbour)>len(owner) or np.any(owner<0) or np.any(neighbour<0):
        raise ValueError("Invalid mesh owner/neighbour addressing")
    count=int(max(np.max(owner),np.max(neighbour) if len(neighbour) else 0))+1
    flux=np.full(len(owner),np.nan)
    flux[:len(neighbour)]=read_internal_scalars(phi_path,size=len(neighbour))
    boundary_count,body=_foam_list(mesh/"boundary")
    names=re.findall(r"(?m)^\s*([A-Za-z0-9_]+)\s*\{",body)
    if len(names)!=boundary_count:
        raise ValueError("Boundary patch count mismatch")
    patches={}
    phi_boundary=_dictionary_block(text,'boundaryField')
    for name in names:
        block=_dictionary_block(body,name)
        n=int(re.search(r"\bnFaces\s+(\d+)\s*;",block).group(1))
        start=int(re.search(r"\bstartFace\s+(\d+)\s*;",block).group(1))
        values=_explicit_patch_scalars(_dictionary_block(phi_boundary,name),n)
        if values is None:
            raise ValueError('Actual face phi must contain explicit scalar patch values')
        if start<len(neighbour) or start+n>len(owner) or np.any(np.isfinite(flux[start:start+n])):
            raise ValueError("Boundary face addressing overlaps or exceeds mesh")
        flux[start:start+n]=values
        patches[name]={"outward_volume_flux_m3_s":float(np.sum(values)),
            "positive_volume_flux_m3_s":float(np.sum(np.maximum(values,0))),
            "negative_volume_flux_m3_s":float(np.sum(np.minimum(values,0)))}
    if not np.all(np.isfinite(flux)):
        raise ValueError("Some mesh-face fluxes were not reconstructed")
    residual=np.zeros(count)
    np.add.at(residual,owner,flux)
    np.add.at(residual,neighbour,-flux[:len(neighbour)])
    if len(axial_patches)!=2 or any(name not in patches for name in axial_patches):
        raise ValueError("Two existing axial-flux reference patches are required")
    axial=max(*(abs(patches[name]["outward_volume_flux_m3_s"]) for name in axial_patches),1e-30)
    return {"flux_type":"volume_flux_m3_s_mass_equivalent_only_at_constant_density",
        "cell_count":count,"face_count":len(owner),"patches":patches,
        "normalizing_axial_patches":list(axial_patches),
        "sum_abs_cell_flux_imbalance_over_axial_flux":float(np.sum(np.abs(residual))/axial),
        "max_abs_cell_flux_imbalance_over_axial_flux":float(np.max(np.abs(residual))/axial),
        "signed_global_flux_imbalance_over_axial_flux":float(np.sum(residual)/axial)}
