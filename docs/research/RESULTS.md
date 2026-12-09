# Research results — Renaissance 001

**Experimental / Draft / HOLD. No physical rotor qualification.**

This laboratory turns the supplied co-rotating ring fan concept into editable comparative geometry, verified elementary flow and elasticity calculations, executed external-solver experiments, explicit assumption sensitivity, and a measurement workflow. Its main scientific conclusion is that **a net aerodynamic advantage of the band remains unresolved**. The band removes the ordinary free blade-tip boundary in the proxy, but its outer housing gap, additional moving surface, mass, inertia and altered flow area introduce competing effects.

This integrated record distinguishes completed, accepted calculations from rejected or interrupted work. The first matched blade-sector cases have passed independent field, wall and force audits; their terminal pressure rises are negative and their spatial accuracy remains unqualified. Additional flow and spatial-sensitivity experiments have separate execution receipts. A prepared case or an interrupted process is not a completed calculation.

## Contents

- **Starting evidence and comparison question** — What the original concept supplies, and which quantities must be matched.
- **Editable geometry and manufacturing screens** — Eight model families, independent integrals, fused exports and geometric limits.
- **Aerodynamic scenario results** — Conditional pressure, power and efficiency comparisons, including reversals under changed assumptions.
- **Executed flow verification and higher-fidelity work** — Actual OpenFOAM fields, rotating-frame checks, finite ends and blade-sector meshes.
- **Conventional generating-section study** — Verified XFOIL calculations, panel sensitivity and an independently diagnosed output-format failure.
- **Structural screening and stiffness–mass competition** — Ideal-annulus elasticity and a separate dimensionless counterexample.
- **Measurement uncertainty and experimental design** — Calibrations, pairing, nonaveraging errors and mechanism identification.
- **What remains plausible, unresolved or unsupported** — A claim-by-claim decision and the next discriminating evidence.
- **Reproduction, qualification and retained failures** — How to rerun, inspect source hashes and distinguish software checks from physical validation.

## Starting evidence and comparison question

The starting repository contains two concept documents. They report an approximately 160 mm diameter, 60 mm deep printed prototype, electrical supply observations, smooth running, brief self-lift, motor airflow and attachment ideas. They contain no measured rotor CAD, RPM record, calibrated pressure-flow curve, shaft torque, acoustic dataset, material coupons or housing-clearance map. Those statements remain historical reports in [the original README](../original-concept-README.md); they are not converted into calibrated inputs.

All dimensions beyond the reported envelope are research assumptions. The nominal proxy uses six helical blades, a 40 mm hub, 8 mm bore, 2 mm band, 1 mm outer running gap, 2.4 mm circumferential arc thickness, 70° axial twist and 20° radial sweep. Arc thickness is distinct from surface-normal thickness. Root reinforcement and overlap are explicit parameters. Positive CAD twist requires negative angular velocity about +z for the declared positive-z pumping convention. Geometry and solver manifests retain that sign; a positive speed magnitude is not silently substituted for a signed rotation.

Removing a finite-thickness band cannot keep exposed blade span, outer diameter, housing diameter and free-tip clearance all unchanged. The following controls therefore answer different questions.

| Comparison | Held equal | Deliberately changed |
|---|---|---|
| Same exposed blades and housing | Main blade surfaces, hub and stationary bore | Band material becomes fluid; the free-tip gap becomes 3 mm |
| Same outer rotor envelope | Outside diameter and housing | Free blades extend from radius 78 to 80 mm |
| Same exposed blades and nominal clearance | Main blades and nominal 1 mm gap | Housing radius shrinks from 81 to 79 mm |
| Small and large splitters | Main blades, band, hub and housing | Outer-passage solidity, blockage and additional surfaces |
| Separate straight and swept axial references | Nominal envelope and gap | Chord, pitch, section and solidity; these are independent designs |

These are research controls, not optimized commercial fans. The independent axial family cannot inherit the helical model's performance values in the browser or API.

Matching also concerns the operating condition. Equal RPM, useful flow, pressure, shaft power, electrical power and sound output are distinct constraints. The laboratory exposes equal-speed, equal-flow/equal-shaft-power, and equal-flow/equal-model-pressure comparisons. Constant voltage is not used as a matching condition. The reduced model's pressure is static-to-static across equal open passage stations, **not** outlet static minus inlet total pressure. Measured pressure stations and useful-flow boundaries must be supplied before comparing it with experiment.

## Editable geometry and manufacturing screens

The Geometry tab edits the proxy, renders it in an orbitable local 3D view, reports validity and matching contracts, and exports JSON parameters, OpenSCAD, OBJ and preview STL. A separate fused OpenSCAD route is audited as a computational solid. Preview components overlap at joints; a visually convincing preview is not a qualified Boolean solid.

