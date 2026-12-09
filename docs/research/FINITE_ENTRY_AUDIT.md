# Independent finite-entry evidence review

The reviewer's [read-only auditor](../../scripts/audit_openfoam_entry_evidence.py)
was executed on six immutable short-chamber cases: N8, N16 and N32 radial
resolutions at the selected numerical rotation conditions 0 and 10 RPM. These
are laminar CFD inputs, not physical rotor operating instructions. Full results,
runtime, thresholds, source hashes and hashes of the consumed evidence are in
[openfoam_entry_refinement_audit.json](../../results/independent_review/openfoam_entry_refinement_audit.json).
The earlier four-case receipt remains unchanged. The
[separate reduction](../../scripts/reduce_openfoam_entry_audit.py) and
[comparison record](../../results/independent_review/openfoam_entry_refinement_summary.json)
combine already-executed audits and preserve the restart provenance.

All six cases pass the independent geometry, field-reduction and actual-face
flux checks. Independently recomputed iteration checks also pass. **This does
not establish an asymptotic spatial error bound or physical validation.**
The paired rotation contrast is much closer at the two finest resolutions,
but its three-level sequence is non-monotone.

## Independent calculation

The auditor imports no aerodynamic solver or aerodynamic postprocessor.
It reuses only the reviewer's ASCII parsers from the earlier independent
periodic-annulus audit. New geometry/reduction calculations use:

- Closed-form volumes and centroids for the actual extruded planar annular
  prisms, rather than the primary signed-tetrahedron centroid implementation.
- Every cell's edge count, face-area-vector closure and owner/neighbour normal
  orientation.
- A signed planar-polygon shoelace formula for actual inlet/outlet face
  centroids and areas.
- The saved pressure-corrected phi on every actual face, assembled by
  owner/neighbour for local and global conservation.
- Actual saved boundary U, p and phi for outward pressure-work, kinetic-energy
  and angular-momentum fluxes. Kinematic pressure is multiplied by the
  configured density exactly once.
- Independent comparison of saved fields separated by the declared iteration
  interval and extraction of the last 20 solver residuals for each component.

The sector's actual face fluxes are scaled by \(2\pi/\theta\). This is the
axisymmetric wedge assumption; it does not create resolved azimuthal
nonuniformity. Volume flux is mass-equivalent for relative conservation checks
only because these cases use constant density.

Across the six cases, the maximum centroid discrepancy is \(6.94\times10^{-17}\)
m and the maximum cell-volume relative discrepancy is \(1.73\times10^{-12}\).
The largest sum of absolute cell flux imbalances divided by the axial wedge
flow is \(9.72\times10^{-11}\); the largest global boundary imbalance is
\(1.10\times10^{-13}\) on that scale. These small numbers verify reduction and
discrete conservation. They are not estimates of physical flow accuracy.

## Preserved interruption and restart

The N32 zero-rotation case completed its 6,000 declared iterations without a
restart. The first N32 rotating attempt was interrupted by an environment
reset after saving a complete state at iteration 3,100. That attempt is not
counted as a completed case. A fresh directory copied that state and completed
the same total 6,000-iteration target; the independent final-state audit uses
its iterations 5,900 and 6,000.

The original interrupted directory, source manifest, control dictionary,
log and U/p/phi at 3,100 remain unchanged. The independent reduction verifies
each against its recorded hash and checks the copied initial state byte for
byte. The completed restart retains the original mesh and physical inputs;
`startFrom latestTime` is explicitly recorded. These are separate paths:

- Uninterrupted zero case: `finite-end-refine-short-zero-v2/L5_G10_rpm0/n32`.
- Interrupted rotating source: `finite-end-refine-short-rotating-v2/L5_G10_rpm10/n32`.
- Completed fresh rotating fork: `finite-end-refine-short-rotating-resumed`.

All paths are beneath the CFD artifact root. The restart used 260.210 seconds
of additional solver execution, as recorded by the primary receipt. This
duration is not a convergence measure. The independent audit rechecked only
the newly completed rotating state; previously sufficient case audits were
retained and combined without repeating them.

## Observed mesh sensitivity

Values below use the actual outlet phi, scaled to the complete annulus.

| Radial resolution | Q at 0 RPM, m³/s | Q at 10 RPM, m³/s | Paired relative contrast, \((Q_{10}-Q_0)/Q_0\) |
|---|---:|---:|---:|
| N8 | 1.9159730183e-5 | 1.9156441703e-5 | −0.0171635% |
| N16 | 1.8603858581e-5 | 1.8601946094e-5 | −0.0102801% |
| N32 | 1.8404392367e-5 | 1.8402488610e-5 | −0.0103440% |

