# Geometry design-space study

The executed study evaluates 5,040 combinations of band thickness, housing gap,
blade count, axial twist and outer splitters. Under its declared nominal
geometry assumptions, 2,192 combinations pass and 2,848 are rejected. These
outcomes describe the implemented geometric rules. They do not establish
printability, a structural envelope, an operating clearance or an allowable
speed.

The complete per-case inputs, rejection reasons and geometric integrals are in
[`sweep_cases.csv`](../../results/geometry/sweep_cases.csv). The machine-readable
[`sweep_summary.json`](../../results/geometry/sweep_summary.json) records the axes,
fixed assumptions, continuous constraint checks and independent integral audit.
The separate [`sweep_fused_witness.json`](../../results/geometry/sweep_fused_witness.json)
preserves the actual six-case CAD run, export hashes and an interrupted repeat.

![Fraction of sampled combinations passing nominal geometry rules](../../results/geometry/geometry_validity.svg)

## Parameter grid and fixed assumptions

| Varied input | Values |
|---|---|
| Band radial thickness | 0.4, 0.8, 1.2, 2, 3, 4 mm |
| Housing radial gap | 0.1, 0.25, 0.5, 1, 2 mm |
| Main blade count | 3, 6, 12, 24 |
| Axial twist | 20, 50, 70, 100, 140, 170 degrees |
| Outer splitters per passage / radial-span fraction | 0/0; 1/0.20; 1/0.40; 1/0.65; 1/0.79; 2/0.40; 3/0.65 |

The rotor outside diameter remains 160 mm and the axial depth remains 60 mm.
The assumed hub diameter is 40 mm, bore 8 mm, blade circumferential arc thickness
2.4 mm, radial sweep 20 degrees, and root/tip collar addition 0.8 mm over 4 mm.
The concealed Boolean join overlap remains 0.6 mm. The minimum nominal wall is
set to 0.8 mm and the minimum nominal clearance to 0.25 mm. These two thresholds
are editable study inputs; they are not printer capability or physical running
limits. No material density, strength or rotational speed is supplied.

Only the approximate 160 mm diameter and 60 mm depth originate from prototype
observations. The other dimensions are unmeasured research assumptions. The
splitter fractions and grid bounds are chosen to exercise the implementation,
including rejected cases. They are not confidence intervals for the prototype.

The Cartesian grid has 6 × 5 × 4 × 6 × 7 = 5,040 cases. It is a deterministic
sample of a continuous parameter space. A percentage in the heatmap is the
fraction of those chosen combinations that pass the rules, not a probability
that a rotor is safe or manufacturable.

## What the rejected cases reveal

Reported rejection categories overlap because a case may violate several
rules. Early validation exits can leave later constraints unevaluated, so these
counts are not an exhaustive catalogue of every defect in every rejected case.

| Reported condition | Cases carrying that condition |
|---|---:|
| Band below the declared wall threshold | 840 |
| Join overlap extends outside the band/hub wall | 840 |
| Housing gap below the declared clearance threshold | 1,008 |
| Blade below the declared local normal-wall threshold | 1,120 |
| Insufficient blade/splitter passage | 72 |

Every 0.4 mm band case is rejected: that wall is below the 0.8 mm input and cannot
contain the fixed 0.6 mm join penetration. The 0.1 mm nominal housing-gap cases
are rejected by the 0.25 mm input. Those results are consequences of the chosen
constraints, not experimental discoveries about a manufacturing process.

At the fixed 2.4 mm arc thickness, none of the 140-degree or 170-degree twist
cases meets the local normal-wall threshold. Increasing twist reduces the
distance normal to the helical surface even when circumferential arc thickness
stays unchanged. This is a geometric coupling that a thickness slider alone can
hide. A different arc thickness, collar, sweep or axial length requires a new
evaluation; these outcomes do not prescribe a universal twist limit.

Crowded outer splitters account for the remaining passage failures. The lowest
accepted circumferential passage in this grid is about 0.25595 mm, close to the
declared 0.25 mm input. That proximity prompted an explicit check for minima
between the originally sampled radial locations.

## Continuous acceptance and adversarial threshold checks

Live `validate_geometry` now finds stationary points of the piecewise cubic
thickness functions. For a local thickness polynomial t(r) and constant k²
from twist and radial sweep, the local normal-thickness estimate is

    t_normal(r) = t(r) / sqrt(1 + k² r²)

Its stationary points satisfy

    t'(r) (1 + k² r²) - k² r t(r) = 0.

The passage function is local circumferential pitch minus the relevant average
adjacent-blade thickness. Its derivative is polynomial on each collar interval.
The implementation evaluates all real stationary roots inside each interval
and all interval endpoints. It uses a normalized local coordinate to avoid
poorly scaled coefficients from absolute radii.

These continuous extrema drive acceptance in the editable browser and Python
API. The historical 129-radius calculation remains in the sweep only as a
sampling-error diagnostic. Across the accepted grid, it overestimated minimum
normal thickness by as much as 0.00245 mm. It missed no smaller passage for this
particular grid, and no case changed classification. That observation would not
justify retaining sampled acceptance for arbitrary edited configurations.

