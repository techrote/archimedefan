# Executed coarse helical-rotor comparisons

Six discrete steady laminar model states pass the declared iterative,
conservation, boundary-kinematic and qualified native-load checks. They do
not have a spatial error interval or physical fan validation. The actual
pressure and shaft-input differences are retained without converting them
into a prototype performance ranking or an efficiency claim.

The complete protocol, boundary conditions and initial failures are in
[OPENFOAM_ROTOR_PILOT.md](OPENFOAM_ROTOR_PILOT.md). The explicit continuation
contract is in [OPENFOAM_ROTOR_CONTINUATION.md](OPENFOAM_ROTOR_CONTINUATION.md).
The table and figure below come from the executed fields, not the separate
reduced blade-element model or assumed tip-loss coefficients.

## Matching and numerical scope

Both geometries have the same six exposed helical blades, 20 mm hub radius,
78 mm blade-tip radius, 81 mm housing radius and inlet/outlet positions
z=−0.32/+0.80 m. The rotor occupies z=−0.03 to +0.03 m. Adding the 78–80 mm
band leaves a 1 mm external annulus; removing it opens the complete 78–81 mm
free-tip region. This is an equal-blades comparison, with deliberately
different open fluid area outside the blade tips. The housing flow is
actually distributed by the solver.

Every condition uses speed magnitude 10 RPM, signed angular velocity
−1.0471975512 rad/s, density 1.2 kg/m³ and viscosity 1.81e−5 Pa·s. Positive
CAD twist and positive-z delivery require this negative signed rotation.
The inlet has a flux-normalized parabolic axial profile and zero swirl;
outlet static pressure is zero. These are declared low-Reynolds-number
numerical inputs, not operating recommendations. A directly matched
60-degree cyclic passage excludes modes that break sixfold symmetry.

The same actual mesh bytes are used at all three flow points for each
variant. The coarse mesh passes topology and quality checks, but the banded
gap faceting bound is approximately 4.04% of clearance. This accepted
coarse-geometry exception remains explicit. Mesh validity, iterative
convergence and qualification of the force implementation are distinct
from spatial convergence of these rotor solutions. Terminal-domain
sensitivity and any unsteady or turbulent physical behavior are unresolved
by this six-point collection.

## Actual accepted points

The pressure is **outlet minus inlet area-mean static pressure at the stated
far terminal planes**, including duct losses. It is not an ISO fan-static
pressure definition. The separately retained pressure-work flux uses
actual solver face flux; it need not equal flow multiplied by the
area-mean pressure difference in a nonuniform field.

Shaft input is the signed value `−Omega * Mz`, where `Mz` is native total
fluid-on-solid rotor torque, including pressure and viscous contributions.
Only the axial moment is multiplied by six to reconstruct the full rotor.
The sign is independently qualified with reversed annular rotation.

| Total housing flow (L/s) | Banded terminal pressure (mPa) | Free-tip terminal pressure (mPa) | Banded signed shaft input (µW) | Free-tip signed shaft input (µW) |
|---:|---:|---:|---:|---:|
| 0.1 | 0.690222 | 0.973727 | 5.020609 | 1.516959 |
| 0.3 | −0.340822 | 0.119456 | 4.842780 | 1.432012 |
| 0.6 | −2.249571 | −1.392560 | 4.601712 | 1.119152 |

![Six accepted coarse model states](../../results/openfoam_rotor/coarse_comparison/coarse_comparison.svg)

Markers identify actual accepted solutions; dotted lines are visual guides.
There is no fitted fan curve, interpolated shutoff point, efficiency or
spatial confidence interval. Negative terminal pressure remains a valid
diagnostic under the imposed inlet flow and selected duct boundaries, but
does not represent positive useful fan head across those terminals. The
common positive-terminal-pressure pair is 0.1 L/s. Its pressure and torque
remain conditional coarse model results.

The complete machine-readable records are
[comparison.json](../../results/openfoam_rotor/coarse_comparison/comparison.json)
and [comparison.csv](../../results/openfoam_rotor/coarse_comparison/comparison.csv).
Each accepted row includes actual field, mesh, input, reduction, native
force-table, executable and qualification hashes; original residual and
state-change checks; signed pressure/viscous moments; and restart provenance
where applicable. No rotor safety conclusion is attached to any point.

## Failed originals and bounded continuations

The original 0.6 L/s cases completed 2,000 iterations. Their initial CI
reducer failed because an explicitly zero-gradient inlet-pressure patch
omitted a redundant value list. Correct read-only evaluation from actual
owner addressing established that both original field pairs passed the
unchanged numerical criteria. The failed reducer receipts remain preserved.

All four original 0.1/0.3 L/s attempts completed 2,000 iterations but failed
the declared velocity-change and significant-residual criteria. Their
final pressure values were never promoted to accepted results. Each was
then continued once, in a fresh case, from its exact saved 2,000 state to
3,000. Only the declared start/end iteration controls changed. Numerical
schemes, physical inputs, boundary conditions, mesh and acceptance limits
were retained. The restart fields were copied byte for byte and separately
preserved outside the solver's purge schedule.

