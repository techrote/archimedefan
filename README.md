# ARCHIMEDEFAN — computational research laboratory

**Experimental · Draft / HOLD · No physical rotor qualification**

An editable, reproducible laboratory for the co-rotating ring-shrouded fan
concept. It compares the banded geometry with explicitly matched free-tip
controls, keeps independent conventional axial references separate, and records
which results are numerical verification, assumed aerodynamic scenarios or
synthetic measurement demonstrations.

The starting repository contained two concept documents and reported an
approximately **160 mm diameter × 60 mm deep** prototype. It supplied no prototype
CAD, measured RPM, calibrated pressure-flow curve, shaft torque, sound-power
dataset or material qualification. The models here are **parametric research
proxies**, not a reconstruction of a measured rotor.

The central finding is that **an aerodynamic advantage is unresolved**.
Removing the ordinary free blade-tip gap is a geometric consequence, but the
outer ring-to-housing gap remains. Assumed leakage benefits compete with bypass,
ring windage, area changes and blade losses. The calculated efficiency difference
changes sign across explicitly chosen closure assumptions; those scenarios do
not establish a physical probability of improvement.

Read the [integrated research results](docs/research/RESULTS.md) for the actual
comparative findings, uncertainty interpretation and retained failures. It
distinguishes completed numerical evidence, retained rejected cases and physical
questions that remain open.

The [executed OpenFOAM record](results/openfoam/execution_receipt.json) contains
eight annular base-flow cases, raw solver fields and mesh-angle/radial refinement.
An [independent audit](docs/research/OPENFOAM_AUDIT.md) reconstructs cell geometry
and every face flux using a separate calculation. These are verified simple-flow
solutions. Additional records retain six rotating-frame cases, eight qualified
native-force cases, and a 22-case finite-end annular collection with 18 accepted
and four rejected final-study cases. Six accepted coarse blade-sector states
compare the banded and same-blade free-tip proxies at three imposed flows. In
this steady laminar, 10 RPM numerical study, the banded proxy has lower terminal
static-to-static pressure rise and higher signed shaft input at all three
sampled conditions. The two higher-resolution attempts reached their declared
40-minute solver timeouts and remain rejected. No spatial error interval or
physical fan-performance ranking is established. See the
[actual blade-sector results](docs/research/OPENFOAM_ROTOR_RESULTS.md).

The [audited CAD models](results/geometry/audited_cad_models.zip) include eight
individually checked fused models, editable configurations/SCAD and the exact
audit records. The [full research report](docs/research/RESULTS.md) connects the
geometry, flow, structural and measurement studies without transferring results
between incompatible regimes or pressure definitions.

## Open the editable laboratory

Use Python 3.12, the Linux/Windows qualification target:

```sh
python -m venv .venv
# Activate the environment using your shell's normal command.
python -m pip install -r requirements-lock.txt
python -m pip install --no-deps -e .
python -m archimedefan serve --open
```

On Windows, `000SETUP.bat` and `000LAB.bat` provide setup and launch shortcuts
for an installed Python interpreter. This is an editable source application.
The browser interface runs locally and includes its own assets.

| Laboratory area | What you can edit or investigate |
|---|---|
| Geometry | Ring, hub, housing gap, blade count/thickness/twist/sweep, root collar and splitter dimensions; eight reference presets; orbitable 3D mesh; JSON, OpenSCAD, OBJ and preview STL |
| Fan comparisons | Matched helical controls, explicit assumed section/loss parameters, pressure-flow and shaft-power curves, unsupported-domain gaps, paired closure sensitivity equal-shaft-power and equal-flow/pressure matching |
| Ring–housing flow | Conservative radial finite volumes, independent exact annular Poiseuille/Couette solutions, grid refinement, flow, torque, dissipation and model-validity flags |
| Executed CFD | Inspect eight archived annular OpenFOAM cases and a separate fixed blade-pilot pressure/native-work record, with actual profiles, analytic overlays, numerical gates and source hashes; loading evidence runs no solver |
| Structural screening | Sparse ideal-annulus elasticity, independent closed solution, plane-stress/plane-strain assumptions, displacement, stress, mass and rotational energy; a separate dimensionless stiffness/mass counterexample |
| Measurements | Labelled CSV import, calibration and covariance, settled repeats, paired comparisons, distinct electrical/shaft efficiencies and downloadable uncertainty records |
| Study design | Target effect, paired covariance, shared-error floor, modelled detection assurance and the distinction between net performance and mechanism identification |
| Evidence & methods | Claim status, primary literature, model boundaries and reproduction commands |

The separate conventional axial geometries use their own chord, pitch and
section parameters. The interface explicitly refuses to assign them the helical
aerodynamic model.

## Make comparisons that answer a defined question

