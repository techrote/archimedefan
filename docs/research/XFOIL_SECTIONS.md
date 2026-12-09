# Isolated section solver study

This study asks whether the *planar generating sections* of the separate
conventional axial CAD reference behave differently from an ordinary NACA0012
section under stated two-dimensional assumptions. It does not calculate a
rotor curve, calibrate the helical blade-element model, or rank the fan designs.

The executable is external XFOIL. Source, binary, commands, applied input checks,
raw polar rows, actual panel coordinates, pressure output and solver logs are
retained. The [declared grid](../../configs/xfoil_sections.json) is saved with
its gates and source hashes before the campaign starts. New output directories
prevent an execution from replacing earlier evidence.

## Exact numerical verification comes first

A symmetric Joukowski airfoil is generated from a circle of radius
`a=1+epsilon`, centred at `-epsilon`, using `Z=zeta+1/zeta` and epsilon0.1.
The circle passes through the trailing-edge critical point and encloses the
other critical point. Its chord is calculated from the mapped leading and
trailing edges, then normalized to one. The Kutta condition gives clockwise
circulation `Gamma/U = 4*pi*a*sin(alpha)`, and the exact lift coefficient is
`Cl = 8*pi*a*sin(alpha)/chord`.

The complex-potential derivative supplies a separate exact pressure solution.
Its trailing-edge limit is evaluated analytically rather than dividing zero
by zero. A separate pressure-force integral on a dense polygon recovers the
circulation-based lift and zero inviscid drag. This verifies the reference
implementation before comparing XFOIL. The conformal-map and circulation
derivation is described in [MIT's classical aerofoil theory notes](https://ocw.mit.edu/courses/18-354j-nonlinear-dynamics-ii-continuum-systems-spring-2015/62405b4d167552f452b8df52513a0ef8_MIT18_354JS15_Ch20.pdf).

XFOIL is executed with 80, 160 and 320 panel nodes at0,±2 and±4degrees. The
finest case must satisfy the stated lift, pressure-field, pressure-force and
symmetry gates. The pressure comparison uses the actual saved panel positions,
including a check that the saved pressure abscissae match them. The pressure
force is integrated from actual saved Cp. XFOIL assigns zero to its inviscid CD
polar column by construction; that column is **not** used as evidence that
drag has converged to zero.

The finest gates are0.2% relative lift error,1% relative pressure-field L2
error,0.2% pressure-integrated lift error, absolute pressure-drag coefficient
below0.0002, and absolute zero-lift/odd-symmetry errors below0.0001. Coarser
errors remain reported. Failure stops the viscous grid. These gates verify an
inviscid boundary-value calculation; they do not validate viscous transition,
separation or physical airfoil data.

## What section is being tested?

The independent axial reference uses a symmetric NACA-derived thickness
polynomial, with an added fourth-power term setting a fixed0.8mm trailing-edge
thickness. The same function that generates its CAD is used here. Its planar
generating section is extracted before pitch rotation, quarter-chord placement,
spanwise sweep and cylinder wrapping.

| Section | Chord | Trailing-edge thickness/chord | Chord/radius |
|---|---:|---:|---:|
| Root generating section |20mm|4.000%|1.000|
| Midspan generating section |24mm|3.333%|0.480|
| Tip generating section |28mm|2.857%|0.350|
| Unmodified planar NACA0012 reference |Normalized|0.252%|Not applicable|

The thickened sections are not ordinary NACA0012 airfoils. Nor is a planar
section a close geometric equivalent of every wrapped CAD section: the large
root chord/radius ratio makes that limitation especially material. Cascade
solidity, spanwise flow, centrifugal and Coriolis effects, wakes, finite blades,
tip leakage and housing interaction are absent. The broad helical fan has a
different blade construction and receives none of these computed polars.

## Viscous sensitivity and unavailable results

The declared grid uses four profiles, Reynolds numbers10000,20000,50000 and
100000, Ncrit1 and9, and80,160 and320 panel nodes. Each curve is run on two
separate continuation branches:0→2→4degrees and0→−2→−4degrees. This gives192
curve executions and576 requested point records, including the deliberately
repeated zero-incidence starts. These are computational inputs, not physical
rotor setpoints.

Every curve starts in a fresh process and directory. The iteration cap is200
per point, with a30second process timeout. An accepted numerical point must
have a successful process, exactly one corresponding saved polar row, finite
coefficients, positive viscous drag, a recorded final residual no greater than
0.0001, and transition positions within the airfoil. Requested panel count is
checked against the actual saved panel file. Mach, Reynolds number and Ncrit
are read back from the polar header; its printed Reynolds-number precision is
recorded when checking agreement.

The solver can fail at low Reynolds number or with separated, thick-edge flow.
Missing rows, failed residuals, invalid transition coordinates, process failures
and timeouts remain explicit. They are not interpolated, assigned a high drag,
or described as proof that no physical steady solution exists. A pressure file
written after a failed final point remains raw diagnostic output and is not
used as a converged viscous pressure distribution.

Panel sensitivity is computed only when all three levels supply accepted
points for the same profile, Reynolds number, transition assumption, branch
and incidence. It reports the last two levels' coefficient change. This is not
a confidence interval or a calibrated discretization error. Ncrit1 and9 are
two assumed disturbance/transition scenarios, not probabilities or measured
surface conditions. No statistical ranking is attached to them.

The [XFOIL primer](https://web.mit.edu/drela/Public/web/xfoil/xfoil_doc.txt)
describes its coupled inviscid and boundary-layer formulation and its limits
for separated flow. [The official distribution](https://web.mit.edu/drela/Public/web/xfoil/)
provides source and licensing. Numerical convergence alone does not establish
that its boundary-layer closure represents these unusually blunt CAD sections.

## Execution and audit

The committed [execution receipt](../../results/xfoil/execution_receipt.json)
records the stock6.99 CI run at source revision092ec7f, workflow48208811796.
All192 curves and576 requested point records meet the stated numerical checks.
The collector verifies1,362 per-case raw file hashes and the exact four source
hashes against that Git revision. The [raw archive](../../results/xfoil/section_evidence.zip),
[compact summary](../../results/xfoil/section_summary.json), and
[all point records](../../results/xfoil/section_points.csv) are retained.

The finest exact-flow errors are0.04789% for lift,0.26390% for pressure-field
L2,0.03807% for pressure-integrated lift, and5.98e-5 for absolute pressure drag.
Last-two-panel-level maximum drag changes are0.395%,0.128%,0.125% and0.068%
for the NACA0012, root, midspan and tip generating sections, respectively.
These are reported sensitivities, without an asymptotic error bound.
Printed polar precision limits the smallest changes.

![Executed isolated-section sensitivity](../../results/xfoil/section_sensitivity.png)

The full geometry-based output contract now checks both transition coordinates
against the fractional one-based contour-node indices printed in the polar.
The declared0.002-chord consistency tolerance covers rounding and linear versus
spline interpolation; it is not a physical transition-accuracy tolerance.
**This check assumes the campaign's unrotated, unit-chord generating sections.**
Raw saved x is not a generic chord-projected x/c for arbitrary translated,
scaled or rotated profiles. No automatic output-column remapping is performed.

The independent [output-layout audit](XFOIL_LAYOUT_AUDIT.md) diagnosed a mismatch
between the header and data ordering in the official6.996 source. That complete
local viscous campaign remains withheld, including any old acceptance labels
written before the schema audit. Its unchanged raw files, source/build receipts,
and the older6.99 reference used in the audit are preserved under
[review history](../../results/xfoil/review_history/). Early display/font failures
and the artifact-upload filename failure are separately identified there.

Reproduce the compact record and figures from the immutable current archive:

```sh
python scripts/collect_xfoil_evidence.py --archive results/xfoil/section_evidence.zip --output artifacts/xfoil-reduced --source-revision 092ec7f2c2180c8ffdbec044f684e48ae9498daf --workflow-run 48208811796
```

This collection command requires that revision in the local Git checkout.
The raw archive is independent of Git and contains every solver command,
saved panel/pressure/polar file, log and receipt. Some native raw filenames
contain colons; extract those raw cases on a filesystem that supports them.

On a system with XFOIL and a display:

```sh
python scripts/run_xfoil_sections.py --graphics --output artifacts/xfoil-study
```

The CI workflow installs the distribution's unmodified XFOIL and runs it under
`xvfb-run`. It archives the package version and executable hash separately from
the case records. A completed workflow means the exact verification passed and
the declared grid finished with failures preserved; it does not mean every
viscous point converged or that any physical fan advantage was established.

For a build supporting display-free execution:

```sh
python scripts/run_xfoil_sections.py --xfoil /absolute/path/to/xfoil --output artifacts/xfoil-study
```

The initial local Debian6.99 execution failed even with graphics disabled.
A separate bounds-checked source build located the exception in the plotting
library's window-size division. Arithmetic exception traps were retained. The
official6.996 source archive executed the inviscid verification locally; its
two-decimal version format rounds6.996 to7.00 in output. Source/archive hashes
and the actual banner distinguish that execution from the packaged6.99 CI
run. Local diagnostic failures are retained and do not count as solved cases.
