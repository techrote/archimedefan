#!/usr/bin/env python3
"""Generate, execute and verify independent OpenFOAM annular base-flow cases.

Requires an installed OpenCFD OpenFOAM with simpleFoam, blockMesh, checkMesh and
postProcess (tested package/version is recorded by actual execution). This is
NOT a rotor simulation. --generate-only produces status prepared_not_executed.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

import numpy as np

# Works from a source checkout as well as an installed package.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from archimedefan.annular_gap import AnnularGapConfig, exact_gap


HEADER = "FoamFile\n{\n version 2.0;\n format ascii;\n class dictionary;\n object %s;\n}\n"


def foam_header(name: str, field_class: str = "dictionary") -> str:
    return (HEADER % name).replace("class dictionary", "class " + field_class)


def write_case(path: Path, config: AnnularGapConfig, cells: int,
               *, angle_deg: float = .5, iterations: int = 2000) -> dict:
    """Periodic axial body force gives exactly the pressure-gradient base flow."""
    a, b, length = config.inner_radius_m, config.outer_radius_m, config.length_m
    theta = math.radians(angle_deg / 2)
    cs, sn = math.cos(theta), math.sin(theta)
    vertices = [(a*cs,-a*sn,0),(b*cs,-b*sn,0),(b*cs,b*sn,0),(a*cs,a*sn,0),
                (a*cs,-a*sn,length),(b*cs,-b*sn,length),(b*cs,b*sn,length),(a*cs,a*sn,length)]
    vs = "\n".join("(%0.16g %0.16g %0.16g)" % v for v in vertices)
    arcs = "\n".join("arc %d %d (%0.16g 0 %0.16g)" % (i,j,r,z)
                     for i,j,r,z in [(0,3,a,0),(1,2,b,0),(4,7,a,length),(5,6,b,length)])
    mesh = foam_header("blockMeshDict") + f"""
convertToMeters 1;
vertices ({vs});
blocks (hex (0 1 2 3 4 5 6 7) ({cells} 1 4) simpleGrading (1 1 1));
edges ({arcs});
boundary
(
 inner {{ type wall; faces ((0 4 7 3)); }}
 outer {{ type wall; faces ((1 2 6 5)); }}
 wedgeMinus {{ type wedge; faces ((0 1 5 4)); }}
 wedgePlus {{ type wedge; faces ((3 7 6 2)); }}
 front {{ type cyclic; neighbourPatch back; faces ((0 3 2 1)); }}
 back {{ type cyclic; neighbourPatch front; faces ((4 5 6 7)); }}
);
mergePatchPairs ();
"""
    omega = config.rpm * math.tau / 60
    velocity = foam_header("U", "volVectorField") + f"""
dimensions [0 1 -1 0 0 0 0];
internalField uniform (0 0 0);
boundaryField
{{
 inner {{ type rotatingWallVelocity; origin (0 0 0); axis (0 0 1); omega constant {omega:.16g}; value uniform (0 0 0); }}
 outer {{ type fixedValue; value uniform (0 0 0); }}
 wedgeMinus {{ type wedge; }}
 wedgePlus {{ type wedge; }}
 front {{ type cyclic; }}
 back {{ type cyclic; }}
}}
"""
    pressure = foam_header("p", "volScalarField") + """
dimensions [0 2 -2 0 0 0 0];
internalField uniform 0;
boundaryField
{
 inner { type fixedFluxPressure; value uniform 0; }
 outer { type fixedFluxPressure; value uniform 0; }
 wedgeMinus { type wedge; }
 wedgePlus { type wedge; }
 front { type cyclic; }
 back { type cyclic; }
}
"""
    nu = config.dynamic_viscosity_pa_s / config.density_kg_m3
    acceleration = config.delta_pressure_pa / (length * config.density_kg_m3)
    source = foam_header("fvOptions") + f"""
axialDrive
{{
 type vectorSemiImplicitSource;
 active true;
 vectorSemiImplicitSourceCoeffs
 {{
  selectionMode all;
  volumeMode specific;
  injectionRateSuSp {{ U ((0 0 {acceleration:.16g}) 0); }}
 }}
}}
"""
    files = {
        "system/blockMeshDict": mesh, "0/U": velocity, "0/p": pressure,
        "constant/transportProperties": foam_header("transportProperties") + f"transportModel Newtonian;\nnu [0 2 -1 0 0 0 0] {nu:.16g};\n",
        "constant/turbulenceProperties": foam_header("turbulenceProperties") + "simulationType laminar;\n",
        "constant/fvOptions": source,
        "system/controlDict": foam_header("controlDict") + f"""