Removing a finite-thickness band cannot preserve blade span, housing diameter,
tip clearance and swept area simultaneously. The defaults therefore provide
three different controls, plus two splitter variants:

| Geometry | Held equal to the banded baseline | Deliberate change |
|---|---|---|
| Banded baseline | Reference proxy | Rotating band and outer housing gap |
| Small / large splitters | Main blades, hub, band, housing | Added outer-passage solidity and blockage |
| Same exposed blades and housing | Main blade surfaces, hub, stationary bore | Band removal leaves a larger free-tip gap |
| Same rotor envelope | Outside rotor diameter and housing | Free blades extend to the former band's outer radius |
| Same exposed blades and running gap | Main blade span and nominal clearance | Stationary bore shrinks |
| Independent axial straight / swept | Nominal rotor envelope and gap | Different chord, section, pitch and solidity; not an isolated ring-effect control |

The interface and exported JSON contain actual dimensions and areas for each
edited family. These references are not optimized commercial products.

**Equal speed**, **equal useful flow**, **equal shaft input**, **equal electrical
input** and **equal acoustic output** are different comparisons. The equal-power
tool fixes useful flow and shaft power, then solves a separate numerical RPM
for every geometry. Constant voltage is not used as a substitute for these
matching conditions. The same-duty tool instead holds useful flow and model
static-to-static pressure, then compares the separately solved speeds and shaft
inputs. This model pressure is not automatically a standardized fan-static
measurement.

## Execute the research campaign

```sh
python -m archimedefan campaign --out artifacts/run-001 --samples 128 --seed 50401
python -m unittest discover -s tests -v
```

Use a new or empty output directory. The campaign produces geometry reports,
the 5,040-case declared geometry-validity sweep, fan scenarios, unsupported
points, finite-volume convergence, a gap sweep,
paired closure draws, matched-power and matched-duty results, ideal-annulus verification,
dimensionless tip-coupling scenarios,
synthetic measurement reduction, nonlinear uncertainty checks, scientific
figures, prospective experiment design, source hashes and an artifact manifest. A failed stage leaves an
explicit failure record.

To package matching tracked source and completed evidence together:

```sh
python -m archimedefan bundle --campaign artifacts/run-001 --out artifacts/archimedefan-research.zip
python -m archimedefan verify-bundle artifacts/archimedefan-research.zip
```

The bundle builder requires a Git checkout, checks that the campaign and current
numerical source hashes agree, and verifies the evidence manifest. The resulting
ZIP can be extracted and used without Git. Its SHA-256 manifest checks internal
byte integrity; it is not a signed certificate or independent physical evidence.

Useful individual entry points:

```sh
python -m archimedefan geometry --config configs/geometry-banded.json --out artifacts/my-geometry
python -m archimedefan compare --geometry configs/geometry-banded.json --out artifacts/fan-scenarios.json
python -m archimedefan duty --flow 0.075 --pressure-factor 1 --out artifacts/same-duty.json
python -m archimedefan gap --out artifacts/gap.json
python -m archimedefan structure --config configs/structure_annulus.json --elements 128 --out artifacts/annulus.json
python -m archimedefan reduce my-observations.csv --config my-calibration.json --out artifacts/reduced.json
python -m archimedefan plan --config configs/experiment_design.json --out artifacts/design-plan.json
```

Fused CAD requires OpenSCAD. The independent CFD runner requires OpenFOAM:

```sh
python -m archimedefan.geometry_experiments --output artifacts/fused-comparison --fused
python -m archimedefan.cad configs/geometry-banded.json --output artifacts/my-rotor.fused.stl
python scripts/run_openfoam_annulus.py --output artifacts/openfoam
```

Consult the corresponding method document for the exact external-solver scope,
environment, numerical acceptance criteria and execution status. Case generation
is not execution. A passing Python test suite does not imply that an external
CAD or CFD job passed.

## What the results establish

- **Geometry:** validity checks and independent surface/volume/inertia audits
  characterize the mathematical proxy and its tessellation. Preview component
  meshes overlap at joints; use the documented audited fused path for a
  computational solid. No export is a manufacturing or rotor-safety approval.
- **Aerodynamics:** the reduced model exposes competing mechanisms without an
  automatic band-efficiency bonus. Its polars and loss coefficients are
  uncalibrated, and it does not represent full rotor CFD, stall, sound generation
  or validated prototype performance.
- **Numerical verification:** refinement, limiting cases, conservation and exact
  solutions test the implemented equations. They do not validate the equations
  for the physical prototype.
- **Uncertainty:** aerodynamic scenario ranges express analyst assumptions.
  Measurement uncertainty instead propagates stated calibration and repeat
  information, including common errors; all supplied observation examples are
  explicitly synthetic.
