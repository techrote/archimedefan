# Evidence, claims and model limits

**Experimental / Draft / HOLD.** The starting repository contains a reported
160 mm × 60 mm prototype and qualitative observations. It has no prototype CAD,
rotational speed record, calibrated fan curves, torque, sound-power data,
material coupons or measured housing-clearance map. Supplied CAD is an editable
proxy. Electrical input observations are retained in the historical notes; they
do not determine shaft power or speed.

## Evidence categories

| Category | What it establishes | What it does not establish |
|---|---|---|
| Reported observation | A statement preserved from the original notes | Independently reproduced or calibrated evidence |
| Geometric consequence | A property of the model's joined surfaces and boundaries | An aerodynamic benefit |
| Verified numerical solution | A discretized equation converges to an independent solution | That the equation describes the prototype |
| Scenario sensitivity | Dependence on explicit assumed coefficients | Physical confidence intervals or probabilities of success |
| Synthetic measurement | A processing and uncertainty demonstration | A physical experiment |
| External experiment | A mechanism measured on another test article | A transferable numerical gain for this fan |
| Unresolved claim | Missing evidence or insufficient model fidelity | A claim proved false |

NASA's verification/validation guidance [R4,R5] motivates these distinctions.
A small linear residual is not a mesh study. Agreement with an exact annulus
solution does not validate a complete fan or a manufactured rotor.

## Assessment of the principal hypotheses

| Claim | Assessment | Evidence needed |
|---|---|---|
| The band removes the ordinary free blade-tip clearance | Geometric consequence if joints are continuous and intact | Manufactured geometry and joint inspection |
| All leakage or tip-region unsteadiness disappears | Unsupported. The outer housing gap remains; related ring fans show reingestion and separation [R1,R2] | Actual housing/ring-end flow and validated unsteady analysis |
| The band improves pressure or efficiency | Plausible in some conditions, unresolved here | Complete matched pressure-flow curves and shaft-power measurements |
| The band always reduces noise | Unsupported; rotating-ring leakage can itself produce substantial noise [R1,R2] | Calibrated matched-duty acoustic tests and background characterization |
| Removing free-tip leakage eliminates rotating instability | Not a universal result; a shrouded-rotor experiment retained instability signatures [R3] | Unsteady pressure and azimuthal/order measurements |
| Short splitters improve restricted flow | Testable hypothesis; guidance competes with drag, blockage, incidence and separation | Baseline/small/large splitter comparisons with other geometry held fixed |
| Larger splitters must be better | Unsupported | Resolved passage behaviour and measured curves |
| Smaller outer clearance always improves the device | Unsupported; ideal leakage/shear tradeoff and real unsteady/mechanical effects remain | Gap geometry, leakage and torque characterization |
| Larger flow area lowers mean axial velocity at the same flow | Follows from continuity; noise/power benefits are not automatic | Matched useful flow and pressure, separating motor/control losses |
| The band changes the structural load path | Geometric consequence; net stresses and dynamics remain unresolved | Full rotor model with measured material/process behaviour |
| Motor airflow or an attachment air gap establishes thermal protection | Not assessed: the supplied proxy contains no motor thermal model or measured temperatures | Loss map, motor/attachment temperatures and actual flow/contact paths |
| Smooth running proves structural safety | Unsupported | Separate controlled engineering evaluation |
| Fibre-filled filament is automatically safer | Unsupported | Process-specific strength, toughness, fatigue, creep and joint evidence |

## Comparative controls

There is no single comparison that keeps every property identical when the
rotating band is removed. The laboratory makes the differences visible:

- **Same exposed blades and housing:** remove the band, preserve the main blade
  surfaces, hub and stationary bore. The free-tip gap includes the removed band
  thickness. This tests a particular geometric change, not a universal optimum.
- **Same outer envelope:** extend conventional free-tip blades to the original
  band outer radius. Swept area and span change; this is a device-level control.
