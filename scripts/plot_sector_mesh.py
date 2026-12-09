#!/usr/bin/env python3
"""Plot actual fluid-cell cross sections of the matched helical sector meshes."""
from __future__ import annotations
import argparse,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.collections import PolyCollection
from archimedefan.cfd_mesh import SectorResolution,build_sector_mesh
from archimedefan.geometry import GeometryConfig


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",default="results/cfd_mesh/mesh_sections.svg")
    parser.add_argument("--resolution-config",default="configs/geometry_cfd_sector_coarse32.json")
    args=parser.parse_args()
    resolution=SectorResolution.from_mapping(json.loads(Path(args.resolution_config).read_text()))
    plt.rcParams.update({"font.size":10,"axes.spines.top":False,"axes.spines.right":False,
                         "svg.hashsalt":"archimedefan-sector-mesh","font.family":"DejaVu Sans"})
    fig,axes=plt.subplots(2,2,figsize=(11,10),gridspec_kw={"height_ratios":[1.3,1.]})
    theta=-np.radians(55);R=np.array([[np.cos(theta),-np.sin(theta)],[np.sin(theta),np.cos(theta)]])
    reports=[]
    for col,(name,banded) in enumerate((("Co-rotating ring",True),("Same blades, ring removed",False))):
        mesh=build_sector_mesh(GeometryConfig(banded=banded),resolution=resolution)
        vertices=mesh["points"];faces=mesh["faces"]
        selected=np.max(np.abs(vertices[faces][:,:,2]),axis=1)<1e-12
        section=vertices[faces[selected]][:,:,:2]@R.T*1000
        reports.append({"variant":name,"cells":len(mesh["cell_volumes"]),"audit":mesh["audit"]})
        for row in (0,1):
            ax=axes[row,col];ax.set_facecolor("#e5e7eb")
            collection=PolyCollection(section,facecolors="#d6f0fa",edgecolors="#236a8a",linewidths=.23 if row==0 else .55)
            ax.add_collection(collection);ax.set_aspect("equal")
            ax.set_xlabel("Rotated x coordinate [mm]");ax.set_ylabel("Rotated y coordinate [mm]")
            ax.grid(False)
        axes[0,col].set_xlim(0,85);axes[0,col].set_ylim(-63,51)
        axes[0,col].set_title(name+f"\n{len(mesh['cell_volumes']):,} fluid cells",fontweight="bold",pad=12)
        axes[0,col].text(7,-10,"Hub",color="#596474",fontsize=11)
        axes[1,col].set_xlim(76,82);axes[1,col].set_ylim(-3.8,3.8)
        axes[1,col].set_title("Outer-gap detail · nominal "+("1 mm" if banded else "3 mm"),pad=10)
        if banded:axes[1,col].text(79,2.3,"Ring",ha="center",color="#374151",fontsize=10)
        axes[1,col].text(81.5,2.3,"Housing",ha="center",rotation=90,color="#374151",fontsize=9)
        del mesh,vertices,faces,section
    fig.suptitle("Matched body-fitted fluid meshes at the rotor mid-plane",fontsize=16,fontweight="bold",y=.985)
    fig.text(.5,.94,"Fluid cells are blue; solid regions and the exterior are gray. Axes are rotated 55° for a common view.",ha="center",fontsize=10)
    fig.text(.5,.027,"Executed coarse mesh: all OpenFOAM checks passed; gap faceting still requires refinement. No flow field is shown.",ha="center",fontsize=10)
    fig.subplots_adjust(left=.09,right=.96,bottom=.09,top=.865,wspace=.32,hspace=.35)
    out=Path(args.output);out.parent.mkdir(parents=True,exist_ok=True)
    fig.savefig(out,metadata={"Date":None,"Title":"ARCHIMEDEFAN matched fluid mesh cross sections","Creator":"scripts/plot_sector_mesh.py"})
    fig.savefig(out.with_suffix(".png"),dpi=150)
    out.with_suffix(".json").write_text(json.dumps({"source":"analytic fluid meshes","resolution":resolution.to_dict(),"cross_section_z_m":0,"view_rotation_deg":-55,"performance_available":False,"cases":reports},indent=2,sort_keys=True,allow_nan=False)+"\n")
    plt.close(fig)
    print(json.dumps({"svg":str(out),"png":str(out.with_suffix('.png')),"bytes":out.stat().st_size}))


if __name__=="__main__":main()