The nominal continuous union volume is 183.211 cm³ for the banded proxy and 123.646 cm³ for the same-blade free-tip control. The band therefore adds 59.565 cm³, about 48.2% relative to that control. At the explicitly assumed density 1,270 kg/m³, these models have masses about 232.68 g and 157.03 g. Their polar moments are approximately 0.000666600 and 0.000194411 kg m². The band accounts for about 70.8% of the banded proxy's polar moment. These are geometry/density calculations, not weighed specimens.

The nominal banded and same-blade models share 170.024 cm² of open blade-passage section. Their outer flow areas differ: the 1 mm band-to-housing annulus is 5.058 cm²; removing the band opens 14.985 cm² outside the blade tips. Blade-passage area, outer-gap area and total housing opening are separately exported. A shaft bore inside the hub is not counted as useful fan passage.

A declared sweep executes 5,040 parameter combinations. Under the selected 0.8 mm minimum wall and 0.25 mm minimum clearance screens, 2,192 pass and 2,848 are rejected. These thresholds are user-editable geometric screening assumptions, not printer capability or structural criteria. Continuous extrema eliminate radial sampling misses within the documented local thin-surface approximation to normal thickness. They do not constitute an exact finite-thickness minimum-distance calculation. Independent integration over 137 distinct accepted shapes agrees with the primary continuous volume to 4.44e-16 relative and polar moment to 8.89e-7 relative.

Eight main fused comparative families passed the documented topology, bounds, volume and inertia checks individually, as did six selected sweep cases. The interrupted full local campaign remains recorded. The axial loft cap construction was corrected and independently checked: at the specified refined tessellation, straight/swept reference volume differences from continuous geometry are approximately −0.0861%/−0.0871%, and polar-moment differences approximately −0.235%/−0.239%. These are tessellation differences, not physical measurement uncertainties.

The [audited CAD archive](../../results/geometry/audited_cad_models.zip) contains all eight individually audited fused model families, matching editable SCAD/configuration files, per-model checks and the archive manifest. It documents the qualified loft construction separately from direct SCAD rendering.

The optional STEP path did not complete: its CadQuery process was killed with exit status 137. No qualified STEP deliverable is claimed. Editable parameters and audited fused mesh exports remain available. See [geometry methods](GEOMETRY.md), [the sweep](GEOMETRY_SWEEP.md) and each export receipt for the exact configuration and acceptance conditions.

## Aerodynamic scenario results

The reduced fan model uses radial blade elements with explicit assumed section and loss closures. It checks conservation, limiting cases, supported incidence and numerical refinement before producing comparisons. It does not resolve the helical passages, outer-gap reingestion or stall. There is no automatic band-efficiency bonus.

At the illustrative common 1,200 RPM and useful flow 0.075 m³/s, the nominal closures give the following model values.

| Geometry | Model static-to-static rise [Pa] | Shaft input [W] | Model efficiency [%] |
|---|---:|---:|---:|
| Banded | 10.419 | 1.6464 | 47.46 |
| Small splitters | 9.719 | 1.7993 | 40.51 |
| Large splitters | 8.976 | 1.8716 | 35.97 |
| Same blades and housing | 9.068 | 1.4874 | 45.72 |
| Same rotor envelope | 12.189 | 1.7334 | 52.74 |
| Same blades and clearance | 10.056 | 1.4874 | 50.71 |

The reduced 1,200 RPM / 75 L/s useful-flow scenarios, the blade diagnostic at 10 RPM / 0.6 L/s total housing flow, and the annular boundary-value tests are separate experiments. No Reynolds-number or measurement-station mapping between them has been established; matching a flow coefficient alone would not bridge those differences.

The table illustrates the dependence on the matching contract and closures. It is not a predicted prototype curve or a design selection. Larger splitters perform worse in this particular assumed model; that does not establish their physical effect.

Of 294 sampled pressure-flow points, 124 are inside the declared supported model domain. Unsupported points remain unavailable, and curves are not joined across unsupported holes. Other executed studies include 36 gap scenarios, 128 paired closure draws across six geometries, 54 equal-power root attempts and a 340-node deterministic mechanism map.

For banded minus same-blade efficiency at the stated common speed and flow, the 5th, 50th and 95th percentiles across the assigned closure draws are **−18.22, −3.94 and +6.89 percentage points**. Those quantiles describe deliberately assigned uniform assumptions. They are not a confidence interval, a physical probability distribution or evidence that a benefit is more or less likely. The sign reversal is useful: the current information does not identify the competing closures well enough to establish a net advantage.

Equal shaft power gives a different numerical comparison. At useful flow 0.075 m³/s and shaft input 1.48735 W, the banded model solves to about 1,170.63 RPM and 9.121 Pa; the same-blade reference is at 1,200 RPM and 9.068 Pa. The conditional efficiency difference is about +0.267 percentage points. Across the declared grid, 51 of 54 attempts find supported roots, with maximum power residual approximately 1.17e-10 W. The remaining cases are retained.