- **Same exposed blades and clearance:** shrink the stationary bore after band
  removal. The stationary boundary changes; that change must remain in the record.
- **Small and large splitters:** keep the main blades, hub, band and housing fixed.
- **Separate conventional axial reference:** a moderate-solidity CAD example
  provides context. It has different blade section/loading and must not be used
  to attribute an isolated effect to the ring.

The matched free-tip controls retain the broad helical proxy; they are not
optimized commercial fans. State whether each comparison fixes speed, useful
flow, pressure, shaft power, electrical power or acoustic output. Constant voltage
does not hold those quantities constant.

## What the numerical experiments mean

The fan screen uses radial blade elements and explicitly assumed polar/loss
closures. It does not resolve the rotor flow. Conservation and limiting-case
checks are necessary, but they do not validate the closures for broad helical
passages. Unsupported incidence/flow states are marked, not extrapolated into
apparently complete fan curves. Ensembles of closure assumptions are conditional
scenario sensitivities, not physical confidence intervals.

The pressure observable also matters: the reduced model predicts static-to-static
rise across equal-open-area passage stations, not outlet static minus inlet total
pressure. Its reported efficiency is based on that model pressure. Measured tap
locations, pressure type, useful-flow boundary and recovery must be compatible
before comparing values. No generic dynamic-head correction is silently applied.

Blade-passage section area and total housing opening are separate geometry
outputs. Removing the band exposes additional area outside the blade tips. The
free-tip reduced model does not solve a separate forward/backward stream tube in
that area; its assumed tip-loss closure cannot establish the actual flow split.
This is a possible comparison bias beyond the sampled coefficient uncertainty.
See [same-duty matching](DUTY_MATCHING.md) for the additional fixed-flow/fixed-model-
pressure comparison and its root-domain limitations.

The annular-gap calculation solves fully developed concentric laminar flow, with
annular Poiseuille and circular Couette references [R6]. It quantifies numerical
error, base-flow leakage and shear. It excludes finite-end separation, entrance
effects, roughness, eccentricity, turbulence, centrifugal instability and
interaction with the blades. The base-flow equations can be solved accurately
even where that physical state would be unstable.

The structural calculation is an isotropic elastic annulus. Plane stress and
plane strain expose boundary-condition sensitivity; neither is the complete
printed rotor and neither is claimed as a conservative bound. Blade-root loads,
ring junctions, retention, print anisotropy, defects, creep, fatigue, fracture and
containment are absent. Energy and unbalance are load measures, not acceptance
criteria. No strength allowables or allowable speed are derived.

A synthetic dataset is supplied to exercise calibration, repeat statistics,
covariance and derived quantities. It is labelled synthetic in the data and
reports. A repeated sample does not remove shared calibration error [R7].

## Next level of aerodynamic fidelity

Start from measured rotor and housing CAD, including ring ends, overlap, inlet
shape, supports, surface condition and clearances. A three-dimensional
rotating-frame incompressible calculation can screen mean trends if it has
mesh/conservation studies, separate pressure and viscous torque, and validation
against pressure-flow data. It does not resolve blade-passing interaction,
leakage reingestion, rotating instability or sound. Sliding-mesh unsteady and
acoustic work are additional levels justified by specific questions and data.

Two additional primary studies sharpen the next questions. Akhtar et al. (2025)
[R11] changed blade count while matching useful flow and pressure; leakage
patterns and spectral features still changed, with a nonmonotonic spectral
response. Their blades, gap and operating conditions differ from this proxy;
this is evidence against a universal "more solidity is quieter" rule, not
validation of these splitters.

Neshat et al. (2026) [R12] compared a coupled steady-flow/structural geometry
calculation and subsequent unsteady flow with measurements on a different
rotating-ring fan. The study distinguishes changed gap geometry and leakage
patterns from bulk leakage rate, and identifies periodic and nonperiodic
components. It used a 20-million-cell unsteady flow grid and reported a limited
five-revolution record. Its results motivate measured end geometry and explicit
statistical convergence; they supply no transferable gain or safety qualification
for this printed concept. The present annulus model has no corresponding axial
blade/ring deformation.

