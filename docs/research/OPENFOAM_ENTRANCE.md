# Finite-end annular throat experiment

## Question and evidence boundary

The verified periodic annular benchmark removes both ends of the gap. Its
Poiseuille and Couette solutions therefore cannot determine entrance loss,
expansion, upstream swirl development or pressure recovery. This experiment
adds explicit ends to a deliberately simple rotating cylinder and stationary housing throat problem and solves it with the same installed OpenFOAM 1912
incompressible finite-volume solver.

This is a conditional numerical boundary-value problem. It is not a
reconstruction of the fan: the inner cylinder continues through both chambers,
whereas a real band has finite rotating end faces and is attached to blades.
Blade wakes, free-tip leakage, reingestion into blade passages, acoustics and
nonperiodic rotor/housing interaction are absent. No coefficient from this
experiment is inserted into the fan scenario model as a calibrated loss.
The diagnostic RPM values are computational inputs, not proposed operating
limits or rotor qualification.

The periodic solver verification is documented in
[OPENFOAM_BENCHMARK.md](OPENFOAM_BENCHMARK.md). Numerical convergence of the
finite-end problem remains distinct from validation against a physical fan.

## Geometry, material and boundary conditions

The continuous inner cylinder has radius 80 mm. The stationary throat has
inner radius 81 mm, giving a 1 mm gap. Throat lengths are 5, 20 and 60 gap widths.
Each upstream/downstream chamber has radius 85 mm by default and length 10 gap
widths; these chosen chamber dimensions are explicit editable assumptions.
The outer wall contracts and expands through stationary sharp shoulders at
the throat ends. The inlet and outlet lie at the far chamber planes.

Density is 1.2 kg/m³ and dynamic viscosity 1.81e-5 Pa·s. The solver uses steady,
laminar, incompressible Navier–Stokes equations. A one-cell angular wedge
represents axisymmetric three-component velocity, including swirl. It cannot
resolve nonaxisymmetric disturbances or demonstrate transient stability.
The final fields must pass mesh, iterative-state and cellwise flux checks.

| Boundary | Specified quantity |
|---|---|
| Inner cylinder | Rotating no-slip velocity, with the same cylinder continuing through both chambers |
| Outer chamber walls, throat and shoulders | Stationary no slip |
| Inlet | Fixed static pressure; natural pressure-driven normal velocity with `pressureInletOutletVelocity` |
| Incoming tangential velocity | Upstream circular Couette profile evaluated at actual mesh face centres |
| Outlet | Fixed static pressure 0; zero-gradient velocity on outflow |
| Wedge sides | OpenFOAM wedge constraints |
| Body force | None |

The continuum inlet swirl matches the inner and outer wall velocities. This
avoids imposing a plug velocity directly against a no-slip wall. The normal
inlet velocity is not prescribed as uniform and is not inferred from a target
flow. OpenFOAM determines it from the pressure-driven solution.

The chosen pressure differences are G times the throat length, with G = 10 or
100 Pa/m. Here G is a convenient pressure-input scale, not a claim that the
actual pressure gradient is uniform throughout the finite domain. The
reference Poiseuille calculation applies the entire end-plane pressure
difference across the throat length alone. Its reference flow omits chamber
resistance and all entrance/exit effects.

These are **fixed static-pressure boundaries**, not an imposed total-head
difference. Changing cylinder RPM also changes the incoming Couette angular
momentum and kinetic-energy flux. A rotating/nonrotating contrast therefore
does not isolate ring windage, an entrance benefit, or rotor-added swirl.
The reduction retains actual signed pressure work, axial/swirl/radial kinetic
flux and angular-momentum flux at both boundaries. Those terms are not a
closed energy ledger: wall work, dissipation and viscous stress work at the
open planes are not included, and no efficiency is calculated.

The advecting volume flux is the solver's pressure-corrected `phi`. On this
collocated discretisation, saved boundary `U` dotted with the face area need
not reproduce `phi` exactly. The reduction reports their signed and absolute
differences and an alternate kinetic flux using `phi/area` for the normal
velocity. This is a postprocessing consistency diagnostic, not an additional
physical energy source or a replacement for actual `phi` conservation.

