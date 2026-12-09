#!/usr/bin/env python3
"""Verify downloaded CI mesh receipts and preserve a compact, reproducible witness."""
from __future__ import annotations
import argparse,hashlib,json
from pathlib import Path


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input",default="artifacts/cfd-sector-ci")
    p.add_argument("--output",default="results/cfd_mesh/refinement_execution_witness.json")
    p.add_argument("--run-id",required=True,type=int)
    p.add_argument("--artifact-ids",required=True,nargs=2,type=int)
    a=p.parse_args();base=Path(a.input);out=Path(a.output);out.parent.mkdir(parents=True,exist_ok=True)
    logs=out.parent/"logs";logs.mkdir(exist_ok=True);cases=[];artifacts=[];heads=set();platforms=[]
    for factor,artifact_id in zip((2,3),a.artifact_ids):
        root=base/f"factor{factor}";summary=json.loads((root/"sector_mesh_qualification.json").read_text())
        heads.add(summary["git_commit"]);platforms.append({k:summary[k] for k in ("recorded_utc","python","platform")})
        artifacts.append({"refinement":factor,"artifact_id":artifact_id,
                          "artifact_url":f"https://github.com/techrote/archimedefan/actions/runs/{a.run_id}/artifacts/{artifact_id}",
                          "zip_sha256":sha(base/f"factor{factor}.zip"),"qualification_summary_sha256":sha(root/"sector_mesh_qualification.json")})
        for execution in summary["cases"]:
            variant=execution["variant"];folder=root/variant/f"factor{factor}"
            manifest=json.loads((folder/"mesh_manifest.json").read_text());receipt=json.loads((folder/"check_mesh_receipt.json").read_text());audit=manifest["audit"]
            rawlog=(folder/"log.checkMesh").read_bytes();textlog=rawlog.decode()
            checks={"manifest_hash_matches_ci_receipt":sha(folder/"mesh_manifest.json")==execution["manifest_sha256"],
                    "check_receipt_hash_matches_ci_receipt":sha(folder/"check_mesh_receipt.json")==execution["check_mesh_receipt_sha256"],
                    "mesh_hashes_match_export_and_external_check":manifest["mesh_files_sha256"]==receipt["source_mesh_sha256"],
                    "openfoam_mesh_ok":receipt["status"]=="pass" and "Mesh OK." in textlog and "Failed " not in textlog,
                    "numerical_mesh_screen_pass":audit["numerical_mesh_screen_status"]=="pass",
                    "clearance_geometry_pass":audit["clearance_geometry_status"]=="pass" and audit["maximum_clearance_relative_geometry_deviation_bound"]<=.01,
                    "cyclic_points_match":audit["rotational_cyclic_max_point_error_m"]<1e-10,
                    "cyclic_transform_matches":audit["cyclic_max_radius_face_correspondence"] and audit["cyclic_inferred_angle_error_rad"]<1e-10,
                    "one_connected_fluid_region":audit["connected_fluid_components_without_periodic_wrap"]==1,
                    "outer_bypass_retained":audit["primary_and_outer_gap_connected_through_end_regions"] and audit["band_radial_cells_removed_only_where_solid"],
                    "positive_volumes":audit["positive_cell_volumes"] and receipt["minimum_volume_m3"]>0,
                    "independent_external_volume_agreement":abs(receipt["total_volume_m3"]/audit["fluid_volume_m3"]-1)<1e-9}
            if not all(checks.values()):raise ValueError(f"Failed independent evidence checks: {factor} {variant}: {checks}")
            logname=f"{variant}_factor{factor}.log";(logs/logname).write_bytes(rawlog)
            compact={k:manifest[k] for k in ("schema_version","status","plan","audit","counts","source_sha256","mesh_files_sha256","physical_rotor_qualified","performance_available")}
            cases.append({"variant":variant,"refinement":factor,"independent_evidence_checks":checks,
                          "manifest_without_repetitive_patch_listing":compact,"full_manifest_sha256":sha(folder/"mesh_manifest.json"),
                          "patch_count":len(manifest["patches"]),"check_mesh_receipt":receipt,
                          "check_mesh_log":"logs/"+logname,"check_mesh_log_sha256":hashlib.sha256(rawlog).hexdigest(),
                          "ci_generation_measurement":execution["generation"],"ci_verification_wrapper_measurement":execution["check_mesh"],
                          "independent_external_relative_volume_difference":receipt["total_volume_m3"]/audit["fluid_volume_m3"]-1})
    if len(heads)!=1:raise ValueError("Evidence uses different source heads; compare them explicitly")
    x=[c["manifest_without_repetitive_patch_listing"]["counts"]["cells"] for c in cases]
    y=[c["check_mesh_receipt"]["peak_sampled_rss_kib"] for c in cases];xm=sum(x)/len(x);ym=sum(y)/len(y)
    slope=sum((a-xm)*(b-ym) for a,b in zip(x,y))/sum((a-xm)**2 for a in x);offset=ym-slope*xm
    residual=[b-(offset+slope*a) for a,b in zip(x,y)]
    report={"schema_version":1,"status":"four_refined_matched_meshes_passed_independent_and_openfoam_audits",
            "source_git_commit":next(iter(heads)),"workflow_run_id":a.run_id,
            "workflow_url":f"https://github.com/techrote/archimedefan/actions/runs/{a.run_id}",
            "artifacts":artifacts,"execution_platforms":platforms,"cases":cases,
            "check_mesh_memory_descriptive_fit":{"offset_kib":offset,"slope_kib_per_cell":slope,
                "maximum_absolute_residual_kib":max(abs(v) for v in residual),
                "interpretation":"Descriptive fit to four checkMesh measurements on these CI runners; not a flow-solver memory model"},
            "physical_rotor_qualified":False,"flow_solution_available":False,"performance_available":False,
            "interpretation":"Executed geometry, topology, periodicity, gap-fidelity and resource qualification only; no blade-resolved flow result"}
    out.write_text(json.dumps(report,indent=2,sort_keys=True,allow_nan=False)+"\n")
    print(json.dumps({"status":report["status"],"cases":len(cases),"output":str(out),"check_mesh_memory_descriptive_fit":report["check_mesh_memory_descriptive_fit"]}))


if __name__=="__main__":main()
