#!/usr/bin/env python3
"""Execute OpenFOAM checkMesh on a prepared sector; never run a flow solver."""
from __future__ import annotations
import argparse,hashlib,importlib.util,json,os,re,subprocess,sys,time
from pathlib import Path

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("case")
    p.add_argument("--openfoam-prefix",default=None)
    p.add_argument("--environment-helper",default=str(Path(__file__).with_name("run_openfoam_annulus.py")))
    p.add_argument("--timeout",type=float,default=180)
    a=p.parse_args();case=Path(a.case).resolve();env=dict(os.environ)
    if a.openfoam_prefix:
        prefix=Path(a.openfoam_prefix).resolve()
        os.environ["PATH"]=str(prefix/"usr/bin")+os.pathsep+env.get("PATH","")
        os.environ["LD_LIBRARY_PATH"]=str(prefix/"usr/lib")+os.pathsep+env.get("LD_LIBRARY_PATH","")
        spec=importlib.util.spec_from_file_location("archimedefan_foam_environment",a.environment_helper)
        helper=importlib.util.module_from_spec(spec);sys.modules[spec.name]=helper;spec.loader.exec_module(helper)
        env=helper.source_openfoam_environment(prefix/"usr/share/openfoam/etc/bashrc")
    env["OPENBLAS_NUM_THREADS"]="1";env["OMP_NUM_THREADS"]="1"
    original={q.name:hashlib.sha256(q.read_bytes()).hexdigest() for q in (case/"constant/polyMesh").iterdir() if q.is_file()}
    command=["checkMesh","-case",str(case),"-allGeometry","-allTopology"]
    started=time.perf_counter();peak=0;timed_out=False
    with (case/"log.checkMesh").open("w") as log:
        process=subprocess.Popen(command,env=env,stdout=log,stderr=subprocess.STDOUT)
        while process.poll() is None:
            try:
                status=Path(f"/proc/{process.pid}/status").read_text()
                found=re.search(r"^VmRSS:\s*(\d+)",status,re.M)
                if found:peak=max(peak,int(found.group(1)))
            except OSError:pass
            if time.perf_counter()-started>a.timeout:
                timed_out=True;process.kill();process.wait();break
            time.sleep(.02)
    log=(case/"log.checkMesh").read_text(errors="replace")
    def number(pattern):
        m=re.search(pattern,log)
        return float(m.group(1).rstrip(".")) if m else None
    report={"schema_version":1,"command":command,"executed":True,"returncode":process.returncode,
            "status":"pass" if process.returncode==0 and "Mesh OK." in log and not timed_out else "fail",
            "timed_out":timed_out,"elapsed_seconds":time.perf_counter()-started,
            "peak_sampled_rss_kib":peak,"rss_sampling_interval_s":.02,
            "openfoam_version":env.get("WM_PROJECT_VERSION"),"source_mesh_sha256":original,
            "cells":number(r"cells:\s*(\d+)"),
            "maximum_nonorthogonality_deg":number(r"Mesh non-orthogonality Max:\s*([\d.eE+\-]+)"),
            "maximum_skewness":number(r"Max skewness\s*=\s*([\d.eE+\-]+)"),
            "maximum_aspect_ratio":number(r"Max aspect ratio\s*[:=]\s*([\d.eE+\-]+)"),
            "minimum_determinant":number(r"Cell determinant \(wellposedness\) : minimum:\s*([\d.eE+\-]+)"),
            "minimum_volume_m3":number(r"Min volume\s*=\s*([\d.eE+\-]+)"),
            "total_volume_m3":number(r"Total volume\s*=\s*([\d.eE+\-]+)"),
            "failed_checks":0 if "Mesh OK." in log else number(r"Failed (\d+) mesh checks"),
            "coupled_point_mean_mismatch_m":number(r"Coupled point location match \(average\s*([\d.eE+\-]+)"),
            "ami_source_weight_sum_range":[number(r"Patch source sum\(weights\) min:([\d.eE+\-]+)"),number(r"Patch source sum\(weights\) min:[\d.eE+\-]+ max:([\d.eE+\-]+)")],
            "ami_target_weight_sum_range":[number(r"Patch target sum\(weights\) min:([\d.eE+\-]+)"),number(r"Patch target sum\(weights\) min:[\d.eE+\-]+ max:([\d.eE+\-]+)")],
            "performance_available":False,"physical_rotor_qualified":False,
            "interpretation":"Executed mesh audit only; no fluid solution or rotor performance result"}
    (case/"check_mesh_receipt.json").write_text(json.dumps(report,indent=2,sort_keys=True,allow_nan=False)+"\n")
    print(json.dumps({k:report[k] for k in ("status","returncode","cells","maximum_nonorthogonality_deg","maximum_skewness","elapsed_seconds","peak_sampled_rss_kib")}))
    return 0 if report["status"]=="pass" else 1

if __name__=="__main__":raise SystemExit(main())