Two adversarial regression cases place an editable threshold strictly between
the sampled and continuous minima. One tests normal wall thickness; the other
uses large outer collars and splitters to create a narrow passage between sample
locations. Both are rejected by live validation. A separate dense radial sample
checks the stationary-point calculation near the grid's narrowest passage.

The normal-wall calculation remains a local thin-surface estimate. Solving its
extrema exactly does not turn it into an exact shortest-distance calculation
for a thick curved solid or a manufacturing tolerance analysis.

## Independent volume and polar-moment checks

The production metrics use analytic annular formulas and Gaussian integration
of polynomial blade thickness. An independent midpoint calculation samples
radial shell occupancy on non-overlapping intervals and integrates both solid
volume and its r²-weighted polar volume moment. This provides a different
numerical check on units, concealed-overlap exclusion and radial weighting.

The 2,192 accepted combinations contain 137 distinct occupancy geometries.
Changing the common axial twist or the external housing gap leaves these
integrals invariant, so equivalent cases reuse the same independent audit.
Using 256 midpoint samples per interval, the maximum relative volume discrepancy
is approximately 4.44 × 10⁻¹⁶ and the maximum polar-volume-moment discrepancy is
8.89 × 10⁻⁷, below the declared 10⁻⁵ audit tolerance. Refinement tests verify the
expected second-order decrease in midpoint polar-moment error; similarity tests
verify cubic volume scaling and fifth-power polar-volume-moment scaling.

Accepted solid volumes range from about 1.2254 × 10⁻⁴ to 7.1930 × 10⁻⁴ m³, and
polar volume moments from 2.3944 × 10⁻⁷ to 2.3126 × 10⁻⁶ m⁵. Multiplying either
quantity by a supplied uniform density gives mass or polar inertia. The study
does not select a density or infer a material property.

This range is not an aerodynamic comparison family. Band thickness changes the
exposed blade radius at fixed rotor outside diameter; blade and splitter count
change solidity and blockage. Those changes cannot be credited to an isolated
ring benefit. Use the separate comparison contracts in
[`GEOMETRY.md`](GEOMETRY.md) for mechanism comparisons.

## Actual CAD subset

Six varied cases were rendered with OpenSCAD's planar Boolean union followed by
the symmetric axial loft. Every exported rotor was independently audited as one
closed, outward-oriented surface, and both signed-tetrahedral volume and polar
volume moment agreed with continuous geometry within the declared 0.5% gate.
The discretization was 24 radial, 32 axial and 128 circular subdivisions.

| Case | Change from baseline | Volume error | Polar-moment error |
|---|---|---:|---:|
| Baseline | Default proxy | -0.04240% | -0.09925% |
| Thin band / small nominal gap | 0.8 mm band, 0.25 mm housing gap | -0.03765% | -0.09203% |
| Steep twist | 100 degrees | -0.05504% | -0.12450% |
| Long outer splitters | One per passage, outer 79% of span | -0.04023% | -0.10239% |
| Many main blades | 24 main blades | -0.03071% | -0.09263% |
| Thick band / dense splitters | 4 mm band, 12 main blades, three 65%-span splitters per passage | -0.03787% | -0.09936% |

The witness retains source SCAD and STL hashes. After continuous extrema were
made the live acceptance rule, all six generated SCAD payloads were checked
byte-for-byte against the executed exports and remained identical. The geometry
construction did not change. A redundant later full run was terminated with
exit 137 during its last CAD case; the first five cases had passed. That
interruption is recorded separately and is not converted into a completed run.

The 0.5% gate is a numerical discretization criterion. A closed surface and an
accurate solid integral do not qualify supports, surface finish, layer adhesion,
motor attachment, bore fit, balance, centrifugal deformation or containment.

## Reproduce and extend

Run the complete lightweight study, including continuous extrema and independent
integrals:

```sh
PYTHONPATH=src python -m archimedefan.geometry_sweep --output artifacts/geometry-sweep
```

Run the actual six-case CAD subset as well:

```sh
PYTHONPATH=src python -m archimedefan.geometry_sweep --output artifacts/geometry-sweep --fused
```

For an edited Cartesian grid, copy
[`geometry_sweep_axes.json`](../../configs/geometry_sweep_axes.json), change its
arrays and pass `--axes edited_axes.json`. The Python API is
`run_geometry_sweep(output_dir, fused=False, axes=None, solver_lock=None)`.
On a shared Unix host, `--solver-lock /path/to/shared.lock` can serialize heavy
CAD runs with other solvers. It does not change resource limits or guarantee
that a process will complete.

The outputs include per-case CSV, a standards-compliant JSON summary, an SVG
heatmap and a SHA-256 manifest. Requested fused exports produce parameters,
editable SCAD, STL and an audit JSON for each subset case. Failed or missing
requested CAD checks make the study fail. A terminated process leaves the last
checkpoint explicitly marked in progress.