All four continuations passed at 3,000, with two-state comparisons at
2,900/3,000. Their velocity L2 changes were approximately 1.96e−7 to
5.14e−7, below the unchanged 1e−5 limit. The largest final pressure residual
was approximately 6.14e−9, below 1e−7. Every native axial-moment change was
below 1.8e−8, against the separate 1e−5 screen. These later successes do not
alter the original rejected classifications. The comparison JSON retains
all four rejected predecessors and explicit links from each accepted
continuation to its original attempt.

Original evidence is retained under `results/cfd_rotor/raw_pilot5291` and
`results/cfd_rotor/raw_lowq482142`. The continuation campaign is Actions run
48217576009, source commit `7d0aae1ae83c61343208bba232264fddb6b8876c`.
Its complete downloaded artifact trees and reassembly manifests are
preserved under `results/cfd_rotor/raw_continuation482175`, separately from
the original attempts. Native force replay uses
the exact qualified maintained OpenCFD 1912.260127 executable and libraries,
on unchanged saved fields; it does not re-solve the flow.

## Actual axial flow inside and outside the blade tips

`scripts/reduce_rotor_axial_partition.py` reads actual internal volumetric
`phi` on the mesh-aligned z=0 plane. It orients each face toward +z and
retains forward and reverse contributions before summation. It verifies
the actual MRF dictionary, volumetric-flux dimensions, original input/mesh
hashes and the frame-normal flux. Rotation about z has no normal component
on these constant-z faces, so relative and inertial axial flux coincide.
Total plane flow closes against delivered flow to within 4.45e−10 relative
for all four collected cases. No solver is rerun.

The bins follow actual **vertex rings**: 20–78 mm blade passage, 78–80 mm
tip-to-ring-outer region, and 80–81 mm outer gap. The banded 78–80 mm bin is
solid and has no fluid faces. No face crosses a bin boundary in these cases;
the reusable reader reports such faces explicitly and rejects silent
assignment. Polygonal areas are not rescaled to ideal circular annuli.

This distinction matters: the outer-gap polygons extend approximately
20.96 µm inside the nominal 80 mm inner circle; the free-tip 78–80 mm
polygons extend approximately 20.39 µm inside 78 mm. These independently
reproduced faceting distances describe the actual topology and do not
constitute a flow-error estimate or exact circular-radius clipping.

The following values combine both bins outside the 78 mm blade-tip ring.
Forward and reverse columns are nonnegative magnitudes, with net equal to
forward minus reverse. Units are µL/s, while the imposed total flows are
100 or 600 mL/s.

| Total flow (L/s) | Geometry | Forward outside-tip axial flow (µL/s) | Reverse outside-tip axial flow (µL/s) | Net outside-tip axial flow (µL/s) | Net fraction of total flow (%) |
|---:|---|---:|---:|---:|---:|
| 0.1 | Banded | 0 | 47.288687 | −47.288687 | −0.047289 |
| 0.1 | Same blades, free tip | 2798.756688 | 1299.495385 | 1499.261303 | 1.499261 |
| 0.6 | Banded | 58.094077 | 0 | 58.094077 | 0.009682 |
| 0.6 | Same blades, free tip | 11114.154194 | 10.791236 | 11103.362958 | 1.850560 |

At 0.1 L/s, the blade-passage plane also has simultaneous forward and reverse
flux: banded 107291.385468/7244.096825 µL/s and free-tip
108977.692938/10476.954286 µL/s. A small net value can therefore hide
substantial opposing contributions. The per-bin records and every selected
face are retained in
[axial_partition](../../results/openfoam_rotor/axial_partition), with a
compact [summary](../../results/openfoam_rotor/axial_partition/summary.json).

These are **axial throughflow and reversal observables**. They do not
identify pressure-side-to-suction-side tip leakage, determine whether a
parcel re-enters the blade region, or establish instability. The difference
between outside-tip fractions is not a leakage-reduction percentage or a
performance gain. Independent audits reproduced every selected face,
owner–neighbour orientation, bin flux, frame correction and total closure,
as well as the positive-pressure pair's restart and native-load provenance.

## Reproduce the reductions and figure

No OpenFOAM solve is needed to redraw the preserved six-point figure:

```bash
python scripts/collect_rotor_coarse_comparison.py --plot-only
python scripts/collect_rotor_axial_partition.py
```

To rebuild the six-point records from raw evidence, first verify and extract
the committed archive parts. Edit the path-only specification
`configs/cfd_coarse_comparison_sources.json` to point at those exact case,
read-only reduction and native-replay directories under a chosen root.
Then run:

```bash
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONPATH=src \
  python scripts/collect_rotor_coarse_comparison.py --case-root /path/to/extracted-evidence
```

The collector refuses changed fields, solver inputs or mesh bytes, mismatched
reduction/native receipts, altered accepted/rejected status, or a different
mesh at another flow point. It also checks the fixed-speed and physical
geometry matching contract. The case map contains only paths and labels;
it does not supply pressures or torques.

For an individual accepted case, extract the exact raw fields and run the
read-only plane reducer into a fresh directory outside that case:

```bash
OPENBLAS_NUM_THREADS=1 PYTHONPATH=src python scripts/reduce_rotor_axial_partition.py \
  --case /path/to/immutable/flow --output /path/to/new-plane-audit \
  --flow-reduction-json /path/to/verified/flow_reduction.json
```

The output includes every face, original field/input/mesh hashes and a
separate acceptance result. A new geometry, plane or case requires its own
checks; the four reported successes are not a general guarantee.
