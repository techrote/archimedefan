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

