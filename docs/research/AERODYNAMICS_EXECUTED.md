# Executed aerodynamic research checkpoint

**Disposition: experimental / Draft / HOLD. No physical performance ranking or
rotor qualification is established.** The machine-readable
[run manifest](../../results/aerodynamics/run_manifest.json) records execution
time, package versions, model-source hashes and output hashes.

## Executed work

- 33 aerodynamic/annular qualification tests passed, including independent
  analytical limits, conservation, invalid-input rejection, geometry matching,
  conditional-domain refusal and adverse bypass conditioning.
- Six radial resolutions were executed for annular numerical convergence.
- 36 annular base-flow parameter combinations were solved.
- 294 comparative pressure-flow samples were evaluated across six proxy
  designs. Only 124 were inside the declared model domain; other performance
  values remain null.
- 768 paired closure scenarios were executed: 128 shared draws across six
  designs, using seed 50401. The larger-splitter configuration had three
  unsupported samples at the selected delivered flow.
- 54 comparisons at matched useful flow and shaft input were attempted; 51 had
  supported roots. RPM was solved separately for each design and the largest
  shaft-power matching residual was 1.17e-10 W.
- 340 deterministic tip-loss versus ring-windage scenarios were evaluated, all
  supported at the selected flow. A conditional equal-efficiency contour was
  solved separately; it is not an empirical loss threshold.
- Eight independent OpenFOAM annular cases were executed: six radial-grid
  cases and two additional angular-refinement cases. Both finest radial cases
  met the 0.2% bulk profile/flow gate; the coarser cases document convergence.

These counts are numerical research work. There were no physical tests,
measured prototype polars, original rotor CAD, or certified operating values.

## Numerical verification

The conservative annular solver reproduced the analytical Poiseuille/Couette
solutions with second-order convergence. At 256 radial cells, the relative
flow error was 1.5259e-5 (0.001526%) and the relative torque error 1.1775e-9.
The wide-gap test independently exercised curvature terms; the narrow-gap test
recovered the plane-channel asymptote. Zero forcing and equal-speed rigid-body
rotation correctly produced zero dissipation/torque where applicable.

The discrete axial-force, torque-flux and power ledgers closed to numerical
roundoff in the tested cases. This verifies the stated equations; it does not
establish that a real spinning ring remains in their laminar base-flow regime.

Raw data: [convergence CSV](../../results/aerodynamics/gap_convergence.csv),
[convergence JSON](../../results/aerodynamics/gap_convergence.json),
[gap parameter sweep](../../results/aerodynamics/gap_sweep.csv).

## A conditional comparison, not a measured fan curve

The following illustration uses the documented default closures, 1200 rpm as a
numerical speed input and 0.075 m3/s delivered flow. Pressure belongs to the
model's ideal constant-open-area stream tube. It is not automatically the
static pressure reported by an ISO/AMCA fan test installation.

| Proxy configuration | Conditional pressure (Pa) | Conditional shaft power (W) | Conditional static efficiency |
|---|---:|---:|---:|
| Banded | 10.419 | 1.6464 | 47.46% |
| Banded, small splitters | 9.719 | 1.7993 | 40.51% |
| Banded, large splitters | 8.976 | 1.8716 | 35.97% |
| Conventional, equal blades | 9.068 | 1.4874 | 45.72% |
| Conventional, equal envelope | 12.189 | 1.7334 | 52.74% |
| Conventional, equal clearance | 10.056 | 1.4874 | 50.71% |

This table is an example of what the assumptions imply, not a performance
claim. The equal-envelope conventional reference has more swept area; the
equal-clearance reference has a smaller housing bore. The small difference
between the first and fourth rows is especially sensitive to unknown losses.
It cannot support an efficiency claim for the printed prototype.

Reproduce an individual row with evaluate_point(default_designs()[name], .075).
The complete declared-domain curves and null exclusions are retained in
[fan_scenarios.json](../../results/aerodynamics/fan_scenarios.json) and
[fan_scenarios.csv](../../results/aerodynamics/fan_scenarios.csv).

The separate same-flow/same-shaft-power grid makes the matching distinction
concrete. At 0.075 m3/s and model shaft input 1.48735 W, the banded configuration
solved to 1170.63 rpm and 9.121 Pa, while the equal-blades reference solved to
1200.00 rpm and 9.068 Pa. The conditional efficiency difference is about +0.27
percentage points in that equal-power comparison, compared with +1.74 points
at equal speed. Neither small difference is an empirical performance claim.