At equal useful flow and model pressure, the target 9.0675196 Pa instead gives the banded model about 1,169.396 RPM and 1.4808046 W, versus 1,200 RPM and 1.4873506 W for the same-blade reference. That is a conditional shaft-input change of −0.4401% and efficiency change of +0.2021 percentage points. All 54 default same-duty cases have supported roots. A separate 129-point scan plus bisection reproduced the primary 65-point scan/Brent root to within 7.62e-11 RPM.

The precision of those root solutions does not make the input closures accurate. It only verifies that the stated equations have been solved consistently. The free-tip model also lacks a separate outer-gap forward/backward stream tube: its tip-loss energy closure is not a volumetric leakage measurement. This unresolved flow allocation is a possible model bias beyond the sampled coefficient ranges. See [aerodynamic methods](AERODYNAMICS.md), [executed scenarios](AERODYNAMICS_EXECUTED.md), [same-duty matching](DUTY_MATCHING.md) and [experimental review](EXPERIMENT_REVIEW.md).

## Executed flow verification and higher-fidelity work

### Fully developed annular flow

The internal conservative finite-volume model is checked against separate annular Poiseuille and circular Couette solutions, including flow, torque and energy identities. The exact base state is useful for numerical verification even where a physical flow would be developing, unstable or turbulent.

The narrow-gap limits explain why a band does not automatically improve the net result. At fixed pressure difference, length, radius and viscosity, fully developed laminar pressure-driven gap flow scales as

\[
Q_{\mathrm{gap}}\simeq\frac{\pi R g^3}{6\mu L}\,\Delta p.
\]

At fixed angular velocity the corresponding rotating-cylinder viscous power scales as

\[
P_{\mathrm{shear}}\simeq\frac{2\pi\mu\Omega^2R^3L}{g}.
\]

Thus reducing the gap suppresses that idealized pressure leakage while increasing shear power. These limits assume a narrow, concentric, fully developed laminar annulus; they are neither a model of the actual open-ended rotor gap nor an operating recommendation. In the exact axisymmetric base state, rotation does not itself change the pressure-driven axial flow. End effects, developing flow and instability require additional models or measurements.

Eight actual OpenFOAM base-flow cases add an independent solver comparison: two annular geometries, three radial resolutions and a separate angular study, with the finest angular case reused rather than counted twice. At the finest narrow-annulus mesh, axial-velocity L2, swirl L2 and volume-flow errors are approximately 0.03660%, 0.008563% and 0.04862%. Corresponding curved-annulus errors are approximately 0.03479%, 0.009762% and 0.04951%.

Velocity errors use actual mesh-derived cell centres and every cell, not just a plotted radial average. Volume flow comes from actual solver phi. A separate reviewer reconstructed the mesh and all-face flux balance without reusing the primary centroid calculation. The refinement record retains coarse failures and angular curvature error. Observed swirl angular orders near 1.99 and 1.97 apply to that study, not to every quantity on every mesh.

The browser's Executed CFD tab reads these committed fields and checks archive, member and analytic-source hashes. It presents saved profiles with separately evaluated analytic overlays and exports the calculation metadata with each figure. Editing the Geometry tab does not alter the fixed archived cases.

### Rotating-frame verification

Six additional actual cases solve the same physical annular flow in stationary and rotating coordinate frames. Wall velocities and axial forcing are unchanged; only the frame differs. On the finest coupled radial/angular grid, flow error is 0.19461%, axial-velocity L2 error 0.14358%, swirl L2 error 0.03018% and radial pressure-shape error 0.90957%, within the declared finest-grid gates.

Changing the coordinate frame leaves absolute velocity within 1.5824e-12 relative and axial flow within 2.9088e-14 relative. Maximum all-cell flux imbalance across the six cases is below 4.8e-14 relative. This verifies the MRF implementation on a simple problem before the blade-sector pilot. It does not validate a rotor or turbulent closure.

Two independently usable committed ZIPs retain all six actual meshes, dictionaries, logs and final U/p/phi fields. See [the MRF verification](OPENFOAM_MRF_VERIFICATION.md) and [execution receipt](../../results/openfoam_mrf/execution_receipt.json).

### Finite-end annular study

The finite-end experiment replaces axial periodicity with two explicit chambers and a narrow throat. It introduces contraction, expansion, developing flow and boundary placement under declared laminar inputs. The pressure difference is specified as Δp = G L_throat, so changing throat length at fixed G also changes the imposed pressure difference. It does not contain actual rotating ring end faces, blades or reingestion into a rotor.

The declared 12-case intermediate grid has eight cases passing the iterative/conservation/boundary gates. Four higher-flow long-throat cases fail the outlet reverse-flow criterion, despite small iterative residuals. Their reverse fractions span approximately 0.072–0.347%, above the declared 0.01% limit. They remain failed boundary cases; their criterion is not relaxed.