The rotating-case N8 flow exceeds its N16 value by 2.98085% when normalized by
N16; its N16 value exceeds N32 by 1.08386%. The corresponding final change for
zero rotation is 1.08380%. The monotone absolute-flow sequences yield descriptive
three-level orders of 1.4751 and 1.4786, respectively, along this particular
coupled radial/axial refinement. Three values alone do not establish that an
asymptotic error law has been reached; no extrapolated uncertainty bound is
asserted.

Those absolute-flow changes are not error bars for the paired contrast:
correlated discretization errors may cancel. The paired contrast changes from
−0.0102801% to −0.0103440% on the two finest meshes, a 0.6185% change relative
to the finest contrast's magnitude. Its absolute change is 0.00006398 percentage
points. This is much smaller than the coarse-to-medium change, but the
three-level contrast sequence reverses direction. The reducer therefore
reports **no observed contrast convergence order**; taking absolute values
of successive differences would spuriously suggest an order near 6.75.
Agreement of the two finest contrasts is useful numerical evidence under
these fixed assumptions, not a demonstrated error bar or physical benefit.

The mesh study refines radial and axial discretization at a fixed wedge angle.
It does not bound wedge-angle, finite-domain or boundary-condition effects.
Steady iterative convergence establishes a discrete fixed point; it does not
establish physical stability against three-dimensional or unsteady disturbances.

## Pressure and imposed incoming swirl

The pressure difference is imposed between the two chamber ends and is a
terminal static-to-static difference. It is not standardized outlet-static
minus inlet-total fan pressure, and these boundary planes do not have an
established mapping to a physical fan test installation. The
fully-developed reference used by the primary study assigns that entire
difference to the narrow throat length. Thus a reported
Q/Q_fully_developed ratio includes chamber resistance, contraction/expansion,
entry development and boundary adjustment. It is not a separately identified
entrance-loss coefficient or a physical ring-leakage reduction.

The rotating inner cylinder continues through both chambers. The stationary
shoulders form the contraction and expansion. This is not a finite rotating
ring with its actual rotating end faces, blade junctions or plenums, and it
does not calculate their drag.

Changing RPM changes both wall rotation and imposed incoming Couette swirl.
For the N8 rotating case, the independently reconstructed inlet pressure work
is −9.57822085e-7 W, inlet swirl kinetic-energy flux is −2.53182914e-8 W and
outlet swirl kinetic-energy flux is +2.20806942e-8 W. The outward sign convention
accounts for the negative inlet values. Inlet angular-momentum flux is
−8.08483043e-8 N m. These terms agree with the separately implemented
primary reduction.

The imposed uniform inlet static pressure is also distinct from radial
equilibrium for a fully developed Couette inflow. For the stated chamber radii,
density and 10 RPM condition, integrating
\(\rho u_\theta^2/r\) between the walls gives a radial-equilibrium pressure
difference of 0.0001701114 Pa, or 0.340223% of the imposed axial difference.
This does not make the numerical boundary condition inadmissible; it identifies
another prescribed boundary adjustment. A small RPM contrast cannot be
attributed solely to ring windage or leakage suppression.

## Boundary velocity and conservative flux

Saved boundary U dotted with the face area is close to, but not identical to,
the saved pressure-corrected phi. For example, the N8 rotating case has a
facewise relative L1 difference of 0.07659% at the inlet and 0.13339% at the
outlet; net differences are substantially smaller. This is a discretization
diagnostic, not failure of the actual phi conservation check.