Uniform static pressure and a Couette swirl profile do not prescribe radial
equilibrium at the inlet: equilibrium would require dp/dr = rho·u_theta²/r.
For the chosen 80–85 mm chamber and 10 RPM diagnostic case, that omitted
radial pressure span is approximately 0.0001701 Pa, or 0.3402% of the smallest
0.05 Pa axial input. The flow can therefore adjust radially near the inlet.
This is another explicit boundary assumption, particularly relevant to very
small rotating/nonrotating flow differences. The receipt reports the span;
it does not reinterpret it as a numerical error or silently alter the BC.

## Reproducible discretisation and convergence protocol

The throat has three axial blocks. Its two end blocks each span the smaller
of 5 gap widths and 40% of the throat length; the middle block spans the
remainder. Each block has N radial cells, one angular cell and 2N axial cells.
Axial grading concentrates cells near both throat ends. Each chamber adds
2N axial cells and 5N radial cells. The full default mesh has 26N² cells:
1,664 at N=8, 6,656 at N=16 and 26,624 at N=32. The radial and axial refinements are
coupled; this does not independently identify their error contributions.

`blockMesh` creates the mesh and `checkMesh` must report `Mesh OK`. A second
reader reconstructs actual cell volume centroids from signed tetrahedra and
requires closed, consistently oriented, convex planar cell faces. Total mesh
volume must agree with the independent polygonal-wedge volume to 1e-9
relative. No nominal radial centre is substituted for an executed cell.

The solver uses SIMPLE, pressure GAMG, smooth velocity solves and linear
spatial interpolation, with corrected surface-normal gradients. All
dictionary inputs, the initial fields after mesh-dependent inlet construction,
the actual mesh and the runtime are saved. Every campaign snapshots its
source files. New studies require a fresh output directory so a rerun cannot
overwrite an older receipt.

An optional `--initial-from-study` uses the installed OpenFOAM 1912
`mapFields -mapMethod interpolate` utility to initialize a refined case from
a previously converged case with identical physical inputs and boundaries.
Only mapped internal `U` and `p` are retained; the exact target boundary data
are restored. Source field/audit hashes and the mapper log are recorded. This
is a startup aid, with no volume-conservative interpolation claim. The refined
case must still execute its own solver and pass every convergence/flux gate.
The N8-to-N16 startup check reproduced the independently initialized N16
flow to approximately 4.2e-11 relative after solving.

The actual 26,624-cell mesh audit was also repeated with compact cell-local
topology bookkeeping. It retains all closedness, convexity and signed-volume
checks while avoiding a global Python edge dictionary; the measured peak RSS
for that read-only audit was about 58 MiB. Earlier interrupted preparations
are retained separately and are not reported as solved fine-grid cases.

The first zero-swirl pilot reached a roundoff-only circumferential component
of approximately 4e-16 m/s. Its normalized residual remained large despite
velocity/pressure changes near 1e-11 and cellwise flux closure near 1e-11.
The original blanket residual stopping attempt is preserved as a failed
protocol. Before the subsequent sweep, the following replacement was declared:

- Run a stated iteration budget and retain two final states at least 100
  iterations apart.
- Require initial residuals no larger than 1e-8 for pressure and every
  significant velocity component over the final 20 component solves.
- Exclude a component only if its maximum magnitude is below the larger of
  1e-14 m/s and 1e-10 times the maximum vector speed; record the threshold,
  actual magnitudes and exclusions.
- Require relative velocity L2 change, maximum velocity change, pressure
  change divided by imposed pressure, and outlet-flux change each below 1e-7.
- Assemble every internal and boundary face flux with owner/neighbour signs.
  The sum of absolute cell imbalances, divided by axial flow, must be below
  1e-6. A small global inlet/outlet residual alone is insufficient.
- Require positive throughflow and less than 1e-4 reverse-flow fraction at
  the outlet.