For the short-throat low-forcing pair, the rotation-associated flow contrasts are approximately −0.0171635%, −0.0102801% and−0.0103440% on the three grids. The last contrast changes by about 0.6185% of its finest magnitude, but the sequence is non-monotonic, so no observed order or asymptotic error bound is assigned to it. Absolute flow still changes by about 1.084% from the intermediate to fine grid; that absolute shift is not the paired contrast’s error bar. The fine rotating run was interrupted at a retained complete state, then completed its original 6000-iteration budget in a fresh restart directory. An independent audit verifies the predecessor and copied restart hashes as well as the final mesh, flux and state gates. No physical rotation effect is established.

The completed collection contains 22 executed final-study cases: 18 accepted and four original reverse-outlet rejections. Four additional followups passed the unchanged independent gates. The long low-pressure final-grid absolute-flow shift is 0.637255%, with descriptive order 1.91968. Halving the short low-pressure wedge changes absolute flow by −0.000411573%, but the corresponding zero-RPM pair was not executed, so that result does not qualify angular sensitivity of the much smaller rotation-associated contrast. Extending the short high-pressure downstream chamber changes flow by −0.941561%. That alteration changes physical resistance, boundary position and chamber cell spacing together; it is not an isolated boundary-error estimate. An accepted extended long high-pressure case does not erase the rejected original domain.

Incoming chamber swirl also changes with the rotation condition. The comparison is not an isolated ring-windage or end-loss measurement. A ratio to a throat-only fully developed flow includes both chambers, both area changes and the boundary conditions. It is not an entrance-loss coefficient. See [the finite-end method](OPENFOAM_ENTRANCE.md) and [independent audit](FINITE_ENTRY_AUDIT.md).

### Body-fitted blade-sector meshes and current pilot

Matched banded and same-blade free-tip meshes preserve the real outer bypass. No disconnected region is removed to obtain a passing check. The source hub bore is closed only across the original hub extent; the upstream and downstream axis remains fluid. Helical cyclic boundaries are paired by axial strips, with congruence and unique face-pair margins explicitly checked.

All four medium/fine meshes passed complete OpenFOAM topology and geometry checks. Cell counts are 686,400/738,624 for the two medium meshes and 2,302,344/2,478,600 for the fine meshes. The finest banded clearance-geometry deviation bound is 0.4269% of the gap; the free-tip bound is 0.1423%. These are geometric bounds. They are not flow-solution error estimates.

The first matched coarse laminar MRF cases completed 2,000 iterations at full-housing flow 0.0006 m³/s and rotation magnitude 10 RPM, with signed Ω=−1.04719755 rad/s. The banded/free-tip cases contain 85,416/91,560 cells and took approximately 503/525 seconds of recorded solver wall time. Both passed the unchanged iterative, field-change, cellwise-conservation, delivered-flow and outlet-reversal gates after an independently checked read-only reduction. The original reducer failure is preserved: zeroGradient inlet pressure legitimately omits an explicit patch value, so the corrected reader uses the actual owner-cell pressure only for that recognized boundary condition. Neither solver was rerun to fix the reader.

The banded/free-tip coarse clearance-geometry bounds remain 4.0385%/1.3462%. The coarse exception is explicit, and spatial qualification stays false. At this diagnostic condition the bulk and rotation Reynolds numbers are about 312.64 and 422.40 under the stated definitions. These values do not qualify a higher-speed regime.

| Accepted coarse diagnostic at Q=0.6 L/s | Banded | Same-blade free-tip |
|---|---:|---:|
| Terminal area-mean static rise [Pa] | −0.002249571 | −0.001392560 |
| Outward terminal pressure work [µW] | −1.349715 | −0.835508 |
| Full-annulus fluid-on-solid axial torque [µN m] | +4.394311 | +1.068711 |
| Signed shaft input, −ΩMz [µW] | +4.601712 | +1.119152 |

Native rotor-wall velocity matches Ω×Cf, rotor-relative wall flux is zero, and stationary-housing absolute flux satisfies impermeability. For housing faces inside the rotating zone, absolute flux includes the geometric frame correction; demanding zero relative flux there was an incorrect observable. That superseded audit remains retained. The primary and independent face reconstructions both satisfy the same physical impermeability threshold. Native moments were replayed on fresh copies of the actual saved fields using the independently qualified runtime, with all six copied U/p/phi files byte-unchanged. Only axial force and moment receive the six-passage multiplier. Shaft input keeps the signed −ΩMz convention.

These numbers establish consistency of these coarse numerical states. Area-mean pressure times total flow differs slightly from the actual pressure-work flux because their weightings differ. Both terminal pressure rises are negative, and the complete energy ledger and spatial convergence are unresolved, so no fan efficiency is reported. The factor-two study retains this first accepted matched condition to examine spatial sensitivity without selecting by favorable pressure.

The output observable is terminal area-mean static-to-static pressure, including duct losses, with signed actual pressure-work and kinetic-energy fluxes. It is not standardized fan-static pressure. A single 60° passage excludes modes breaking sixfold symmetry. A converged periodic pilot does not establish turbulence behaviour, rotating instability, sound or a physical efficiency advantage.