- **Structure:** an ideal homogeneous annulus illustrates loads and sensitivity.
  Blade roots, joints, attachments, print anisotropy, defects, fatigue, creep and
  fracture remain outside that model. There are no strength allowables,
  certified margins or allowable rotor speeds.

Physical rotor qualification requires separate controlled engineering
evaluation. The speed fields in this software are mathematical scenario inputs.

## Research documentation

| Document | Purpose |
|---|---|
| [Workflow and reproducibility](docs/research/WORKFLOW.md) | Installation, commands, output interpretation, provenance and CI |
| [Evidence and claim ledger](docs/research/EVIDENCE.md) | Physically plausible mechanisms, unsupported claims, missing evidence and primary sources |
| [Geometry methods](docs/research/GEOMETRY.md) | Parameter equations, matching contracts, validation, tessellation and CAD audit |
| [Geometry sweep](docs/research/GEOMETRY_SWEEP.md) | Continuous minimum checks, 5,040 parameter combinations and six selected executed sweep-case CAD exports |
| [Aerodynamic methods](docs/research/AERODYNAMICS.md) | Equations, energy accounting, closures, applicability and sensitivity |
| [Same-duty comparison](docs/research/DUTY_MATCHING.md) | Fixed useful flow and model pressure, supported root searches and separately solved shaft input |
| [Executed aerodynamic record](docs/research/AERODYNAMICS_EXECUTED.md) | Actual numerical results and their source/environment record |
| [Independent OpenFOAM benchmark](docs/research/OPENFOAM_BENCHMARK.md) | External solver setup, mesh/refinement checks and execution limitations |
| [Independent CFD evidence audit](docs/research/OPENFOAM_AUDIT.md) | Separate geometry formulas, all-face flux balance and profile-error reconstruction from actual solver files |
| [Structural screening](docs/research/STRUCTURE.md) | Ideal-annulus verification, material assumptions and exclusions |
| [Free tip-coupling counterexample](docs/research/TIP_COUPLING.md) | Separate dimensionless stiffness/mass competition, with no physical frequencies or rotor limits |
| [Rotating-frame verification](docs/research/OPENFOAM_MRF_VERIFICATION.md) | Six actual annular cases, frame invariance and complete archived fields |
| [Native force verification](docs/research/OPENFOAM_FORCE_QUALIFICATION.md) | Eight exact wall-force/torque cases, frame/sign checks and qualified saved-field replay |
| [Blade-sector pilot](docs/research/OPENFOAM_ROTOR_PILOT.md) | Matched actual helical meshes, explicit laminar boundary conditions and separate convergence gates |
| [Blade-pilot evidence viewer](docs/research/BLADE_PILOT_BROWSER.md) | Fixed signed pressure and shaft-work diagnostics from the accepted coarse pair, with source-pinned data and no efficiency claim |
| [Conventional section study](docs/research/XFOIL_SECTIONS.md) | Exact XFOIL verification, 576 executed section records, transition assumptions and output-schema review |
| [Experimental methods](docs/research/EXPERIMENTS.md) | Instrumentation, calibrated measurements, covariance and data reduction |
| [Independent experimental review](docs/research/EXPERIMENT_REVIEW.md) | Pressure and flow observables, signed gap flux, mechanism discrimination and unquantified bias |
| [Prospective study design](docs/research/EXPERIMENT_DESIGN.md) | Paired effects, calibration floors, sample-size assumptions, preregistration and mechanism identifiability |

The [research qualification workflow](.github/workflows/research.yml) executes
Linux/Windows numerical campaigns, fused CAD audits, real Chromium/Firefox
interactions and an independent OpenFOAM benchmark. Check the separate job
conclusions and raw artifacts. Source-controlled results are retained under
[results/](results/); CI artifacts have a finite retention period.

## Historical concept record

The original [concept README](docs/original-concept-README.md) and
[design rationale](docs/design-rationale-2026-10-03.md) are preserved. Their
prototype anecdotes and electrical-input observations are historical reports,
not calibrated aerodynamic or structural evidence. Only the research branch is
changed; this work does not publish a qualified rotor design.

The **Executed CFD** tab displays the committed OpenFOAM fields and their independent audit. See [the archive viewer method](docs/research/ARCHIVED_SOLVER_VIEWER.md). The separate [finite-end annular study](docs/research/OPENFOAM_ENTRANCE.md) and [independent finite-entry review](docs/research/FINITE_ENTRY_AUDIT.md) retain boundary-placement and refinement limitations.

The independent conventional reference now also has an [isolated-section XFOIL workflow](docs/research/XFOIL_SECTIONS.md), with exact potential-flow verification before the viscous sensitivity grid. This does not supply a rotor performance curve or calibrate the helical-blade model. The [blade-sector mesh specification](docs/research/CFD_MESH_SPEC.md) links the executed matched refinement audits and their remaining flow-solver requirements.
