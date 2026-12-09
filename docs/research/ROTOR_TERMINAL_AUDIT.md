# Independent terminal-pressure and transport audit of the blade pilot

The two saved coarse blade-passage cases pass an independent reconstruction
of every original iterative/conservation criterion. At the imposed flow,
both show a **terminal static-pressure drop**: approximately 0.002250 Pa for
the banded case and 0.001393 Pa for its same-blade free-tip control. These
conditional duct-plus-rotor results do not establish positive fan pressure
gain, efficiency, a physical band benefit or spatially qualified performance.

The [read-only audit](../../scripts/audit_openfoam_rotor_terminals.py) was
executed on the immutable CI cases and their saved states at iterations
1,900 and 2,000. The [full receipt](../../results/independent_review/rotor_terminal_audit.json)
contains actual input/mesh/field hashes, pressure-value provenance, terminal
transport, original acceptance thresholds and independent checks. It imports
none of the primary aerodynamic postprocessor. It neither solves flow nor
reconstructs helical cell centroids.

## A specific omitted boundary value, not a changed physical condition

The original solver processes completed their declared 2,000 iterations. The
original reduction then failed because the saved inlet pressure patch has
`type zeroGradient;` and omits an optional explicit `value` entry. The original
execution receipt retains this reduction failure.

