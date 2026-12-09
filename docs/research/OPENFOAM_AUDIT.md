# Independent audit of executed OpenFOAM evidence

The specialist responsible for structural and experimental methods independently
reduced the eight immutable cases in the aerodynamic specialist's executed
annular benchmark. This is a read-only audit of existing mesh and field evidence,
not another solver run. It verifies numerical reconstruction and reporting;
there is no physical fan validation or rotor qualification.

The original cases use OpenFOAM simpleFoam v1912, steady laminar flow, axial
periodicity with an equivalent pressure-gradient body force, a rotating inner
wall and a stationary outer wall. The two base geometries have radial counts
16, 32 and 64 at a 0.125-degree wedge angle. Two additional narrow-gap cases
use 0.5 and 0.25 degrees at 64 radial cells. The final 0.125-degree row in the
angle-study table reuses the base case; it is not a ninth solver execution.

## Reproduce the audit

Generate or obtain the complete executed case directory, including polyMesh,
final U/p/phi fields, geometry CSVs, manifests, logs and
openfoam_verification.json. A compact summary alone is insufficient.

~~~sh
python scripts/audit_openfoam_evidence.py \
  --case-root artifacts/openfoam-benchmark \
  --output results/independent_review/openfoam_audit.json
~~~

The committed JSON contains the executed audit result. It records the auditor's
source SHA-256, Python/NumPy/platform information, long-double precision, the
primary summary hash, per-case raw-input hashes and explicit numerical gates.
The script checks generated input files against their case-manifest hashes and
records the mesh, fields, CSVs and solver logs used in the independent review.
It writes no solver input or result file.

The extracted CLI was executed once against the immutable eight-case dataset.
Its common numerical outputs exactly match the preceding independent reduction.
All audit gates pass. The gates are floating-point reconstruction, conservation
and result-reproduction checks, not experimental uncertainty bounds.

## Geometry: a different calculation from the primary reducer

The primary reducer reconstructs cell volume and centroid using signed
tetrahedral integrals. The independent auditor instead identifies the actual
annular-prism vertices in polyMesh and uses closed prism formulae. It does not
substitute nominal mesh coordinates for the executed points.

For an annular trapezoid extruded through axial thickness dz, with actual inner
and outer vertex radii a and b and angular width theta,

\[
V=\frac12\sin\theta\,(b-a)(b+a)\,dz,
\qquad
r_C=\frac23\cos(\theta/2)\frac{b^2+ab+a^2}{b+a}.
\]

The centroid lies on the angular mid-plane and at the axial midpoint. The
factorized radius expression avoids subtracting nearby cubes and squares.
Each cell is checked for the supported eight-vertex prism geometry, two radius
levels, two angular planes and two axial levels.

