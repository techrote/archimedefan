# Rotating-frame verification before blade-resolved calculations

The executed six-case study verifies OpenFOAM's multiple-reference-frame
(MRF) treatment against the same analytic annular flow in two coordinate
frames. It passes the declared finest-grid velocity, flow and pressure-shape
criteria. This verifies numerical machinery on a simple geometry; it does
not validate a helical impeller, turbulence closure, rotating instability,
acoustics or rotor safety.

## Physical problem and invariance

The inner radius is 80 mm, outer radius 81 mm and axial period 6 mm. Density
is 1.2 kg/m³ and dynamic viscosity is 1.81e-5 Pa·s. The inner cylinder rotates
at a diagnostic positive 10 RPM and the outer cylinder is stationary.
Uniform axial acceleration represents a 0.01 Pa pressure drop per period.
The exact axial solution is annular Poiseuille flow; the exact tangential
solution is circular Couette flow. Physical wall velocities and axial forcing
are identical between the two frame calculations.

A 60-degree sector uses directly coupled rotational cyclic boundaries in
azimuth and translational cyclic boundaries axially. Every cell is in
`rotatingZone`. The frame speed is either 0 or 10 RPM. Both physical wall
patches are excluded from MRF's boundary-velocity overwrite, so the same
explicit inner `rotatingWallVelocity` and stationary outer velocity apply in
both calculations. This is different from a blade-sector case, where the
moving helical surfaces require the full absolute velocity Omega cross r.

OpenFOAM writes absolute Cartesian `U`, while its transported `phi` is
relative to the local frame. Azimuthal flux therefore changes between
frames. The axial normal flux is unchanged because Omega cross r has zero
axial component. All internal and boundary relative fluxes are assembled
with owner/neighbour signs to test cellwise conservation.

The reference radial kinematic pressure follows dp/dr = u_theta²/r. For
u_theta = A r + B/r, its difference from the inner-wall value is

\[
 p(r)-p(a)=\tfrac12 A^2(r^2-a^2)+2AB\log(r/a)
            +\tfrac12B^2(a^{-2}-r^{-2}).
\]

Pressure is defined up to an additive constant in this periodic problem;
the comparison removes only that constant. No pressure-gradient or shape
adjustment is fitted to the numerical result. Exact initial fields are
evaluated at audited actual mesh centroids, then the real solver is executed
to its residual criterion. They are not substituted for the final fields.

The implementation uses OpenFOAM's documented absolute/relative field and
flux transformations and the MRF acceleration term in the steady momentum
equation: [MRFZone API](https://api.openfoam.com/2512/MRFZone_8H_source.html)
and [simpleFoam momentum equation](https://api.openfoam.com/2512/incompressible_2simpleFoam_2UEqn_8H.html).
Compatibility with the installed v1912 package is established by the saved
execution, rather than by assuming identical behaviour across releases.

## Executed refinement and criteria

All six cases passed `checkMesh -allGeometry -allTopology`, positive-volume
and actual-polygon-volume checks. SIMPLE reached the declared p and U
initial-residual criterion of 1e-9. Velocity and pressure errors are
unweighted discrete cell-sample L2 norms; flow comes from actual axial
boundary `phi`. Radial and angular refinement are coupled in this study.

| Radial / angular cells | Total cells | Flow error, frame 0 | Axial velocity L2 error | Swirl L2 error | Radial pressure-shape L2 error |
|---|---:|---:|---:|---:|---:|
| 8 / 64 | 2,048 | 3.11355% | 2.29801% | 0.48197% | 5.30609% |
| 16 / 128 | 8,192 | 0.77845% | 0.57438% | 0.12068% | 2.32954% |
| 32 / 256 | 32,768 | 0.19461% | 0.14358% | 0.03018% | 0.90957% |

The gate applies to the finest level: at most 0.2% for velocity and flow,
1% for radial pressure shape, 0.2% for frame-to-frame velocity and flow,
and 1e-8 for the sum of absolute cell flux imbalances divided by axial
flux. Coarser cases deliberately expose discretisation error; they are not
described as individually meeting the fine-grid target. The approximate
fourfold velocity/flow error reduction is evidence for this coupled
refinement family, not a universal order for pressure or arbitrary meshes.

At the finest level, changing the frame leaves the absolute velocity norm
within 1.5824e-12 relative and axial volume flow within 2.9088e-14 relative.
The maximum all-cell relative flux imbalance among the six cases is below
4.8e-14. The cases converged in 60, 169 and 517 SIMPLE iterations by level;
the complete measured study took approximately 293 seconds in its recorded
environment. Runtime is descriptive, not a resource guarantee.

## Direct force-output limitation

The tested Debian v1912 build fails before iteration when a `forces`
function object is enabled, with an IOstream `sha1` error. A prior
`postProcess` function-object attempt showed the same failure. Both failed
attempts are retained. Empty-function-object cases execute normally and
produce the actual U, p, phi and mesh used above. The cause is not established.

No integrated wall torque or viscous torque is reported from this study.
The optional `--with-forces` flag allows an independent installation to test
that path, but its output must be separately verified before use. The
velocity/flux verification does not make an unavailable torque channel valid.

## Reproduce and inspect

With the repository's Python dependencies and a configured OpenFOAM
installation:

```bash
PYTHONPATH=src python scripts/run_openfoam_mrf_annulus.py \
  --output artifacts/mrf-annulus-new-study \
  --levels 8:64 16:128 32:256 --frames 0 10
```

Use a fresh output directory. `--generate-only` prepares inputs and labels
them unexecuted. The executed report, input/source hashes and two complete raw
frame archives are under `results/openfoam_mrf/`. Each frame ZIP contains all
three grids; they can be extracted into one case directory because their
common source/report files are identical. A combined ZIP is produced locally.
The source snapshot in the
archive identifies the exact code used for these results, including later
read-only analysis differences. These computational inputs are not physical
speed recommendations.