The old Debian OpenFOAM package failed before iteration when native force function objects initialized. An unmodified official maintained v1912.260127 runtime resolves that execution defect. Its force/torque channel passed all eight analytic annular cases, including both coordinate frames and reversed physical/frame rotation. Finest relative torque and axial shear-force errors are approximately 2.99e-6 and 6.91e-6. The replayed native rotor loads pass the same-runtime checks; shaft efficiency remains withheld because the relevant spatial and energy accounting are incomplete. See [mesh specification](CFD_MESH_SPEC.md) and [pilot protocol](OPENFOAM_ROTOR_PILOT.md).

### Accepted coarse pressure-flow comparison

Four additional 2,000-iteration runs at 0.1 and 0.3 L/s completed their solver budgets but failed the unchanged velocity-change and residual criteria. The failures and their full fields remain preserved. Their steadily decreasing residuals motivated one explicitly separate continuation from each saved 2,000 state to a fixed endpoint of 3,000. No model, mesh, boundary condition, convergence threshold or output cadence changed. Each continuation retained an immutable starting-state copy and checked that the original predecessor files were unchanged.

All four continuations passed the original flow gates, the qualified native wall/force replay audit and the separate load-change screen. The additional solves took 281–322 seconds each. Their maximum final-20 pressure residual is 6.14e-9, largest velocity L-infinity state change 1.20e-6, and all-cell flux L1/Q below 7.1e-11. These quantities describe iterative consistency, not spatial or physical accuracy.

The resulting six accepted coarse diagnostics share the same 10 RPM magnitude, fluid properties, terminal planes and per-variant mesh. Pressure includes the modeled ducts. Positive shaft input uses the native fluid-on-solid moment with the signed −ΩMz convention.

| Total housing Q [L/s] | Banded terminal rise [mPa] | Free-tip terminal rise [mPa] | Banded shaft input [µW] | Free-tip shaft input [µW] |
|---|---:|---:|---:|---:|
| 0.1 | +0.690222 | +0.973727 | 5.020609 | 1.516959 |
| 0.3 | -0.340822 | +0.119456 | 4.842780 | 1.432012 |
| 0.6 | -2.249571 | -1.392560 | 4.601712 | 1.119152 |

At all three sampled conditions, the accepted coarse banded solution has lower terminal pressure rise and higher shaft input than the same-blade/housing control. Both designs have positive terminal pressure rise at 0.1 L/s. This is a conditional result of the present coarse laminar periodic model. It does not establish a prototype ranking, a turbulent-regime result, a spatial error interval or fan efficiency, and it does not validate the separate 1,200 RPM reduced-model table. The original rejected attempts are not relabeled as successful. See [the fixed continuation protocol](OPENFOAM_ROTOR_CONTINUATION.md).

![Actual accepted coarse pressure and shaft-input diagnostics](../../results/openfoam_rotor/coarse_comparison/coarse_comparison.svg)

Markers identify executed accepted states; dotted lines only guide the eye. No shutoff point, continuous fan characteristic or spatial error band is fitted.

### Declared higher-resolution attempt: rejected

The selected 0.6 L/s condition was also executed on meshes with 686,400 banded
and 738,624 free-tip cells. Both meshes passed full `checkMesh` topology and
geometry checks. The fixed protocol allowed 600 SIMPLE iterations and 2,400
seconds of solver time after a recorded coarse-field initial guess. Both actual
solver runs hit that timeout, returning −9 with `timed_out: true`; neither
reached the target iteration budget or the flow-acceptance stage, and neither
produced a qualified native-load audit. The observed elapsed times were
2,400.073 seconds and 2,400.040 seconds. They are retained as incomplete/rejected
executions, not additional pressure-flow points.

The nominal radial/angular factor of two also changes the rotor's axial cell
count from 32 in the immutable coarse cases to 68 in these targets. This is a
coupled mesh change, not an exact uniform refinement ratio. The failed targets
supply no accepted coarse-to-medium difference, convergence order, GCI or
spatial uncertainty interval. The six coarse results above therefore retain
unresolved spatial accuracy. The [blade-sector report](OPENFOAM_ROTOR_RESULTS.md)
and durable raw archives preserve the exact protocol, fields and failure
receipts. The factor-three meshes were checked geometrically; no factor-three
flow solution was executed.

### Axial throughflow at the rotor midplane

A separate read-only reduction sums actual internal face flux on the aligned z=0 plane. Each face is oriented toward +z. The rotating-frame normal correction is zero on this plane, and the complete plane flux closes delivered flow within 4.45e-10 relative across the four inspected states. An independent reducer reproduces every selected face, its orientation, radial-bin assignment and flux.