This retains the significant-component residual target and adds independent
state checks. A failed check leaves the case failed; it is not rescued by an
attractive flow value. A fixed-point convergence result does not establish
uniqueness or stability of a steady solution.

## Spatial, long-domain and boundary-placement checks

The downstream throat profile is compared with the exact annular profile
scaled to the **actual computed flow**. The pressure gradient over
z/L = 0.6–0.8 is compared with the corresponding fully developed gradient.
For L/gap ≥ 50, a separate recovery screen requires both profile and gradient
agreement within 1%. This tests recovery of the expected interior behaviour;
it does not assert that the entire finite domain has fully developed flow.

Spatial qualification requires executed refinement of selected short and
long cases. Report flow changes, observed orders only when monotonic and
supported by the actual grids, and a clearly conditional discretisation
estimate. Iterative residuals are not used as spatial error bars. The angular
wedge also approximates curved walls with planar faces, so an angular
refinement check is needed to bound that separate geometry contribution.

Selected chamber lengths are varied to expose boundary-placement dependence.
Extending a viscous chamber also changes the physical computational domain;
its additional resistance must not be mislabeled purely numerical error.
An excess pressure defined by subtracting the throat-only Poiseuille drop
would include chamber viscous resistance, contraction/expansion effects and
the chosen inlet state. It would be Reynolds-dependent and would not be a
calibrated prototype entrance coefficient.

## Preserved exploratory cases

Earlier `sharp_uniform` cases placed a uniform axial inlet directly at the
throat. This creates incompatible velocity data at its no-slip corners.
Although their iterative and mass checks pass, the short low-pressure case's
flow changed by about 5% between 8 and 16 radial cells. Those fields are retained
as an unresolved boundary-condition sensitivity study. No physical entrance
coefficient or converged wall torque is inferred from them.

An upstream-only 30 RPM chamber pilot also failed the declared convergence
audit after 1,000 iterations. It remains failed. The later two-ended 0/10 RPM
study is a separately specified diagnostic problem; neither case selection
nor numerical convergence supplies a rotor operating recommendation.

## Run and inspect

With the same dependencies as the periodic OpenFOAM runner:

```bash
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python scripts/run_openfoam_entrance.py \
  --cells 16 --iterations 4000 --output artifacts/finite-end-new-run
```

A fully explicit selected case is:

```bash
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python scripts/run_openfoam_entrance.py \
  --case L5_G10_rpm10 --cells 16 --iterations 4000 \
  --upstream-length-over-gap 10 --downstream-length-over-gap 10 \
  --output artifacts/finite-end-selected-new-run
```

`--generate-only` saves a prepared status, not an execution claim. The actual
mesh must exist before the runner can construct the inlet profile and initial
fields; running a raw prepared directory manually skips that recorded step.
Each executed case retains `U`, kinematic `p`, volumetric `phi`, mesh, logs,
input hashes, convergence audit and section/cell CSVs. `entry_study.json`
records failures alongside completed cases. Numerical review should read
these receipts before interpreting a graph.

## Method sources