application simpleFoam;
startFrom startTime;
startTime 0;
stopAt endTime;
endTime {iterations};
deltaT 1;
writeControl timeStep;
writeInterval 100;
purgeWrite 2;
writeFormat ascii;
writePrecision 16;
writeCompression off;
timeFormat general;
timePrecision 10;
runTimeModifiable false;
functions {{ }}
""",
        "system/fvSchemes": foam_header("fvSchemes") + """
ddtSchemes { default steadyState; }
gradSchemes { default Gauss linear; }
divSchemes
{
 default none;
 div(phi,U) Gauss linear;
 div((nuEff*dev2(T(grad(U))))) Gauss linear;
}
laplacianSchemes { default Gauss linear corrected; }
interpolationSchemes { default linear; }
snGradSchemes { default corrected; }
fluxRequired { default no; p; }
""",
        "system/fvSolution": foam_header("fvSolution") + """
solvers
{
 p { solver PCG; preconditioner DIC; tolerance 1e-12; relTol 0; }
 U { solver smoothSolver; smoother symGaussSeidel; tolerance 1e-13; relTol 0; }
}
SIMPLE
{
 nNonOrthogonalCorrectors 1;
 pRefCell 0;
 pRefValue 0;
 residualControl { p 1e-9; U 1e-10; }
}
relaxationFactors { fields { p 0.3; } equations { U 0.7; } }
""",
    }
    for name, content in files.items():
        target = path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    manifest = {"config": asdict(config), "radial_cells": cells, "axial_cells": 4,
        "wedge_angle_deg": angle_deg, "pressure_gradient_equivalent_pa_m": config.delta_pressure_pa/length,
        "axial_acceleration_m_s2": acceleration,
        "inputs_sha256": {name: hashlib.sha256(content.encode()).hexdigest() for name, content in files.items()},
        "scope": "steady laminar periodic annular base flow; no blades, ends, turbulence or instability validation"}
    (path / "case_manifest.json").write_text(json.dumps(manifest, indent=2, allow_nan=False)+"\n")
    return manifest


def openfoam_environment_ready(env: dict) -> bool:
    """A distribution package can expose binaries without its required etc files."""
    commands = ("simpleFoam", "blockMesh", "checkMesh", "postProcess")
    if not all(shutil.which(cmd, path=env.get("PATH", "")) for cmd in commands):
        return False
    locations = []
    if env.get("FOAM_ETC"):
        locations.append(Path(env["FOAM_ETC"]) / "controlDict")
    if env.get("WM_PROJECT_DIR"):
        locations.append(Path(env["WM_PROJECT_DIR"]) / "etc" / "controlDict")
    return any(path.is_file() for path in locations)


def source_openfoam_environment(candidate: Path) -> dict:
    # OpenFOAM treats non-assignment positional arguments as extra files to
    # source. Clear our filename argument first, or bashrc can source itself
    # recursively. Never interpolate the path into shell source text.
    setup = ('archimedefan_foam_rc=$1; shift; '
             'source "$archimedefan_foam_rc" >/dev/null 2>&1 || exit $?; env -0')
    result = subprocess.run(["bash", "-c", setup, "bash", str(candidate)],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False, timeout=30)
    if result.returncode != 0:
        return {}
    # Captured environment is used internally and never printed/logged.
    return dict(item.split("=",1) for item in result.stdout.decode(errors="replace").split("\0") if "=" in item)


def openfoam_environment() -> dict:
    """Use a configured environment, otherwise source an installed bashrc quietly."""
    env = dict(os.environ)
    if openfoam_environment_ready(env):
        return env
    candidates = [Path("/usr/share/openfoam/etc/bashrc")]
    for root, pattern in (("/usr/share", "openfoam*/etc/bashrc"), ("/usr/lib/openfoam", "*/etc/bashrc"), ("/opt", "openfoam*/etc/bashrc")):
        candidates.extend(Path(root).glob(pattern))
    for candidate in candidates:
        if candidate.is_file():
            parsed = source_openfoam_environment(candidate)
            if openfoam_environment_ready(parsed):
                return parsed
    raise RuntimeError("OpenFOAM environment unavailable; install/source an OpenCFD package with simpleFoam, blockMesh, checkMesh, postProcess and its etc/controlDict configuration")


def run_command(case: Path, args: list[str], env: dict, *, timeout: int) -> str:
    log_path = case / ("log." + args[0])
    with log_path.open("w", encoding="utf-8") as log:
        completed = subprocess.run(args, cwd=case, env=env, stdout=log, stderr=subprocess.STDOUT,
                                   timeout=timeout, check=False)
    text = log_path.read_text(errors="replace")
    if completed.returncode != 0:
        print(f"Last solver log lines from {log_path}:", file=sys.stderr)
        print("\n".join(text.splitlines()[-60:]), file=sys.stderr)
        raise RuntimeError(f"{args[0]} exited {completed.returncode}; see {log_path}")
    return text


def read_vector_field(path: Path) -> np.ndarray:
    text = path.read_text(encoding="utf-8")
    match = re.search(r"internalField\s+nonuniform\s+List<vector>\s+(\d+)\s*\((.*?)\)\s*;", text, re.S)
    if not match:
        raise ValueError(f"Expected nonuniform ASCII vector field in {path}")
    vectors = re.findall(r"\(([^()]+)\)", match.group(2))
    array = np.asarray([[float(x) for x in row.split()] for row in vectors], dtype=float)
    if array.shape != (int(match.group(1)),3) or not np.all(np.isfinite(array)):
        raise ValueError(f"Invalid finite vector data in {path}")
    return array


def latest_time(case: Path) -> Path:
    times = []
    for p in case.iterdir():
        if p.is_dir():
            try:
                value = float(p.name)
            except ValueError:
                continue
            if value > 0 and (p/"U").is_file():
                times.append((value,p))
    if not times:
        raise RuntimeError("No positive-time velocity result; solver execution is not verified")
    return max(times)[1]


def inspect_result(case: Path, config: AnnularGapConfig, cells: int, angle_deg: float) -> dict:
    folder = latest_time(case)
    centres, velocity = read_vector_field(folder/"C"), read_vector_field(folder/"U")
    if centres.shape != velocity.shape:
        raise ValueError("Cell centre and velocity sizes differ")
    radius = np.hypot(centres[:,0], centres[:,1])
    swirl = (centres[:,0]*velocity[:,1]-centres[:,1]*velocity[:,0])/radius
    radial = (centres[:,0]*velocity[:,0]+centres[:,1]*velocity[:,1])/radius
    reference = exact_gap(config, radius)
    axial_ref, swirl_ref = reference["axial_velocity_m_s"], reference["azimuthal_velocity_m_s"]
    rel = lambda error, ref: float(np.linalg.norm(error)/max(np.linalg.norm(ref),1e-30))
    rows = []
    for r in sorted(set(np.round(radius,13))):
        select = np.abs(radius-r)<2e-13
        rows.append([float(np.mean(radius[select])),float(np.mean(velocity[select,2])),float(np.mean(swirl[select])),float(np.mean(radial[select]))])
    if len(rows) != cells:
        raise ValueError(f"Expected {cells} radial levels, received {len(rows)}")
    profile = np.asarray(rows)
    # Midpoint integration is intentionally independent of the SciPy FV solver.
    dr = (config.outer_radius_m-config.inner_radius_m)/cells
    flow = float(np.sum(2*math.pi*profile[:,0]*profile[:,1]*dr))
    exact_flow = reference["flow_m3_s"]
    np.savetxt(case/"radial_profile.csv",profile,delimiter=",",comments="",header="radius_m,axial_m_s,azimuthal_m_s,radial_m_s")
    return {"cells":cells,"mesh_cells":len(radius),"last_iteration":float(folder.name),
        "axial_velocity_relative_l2_error":rel(velocity[:,2]-axial_ref,axial_ref),
        "azimuthal_velocity_relative_l2_error":rel(swirl-swirl_ref,swirl_ref),
        "max_radial_velocity_m_s":float(np.max(np.abs(radial))),"flow_m3_s":flow,
        "flow_exact_m3_s":exact_flow,"flow_relative_error":abs(flow/exact_flow-1),
        "wedge_angle_deg":angle_deg,"scope":"independent OpenFOAM verification of laminar base flow only"}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,default=Path("results/openfoam"))
    parser.add_argument("--cells",nargs="+",type=int,default=[16,32,64])
    parser.add_argument("--iterations",type=int,default=2000)
    parser.add_argument("--timeout",type=int,default=300)
    parser.add_argument("--generate-only",action="store_true")
    args = parser.parse_args()
    if len(args.cells)<3 or any(n<8 or n>512 for n in args.cells) or any(b<=a for a,b in zip(args.cells,args.cells[1:])):
        parser.error("--cells requires at least three increasing counts between8 and512")
    if not 100<=args.iterations<=20000 or not 10<=args.timeout<=3600:
        parser.error("iterations/timeout outside numerical resource limits")
    args.output.mkdir(parents=True,exist_ok=True)
    cases = {
        "narrow": AnnularGapConfig(inner_radius_m=.080,outer_radius_m=.081,length_m=.006,rpm=10,delta_pressure_pa=.01),
        "curved": AnnularGapConfig(inner_radius_m=.020,outer_radius_m=.030,length_m=.020,rpm=1,delta_pressure_pa=.001),
    }
    summary = {"status":"prepared_not_executed","solver":"OpenFOAM simpleFoam",
        "cases":{},"physical_rotor_validation":False,
        "interpretation":"Independent numerical base-flow verification; no blades, actual rotor CFD, turbulence, noise or structural qualification."}
    start = time.perf_counter()
    try:
        env = None if args.generate_only else openfoam_environment()
        if env is not None:
            summary["openfoam_version"] = env.get("WM_PROJECT_VERSION","see solver log")
        for name, config in cases.items():
            rows = []
            for cells in args.cells:
                case = (args.output/name/f"n{cells}").resolve()
                manifest = write_case(case,config,cells,iterations=args.iterations)
                if args.generate_only:
                    rows.append({"cells":cells,"status":"prepared_not_executed","manifest":manifest})
                    continue
                run_command(case,["blockMesh"],env,timeout=args.timeout)
                mesh_log=run_command(case,["checkMesh"],env,timeout=args.timeout)
                if "Mesh OK" not in mesh_log:
                    raise RuntimeError(f"checkMesh did not report Mesh OK for {case}")
                run_command(case,["simpleFoam"],env,timeout=args.timeout)
                run_command(case,["postProcess","-func","writeCellCentres","-latestTime"],env,timeout=args.timeout)
                row=inspect_result(case,config,cells,.5)
                if rows:
                    for key in ("axial_velocity_relative_l2_error","azimuthal_velocity_relative_l2_error","flow_relative_error"):
                        old,new=rows[-1][key],row[key]
                        row[key+"_observed_order"]=math.log(old/new)/math.log(cells/rows[-1]["cells"]) if old>0 and new>0 else None
                rows.append(row)
                print(json.dumps({"case":name,**row},allow_nan=False),flush=True)
            summary["cases"][name]={"config":asdict(config),"rows":rows}
        if not args.generate_only:
            fine=[c["rows"][-1] for c in summary["cases"].values()]
            # Profile agreement and refinement are reported separately. This
            # threshold is a numerical test gate, not a physical uncertainty.
            passed=all(r["axial_velocity_relative_l2_error"]<.002 and
                       r["azimuthal_velocity_relative_l2_error"]<.002 and
                       r["flow_relative_error"]<.002 for r in fine)
            summary["status"]="executed_verification_pass" if passed else "executed_verification_fail"
            summary["numerical_relative_error_gate"]=.002
    except (OSError,RuntimeError,ValueError,subprocess.TimeoutExpired) as exc:
        summary["status"]="execution_failed"
        summary["error"]=str(exc)
    summary["elapsed_seconds"]=time.perf_counter()-start
    (args.output/"openfoam_verification.json").write_text(json.dumps(summary,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    print(json.dumps(summary,indent=2,allow_nan=False),flush=True)
    return 0 if summary["status"] in ("executed_verification_pass","prepared_not_executed") else 1


if __name__=="__main__":
    raise SystemExit(main())