The auditor also independently checks topological and geometrical closure:
every cell edge belongs to exactly two faces, each owner/neighbour face normal
points outwards of its corresponding cell, and the sum of outward face-area
vectors is near zero. These are the closed-cell conditions described in the
[OpenFOAM mesh specification](https://www.openfoam.com/documentation/user-guide/4-mesh-generation-and-conversion/4.1-mesh-description).
This matters because positive tetrahedra alone do not prove that an arbitrary
input surface is closed. The actual benchmark additionally retains successful
checkMesh logs.

Across the eight cases:

| Independent check | Largest observed difference/residual |
|---|---:|
| Prism centroid versus saved signed-tetrahedron centroid | 2.23e-16 m |
| Individual prism volume versus saved cell volume, relative | 2.10e-12 |
| Cell face-area closure divided by total face area | 1.62e-16 |
| Cell edge multiplicity | Exactly two uses for every edge |
| Owner/neighbour outward orientation | Passed for every face/cell incidence |

These differences assess two numerical reconstructions of the generated mesh.
Their small size is not evidence that a manufactured ring has those dimensional
accuracies. The independent prism method is deliberately limited to these
planar annular-wedge cells; it is not a general curved/polyhedral geometry reader.

## Flux signs and local conservation

The final phi field explicitly has dimensions [0 3 -1 0 0 0 0]: volume flux.
At constant density its relative balance is also a relative mass balance.
The auditor reconstructs the flux of every face from the internal field and
boundary dictionaries, then adds owner fluxes and subtracts neighbour fluxes.
It checks local cell balances as well as total boundary balance.

The front axial patch has negative outward flux and the back patch positive
outward flux in every case, consistent with the positive axial forcing.
The two circumferential wedge patches carry substantial opposite swirl fluxes;
they are not zero-flux walls. Including them is necessary for a complete
conservation check. The
[OpenFOAM wedge condition](https://doc.openfoam.com/2306/tools/processing/boundary-conditions/rtm/constraint/wedge/)
represents paired planes of a rotationally symmetric domain.

The largest sum of absolute cell imbalances divided by the axial wedge flow
is 6.57e-14. The largest total-boundary imbalance on that same normalization
is 4.10e-14. These full-face checks supplement the primary report's axial
front/back cancellation near machine precision.

Full-annulus volume flow is reconstructed from the axial patch flux using
2*pi/theta. The finite wedge has planar radial faces and a sine-angle cross
section, so the geometric angle approximation remains part of the comparison
with an exact cylinder. It is not silently removed by rescaling with sin(theta).

## Profiles, norms and the actual numerical gate

The independent reducer converts actual Cartesian velocities to cylindrical
swirl using its independently reconstructed centroids. It evaluates separate
long-double circular-Couette and annular-Poiseuille expressions at those
locations. The reproduced relative error measures differ from the primary
report by at most 2.6e-14 in absolute error-ratio units.

The reported profile norm is an **unweighted discrete cell-sample L2 norm**.
It is not a continuum, volume-weighted norm. Repeated axial levels have the
same intended fully developed profile. Flow uses actual phi rather than a
midpoint integration of the cell velocities.

| Geometry and grid | Axial profile error | Swirl profile error | Flow error |
|---|---:|---:|---:|
| Narrow, 16 radial cells | 0.5350% | 0.01154% | 0.7811% |
| Narrow, 64 radial cells | 0.03660% | 0.008563% | 0.04862% |
| Curved, 16 radial cells | 0.5581% | 0.1526% | 0.7951% |
| Curved, 64 radial cells | 0.03479% | 0.009762% | 0.04951% |

The primary 0.2% numerical gate applies to the **finest radial case of each
base geometry**. Both finest cases pass. It does not say that every coarse or
angle-study case passes. In particular, the narrow 0.5-degree case has a 0.2444%
axial profile error and is retained to expose angular discretization effects.

For narrow-gap swirl, radial refinement at fixed 0.125 degrees approaches an
angular error floor: observed radial orders are approximately 0.334 and 0.097.
At fixed 64 radial cells, reducing the angle from 0.5 to 0.25 to 0.125 degrees
gives swirl errors 0.1338%, 0.03364% and 0.008563%, with angular orders 1.992 and
1.974. This supports approximately second-order angular behaviour for that
quantity and sequence.

The other outputs do not show the same order: narrow axial angular orders are
1.825 and 0.915 as the radial contribution becomes important. Flow error changes
slightly upward, from 0.04565% to 0.04862%, as cancellation between contributions
changes. A universal second-order or monotonic-total-error claim would therefore
be incorrect. The benchmark reports exact-solution numerical differences;
neither its gate nor its observed orders estimate physical model uncertainty.

## Wall torque is a separate estimator

The aerodynamic specialist additionally reconstructs near-wall torque from
angular velocity Omega(r)=u_theta/r, using the imposed wall value and the first
two actual cell centres. The independent review confirmed the reported values
by a direct three-point derivative formula.

The reconstruction must use the **actual planar wall-face radius**
rw=a*cos(theta/2), including that radius in the moment arm. For distances
x1=r1-rw and x2=r2-rw, the derivative weights are

\[
\Omega'_w=-\frac{x_1+x_2}{x_1x_2}\Omega_w
+\frac{x_2}{x_1(x_2-x_1)}\Omega_1
-\frac{x_1}{x_2(x_2-x_1)}\Omega_2,
\qquad T=-2\pi\mu Lr_w^3\Omega'_w.
\]

That geometry choice reproduces narrow-gap torque errors approximately
0.0779%, 0.0389% and 0.0194%, and curved-gap errors 2.897%, 1.505% and 0.767%
over 16/32/64 radial cells. Substituting nominal cylinder radius a in the
narrow fine-grid reconstruction would instead give a 0.836% error; at a
0.5-degree wedge angle the mismatch would produce about 14.18% error. A wall
derivative amplifies the wall/centroid-coordinate mismatch.

This is a reconstructed near-wall torque, not directly integrated OpenFOAM
wall-stress output. Its observed first-order convergence and separate geometry
sensitivity must remain outside the 0.2% bulk-profile/flow gate. The runnable
auditor and its JSON cover the baseline mesh/profile/flux audit; the additional
torque results belong to the aerodynamic specialist's separately reported
torque reconstruction.

## What this evidence does not establish

The executed benchmark and its independent reduction provide credible evidence
that the selected steady laminar annular equations, numerical implementation
and postprocessing agree under the documented conditions. There are no blades,
ring ends, eccentricity, roughness, turbulent closure, unsteady instability,
fan pressure-flow prediction, acoustic prediction or manufactured-part
evaluation in this benchmark. Small residuals and profile errors do not resolve
those missing mechanisms.
