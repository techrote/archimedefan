# Independent finite-entry evidence review

The reviewer's [read-only auditor](../../scripts/audit_openfoam_entry_evidence.py)
was executed on four immutable short-chamber cases: N8 and N16 radial
resolutions at the selected numerical rotation conditions 0 and 10 RPM. These
are laminar CFD inputs, not physical rotor operating instructions. Full results,
runtime, thresholds, source hashes and hashes of the consumed evidence are in
[openfoam_entry_audit.json](../../results/independent_review/openfoam_entry_audit.json).

All four cases pass the independent geometry, field-reduction and actual-face
flux checks. Independently recomputed iteration checks also pass. **This does
not establish spatial convergence or physical validation.** The paired
rotation contrast changes between the two resolutions.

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

Across the four cases, the maximum centroid discrepancy is \(6.94\times10^{-17}\)
m and the maximum cell-volume relative discrepancy is \(6.53\times10^{-13}\).
The largest sum of absolute cell flux imbalances divided by the axial wedge
flow is \(9.72\times10^{-11}\); the largest global boundary imbalance is
\(1.07\times10^{-13}\) on that scale. These small numbers verify reduction and
discrete conservation. They are not estimates of physical flow accuracy.

## Observed mesh sensitivity

Values below use the actual outlet phi, scaled to the complete annulus.

| Radial resolution | Q at 0 RPM, m³/s | Q at 10 RPM, m³/s | Paired relative contrast, \((Q_{10}-Q_0)/Q_0\) |
|---|---:|---:|---:|
| N8 | 1.9159730183e-5 | 1.9156441703e-5 | −0.0171635% |
| N16 | 1.8603858581e-5 | 1.8601946094e-5 | −0.0102801% |

The rotating-case N8 flow exceeds its N16 value by 2.98085% when normalized by
N16. That absolute-flow change is not itself an error bound for the paired
contrast: correlated discretization errors may cancel. The paired contrast
also visibly changes here, from −0.01716% to −0.01028%, so it has not been
qualified by this two-level review. Additional refinements must assess the
contrast as well as each absolute flow. Two levels do not establish an
asymptotic convergence order or a defensible extrapolation uncertainty.

The mesh study refines radial and axial discretization at a fixed wedge angle.
It does not bound wedge-angle, finite-domain or boundary-condition effects.
Steady iterative convergence establishes a discrete fixed point; it does not
establish physical stability against three-dimensional or unsteady disturbances.

## Pressure and imposed incoming swirl

The pressure difference is imposed between the two chamber ends. The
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

## Reproduce the review

With the preserved raw case directories available, run:

~~~sh
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 \
python scripts/audit_openfoam_entry_evidence.py \
  artifacts/chambers-two-ended-r10-retry/L5_G10_rpm10/n8 \
  artifacts/finite-end-canonical-n16/L5_G10_rpm0/n16 \
  artifacts/finite-end-canonical-n16/L5_G10_rpm10/n16 \
  artifacts/chambers-two-ended-pilot/L5_G10_rpm0/n8 \
  --output results/independent_review/openfoam_entry_audit.json
~~~

Absolute case locations in the JSON depend on where the evidence is unpacked;
the consumed file hashes identify the underlying data. The code accepts
additional case paths without running the CFD solver. Geometry/reduction gates
and the separately reported iteration status should both be inspected.

The periodic baseline verification remains separately documented in
[OPENFOAM_AUDIT.md](OPENFOAM_AUDIT.md). It was not rerun for this review.
