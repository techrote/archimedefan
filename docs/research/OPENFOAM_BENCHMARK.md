# Independent OpenFOAM annular-flow verification

This workflow exercises an established incompressible Navier–Stokes solver
independently of the repository's radial SciPy implementation. It contains no
blades and is not a three-dimensional rotor CFD qualification.

## Problem and numerical experiment

The runner generates two concentric annular domains:

| Case | Inner/outer radius | Axial periodic length | Inner rotation | Equivalent pressure difference |
|---|---:|---:|---:|---:|
| Narrow annulus | 80/81 mm | 6 mm | 10 rpm | 0.01 Pa over the periodic length |
| Curved annulus | 20/30 mm | 20 mm | 1 rpm | 0.001 Pa over the periodic length |

These are low-Reynolds-number numerical benchmark inputs. The axial length is
a periodic computational period, not the actual rotor's 60 mm axial depth.
The values are not proposed operating conditions or structural limits.

Each domain uses a 0.5-degree axisymmetric wedge, one circumferential cell, four
axial cells and 16/32/64 radial cells. The inlet and outlet are periodic. An
explicit uniform axial acceleration, delta_p/(rho L), represents the pressure
gradient. The inner wall uses OpenFOAM's rotatingWallVelocity condition; the
housing is stationary. The fluid is Newtonian and the simulation type is
laminar. SIMPLE iteration solves the steady incompressible equations.

The runner requires blockMesh and checkMesh to succeed, runs simpleFoam,
exports actual cell centres with postProcess, and reads the generated ASCII
velocity field. It transforms velocity to cylindrical components and compares
axial and azimuthal profiles against the analytic annular Poiseuille/Couette
solutions. A separate midpoint radial integral estimates volume flow.

The output reports radial mesh convergence, relative profile and flow errors,
unwanted radial velocity, solver version, last iteration, input hashes and raw
profiles. A 0.2% finest-grid error gate is a numerical acceptance test; it is
not an uncertainty statement about a physical fan. Wedge-angle geometry error
can impose a floor on radial refinement and remains visible in the report.

Neither the periodic domain nor a steady axisymmetric solve resolves finite
ends, gap ingestion, eccentricity, rotating instability, Taylor-vortex growth,
turbulence, acoustic propagation or any structural failure mechanism.

## Execute with an installed solver

The workflow targets the OpenCFD OpenFOAM family with simpleFoam, blockMesh,
checkMesh and postProcess. The version actually executed is recorded; a case
template alone does not qualify compatibility with a particular release.

On an Ubuntu/Debian system where the distribution provides an OpenFOAM package,
install that package using the system's normal package manager, then source its
etc/bashrc if required. The script requires both executable commands and the
installed etc/controlDict configuration; PATH executables alone are insufficient.
It then searches the standard installed-package bashrc locations. It does not
download, install or execute a remotely fetched setup script.

From a configured checkout:

```bash
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 \
python scripts/run_openfoam_annulus.py --output results/openfoam
```

The output directory contains each exact generated case, command logs, radial
profile CSV files and openfoam_verification.json. A nonzero exit code means the
solver failed, a required result was missing, or the numerical error gate did
not pass. Missing OpenFOAM is reported as execution_failed, not as a successful
skip.

Preparation without execution is available explicitly:

```bash
python scripts/run_openfoam_annulus.py --generate-only --output artifacts/openfoam_prepared
```

Its status is prepared_not_executed. Do not describe this as a CFD result.

## Primary implementation references

- [OpenFOAM semi-implicit source](https://doc.openfoam.com/2306/tools/processing/numerics/fvoptions/sources/rtm/semiImplicit/)
  documents the explicit Su and implicit Sp source terms and the specific
  volume mode used for the uniform acceleration.
- [OpenFOAM rotatingWallVelocity](https://doc.openfoam.com/2306/tools/processing/boundary-conditions/rtm/derived/wall/rotatingWallVelocity/)
  documents rotational wall motion.
- [OpenFOAM wedge boundary](https://doc.openfoam.com/2306/tools/processing/boundary-conditions/rtm/constraint/wedge/)
  documents the axisymmetric wedge constraint.
- [NASA/NPARC spatial-convergence guidance](https://www.grc.nasa.gov/www/wind/valid/tutorial/spatconv.html)
  describes numerical convergence assessment.
- [University of Texas cylindrical Couette derivation](https://farside.ph.utexas.edu/teaching/336L/Fluidhtml/node137.html)
  gives the independent rotational base-flow reference.

The archived case manifest and executed logs take precedence over assumptions
about solver version, successful installation or completed computation.

## Recorded setup failures

The first CI attempt, run 48188908158, installed Ubuntu's OpenFOAM package
1912.200626-2build3 but failed in blockMesh before creating a mesh: its required
etc/controlDict could not be found. The helper had accepted binaries on PATH
without a configured OpenFOAM environment; it now checks the configuration.

The second attempt, run 48190342720, stopped while sourcing the package bashrc.
The wrapper unintentionally left its filename as a shell positional argument.
OpenFOAM's documented configuration mechanism treats non-assignment arguments
as files to source, permitting recursive self-sourcing in this call. The helper
now saves the path, shifts that argument, then sources the installed file with
no accidental arguments. A real-shell regression with a path containing spaces
checks that contract. The environment is captured privately, never logged.

This correction uses the package's normal startup script. It changes no solver
settings, results or acceptance criteria. Both failed attempts remain failures;
neither produced a fluid solution. See the distribution's upstream
[configuration documentation](https://sources.debian.org/src/openfoam/1912.200626-3/doc/Config.md/)
for positional-argument handling.
