# Matching useful flow and model pressure

The question is: **what shaft input does each conditional model require to
produce the same useful flow and the same static-to-static pressure rise?**
This differs from the equal-speed comparison and from fixing shaft input.
Different comparisons answer different questions; they need not produce the
same efficiency difference.

## Defined observable

`pressure_pa` is the reduced model's static-to-static rise across an ideal
constant-open-area blade-passage stream tube, after the declared loss deductions.
Its two stations have equal axial velocity, so there is no axial kinetic-energy
change between them. Added exit swirl is separately present in the power ledger.
This pressure is **not** outlet static pressure minus inlet total pressure.
Physical station areas, recirculation, mixing and pressure recovery are not
specified sufficiently to apply a universal dynamic-pressure correction.

The reported model efficiency is

\[
\eta_{ss}=Q_{\rm useful}\Delta p_{ss}/P_{\rm shaft}.
\]

The legacy JSON key `static_efficiency` remains for compatibility. It does not
establish standardized fan-static efficiency. A measured pressure observable
must be mapped to the same boundaries before comparing it with the model.

## Numerical experiment

`duty_matching.py` uses the same geometry adapter, polar assumptions, loss
closures and supported-domain rules as `aerodynamics.py`. The default experiment
selects useful flows of 0.050, 0.065 and 0.075 m³/s. At each flow, pressure targets
are 0.8, 1.0 and 1.2 times the same-blade free-tip reference's baseline pressure.
Each of six designs then has its own numerical speed solution.

A 65-point speed scan retains supported points and exclusion reasons. Only
adjacent supported points can provide a sign-changing bracket. Brent refinement
checks support at every evaluated state, and the final pressure residual must
pass the declared numerical gate. Multiple detected roots, a failed bracket or
no detected root produce an unavailable result. A finite scan is not an
exhaustive mathematical proof that no tangent or narrow disconnected root exists.

The speed interval is a computational search interval. It is not an allowable
physical operating range. The matched outputs remain conditional on unmeasured
geometry and uncalibrated aerodynamic closures.

The initial executed 54-point duty grid found 54 supported matches. Its largest
absolute pressure residual was 1.44 × 10⁻¹¹ Pa. That small root residual measures
the inversion of the model, not physical pressure accuracy.

At 0.075 m³/s and the reference model pressure of 9.0675196 Pa:

| Proxy | Solved numerical RPM | Shaft input, W | Model efficiency, % |
|---|---:|---:|---:|
| Banded | 1169.396 | 1.480805 | 45.9253 |
| Small splitters | 1186.214 | 1.716131 | 39.6277 |
| Large splitters | 1201.854 | 1.883516 | 36.1061 |
| Same exposed blades and housing | 1200.000 | 1.487351 | 45.7232 |
| Same rotor envelope | 1127.864 | 1.345003 | 50.5622 |
| Same exposed blades and clearance | 1176.848 | 1.367231 | 49.7403 |

The nominal banded-minus-same-blade shaft difference is −0.006546 W, about
−0.440%. This is **not a measured saving or a physical ranking**. The other
controls change span or housing diameter as recorded in the geometry contract.
The closure sensitivity study already demonstrates that the band benefit changes
sign under other stated assumptions. Matching duty does not calibrate the
closures, resolve conventional outer-gap flow allocation, or model a motor.

## Reproduction and checks

For an edited helical family:

```sh
python -m archimedefan duty --geometry configs/geometry-banded.json --flow 0.075 --pressure-factor 1 --out artifacts/same-duty.json
```

The normal campaign writes `duty_matching/matched_duty.json`, a compact CSV and
`figures/matched-duty.svg`. The JSON retains the sampled root search, solved
point, geometry contract and source provenance. The browser's **Match flow and
pressure** button exposes the same calculation and exports its full record.

Tests recover an independently chosen supported speed, verify that equal duty
does not force equal RPM or shaft power, reject multiple detected roots, prevent
interpolation across an unsupported interior state, and reject invalid or
unattainable targets. Separate actual-browser qualification checks the exported
calculation, residuals and observable definition.