| Total housing flow [L/s] | Banded net outside-tip axial flux / delivery [%] | Free-tip net outside-tip axial flux / delivery [%] |
|---|---:|---:|
| 0.1 | −0.047289 | +1.499261 |
| 0.6 | +0.009682 | +1.850560 |

At 0.1 L/s every banded outer-gap face on this plane carries reverse axial flow, totaling about 0.04729 mL/s. The free-tip outside region simultaneously carries about 2.79876 mL/s forward and 1.29950 mL/s backward, leaving the positive net shown above. Both blade-passage cuts also contain opposing contributions. The reader retains forward, reverse and net quantities separately, so cancellation is visible.

The bins follow the actual polygonal vertex rings: 20–78 mm blade passage, 78–80 mm former band region, and 80–81 mm outer gap. The banded middle bin is solid. These are mesh-topology bins, not exact circular-radius clipping; polygon edges extend roughly 20–21 micrometres inside the corresponding nominal inner circles. That geometric observation is not a flow-error estimate.

The band therefore does not eliminate axial gap exchange in these computed states. This cut does not identify pressure-side-to-suction-side tip leakage, trace parcel reingestion or establish instability. The contrast between outside-tip fractions is not a leakage-reduction percentage or an efficiency gain. See [the full accepted-flow record](OPENFOAM_ROTOR_RESULTS.md) and [independent plane audit](ROTOR_AXIAL_PARTITION_AUDIT.md).

## Conventional generating-section study

The separate axial CAD uses a modified symmetric NACA thickness polynomial with a fixed 0.8 mm trailing edge. The root, midspan and tip generating sections therefore have trailing-edge thickness/chord ratios 4.000%, 3.333% and 2.857%, compared with 0.252% for the finite-edge NACA 0012 reference. These sections are not ordinary NACA 0012 profiles.

XFOIL receives the planar generating sections before pitch, sweep and cylindrical wrapping. Chord/radius reaches 1.0 at the root, so the planar geometry is particularly different from the wrapped root surface. Cascade effects, spanwise flow, rotation, finite span, tip leakage and housing interaction are absent. These polars do not calibrate the broad helical fan model.

Before the viscous cases, the external solver is checked against an exact symmetric Joukowski solution at 0°, ±2° and ±4°, using 80, 160 and 320 panel nodes. The finest stock 6.99 result has maximum relative lift error 0.04789%, pressure-field L2 error 0.26390%, pressure-integrated lift error 0.03807% and absolute pressure-drag coefficient 5.98e-5. All declared fine-grid gates pass. XFOIL's identically zero inviscid CD column is not used as validation; actual saved Cp is integrated on the saved polygon.

The declared viscous grid has four profiles, four Reynolds numbers (10000, 20000, 50000, 100000), two Ncrit assumptions (1 and 9), three panel counts, and two independent continuation branches 0→±2→±4°. It executes 192 curves and 576 requested point records. Stock 6.99 completed all 576 under the stated iteration, input, finite-value and output-schema checks. This is numerical completion, not validation of transition or separated blunt-edge flow.

Last-two-level drag changes range from 0 to about 0.395% for NACA 0012, 0.128% for the root generating section, 0.125% for midspan and 0.068% for the tip. Maximum absolute lift changes are about 0.0029, 0.0017, 0.0010 and 0.0018 respectively. Printed coefficient precision limits the smallest differences; a displayed zero change is not proof of zero error. No Richardson error bound is assigned to this panel study.

Results depend materially on transition assumptions. For example, the root generating section's calculated drag change relative to NACA 0012 changes sign across Reynolds number, Ncrit and incidence. It would be inappropriate to turn this into a general recommendation for a thicker trailing edge. The numerical study makes the geometric difference and closure sensitivity inspectable.

An independent audit identified a separate output-format defect in the official 6.996 source distribution: its polar writer emits transition fields in side-major order while the header lists parameter-major order. The older 6.99 output agrees with the literal header and saved panel geometry for all 576 rows. The newer run remains withheld; no automatic column swap repairs it. Source-file hashes, actual raw output hashes, fractional contour-index interpretation and both explicit layouts are retained in [the layout audit](XFOIL_LAYOUT_AUDIT.md). The runner now checks printed transition x/c against the saved fractional contour index.

See [the section study method](XFOIL_SECTIONS.md), its exact verification equations, declared protocol and primary MIT source links.

## Structural screening and stiffness–mass competition

The structural FE model is an ideal homogeneous isotropic rotating annulus, independently checked against its closed solution in plane stress and plane strain. The study includes 30 convergence cases, 30 explicit boundary/material/dimension scenarios and 4096 assigned uncertainty draws. The two elastic idealizations expose different constraints; neither is asserted to bound the full printed rotor.