The distinction is consistent with the normal-component treatment of
pressureInletOutletVelocity described in the
[OpenFOAM boundary-condition reference](https://www.openfoam.com/documentation/user-guide/a-reference/a.4-standard-boundary-conditions).
The audit reports both the kinetic flux using saved boundary U and that using
a normal velocity reconstructed from phi/face area. The resulting N8 rotating
total-kinetic-flux differences are approximately 1.94e-13 W at the inlet and
6.19e-13 W at the outlet. These are numerical reconstruction differences,
not instrument uncertainties.

Pressure work and volume flow use the actual conservative phi. Wall work,
viscous stress work at the ends and dissipation are absent from the quoted
transport terms. Consequently this is an incomplete mechanical-energy
ledger, and no efficiency or windage is inferred from it.

## Additional completed grid, angle and chamber checks

Four new immutable cases were independently reduced with the unchanged
audit: the long low-pressure N32 case, the long high-pressure case with a
20-gap downstream chamber, the short low-pressure half-angle case, and the
short high-pressure case with a 20-gap downstream chamber. Their
[full followup audit](../../results/independent_review/openfoam_entry_followup_audit.json)
passes every geometry, field, conservation and original manifest-criterion
iteration check. No earlier case or CFD solve was repeated. The
[comparison summary](../../results/independent_review/openfoam_entry_followup_summary.json)
records the source hashes and distinguishes newly independent reductions
from coarser values read from the primary evidence collection.

| Newly audited condition | Outlet volume flow, m³/s | Interpretation |
|---|---:|---|
| 60 mm throat, 0.6 Pa, N32 | 2.282097825e-5 | Final N16→32 shift is 0.637255% of the fine value |
| 60 mm throat, 6 Pa, 20-gap downstream chamber, N16 | 2.253182767e-4 | Accepted changed domain; original 10-gap case remains rejected |
| 5 mm throat, 0.05 Pa, 0.0625° wedge, N16 | 1.860186953e-5 | −0.000411573% relative to the 0.125° wedge |
| 5 mm throat, 0.5 Pa, 20-gap downstream chamber, N16 | 1.660139357e-4 | −0.941561% relative to the 10-gap chamber |

All four use the same selected 10 RPM mathematical condition. These are
computational inputs, not operating instructions. The long low-pressure
N8/N16/N32 flows are 2.351661739e-5, 2.296640600e-5 and 2.282097825e-5 m³/s.
Their descriptive order is 1.91968 under joint radial/axial refinement at
fixed wedge angle. Three points do not independently establish asymptotic
convergence or a rigorous error bound. The coarse long-case ratio to the
throat-only fully-developed reference was above one; the fine ratio is
0.97998. That coarse crossing should not be interpreted as physical entrance
relief.

The half-angle case demonstrates small sensitivity of this absolute flow
observable. A matching half-angle zero-RPM case is absent, so this single
check does not independently establish angular sensitivity of the much
smaller paired RPM contrast. It cannot substitute for the contrast's own
refinement and boundary analysis.

Doubling a chamber length changes physical chamber resistance and the
location of the imposed static-pressure boundary. The reported N16 cases
retain 6,656 cells, so the extension also changes axial cell spacing within
that chamber. These comparisons therefore describe conditional domain and
discretization sensitivity; they do not isolate a boundary-truncation error
or demonstrate domain independence. The accepted high-pressure extended
case does not retroactively qualify the original rejected case. The complete
primary collection retains 22 executed rows: 18 accepted under its declared
iteration/flux rules and four original reverse-outlet rejections.

## Reproduce the review

With the preserved raw case directories available, run:

~~~sh
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 \
python scripts/audit_openfoam_entry_evidence.py \
  artifacts/chambers-two-ended-r10-retry/L5_G10_rpm10/n8 \
  artifacts/finite-end-canonical-n16/L5_G10_rpm0/n16 \
  artifacts/finite-end-canonical-n16/L5_G10_rpm10/n16 \
  artifacts/chambers-two-ended-pilot/L5_G10_rpm0/n8 \
  artifacts/finite-end-refine-short-zero-v2/L5_G10_rpm0/n32 \
  artifacts/finite-end-refine-short-rotating-resumed \
  --output artifacts/review/openfoam_entry_all_cases.json

python scripts/reduce_openfoam_entry_audit.py \
  artifacts/review/openfoam_entry_all_cases.json \
  --combined-output results/independent_review/openfoam_entry_refinement_audit.json \
  --summary-output results/independent_review/openfoam_entry_refinement_summary.json

OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 \
python scripts/audit_openfoam_entry_evidence.py \
  artifacts/finite-end-refine-long-lowpressure-v4/L60_G10_rpm10/n32 \
  artifacts/finite-end-long-highpressure-downstream-20-v4/L60_G100_rpm10/n16 \
  artifacts/finite-end-angle-halved-v4/L5_G10_rpm10/n16 \
  artifacts/finite-end-downstream-20-v4/L5_G100_rpm10/n16 \
  --output results/independent_review/openfoam_entry_followup_audit.json

python scripts/summarize_openfoam_entry_followups.py \
  --audit results/independent_review/openfoam_entry_followup_audit.json \
  --collection results/openfoam_entry/finite_end_evidence.json \
  --output results/independent_review/openfoam_entry_followup_summary.json
~~~

Absolute case locations in the JSON depend on where the evidence is unpacked;
the consumed file hashes identify the underlying data. The code accepts
additional case paths without running the CFD solver. Geometry/reduction gates
and the separately reported iteration status should both be inspected.

The periodic baseline verification remains separately documented in
[OPENFOAM_AUDIT.md](OPENFOAM_AUDIT.md). It was not rerun for this review.