All target definitions, differing solved speeds, exclusions and power residuals
are retained in
[matched_power_scenarios.json](../../results/aerodynamics/matched_power_scenarios.json)
and [matched_power_scenarios.csv](../../results/aerodynamics/matched_power_scenarios.csv).

## What the closure sweep tells us

At the same selected delivered flow, the banded-minus-equal-blades efficiency
difference ranged across both signs in the selected closure ensemble. Its
5th/50th/95th percentiles were approximately -18.22 / -3.94 / +6.89 percentage
points. These are scenario-set summaries, not confidence limits or estimated
probabilities of physical benefit.

The nominal windage multiplier of 3 lies near the low end of the selected
uniform interval [1,20]. The nominal positive difference and the negative
ensemble median consequently refer to different weightings of uncalibrated
assumptions. Neither provides evidence for or against the physical ring.

The deterministic mechanism map makes that dependence directly inspectable.
With all other coefficients fixed at their nominal values and k_tip=3, the
model's equal-efficiency windage multiplier is about 4.115. Choosing a multiplier
below or above it reverses the conditional ranking. At zero assumed free-tip
penalty, no zero contour exists in the plotted windage interval [1,20]. These
numbers are consequences of the chosen closures, not measured design limits.

The complete 340-node map and supported zero contour are recorded in
[mechanism_tradeoff.json](../../results/aerodynamics/mechanism_tradeoff.json),
[mechanism_tradeoff.csv](../../results/aerodynamics/mechanism_tradeoff.csv) and
[mechanism_zero_contour.csv](../../results/aerodynamics/mechanism_zero_contour.csv).
The public API permits other valid ranges and retains their exact definitions.

The chosen default splitters did not receive an automatic improvement factor.
Their extra area can create lift, blockage and drag; sufficiently ineffective
splitters are an explicit loss. Their poorer result in this scenario set does
not rule out a better geometry, different incidence, realistic cascade effects
or a measured benefit under restriction. It does rule out treating added
splitter area as a free pressure/efficiency improvement inside this model.

The useful conclusion is a measurement priority: the result depends materially
on the unknown blade/cascade polar, conventional tip-loss penalty, rotating-ring
windage and splitter effectiveness. Reducing numerical discretisation error
cannot settle those uncertainties.

Raw paired draws, per-sample exclusions, exact configurations, matching
contracts and summaries are retained in
[closure_sensitivity.json](../../results/aerodynamics/closure_sensitivity.json),
[closure_draws.csv](../../results/aerodynamics/closure_draws.csv), and
[closure_sensitivity.csv](../../results/aerodynamics/closure_sensitivity.csv).

## Independent solver status

The independent Debian OpenFOAM1912 execution records
executed_verification_pass after eight real mesh/solver runs. At 64 radial cells
and a 0.125-degree wedge, the narrow case had axial/swirl/flow relative errors
of 0.03660% / 0.008563% / 0.04862%, and the wider curved case had 0.03479% /
0.009762% / 0.04951%. Actual inlet/outlet phi balances closed below 6e-15.

An angular-refinement study distinguished polygonal-wall error from radial
discretisation error. The 0.5-degree narrow case reached a profile-error floor
and did not meet the finest-grid gate; reducing the angle resolved that
limitation. The raw failed attempt remains available alongside the passed run.

The distribution's postprocessing SHA1-stream failure is recorded explicitly.
Actual polyMesh volume centroids were independently reconstructed from signed
tetrahedral integrals, with geometry checks, while the solved U/p/phi fields
were retained unchanged. This verifies a laminar base-flow problem, not a
blade-resolved rotor, finite entrance, instability or physical fan model.

The [execution receipt](../../results/openfoam/execution_receipt.json),
[numerical summary](../../results/openfoam/openfoam_verification.json) and
[complete raw archive](../../results/openfoam/annular_base_flow_evidence.zip)
retain the solver version, source/configuration hashes, actual fields, logs
and reduction method. Earlier CI setup failures are documented in the protocol;
they are not counted as successful fluid solutions.

See [model derivations and limitations](AERODYNAMICS.md) and the
[OpenFOAM benchmark protocol](OPENFOAM_BENCHMARK.md).
