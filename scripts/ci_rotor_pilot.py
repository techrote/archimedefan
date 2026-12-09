#!/usr/bin/env python3
"""Generate one matched coarse mesh and execute its declared laminar pilot.

The coarse geometry exception is explicit and never changes the stored geometry
gate. Native force files are collected for separate verification/reduction.
"""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from run_openfoam_annulus import source_openfoam_environment, openfoam_environment_ready


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--variant",choices=("banded","same_blade_free_tip"),required=True)
    parser.add_argument("--openfoam-bashrc",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--flow-m3-s",type=float,default=.0006)
    args=parser.parse_args()
    root=args.output.resolve()
    if root.exists() and any(root.iterdir()):
        raise ValueError("Use a new evidence directory")
    root.mkdir(parents=True,exist_ok=True)
    env=source_openfoam_environment(args.openfoam_bashrc.resolve())
    if not openfoam_environment_ready(env):
        raise RuntimeError("The explicit maintained runtime did not initialize")
    receipt={"recorded_utc":datetime.now(timezone.utc).isoformat(),"variant":args.variant,
             "openfoam_bashrc":str(args.openfoam_bashrc.resolve()),"commands":[],
             "requested_full_housing_flow_m3_s":args.flow_m3_s,
             "openfoam_version":env.get("WM_PROJECT_VERSION"),"executables":{},
             "scope":"Coarse laminar periodic flow pilot; no spatial or physical qualification. Force files require separate verified reduction."}
    for name in ("simpleFoam","checkMesh"):
        path=Path(shutil.which(name,path=env["PATH"])).resolve()
        receipt["executables"][name]={"path":str(path),"sha256":hashlib.sha256(path.read_bytes()).hexdigest()}
    mesh=root/"mesh"
    command=[sys.executable,"-m","archimedefan.cfd_mesh","--output",str(mesh),
             "--resolution-config","configs/geometry_cfd_sector_coarse32.json"]
    if args.variant=="same_blade_free_tip":command.append("--unbanded")
    commands=[command,[sys.executable,"scripts/run_openfoam_rotor.py","--mesh-case",str(mesh),
                      "--output",str(root/"flow"),"--rpm","10","--flow-m3-s",str(args.flow_m3_s),
                      "--iterations","2000","--timeout","2400","--allow-coarse-geometry","--with-forces"]]
    for index, command in enumerate(commands):
        log=root/f"orchestration-{index}.log"
        with log.open("w") as stream:
            result=subprocess.run(command,env=env,stdout=stream,stderr=subprocess.STDOUT,check=False)
        receipt["commands"].append({"command":command,"returncode":result.returncode,
                                    "log":log.name,"log_sha256":hashlib.sha256(log.read_bytes()).hexdigest()})
        receipt["status"]="completed" if index==1 and result.returncode==0 else "incomplete_or_failed"
        (root/"ci_execution.json").write_text(json.dumps(receipt,indent=2)+"\n")
        print(json.dumps({"variant":args.variant,"step":index,"returncode":result.returncode}),flush=True)
        if result.returncode:return result.returncode
    return 0


if __name__=="__main__":raise SystemExit(main())