For the illustrative 78–80 mm radius, 60 mm long annulus with assumed density 1270 kg/m³, Young modulus 2 GPa, Poisson ratio 0.38 and a purely numerical 1000 RPM input, the ring mass is about 75.647 g, polar moment 0.000472189 kg m² and rotational energy 2.589 J. Ideal peak hoop stress is about 88.45 kPa and radial expansion 3.45 micrometres. The default stress/displacement values use plane stress with free radial faces and centrifugal self-loading. The 60 mm axial extent scales mass and force; no three-dimensional joint mesh or CFD load transfer is included. These low ideal values cannot establish a strength margin: actual blade-root and ring-joint loads, retention, anisotropy, flaws, fatigue, creep, fracture and containment are absent. No allowable strength or safe RPM exists in the software.

A separate dimensionless tip-coupling model addresses the claim that a band must improve vibration behaviour. Its free coupling matrix preserves collective translation and two tilt patterns; it does not replace the band with a fixed support. With assigned coupling ratio 4 and added effective-mass ratio 1, three frequency ratios are 0.7071 and three are 1.5811 relative to the uncoupled reference. Differential compliance falls to 0.2, while the single loaded-tip displacement ratio is 0.6.

With coupling ratio 0.25 and the same added mass, every frequency ratio is below 1, despite increased differential stiffness. This is a verified counterexample to a universal modal-benefit claim, not a prediction of the actual rotor. Actual continuous helical joints, joint rotations, modal masses, hub motion and spin terms are not identified. Uniform compliance in this surrogate is not a statement about the prototype's collective stiffness.

The browser keeps this counterexample separate from the material-based annulus screen. It reports ratios, not Hz or operating ranges. See [structural methods](STRUCTURE.md) and [tip-coupling assumptions and equations](TIP_COUPLING.md).

## Measurement uncertainty and experimental design

The data workflow accepts explicitly labelled synthetic or user-labelled measured rows, preserves calibration references and pressure/flow observables, and refuses to mix synthetic and measured categories. One row represents an independent settled repeat, not one raw DAQ sample. Missing shaft torque remains missing; electrical and shaft efficiencies are separate quantities.

The supplied 48-row dataset is synthetic. Its six groups and three paired comparisons demonstrate calibration gains/offsets, covariance, repeat statistics and derived quantities. A separate 8,192-sample synthetic signal demonstrates spectral processing. A 65,536-draw nonlinear calculation gives finite-sample Monte Carlo standard deviation 0.00269812 for a nominal wire-to-air efficiency of 0.20, compared with first-order Type B standard uncertainty 0.00269671: a 0.0523% difference in this assigned example. This finite dispersion does not establish exact ratio moments under unbounded Gaussian tails, and agreement here does not validate an actual instrument.

A separate near-zero denominator example has 16.06% invalid draws. An additional 34.02% of all draws have positive electrical power at or below one denominator standard uncertainty from zero. The software withholds an unconditional standard uncertainty instead of silently discarding invalid samples and reporting the remainder as a valid interval.

Shared errors require careful treatment. A common pressure offset cancels from a pressure difference, but need not cancel from an efficiency difference when flow/power sensitivities differ. Complete paired repeats use the pairing. Disjoint groups can use independent Type A terms. Partly overlapping pair identifiers require covariance that the present reducer does not infer: the mean contrast and shared Type B contribution remain, but Type A, combined and expanded intervals are explicitly unavailable. A simple exact enumeration demonstrates that treating partial overlap as independence can err in either direction.

The prospective design tool separates a target effect, repeat variation and nonaveraging uncertainty floor. Under the supplied assumptions, a 1 percentage point effect, roughly 1.621 percentage point paired-repeat standard deviation and 0.2005 percentage point nonaveraging floor require 31 independent paired blocks for the declared 0.8 detection-assurance target, one primary contrast and two-sided α=0.05. Increasing the additional differential floor to 0.6 percentage points makes that target unreachable even with indefinitely many repeats; the resulting total floor is 0.600174 percentage points and limiting assurance about 0.3846.

These are assigned-distribution marginal detection assurances, averaging over the stipulated zero-mean Type B calibration distribution. They are not frequentist power conditional on one unknown fixed calibration bias, and a zero-mean assumption is not a demonstrated bias bound. The supplied distributions are planning assumptions, not measured apparatus precision. The study executes 27 design scenarios, eight 65536-draw Monte Carlo checks and three pilot-variance examples.

Instrumentation planning calls for defined pressure stations, calibrated useful-flow measurement, independent RPM and torque channels, simultaneous electrical input, environmental conditions, time synchronization and restriction/temperature records. Acoustic, clearance and vibration measurements answer separate questions. Randomized paired ordering and declared primary contrasts help distinguish specimen differences from drift. Physical setpoints remain unspecified.

Net efficiency alone need not identify leakage and windage separately. Under one illustrative affinity-scaling law, their design columns are rank deficient. A separate exact Couette/Poiseuille scaling counterexample has rank 2 but strongly correlated estimates. Identifiability therefore depends on the selected model and experiment; the code does not claim that every speed sweep is fundamentally unable to separate mechanisms. Signed gap-flow measurements, wall torque, outlet swirl and controlled boundary changes can supply additional observables. See [experimental methods](EXPERIMENTS.md), [independent review](EXPERIMENT_REVIEW.md) and [design study](EXPERIMENT_DESIGN.md).