- OpenCFD [pressureInletOutletVelocity](https://doc.openfoam.com/2306/tools/processing/boundary-conditions/rtm/derived/inletOutlet/pressureInletOutletVelocity/): natural normal inlet velocity and optional tangential field.
- OpenCFD [pressureInletUniformVelocity](https://doc.openfoam.com/2306/tools/processing/boundary-conditions/rtm/derived/inlet/pressureInletUniformVelocity/): the explicitly uniform condition used in the preserved exploratory model.
- OpenCFD [rotatingWallVelocity](https://doc.openfoam.com/2306/tools/processing/boundary-conditions/rtm/derived/wall/rotatingWallVelocity/) and [wedge](https://doc.openfoam.com/2306/tools/processing/boundary-conditions/rtm/constraint/wedge/) conditions.
- Sparrow and Lin, 1964, [The Developing Laminar Flow and Pressure Drop in the Entrance Region of Annular Ducts](https://doi.org/10.1115/1.3655963). The retrieved abstract establishes the relevance of annular entry development; this laboratory has not reproduced or validated against the paper's full numerical tables.
- NASA/NPARC [spatial convergence guidance](https://www.grc.nasa.gov/www/wind/valid/tutorial/spatconv.html): distinguish observed discretisation convergence from physical validation.


## Executed result set

The final collector contains **22 actually executed chamber cases**: 18 pass
the declared iterative-state and cellwise-flux criteria, and four original
higher-pressure cases fail the outlet-reversal criterion. These counts refer
to iteration/flux acceptance. The separate long-throat recovery screen and
spatial sensitivity remain visible in each row. In particular, the coarse
N8 long-throat case passes iteration/flux checks but fails the 1% interior
recovery screen; its flow ratio above one is a discretisation warning, not
a physical gain.

The twelve-case N16 baseline varies L/g = 5, 20 and 60; G = 10 and 100 Pa/m;
and RPM magnitude = 0 and 10. All use 10g upstream/downstream chambers. The
selected refinements, inlet/outlet extent changes and angular halving were
executed after that baseline. Raw final fields, meshes, inputs, full logs,
source snapshots and original failed receipts are archived per case under
`results/openfoam_entry/raw_cases/`. No failed case is silently replaced by
a later accepted domain variant.

At G = 10 Pa/m, the following accepted results illustrate the finite-end
effect within this specified boundary-value problem:

| Throat L/g | Grid N | RPM magnitude | Actual outlet flow [m³/s] | Q / throat-only fully developed Q |
|---:|---:|---:|---:|---:|
| 5 | 16 | 0 | 1.860385858e−5 | 0.79888816 |
| 5 | 16 | 10 | 1.860194609e−5 | 0.79880603 |
| 5 | 32 | 0 | 1.840439237e−5 | 0.79032267 |
| 5 | 32 | 10 | 1.840248861e−5 | 0.79024092 |
| 20 | 16 | 10 | 2.202426946e−5 | 0.94576768 |
| 60 | 16 | 10 | 2.296640600e−5 | 0.98622497 |
| 60 | 32 | 10 | 2.282097825e−5 | 0.97998000 |

For the selected short and long refined cases, the throat-only calculation
therefore overstates computed flow: the actual/reference ratios are about
0.790 and 0.980. The difference includes the declared chambers, inlet state,
contraction and expansion. It does not measure the real fan's ring-housing
bypass, whose rotating end faces and interaction with blade passages are
absent.

![Executed finite-end conditional results](../../results/openfoam_entry/finite_end_comparison.svg)

### Spatial and angular sensitivity

| Selected family | N16-to-N32 absolute-flow change, relative to N32 | Descriptive three-level order | Conditional fine-grid GCI, factor 1.25 |
|---|---:|---:|---:|
| L/g 5, 0 RPM | 1.08380% | 1.47861 | 0.75820% |
| L/g 5, 10 RPM | 1.08386% | 1.47509 | 0.76113% |
| L/g 60, 10 RPM | 0.63725% | 1.91968 | 0.28619% |

These estimates come from the actual N8/N16/N32 sequence with radial and
axial counts refined together. The Richardson/GCI calculation assumes that
these three grids follow one asymptotic error law; that assumption has not
been independently established. The estimates are neither measurement
confidence intervals nor guaranteed bounds. The data support reporting the
observed grid changes; they do not justify a blanket claim of grid independence.

The N32 long-throat case recovers the actual-Q-scaled Poiseuille profile
with maximum discrete section L2 difference 0.0923%; its interior pressure
gradient is 0.9980526 times the developed reference, a 0.1947% difference.
Both pass the predeclared 1% recovery screen. The selected N16 short rotating
case changes flow by −0.0004116% when the wedge angle is halved from 0.125°
to 0.0625°, with physical dimensions and radial/axial counts fixed. That is
a selected angular-faceting diagnostic, not a bound for all geometries.
There is no half-angle zero-RPM companion, so this single absolute-flow
check does not quantify the paired RPM contrast's angular uncertainty.

### Paired rotation contrast

For the short G = 10 Pa/m case, the 10-versus-0 RPM relative flow contrasts
are −0.0171635%, −0.0102801% and −0.0103440% on N8, N16 and N32 respectively.
The paired sequence is nonmonotone. Its final change is about 0.619% of the
small N32 contrast magnitude, but no monotonic Richardson order is inferred
from this contrast. Using absolute differences would produce a misleading
high apparent order. The absolute-flow uncertainty cannot simply be
substituted for the uncertainty of a correlated paired difference.

This tiny contrast is not an isolated rotational advantage or penalty.
Changing RPM changes both the rotating wall and prescribed incoming swirl.
The uniform-static-pressure inlet also omits the Couette radial-equilibrium
pressure profile. The result is conditional on those choices, and the 60°
rotor study is a separate physical/numerical problem.

### Boundary/domain variants and retained failures

At L/g = 5, G = 100 Pa/m and 10 RPM, doubling only the upstream chamber
length from 10g to 20g changes flow by −0.44494%; doubling only the downstream
chamber changes it by −0.94156%. Both variants pass the same iteration and
flux checks. The chamber cell counts remain fixed, so the variants change
physical viscous resistance, boundary placement and chamber cell spacing
together. They are conditional domain sensitivities, not isolated estimates
of artificial-boundary error or demonstrations of domain independence.

The original L/g = 20 and 60, G = 100 Pa/m cases at both 0 and 10 RPM have
nonzero outlet reverse-flow fractions above the declared 1e−4 threshold.
Their fractions range from 0.000723 to 0.003471 and they remain rejected.
The separate L/g = 60, G = 100 Pa/m, 10 RPM case with a 20g downstream chamber
passes the original gate, with Q = 2.253182767e−4 m³/s and Q/Q_developed =
0.96756328. The changed domain does not retrospectively qualify the original
case. The longer-domain result also passes the interior recovery screen.

The receipts include an algebraic excess-static-pressure diagnostic,
Delta-p minus the throat-only developed resistance times actual Q. Its
dimensionless coefficient uses actual mean throat speed. It contains chamber
viscous loss and the selected inlet state, and varies strongly with Reynolds
number and discretisation. For example, the N16 short 10 RPM values are
approximately 12.40 at G = 10 Pa/m and 2.13 at G = 100 Pa/m. This is not a
constant entrance-loss coefficient, and none of these values calibrates the
fan model. The coarse long case even produces a negative numerical excess,
which is another reason to retain the refinement evidence before interpreting
small resistance differences.

### Interrupted-run and development provenance

The short N32 zero-RPM solve completed its 6,000-iteration budget uninterrupted.
The rotating original was interrupted after a complete state at iteration
3,100. A fresh directory explicitly forked that state, retained source/log/
input hashes and continued to 6,000. Its 5,900/6,000 states independently pass
the same final criteria. The original 3,100 directory, restart receipt and
completed successor are separately preserved; the original is not labelled
a completed 6,000-iteration solve.

`development_history.json` additionally indexes complete raw witnesses for
the original blanket-residual failure, two unresolved sharp-inlet grid
levels and the failed upstream-only 30 RPM pilot. The original exploratory
reports are preserved verbatim in `development_reports/`; their provisional
labels do not override the final scope or independent review. This history
explains method changes without treating a solver failure as a physical
performance result.

### Reproduce the evidence reduction

The solver commands above create fresh experiments. To reproduce the saved
evidence reduction from the original case directory structure, run:

```bash
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONPATH=src \
  python scripts/collect_openfoam_entry_evidence.py --archive
PYTHONPATH=src python scripts/collect_openfoam_entry_history.py
python scripts/plot_openfoam_entry_evidence.py
```

Each per-case ZIP contains an `archive_content_sha256.json` for its individual
files; the top-level JSON records the ZIP hash and byte count. The compact
cell-profile CSV is omitted as a duplicate: it can be regenerated from the
archived actual fields and mesh. The independent auditor uses its own
closed-prism formulae, face orientations and full phi assembly, rather than
calling the collector's profile calculations.
