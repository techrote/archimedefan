# Blade-resolved laminar sector pilot: declared question and gates

This experiment asks whether a controlled steady Navier–Stokes calculation
can be executed on the independently audited helical proxy and its matched
same-blade free-tip control. It follows the exact annular base-flow and MRF
frame verification. Preparation alone is not execution, mesh validity is not
solution convergence, and a converged periodic branch is not physical fan
validation. The current script reports each status separately.

## Geometry and matching

The input is an actual `cfd_mesh.py` case and its mesh manifest. The two
geometries retain the same exposed blades, housing, hub exterior, duct lengths
and end planes. The band occupies radii 78–80 mm; the stationary housing
radius is 81 mm. Thus adding the band leaves a 1 mm external gap, while removing
it opens a 3 mm free-tip region. The ring volume becomes actual fluid in the
control. The solver does not assign all housing flow to the blade annulus or
insert a fitted tip-loss coefficient.

The source bore is explicitly filled only over the hub's original axial
extent. The upstream and downstream axis remains fluid. Both source and
effective CFD configurations are retained. The default inlet is z=−0.32 m
and outlet z=+0.80 m; the rotor spans −0.03 to +0.03 m. These far boundary
positions still require a selected domain-length study before a mature
performance interpretation.

The 60-degree periodic cuts follow the analytic helix and radial sweep. They
are split into directly matched cyclic strips. Their exact congruence,
positive fluid volumes, bypass connectivity and rotor-wall zone ownership
are independently audited by the geometry writer. The runner copies the
mesh verbatim, verifies every file against the manifest and executes
`checkMesh -allGeometry -allTopology` again. Details and refined mesh
qualification are in [CFD_MESH_SPEC.md](CFD_MESH_SPEC.md).

The old coarse32 mesh passes topology/quality checks but its banded gap
geometry bound is 4.04% of clearance. It is accepted only with the explicit
`--allow-coarse-geometry` pilot flag, retains a failed narrow-gap geometry
gate and cannot be labeled spatially qualified. Medium/fine mesh geometry
qualification does not by itself qualify a flow field on those meshes.

## Initial controlled operating condition

The first declared diagnostic input is speed magnitude 10 RPM and full
housing volume flow 0.0006 m³/s. This is a numerical boundary condition, not a
suggested operating speed or a printed-rotor limit. For the positive source
twist, signed angular velocity is negative about +z, giving the intended
positive-z throughflow convention. Density is 1.2 kg/m³ and dynamic viscosity
1.81e-5 Pa·s. The bulk pipe Reynolds number is approximately 313; rotational
Reynolds number Omega R_tip²/nu is approximately 422. The laminar model is an
explicit assumption, not proof that the periodic steady solution is unique
or dynamically stable.

The inlet has zero swirl and a parabolic full-pipe axial profile. It is
sampled at actual planar boundary-face centroids and normalized by the sum
of actual face fluxes so the sector receives precisely one-sixth of the
requested housing flow. The profile tends continuously to zero at the
housing wall. Internal uniform bulk flow is only a startup guess.

Outlet static pressure is fixed at 0. `pressureInletOutletVelocity` permits
natural outflow but the final acceptance gate requires negligible outlet
reversal. Housing velocity is zero. All rotor walls lie inside `rotorZone`,
which extends beyond both ends; fixed-value rotor velocities are overwritten
by MRF's full absolute Omega cross face-centre velocity. A tangentially
projected rotating-wall condition is not applied to the helical blade faces.

The pressure observable is outlet minus inlet **area-mean static pressure**
at these declared terminal planes. It includes duct losses. Signed actual
pressure-work flux and axial, swirl, radial kinetic-energy and angular-
momentum fluxes are also reported. This is not a standardized fan-static
pressure measurement or a completed mechanical-energy ledger.

## Numerical protocol

The solver is steady incompressible `simpleFoam`, with laminar viscosity,
SIMPLE pressure correction, two nonorthogonal correctors, linear-upwind
convection and corrected diffusion. Pressure relaxation is 0.3 and velocity
relaxation 0.7. All dictionary, geometry, source and final-state hashes are
retained, together with complete logs and sampled process RSS.

A 200-iteration smoke run is solely a check of executable mesh, cyclic
coupling, MRF and boundary-condition wiring. The initial full case budget is
2,000 iterations with a 2,400-second per-solver wall-time budget. A timeout
or failed convergence criterion remains a failed case. Any later extension
must use explicit provenance and must not overwrite earlier raw states.

Final acceptance requires all of the following:

- Two final saved states at least 100 iterations apart, reaching the stated
  total iteration budget.
- Maximum initial pressure residual and every significant velocity
  component residual below 1e-7 over the final 20 component solves. Only a
  component below max(1e-14 m/s, 1e-10 times maximum speed) may be excluded
  as roundoff; its actual magnitude is recorded.
- Relative velocity L2 and maximum-norm changes below 1e-5.
- Maximum pressure change and terminal pressure-rise change below 1e-4 of
  the declared tip/bulk dynamic-pressure scale.
- Sum of absolute all-cell flux imbalances divided by terminal flow below
  1e-6, imposed/delivered flow agreement within 1e-6 and outlet reverse-flow
  fraction below 1e-4.

These are iterative and conservation criteria, not spatial error bars.
Matched grid refinement, scheme and domain-length sensitivities remain
necessary. A single periodic passage suppresses modes that break sixfold
symmetry, so this experiment cannot establish stability or acoustic benefit.

