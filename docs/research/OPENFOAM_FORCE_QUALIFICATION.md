# Native OpenFOAM force-output qualification

## Status and scope

The official maintained OpenCFD v1912.260127-1 runtime executes the native `forces` and `writeCellCentres` function objects that failed at startup in the initially extracted Debian v1912.200626-3+b1 runtime. No local solver source patch, binary interposition, disabled I/O check, or changed flow equation was used. The new runtime occupies a separate user-owned prefix.

**All eight exact annular cases passed the flow, force and rotating-frame gates** in [GitHub Actions run 48209636657](https://github.com/techrote/archimedefan/actions/runs/48209636657), job 147982249143, at source commit `dd7e83a8287ca5d736a108619c5790e448416f2a`. The [execution witness](../../results/cfd_toolchain/ci_48209636657/execution_witness.json) independently reproduces all native load reductions and checks every input/mesh hash against the saved manifests. The complete campaign took 308.48 seconds.

The earlier local campaign completed five cases before its encompassing process received external SIGKILL (exit 137). Its [partial witness](../../results/cfd_toolchain/local_partial/execution_witness.json) remains explicitly incomplete. CI then independently executed the full campaign, including the fine rotating-frame cases and reversed physical rotation. The original package startup failure is retained in [its own evidence directory](../../results/cfd_toolchain/original_sha1_failure/).

These tests qualify a numerical toolchain on a smooth, exact laminar annular reference. They establish neither fan performance nor rotor structural suitability. A force function object reporting numbers is insufficient for a blade-resolved performance claim: that calculation also needs converged fields, appropriate wall motion, mass and energy closure, geometry fidelity, and mesh/domain sensitivity.

## Compatibility diagnosis and pinned runtime

The original failure occurred before iterations, while the function-object dictionary was hashed:

    FOAM FATAL IO ERROR: error in IOstream "sha1"

This pattern is consistent with the documented missing stream-buffer overflow handling in older SHA-1 stream implementations. The OpenFOAM Foundation's [C++11 compatibility correction b0c15beb](https://github.com/OpenFOAM/OpenFOAM-9/commit/b0c15bebd37142f3902901ed5e9a60e33ed456eb) explains the mechanism; OpenCFD's [documented stream implementation](https://api.openfoam.com/2412/OSHA1stream_8H_source.html) also supplies overflow handling. These are distinct OpenFOAM development lines. We did not transplant one project's patch into another binary, and the experiment does not isolate a single change among all intervening maintenance changes. The direct evidence is that the unmodified maintained OpenCFD runtime executes the same case and function-object configuration successfully.

The selected files are published by the [official OpenCFD Debian repository](https://dl.openfoam.com/repos/deb/dists/bookworm/main/pool/). They were checked against the SHA-256 entries in its Packages index.

| Package | Version | Download bytes | SHA-256 |
|---|---|---:|---|
| openfoam1912 | 1912.260127-1 | 68,626,352 | `51531968a2d505d501b13bc9b2e0bc3eb1a8234ee370f4ba42698cd5c1bd2b8b` |
| openfoam1912-common | 1912.260127-1 | 1,104,528 | `1155cf90c38722a0a5b24df65fd976fe93d3e9851db6a02eca3cca19660b0c67` |

The runtime plus common files require 69,730,880 downloaded bytes and approximately 434 MB extracted. Actual solver logs identify build `_389a4693-20260127 OPENFOAM=1912 patch=260127`, double precision, 32-bit labels. The isolated `simpleFoam` executable SHA-256 is `dd027d0eb388fb99c8c6ca390a738e188cfdbb655950e9f53eff350f8fa7710d`.

The native solver and `libforces.so` had no unresolved dependencies in the tested local environment. A repeat extraction without a decompressor thread bound ended with tar EOF despite the archive retaining the official hash; bounded extraction succeeded. The installer therefore uses `dpkg-deb --threads-max=1 --extract`. The EOF cause was not independently established. Neither that failed extraction nor the later process interruption is treated as a numerical result.

## Exact physical reference and force convention

The existing [annular MRF verification](OPENFOAM_MRF_VERIFICATION.md) supplies the mesh, equations, initialization, convergence gates and independently reconstructed planar cell geometry. The reference radii are a = 0.080 m and b = 0.081 m, length L = 0.006 m, density 1.2 kg/m³, dynamic viscosity 1.81×10⁻⁵ Pa·s, imposed axial pressure difference 0.01 Pa, and a 60° periodic sector. The physical inner wall rotates at +10 RPM, the outer wall is stationary, and the two numerical frame speeds are 0 and +10 RPM. These are deliberately small numerical test conditions, not a recommended operating point.

For angular velocities ωᵢ and ωₒ, the exact circumferential velocity is

\[
u_\theta(r)=Ar+B/r,\qquad
B=\frac{(\omega_i-\omega_o)a^2b^2}{b^2-a^2}.
\]

The circumferential viscous stress is μ(duθ/dr − uθ/r) = −2μB/r². Integrating the traction exerted by fluid on the inner solid over sector angle φ gives

\[
T_{z,\mathrm{fluid\ on\ solid}}=-2\mu B L\phi.
\]

For positive inner-wall rotation this torque is negative. The opposite sign is the external shaft torque required to maintain that steady rotation. At the stated positive-rotation condition, the exact 60° torque is −6.212139398134484×10⁻⁸ N·m.

The pressure-driven velocity and axial force follow from the exact annular Poiseuille profile. For pressure difference Δp over L,

\[
F_{z,\mathrm{inner}}=
\frac{\phi a\Delta p}{4}
\left[-2a+\frac{b^2-a^2}{a\ln(b/a)}\right].
\]

The exact sector axial viscous force is +4.197516806157033×10⁻⁷ N. Pressure produces zero axial force and zero axial torque on this ideal cylindrical inner wall. The force reference is the exact circular surface, so the reported error includes the numerical polygonal surface approximation.

The native dictionary uses `rho rhoInf; rhoInf 1.2;` because the solver's pressure is kinematic. This conversion and the separation into pressure/viscous contributions follow the [official forces documentation](https://doc.openfoam.com/2606/tools/post-processing/function-objects/forces/forces/). The results are not obtained by treating kinematic pressure as pascals.

## Executed force and flow measurements

| Radial × angular cells | Total cells | Physical RPM | Frame RPM | Torque relative error | Axial-force relative error |
|---|---:|---:|---:|---:|---:|
| 8 × 64 | 2,048 | 10 | 0 | 4.64897617e-05 | 0.000109594092 |
| 8 × 64 | 2,048 | 10 | 10 | 4.64885183e-05 | 0.000109593972 |
| 16 × 128 | 8,192 | 10 | 0 | 1.17448072e-05 | 2.74158459e-05 |
| 16 × 128 | 8,192 | 10 | 10 | 1.17447316e-05 | 2.74157056e-05 |
| 32 × 256 | 32,768 | 10 | 0 | 2.98846897e-06 | 6.9054006e-06 |
| 32 × 256 | 32,768 | 10 | 10 | 2.98846729e-06 | 6.90540047e-06 |
| 32 × 256 | 32,768 | -10 | 0 | 2.9884685e-06 | 6.90540045e-06 |
| 32 × 256 | 32,768 | -10 | -10 | 2.98846753e-06 | 6.90540057e-06 |

Both force errors decrease by approximately a factor of four for each doubling of radial and angular resolution. Each case reached the original strict SIMPLE residual criteria, and every native force/moment history extends to the final converged iteration. All four fine-grid cases converged at iteration 517. The largest fine-grid discrepancy between numerical frames across velocity, flow, torque and axial force was 1.678×10⁻¹² relative. Reversing physical rotation reverses the resisting torque sign while preserving the axial shear force, as required by the exact reference.

The fine-grid flow error was 0.19461%, axial-velocity relative L2 error 0.14358%, swirl relative L2 error 0.030179%, and gauge-adjusted radial pressure-shape error 0.90957%. These field errors remain distinct from the much smaller integrated wall-load errors. The [full numerical summary](../../results/cfd_toolchain/ci_48209636657/force_qualification.json) retains every case, threshold, flux balance and frame comparison. Native time histories and checkMesh logs are committed alongside the witness.

The [full raw-case artifact](https://github.com/techrote/archimedefan/actions/runs/48209636657/artifacts/16241110120) contains all meshes, field files and solver logs. Its downloaded 34,730,592-byte ZIP has SHA-256 `5ae2bd4b3b55f263598ae372569d11b14033fd4010832db0e6fe27ef318f79e1`, equal to the published GitHub artifact digest. The exact archive is also [preserved in the repository as five binary segments](../../results/cfd_toolchain/raw/README.md), with per-segment and full-archive checksums and a portable Python reassembler. A successful 34,730,592-byte round trip reproduced the published archive hash; a deliberately incorrect segment digest was rejected without publishing an output. This retained copy remains available after CI artifact expiry, and the pinned installer/source scripts can independently regenerate the cases.

## Native geometry fields and runtime regression

The [old/new runtime comparison](../../results/cfd_toolchain/runtime_regression.json) checked the executed N8/frame0 case. Initial fields, physical parameters, mesh dictionary, boundary conditions, numerical schemes and solver controls matched byte for byte; the control dictionary differed only in its function-object block. Final parsed Cartesian velocity, kinematic pressure and axial flow differences were exactly zero. File headers differ, so the final field files have different hashes. This establishes equality for that executed case, not equivalence of all behavior in the two runtime distributions.

The [native geometry audit](../../results/cfd_toolchain/native_geometry/audit.json) executed `postProcess -func writeCellCentres -latestTime` and `postProcess -func writeCellVolumes -latestTime` on the completed N8/frame0 case. All 2,048 internal cell centres agreed with independent planar-polyhedron reconstruction to a maximum Euclidean difference of 5.596×10⁻¹⁷ m. Native volume summed to 5.057738480379591×10⁻⁷ m³; independent signed-tetrahedron integration gave 5.057738480379592×10⁻⁷ m³. Relative error against the exact polygonal-sector volume was 1.55×10⁻¹⁵.

The wall `C` boundary values were directly checked against independently integrated face centroids. Inner and outer discrepancies were at most 4.39×10⁻¹⁷ and 4.66×10⁻¹⁷ m. Their radii matched a·cos(Δθ/2) and b·cos(Δθ/2) to 5.55×10⁻¹⁷ m, and their axial coordinates matched to 3.47×10⁻¹⁸ m. Wall values were separated from adjacent owner-cell centres by at least 6.24×10⁻⁵ m. This directly verifies that the native wall values are face centres, rather than relying on the internal-field meaning of `C`. Cyclic patches have no explicit `value` entry.

The independent reader used for this test is restricted to planar annular faces. A helical-wall audit should use the native face-centre output, with a separately audited warped-face volume or surface calculation. The planar-only reader must not silently process helical faces.

## Saved-field native force postprocessing

A second [executed verification](../../results/cfd_toolchain/saved_field_postprocessing.json) copied the N8 benchmark inputs and final `U`, `p` and `phi` into a fresh directory, omitted old force histories, and ran the qualified executable with `simpleFoam -postProcess -latestTime`. The command instantiated the laminar stress model and produced native force/moment values without flow iterations. All three saved field SHA-256 values remained byte-identical before and after postprocessing. Total force and moment agreed with the original converged native values to 8.32×10⁻¹⁷ and 3.78×10⁻¹⁶ relative.

The function wrote `postProcessing/innerForces/0/force.dat` and `moment.dat`, each with one sample at time 60. The directory label remains 0, so consumers must inspect the sample time and match it to the saved fields. The verification records SHA-256 values of the executable, `libOpenFOAM.so`, `libforces.so`, source and log. This provides an explicit route to recompute loads from unchanged saved fields when the original solve lacks complete binary provenance. It does not retroactively establish convergence or physical adequacy of those saved fields.

## Reproduction and interpretation gates

From the integrated repository:

```sh
python scripts/fetch_openfoam_maintenance.py --output artifacts/openfoam-maintenance
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONPATH=src python scripts/qualify_openfoam_forces.py --project-directory artifacts/openfoam-maintenance/prefix/usr/lib/openfoam/openfoam1912 --output artifacts/force-qualification --include-reverse
```

Use a fresh output directory. The helper validates pinned archive size and hash, extracts into a separate prefix, and runs no package maintainer scripts. The qualification runner checks that `simpleFoam` resolves inside the requested project, records executable/library/source hashes, and retains each input manifest, mesh/solver log and native force history. With `--include-reverse`, the final grid is also executed for physical rotation −10 RPM in frames 0 and −10 RPM.

The final gates require finest-grid flow and velocity errors ≤0.2%, pressure-shape error ≤1%, torque and axial-force errors ≤0.2%, frame differences ≤0.2%, and cellwise relative flux imbalance ≤10⁻⁸. These are numerical verification thresholds. They are unrelated to rotor safety or allowable speed. The runner returns a nonzero exit status if any required case or gate fails.

The tested function-object dictionary is:

```text
functions
{
    innerForces
    {
        type forces;
        libs ("libforces.so");
        patches (inner);
        rho rhoInf;
        rhoInf 1.2;
        CofR (0 0 0);
        log false;
        executeControl timeStep;
        executeInterval 1;
        writeControl timeStep;
        writeInterval 1;
    }
}
```

Native outputs are `postProcessing/innerForces/0/force.dat` and `moment.dat`. Columns contain total, pressure and viscous vectors; the reducer verifies their sum, finite values, increasing sample times, and agreement between final sample and converged field time. A blade-sector case must select all actual rotor wall patches, use the same density convention, multiply sector torque by the number of sectors, and explicitly distinguish fluid torque from applied shaft torque. Any shaft efficiency additionally requires a signed shaft-power balance and appropriate pressure/flow measurement stations; this annular test alone does not establish those conditions.


To audit native geometry and saved-field postprocessing on a completed case, use `scripts/audit_native_annular_geometry.py --execute` and `scripts/verify_saved_field_forces.py`; each requires an explicit case and runtime path and writes a JSON receipt. `scripts/compare_openfoam_annular_runtimes.py` performs the separate old/new regression. The evidence collector `scripts/collect_openfoam_force_evidence.py` rechecks native histories, input/mesh hashes, actual convergence logs and pinned package metadata; incomplete campaigns require an explicit `--allow-partial` argument.