An optional independent OpenFOAM annular benchmark is a solver cross-check of a
simple model, not a full fan simulation. Its result is only described as executed
when its workflow has actually completed. No full-rotor CFD result is claimed.

Physical rotor qualification is a separate controlled engineering programme.
The numerical speed fields are hypothetical inputs. Instrumentation planning
does not authorize an unverified physical operating point.

## Primary sources

Accessed 8–9 December 2026. Quantitative improvements from other fans have not been
imported as calibrated coefficients for this prototype.

- **R1** Canepa, Cattanei, Moradi, Nilberto (2021), *Experimental Study of the
  Leakage Flow in an Axial-Flow Fan at Variable Loading*, IJTPP 6(4),40.
  <https://doi.org/10.3390/ijtpp6040040>. Loading-dependent ring leakage observed
  using PIV.
- **R2** Canepa et al. (2016), *An experimental investigation on the tip leakage
  noise in axial-flow fans with rotating shroud*.
  <https://doi.org/10.1016/j.jsv.2016.04.009>. Published abstract and indexed excerpt
  consulted; full article not retrieved in this mission.
- **R3** Pardowitz, Moreau, Tapken, Enghardt (2015), *Experimental identification
  of rotating instability of an axial fan with shrouded rotor*.
  <https://doi.org/10.1177/0957650915595898>. Published abstract consulted.
- **R4** NASA NPARC, *Examining Spatial (Grid) Convergence*.
  <https://www.grc.nasa.gov/www/wind/valid/tutorial/spatconv.html>.
- **R5** NASA NPARC, *Validation Assessment*.
  <https://www.grc.nasa.gov/www/wind/valid/tutorial/valassess.html>.
- **R6** Richard Fitzpatrick, University of Texas at Austin, *Taylor-Couette Flow*.
  <https://farside.ph.utexas.edu/teaching/336L/Fluidhtml/node137.html>.
- **R7** NIST Technical Note1297, Appendix A, *Law of Propagation of Uncertainty*.
  <https://www.nist.gov/pml/nist-technical-note-1297/nist-tn-1297-appendix-law-propagation-uncertainty>.
- **R8** ISO5801:2017 and Amendment1:2025, official catalogue scope/version.
  <https://www.iso.org/standard/56517.html> and
  <https://www.iso.org/standard/88365.html>.
- **R9** ANSI/AMCA210-25 / ASHRAE51-25, publisher scope, *Laboratory Methods of
  Testing Fans for Certified Aerodynamic Performance Rating*.
  <https://www.amca.org/publish/publications-and-standards/amca-standards/amca-%EF%BB%BFstandard-210-07-laboratory-methods-of-testing-fans-for-certified-aerodynamic-performance-rating.html>.

R8/R9 identify relevant measurement frameworks. The complete normative procedures
have not been implemented or audited, and no standards conformance is claimed.
The original design rationale is preserved as historical reasoning, not approved
manufacturing or operating instructions.

- **R10** Canepa, Cattanei, Mazzocut Zecchin (2019), *Leakage Noise and Related
  Flow Pattern in a Low-Speed Axial Fan with Rotating Shroud*.
  <https://doi.org/10.3390/ijtpp4030017>. Primary acoustic/PIV study; no acoustic
  amplitudes are transferred to this concept.
- **R11** Akhtar et al. (2025), *Effect of Solidity on the Leakage Flow and Related
  Noise in Axial-Flow Fans with Rotating Shroud Operating at Fixed Performance*.
  <https://doi.org/10.3390/ijtpp10030027>.
- **R12** Neshat, Canepa, Cattanei (2026), *CFD Study of the Leakage Flow in a
  Low-Speed Axial Fan with Rotating Shroud*.
  <https://doi.org/10.3390/ijtpp11030038>.