## Geometry reduction and torque channel

Helical quadrilateral faces can be warped. The planar convex annular
cell-centroid reader is never applied to this mesh. The runner uses the
geometry specialist's shared-face/signed-pyramid audit and executed
OpenFOAM mesh checks, with exact mesh-file hashes. Its initial flux and
pressure reduction evaluates only the planar end faces. Global U/p state
norms do not require invented nominal cell centres.

The original Debian1912 runtime fails in function-object SHA-1 stream
initialization. Empty-function-object flow cases execute successfully.
The optional `--with-forces` path must be qualified on a supported runtime
against exact annular wall torque before a blade result is interpreted.
The current terminal reduction does not infer wall shear from an unverified
near-wall gradient, report shaft power, or calculate efficiency. Actual
native force output, when present, is preserved for a separately verified
reduction.

## Run an explicit case

Prepare and verify the geometry first, then run from the repository root
with a configured OpenFOAM environment:

```bash
PYTHONPATH=src python scripts/run_openfoam_rotor.py \
  --mesh-case artifacts/cfd-sector/banded \
  --output artifacts/rotor-banded-new-study \
  --rpm 10 --flow-m3-s 0.0006 --iterations 2000 --timeout 2400
```

Use `--allow-coarse-geometry` only for the explicitly unqualified coarse
pilot. Use `--generate-only` to prepare a reviewable case without executing
the solver. `rotor_study.json` and `flow_reduction.json` distinguish actual
execution, failed criteria, geometry fidelity and absent physical validation.

## Executed coarse pair and read-only corrections

The first actual pair completed 2,000 SIMPLE iterations per geometry in CI
(source `5291abdf24a87719910a66ba10d18c89c1fe47ed`). Both original jobs
failed in the reducer because an explicitly `zeroGradient` inlet-pressure
patch omitted a redundant `value` list. The corrected reader reconstructs
only this declared boundary condition from the actual owner-cell addressing;
it does not invent unspecified boundary values. Fresh read-only reductions
verify the original input, mesh and final-field hashes. Both cases pass every
original iteration, terminal-flow and cellwise-conservation criterion.
The original failed receipts remain in the raw evidence.

At the selected 10 RPM and 0.0006 m³/s input, the terminal static-pressure
changes are −0.002249570686 Pa (banded) and −0.001392560266 Pa (same blades
without the band). These are negative-head diagnostic cases, including the
chosen duct losses. Neither is evidence of positive useful fan duty. The
coarse gap representation remains spatially unqualified.

The maintained official OpenCFD 1912.260127 runtime passed the separate exact
annular velocity, force, frame and reversed-rotation qualification. On fresh
copies of these rotor fields, native `writeCellCentres` and `writeCellVolumes`
provide actual warped-mesh geometry. Native wall C values agree with an
independent polygon-face centroid calculation, and native V agrees with the
mesh writer's independent signed-pyramid volume. Every moving wall has full
absolute velocity Omega cross its actual face centroid.

Impermeability is checked in the appropriate frame. Rotor-wall relative
flux is zero. For stationary housing faces whose owners lie in the MRF zone,
the inertial flux is the saved relative flux plus
`(Omega cross Cf) dot Sf`; outside the zone it is the saved flux. A first
audit incorrectly applied zero relative flux to every stationary housing
face. Its failed receipt is retained. The corrected observable resolves the
faceted-housing frame contribution without changing the flow, boundaries or
threshold. For the banded case, housing relative-flux L1/Q is 3.31143e−6,
while inertial impermeability L1/Q is 3.37e−16. The actual operator is
documented in the official [MRF source](https://api.openfoam.com/2312/MRFZoneTemplates_8C_source.html);
that newer source explains the operation, while executed binary checks
establish the behavior of the selected 1912 runtime.

Native loads are replayed with the exact qualification-matched executable,
libforces and libOpenFOAM hashes on the copied 1,900 and 2,000 iteration states.
`simpleFoam -postProcess -time 1900,2000` performs no flow iterations; hashes
confirm that U, p and phi are unchanged. Only the copied force object's
output cadence changes. Original force files are a separately labeled
comparison, not the provenance source of the qualified replayed loads.
The two replayed axial-moment samples pass the declared load-change screen.
Fluid-on-solid axial torque is multiplied by six; signed shaft input is
`-Omega * Mz`. Lateral Cartesian force/moment vectors are not simply
multiplied by six.

The conditional full-annulus torques are 4.394310898e−6 N·m (banded) and
1.068710976e−6 N·m (free tip), giving signed shaft inputs 4.601711612e−6 W
and 1.119151517e−6 W. These are coarse steady-model loads. No efficiency is
reported: pressure is negative at this input, spatial/domain sensitivity
is unresolved, and a complete mechanical-energy balance has not been
qualified. The complete small receipts are under
`results/openfoam_rotor/pilot_5291/`.

Re-reduce a preserved case with `scripts/reduce_openfoam_rotor.py --case
CASE --output FRESH_DIRECTORY`. Run the independent native audit with
`scripts/audit_openfoam_rotor_native.py --case CASE --output FRESH_DIRECTORY
--project-directory QUALIFIED_PROJECT --qualification-json PASS_RECEIPT
--flow-reduction-json CORRECTED_REDUCTION`. Neither command overwrites the
original case or reruns its flow solution.