## What remains plausible, unresolved or unsupported

| Claim | Current assessment | Discriminating next evidence |
|---|---|---|
| Continuous band removes an ordinary free blade-tip gap | Geometric consequence of an intact joint | Measured manufactured geometry and joint continuity |
| Band reduces some tip-related aerodynamic loss | Plausible mechanism, net effect unresolved | Matched useful flow/pressure and shaft input; resolved outer-gap exchange |
| Ring-to-housing leakage disappears | Unsupported; outer gap persists | Signed gap flux and reingestion measurements |
| Smaller clearance always improves efficiency | Unsupported universal claim | Leakage/shear tradeoff, geometry uncertainty and matched-duty data |
| Splitters improve restricted-flow performance | Testable hypothesis | Matched baseline/small/large cases, incidence/separation evidence and measured curves |
| Band necessarily lowers noise | Unsupported | Matched-duty sound-power/order data and background characterization |
| Removing free tips eliminates rotating instability | Unsupported universal claim | Unsteady circumferential pressure and modal/order measurements |
| Band ties blade tips and redistributes loads | Mechanically plausible | Identified full-rotor/joint model with measured process properties |
| Added coupling raises every natural frequency | False as a universal mechanical proposition | Actual modal masses, stiffness, spin terms and measured mode shapes |
| Smooth running, airflow or self-lift proves structural/thermal safety | Unsupported | Separate controlled structural and thermal evaluation |
| Any current numerical result qualifies a printed rotor | Not established | Independent physical engineering qualification |

Related primary experiments on other rotating-shroud fans document loading-dependent leakage and noise, while a shrouded-rotor experiment retains rotating-instability signatures. Recent matched-performance solidity and unsteady CFD studies motivate the questions above. Their geometries and operating points differ from this concept; no numerical gain or safe operating limit has been transferred. The [evidence ledger](EVIDENCE.md) records consulted sources and whether full text or only a published abstract was available.

## Reproduction, qualification and retained failures

Install the pinned Python environment and run the local application:

```sh
python -m pip install -r requirements-lock.txt
python -m pip install --no-deps -e .
python -m archimedefan serve --open
```

Generate a fresh complete campaign, run the tests and package matching source/evidence:

```sh
python -m archimedefan campaign --out artifacts/reproduction --samples 128 --seed 50401
python -m unittest discover -s tests -v
python -m archimedefan bundle --campaign artifacts/reproduction --out artifacts/archimedefan-research.zip
python -m archimedefan verify-bundle artifacts/archimedefan-research.zip
```

A campaign requires a new or empty directory, writes provenance before execution, and verifies source hashes again before declaring completion. A source change during execution leaves a failure record. The bundle checks source/evidence compatibility and every recorded file hash; it is an internal integrity record, not an authenticated signature or physical certificate. Extracted source runs without Git.

OpenSCAD, OpenFOAM and XFOIL have separate executable/version/source records and explicit workflows. The generic Python campaign does not silently run a full rotor solver. Dedicated CI jobs retain raw results even when a numerical or infrastructure gate fails. Source-controlled archives provide durable selected records; ordinary CI artifacts expire.

Failed or limited paths are part of the research record: unqualified STEP, coarse annular/angular errors, finite-end reverse-flow cases, interrupted local refinements, the old OpenFOAM force-object failure, the two timed-out higher-resolution blade-sector attempts, unsupported reduced-model points, the 6.996 polar-header discrepancy and early XFOIL display/font/artifact-upload failures. None is removed by changing a numerical gate. The maintained runtime is a distinct declared execution environment.

The frozen numerical-source checkpoint `fb1016119dad9e6456e353187b603269ffe9165d`
passed all 231 local tests. Its final local campaign completed all eight stages
with 128 assigned closure scenarios, seed 50401, 80 recorded artifacts and
unchanged numerical-source hashes. All five jobs in research-qualification run
`48221707043` passed: Linux and Windows numerical workflows, fused CAD, the
independent annular solver benchmark and Chromium/Firefox interaction checks.
The exact [local receipt](../../results/qualification/fb101611_local/receipt.json)
and [CI receipt](../../results/qualification/fb101611_ci.json) retain the
source revision, commands, logs or step outcomes, artifact identities and hashes.
Later delivery edits add documentation and immutable results; the bundle checks
that the 115 numerical-source hashes still match the completed campaign.
Separate blade-sector and native-force workflows have their own conclusions.
Passing the software or mesh checks does not imply a passing flow solution, and
none establishes physical rotor safety.

For exact commands, output paths, seeds and external-solver dependencies, use [the workflow guide](WORKFLOW.md) and each method document. Physical rotor qualification remains a separate controlled engineering evaluation.