For this specific scalar boundary condition, the patch pressure is the
adjacent internal cell pressure. This is the documented
[zero-gradient field convention](https://doc.openfoam.com/2306/tools/processing/boundary-conditions/rtm/derived/general/zeroGradient/).
The independent code requires the actual saved patch to be the named inlet
with precisely this condition, then reads its owner indices from the actual
polyMesh and evaluates p_face=p_owner. It does not substitute zero, a mean
pressure, or a fitted value. A missing value under any other boundary type
raises an error.

The initial input and saved boundary type are not edited. Kinematic pressure
is multiplied by the configured density once, and field dimensions are
checked explicitly. The receipt identifies derived zeroGradient values
separately from the explicitly saved outlet value. This changes a reader's
handling of the declared condition; it does not relax an acceptance gate or
change the solved equations.

## Independent geometry, flux and iteration reconstruction

Only the inlet and outlet geometries are reduced. Their actual planar
polygon centroids and signed areas come from an independent shoelace formula.
Every face is checked for a constant-z plane and the expected outward normal
sign. The terminal owner indices are checked against the actual rotorZone
cell-label list: both stations lie outside the rotating frame region.

The final stations are z=−0.32 m and z=+0.80 m. Each has 909 sector faces and
a full-annulus polygonal area of approximately 0.02060545 m². Both variants
use the same inlet geometry, parabolic no-swirl inlet and specified total
housing flow of 0.0006 m³/s. Signed angular velocity is −1.04719755 rad/s.
These are mathematical conditions of the saved laminar pilot, not physical
rotor test instructions.

The audit reconstructs all-cell flux balance from every face's saved phi and
owner/neighbour indices, including the cyclic cuts. This uses no cell-centroid
assumption. It also recomputes the original velocity/pressure state changes,
terminal flow agreement, reversal and the final 20 component residuals.
Both cases pass every criterion from the unchanged original manifest.

| Independent diagnostic | Banded | Same-blade free-tip |
|---|---:|---:|
| Actual fluid cells | 85,416 | 91,560 |
| Relative velocity L2 change, 1900→2000 | 2.39e-12 | 6.58e-11 |
| Relative maximum velocity change | 8.11e-12 | 2.02e-10 |
| Maximum pressure change / declared dynamic scale | 1.58e-12 | 4.71e-11 |
| Delivered-flow relative error | 1.93e-10 | 1.94e-10 |
| Sum of absolute cell flux imbalances / terminal sector flow | 1.79e-11 | 1.52e-11 |
| Global boundary flux imbalance / terminal sector flow | 1.55e-13 | 5.85e-13 |
| Outlet reverse-flow fraction | 0 | 0 |

These quantify iteration and discrete conservation. The original coarse gap
geometry gates remain failed: the clearance-relative bounds are 4.0385% for
the banded geometry and 1.3462% for the free-tip case. Neither flow solution is
spatially qualified, and the one-passage periodicity excludes modes that break
the imposed sixfold symmetry.

## Pressure observables and signed transport

All transport terms below are scaled from the actual sector to the complete
annulus. Outward transport is positive, so inlet terms normally have negative
sign. Pressure is static pressure at the specified terminal planes.

| Final quantity | Banded | Same-blade free-tip |
|---|---:|---:|
| Outlet volume flow, m³/s | 0.000599999999884 | 0.000599999999884 |
| Outlet minus inlet area-mean static pressure, Pa | −0.002249570686 | −0.001392560266 |
| Outlet minus inlet flux-weighted static pressure, Pa | −0.002249524341 | −0.001392514010 |
| Net outward pressure-work transport, W | −1.349714604e-6 | −8.355084058e-7 |
| Outlet Q × area-mean static-pressure rise, W | −1.349742411e-6 | −8.355361592e-7 |
| Inlet outward kinetic-energy transport, W | −6.097382355e-7 | −6.097382355e-7 |
| Outlet outward kinetic-energy transport, W | +5.399386280e-7 | +5.207817145e-7 |
| Outlet swirl kinetic-energy transport, W | +4.632538052e-9 | +2.505218618e-8 |
| Outlet angular-momentum transport about z, N m | −1.082006858e-7 | −2.456333744e-7 |

For a patch with area A and actual outward volume flux phi, the pressure
summaries answer different questions:

\[
\bar p_A=\frac{\sum p_f A_f}{\sum A_f},\qquad
\bar p_Q=\frac{\sum p_f\phi_f}{\sum\phi_f},\qquad
\dot W_{p,out}=\sum p_f\phi_f.
\]

The signed pressure-work transport is calculated directly. Q times the
area-mean pressure difference is not assumed to equal that transport when
pressure and normal velocity are nonuniform. Their small difference in this
particular pilot is retained, rather than suppressed.

This terminal area-mean static-to-static pressure includes the upstream and
downstream duct losses. It is not standardized outlet-static minus inlet-total
fan pressure. Nor has a mapping been established to the equal-open-area
stations in the reduced blade-element model. A negative terminal difference
does not by itself identify the pressure change across the rotor alone.

The kinetic transport is decomposed into axial, circumferential and radial
components, and the sum is independently checked. The angular-momentum flux
uses rho times phi times the actual axial angular-momentum arm
(x U_y−y U_x). A negative angular-momentum flux is consistent with the declared
negative angular velocity; its sign is not converted into an absolute value.

## Reconstruction and energy-accounting limits

The saved pressure-corrected phi is the advecting flux. Boundary U dotted with
the face-area vector need not be identical to that discrete flux. The relative
outlet L1 differences are approximately 0.006166% and 0.041644% for the two
cases. Actual phi still passes the independent local/global conservation
checks.

The report also evaluates kinetic transport after replacing only the normal
boundary velocity by phi/face area. That changes outlet kinetic transport by
about 3.23e-11 W and 1.84e-10 W, respectively. These are reconstruction
diagnostics, not instrument uncertainties or established spatial-error bounds.

The calculated pressure-work and kinetic terms form an incomplete
energy ledger. Rotating-wall work, viscous stress work at the ends and internal
dissipation are absent from this audit. The negative net outward terminal
transport cannot be identified with shaft power or dissipation alone.
Likewise, terminal angular-momentum transport does not isolate rotor torque
without accounting for housing torque and end-plane stresses.

Native force interpretation belongs to the separate force-runtime and replay
qualification. For rigid rotation, the signed shaft-input calculation
uses −Omega dot M_fluid-on-solid, including pressure and viscous moments.
Only axial force and axial torque multiply directly by passage count; transverse
Cartesian force vectors require rotated-vector summation. This terminal audit
reports no shaft power, fan efficiency, acoustic benefit or physical rotor
qualification.

## Completed independent replay and wall-frame review

The subsequent [read-only replay review](../../scripts/review_openfoam_rotor_replay.py)
was executed on both fresh native-postprocessing directories. Its
[receipt](../../results/independent_review/rotor_replay_review.json) independently
parses the raw force/moment tables, checks component sums and saved sample
times, verifies the original and copied recorded input/field hashes, and
reconstructs the wall-frame flux correction. It imports none of the primary
aerodynamic reducer and executes no solver.

The selected `simpleFoam`, `libOpenFOAM.so` and `libforces.so` SHA-256 values
match the complete passing annular qualification. The separately executed
[saved-field benchmark](../../results/cfd_toolchain/saved_field_postprocessing.json)
verified the force replay route on the analytic reference. Both pilot replay
logs select the laminar stress model, contain no flow-equation iterations,
and process exactly the saved states at 1,900 and 2,000. The copied force
object's output cadence is the only changed control-dictionary content.
All six U, p and phi files remain byte-identical to their original states.
Original load histories are a separate comparison; the qualified replay is
the provenance of the interpreted load values.

The independent wall check uses the full absolute velocity
\(U_w=\Omega\times C_f\) on every moving rotor patch, without tangential
projection. On those patches, impermeability requires relative phi to be
zero. On the stationary housing it requires absolute phi to be zero:

\[
\phi_{abs}=\phi_{rel}+(\Omega\times C_f)\cdot S_f.
\]

The correction applies only to faces whose actual owner belongs to the
rotating cell zone. The actual MRF dictionary explicitly excludes the
stationary housing from rotating-wall treatment. Polygon edge cross-products
independently reconstruct each area vector; native boundary C supplies the
actual wall face centre. This is consistent with the
[documented MRF flux transformation](https://api.openfoam.com/2312/MRFZoneTemplates_8C_source.html).
No planar annular cell-centroid formula is used for the helical rotor mesh.

Each housing has 2,496 faces, of which 1,008 have zone-owned adjacent cells.
Its relative-phi L1 norm divided by sector flow is 3.31143e-6. After the
independent geometric frame correction, the absolute impermeability norm is
6.75e-14, well below the unchanged 1e-8 screen. The primary implementation's
centred geometric arithmetic gives 3.37e-16; both are finite-precision
reconstructions of the same condition. The initial blanket zero-relative-phi
housing gate was the wrong observable for this faceted stationary boundary.
Its failed receipt remains preserved. Rotor-wall relative phi is exactly
zero, and every full wall-velocity check passes.

| Qualified replay quantity | Banded | Same-blade free-tip |
|---|---:|---:|
| Full-annulus fluid-on-solid axial torque, N m | +4.394310898e-6 | +1.068710976e-6 |
| Pressure contribution to that torque, N m | −3.815739904e-7 | +2.755595465e-7 |
| Viscous contribution to that torque, N m | +4.775884889e-6 | +7.931514296e-7 |
| Signed shaft input, −Omega Mz, W | +4.601711612e-6 | +1.119151517e-6 |
| Last axial-moment component change / largest final component | 2.68e-13 | 9.04e-14 |

The signed shaft input is positive because the resisting fluid moment has
the opposite sign from the imposed negative angular velocity. The component
change screen is 1e-5; it measures stability of two saved discrete states,
not spatial accuracy. These conditional rotor-work values add a verified
quantity to the record. They do not close the energy ledger: terminal viscous
stress work and volume dissipation remain absent. With negative terminal
pressure rise and unqualified spatial accuracy, this review reports no fan
efficiency or physical ranking of the geometries.

## Reproduce this audit

~~~sh
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 \
python scripts/audit_openfoam_rotor_terminals.py \
  artifacts/pilot5291/banded/extracted/artifacts/rotor/flow \
  artifacts/pilot5291/same_blade_free_tip/extracted/artifacts/rotor/flow \
  --output results/independent_review/rotor_terminal_audit.json

OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 \
python scripts/review_openfoam_rotor_replay.py \
  artifacts/rotor5291-native-banded-v2/native_wall_audit.json \
  artifacts/rotor5291-native-free-v2/native_wall_audit.json \
  --qualification results/cfd_toolchain/ci_48209636657/force_qualification.json \
  --saved-field-verification results/cfd_toolchain/saved_field_postprocessing.json \
  --output results/independent_review/rotor_replay_review.json
~~~

The absolute paths in the receipt identify this execution environment; the
file hashes identify the actual evidence after relocation. The original failed
reduction receipt remains preserved alongside the successful solver log and
saved states. See [the declared pilot protocol](OPENFOAM_ROTOR_PILOT.md) for
the selected physics and model limits.
