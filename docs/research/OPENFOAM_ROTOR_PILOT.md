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
