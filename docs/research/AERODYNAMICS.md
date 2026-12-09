# Aerodynamic models, numerical verification and comparative experiments

## Evidence status

The repository supplied no measured pressure-flow curve, RPM trace, shaft torque,
airfoil polar or original rotor CAD. The approximately 160 mm diameter and 60 mm
depth are observations; the remaining geometry and aerodynamic closures are
explicit research proxies. The electrical observations in the original README
cannot determine rotational speed, air power, efficiency, or a structural limit.

The laboratory separates three different activities:

| Activity | What an executed result supports | What it does not support |
|---|---|---|
| Annular finite-volume solver against exact solutions | Correct discretisation, conservation and numerical convergence for the stated base-flow equations | Real rotor-gap leakage, turbulent windage, noise or safety |
| Matched blade-element scenarios | Consequences of chosen geometry, polar and loss assumptions; sensitivity and energy accounting | A validated fan curve or a guaranteed advantage of a band/splitter |
| Controlled physical measurements | Empirical performance within the actual calibrated experiment and uncertainty budget | Unmeasured operating conditions or structural qualification |

An optional independent OpenFOAM benchmark is documented in
[OPENFOAM_BENCHMARK.md](OPENFOAM_BENCHMARK.md). A generated case is not an executed
experiment. Its results are accepted only when the runner records successful
solver execution and comparison against analytic fields.

## What the literature actually supports

Canepa et al. measured leakage around low-speed rotating-shroud fans with
particle-image velocimetry. Their 2021 experiment found loading-dependent
recirculation and separation near the ring. Their 2016 acoustic experiment
showed that reducing the ring/housing gap did not eliminate the related noise.
This is directly relevant to the concept: closing the blade-tip junction does
not close the separate outer ring/housing bypass route.

These results motivate the laboratory's mechanism separation; they do not
supply calibrated coefficients for the present geometry.

- Canepa et al., *Experimental Study of the Leakage Flow in an Axial-Flow Fan at
  Variable Loading*, 2021, [doi:10.3390/ijtpp6040040](https://doi.org/10.3390/ijtpp6040040).
- Canepa et al., *An experimental investigation on the tip leakage noise in
  axial-flow fans with rotating shroud*, 2016,
  [doi:10.1016/j.jsv.2016.04.009](https://doi.org/10.1016/j.jsv.2016.04.009).
- *Experimental identification of rotating instability of an axial fan with
  shrouded rotor*, [doi:10.1177/0957650915595898](https://doi.org/10.1177/0957650915595898):
  suppressing conventional tip vortices did not eliminate the observed rotating
  instability in that experiment.
- NASA/NPARC [verification assessment](https://www.grc.nasa.gov/www/wind/valid/tutorial/verassess.html)
  and [spatial convergence](https://www.grc.nasa.gov/www/wind/valid/tutorial/spatconv.html)
  explain why grid convergence verifies a numerical calculation rather than
  validating an application against reality.
- The University of Texas [Taylor-Couette derivation](https://farside.ph.utexas.edu/teaching/336L/Fluidhtml/node137.html)
  gives the laminar cylindrical velocity and torque solution.
- Lueptow, [Taylor-Couette flow](https://www.scholarpedia.org/article/Taylor-Couette_flow),
  doi:10.4249/scholarpedia.6389, describes the transition from the base solution
  and the effect of axial flow. No universal transition threshold is imported
  into this fan laboratory.

## Conservative annular base-flow solver

The domain is a concentric annulus with inner radius a, outer radius b and axial
length L. Both cylindrical walls have zero axial velocity. Inner and outer
angular speeds are independent; the housing default is stationary.

The assumptions are steady, incompressible, Newtonian, laminar, axisymmetric and
fully developed flow, with zero radial velocity. Let G = delta_p / L. The solved
equations are

    -d(r du_z/dr)/dr = (G/mu) r
    -d(r^3 dOmega/dr)/dr = 0

The axial velocity is

    u_z(r) = G/(4 mu) [a^2-r^2 + (b^2-a^2) log(r/a)/log(b/a)].

The circumferential velocity has the independent closed form

    u_theta(r) = A r + B/r.

The inner torque magnitude for a stationary outer wall is

    T = 4 pi mu L Omega_i a^2 b^2 / (b^2-a^2).

The exact volume-flow expression is evaluated with a cancellation-resistant
series for narrow gaps. It is not approximated by the plane-channel expression.
The plane-channel limit is instead an independent test.

The numerical implementation uses uniform radial nodes, Dirichlet wall values,
conservative face fluxes, and SciPy's banded linear solve. Integrating angular
velocity with r^3 conductance makes torque conservation explicit. The axial
volume quadrature and viscous work use the same control volumes, so the discrete
pressure-work/dissipation balance is independently inspectable.

The campaign executes 8, 16, 32, 64, 128 and 256 radial cells and reports errors
against exact flow and torque as well as observed order. Tests also cover a
wide-gap case, the narrow-gap limit, reverse forcing, rigid-body rotation,
zero forcing and density independence at fixed dynamic viscosity.

The Reynolds numbers and a clearly defined centrifugal parameter
Omega^2 a (b-a)^3 / nu^2 are diagnostics. No transition threshold is asserted.
Finite ends, entrance losses, eccentricity, roughness, Taylor vortices,
turbulence, rotor deformation and housing interaction are absent. A small
numerical error does not reduce those model omissions.

## Geometry matching

The primary CAD family uses the same helical blade surfaces and smooth radial
root collars. The aerodynamic adapter calls the geometry module's radius
derivation and carries the collar law into the actual open cross-sectional
area. This prevents the former band thickness from silently disappearing when
the band is removed.

| Configuration | Blade-tip radius | Housing radius | Relevant clearance | What changes |
|---|---:|---:|---:|---|
| Banded proxy | 78 mm | 81 mm | 1 mm outside 80 mm ring | Continuous rotating band |
| Conventional equal blades | 78 mm | 81 mm | 3 mm free tip | Band removed, original housing retained |
| Conventional equal envelope | 80 mm | 81 mm | 1 mm free tip | Blade span and swept area increase |
| Conventional equal clearance | 78 mm | 79 mm | 1 mm free tip | Housing bore decreases |
| Small/large splitters | 78 mm | 81 mm | 1 mm outside ring | Outer 20%/40% additional blades, solidity and blockage |

The equal-envelope reference has approximately 5.56% more swept annulus area.
No single reference matches swept area, housing, free-tip gap, rotating mass
and all blade geometry at once. Use the full comparison rather than selecting
only the comparator most favourable to the concept.

The separate conventional axial/NACA-type CAD family is a visual/manufacturing
reference. Its chord, section and pitch differ. It is deliberately rejected by
the helical aerodynamic adapter until appropriate section/cascade modelling is
provided. It is not causal evidence for or against the rotating band.

## Blade-element scenario and energy accounting

At radius r, the helical geometry supplies

    beta = atan[L/(r * twist_radians)]
    chord = sqrt[L^2 + (r * twist_radians)^2].

Beta is measured from the circumferential direction. RPM is a magnitude in the
chosen pumping direction; a positive geometric theta(z) twist requires negative
theta rotation for positive-z pumping. Radial sweep is retained in provenance,
but its three-dimensional aerodynamic effect is not resolved.

The geometry adapter preserves this handedness in cad_twist_sign, while
twist_deg and RPM remain magnitudes in the scalar aerodynamic calculation.
Every matching record and evaluated point includes kinematic_convention:
signed CAD twist, the corresponding signed rotation about +z, the modeled +z
flow direction and the fact that power/gap closures use magnitudes. A positive
70-degree CAD twist therefore maps to negative physical rotation about +z;
negative CAD twist maps to positive rotation. A tangent-alignment test checks
both signs. The independently verified positive-Omega Couette benchmark does
not silently define a rotor pumping direction.

The flow input is **delivered volumetric flow**. The model solves a larger gross
flow when a rotating-ring bypass is present. Axial velocity is gross flow
divided by the exact open cross-sectional area. At each radial station, the
relative tangential velocity is U - swirl_exit/2. A bounded root solve enforces
the local angular-momentum balance between blade torque and downstream swirl.

The modeled open area is the **blade-passage annulus**, not the complete housing
flow area. All useful flow is assigned to that annulus with a uniform axial
speed. In the conventional same-blade control, the additional78–81mm free-gap
annulus is about8.39% of the swept annulus and has no separately solved axial
stream tube. Its throughflow distribution, pressure-driven tip leakage and
radial exchange remain unresolved beyond the assumed tip-loss closure. This
is a material possible comparison bias that an exact energy ledger does not
remove. The API reports the unresolved gap area, assumption and warning; it
does not invent a separate tip-leakage volume.

The pressure quantity belongs to an ideal stream tube of constant open area.
It is not automatically equivalent to fan static pressure measured across an
ISO/AMCA installation: inlet/outlet area change, diffuser recovery, plenum
kinetic energy and the measurement reference planes need separate treatment.
More precisely, it is a **static-to-static pressure rise**, with equal axial
speed at the two ideal blade-passage stations and zero inlet swirl. Axial
kinetic-energy change is zero by that assumption. Added outlet swirl kinetic
power is a separate shaft-power ledger term. The model does not subtract inlet
dynamic pressure, so its pressure is not outlet static minus inlet total.
The retained API key `static_efficiency` means model eta_ss = deliveredQ times
this static-to-static rise divided by shaft power. A physical measurement
comparison needs declared stations and channel types; no generic dynamic-head
correction is applied. Every point and matching contract carries this definition.

The assumed section coefficients are

    C_L = lift_slope * incidence
    C_D = profile_cd0 + profile_cd2 * C_L^2.

All coefficients are uncalibrated. The default 12-degree incidence domain is a
declared model domain, not a measured stall angle. Clipping is used internally
only to find the implicit swirl root; a converged station outside that domain
causes the public performance quantities to become null. Shutoff, stalled,
windmilling, reverse-torque and compressible branches are not extrapolated.

The default proxy has high solidity. Isolated-section polar assumptions and
uniform axial velocity omit cascade interference, radial equilibrium,
secondary flow, hub separation, tip-region three-dimensional effects and
unsteady pressure distribution. Those omissions can dominate numerical error.

Before extra losses, the integration enforces

    blade shaft power
      = gross-flow pressure work + downstream swirl kinetic power
        + profile viscous loss.

The conventional free-tip loss is a declared phenomenological fraction

    fraction = 1 - exp[-k_tip * tip_gap / blade_span],

applied to positive core pressure work and separately charged to the loss
ledger. It is not an empirical law established for this rotor. Its scenario
range includes zero; the implementation has no unconditional band benefit.

For the banded case, the outer annular bypass is solved from

    delta_p = R_laminar * Q_bypass + K_entry * rho/2 * (Q_bypass/A_gap)^2.

R_laminar comes from the verified exact annular solution; K_entry and the ring
windage multiplier are unknown closures. Multiplying an exact laminar result
by an assumed correction does not validate a real gap model.

Bypass root bracketing only uses supported internal swirl solutions. The final
mass-balance residual is reported and checked against max(1e-10 m3/s,
1e-7 times gross flow); meeting a root-variable tolerance alone is insufficient
near an ill-conditioned, almost zero-pressure operating point.

Splitters receive their actual extra surface area and blockage. Their lift
effectiveness is independently varied from zero to one while their drag
remains present. There is no splitter-improvement multiplier.

The final public energy ledger is

    total shaft power = delivered static air power + bypass recirculation loss
      + profile loss + swirl kinetic power + tip loss + ring windage.

Electrical power, motor/controller losses, acoustic level and temperature are
not inferred. Static efficiency is a model ratio of delivered pressure-flow
work to model shaft power, not measured fan efficiency.

## Scenario sensitivity and supported comparisons

The campaign uses a recorded NumPy seed and paired closure draws: each design
shares the same lift slope, profile-drag and loss draw. This avoids confusing
unrelated parameter draws with a geometry effect.

The uniform ranges in configs/aerodynamics_scenarios.json are deliberately
selected research scenarios. They are not calibrated distributions, confidence
intervals, credible intervals or exhaustive bounds. The 5th/50th/95th percentiles
summarise only the selected ensemble. The fraction of scenarios in which a
design performs better is not a probability that it will outperform physically.

The public DEFAULT_CLOSURE_RANGES mapping supplies the reproducible defaults.
uncertainty_comparison accepts a closure_ranges mapping with complete or partial
overrides. Only the seven named closures may be varied; bounds must be finite,
strictly increasing and within the documented model's admissible interval.
The output records all resulting ranges, the independent uniform sampling
assumption, shared paired draws, seed and complete configurations. Editing the
ranges changes the scenario weighting. It does not estimate an empirical
distribution.

Every summary reports the number of supported samples. Excluding unsupported
cases conditions the result; a design with many excluded samples must not be
treated as broadly qualified.

Same-RPM, same-delivered-flow curves are the main comparison. The
match_shaft_power function also offers same-flow/same-shaft-power comparisons
only when a unique increasing supported numerical branch is found. Search
bounds are not operating limits. No voltage-matching shortcut is used.

mechanism_tradeoff_map separately varies the conventional tip-loss coefficient
and rotating-ring windage multiplier on a deterministic grid at the same flow
and RPM. Other assumptions stay fixed and are included in its provenance. The
default 17 by 20 grid covers k_tip=0..8 and windage multiplier=1..20. A bounded
root solve traces conditional equal efficiency where a supported zero lies
inside those ranges. The map has no scenario weights and no probability
interpretation. It shows which assumed loss combinations reverse a comparison;
it does not measure a physical break-even threshold.

## Reproduction and outputs

From a configured repository environment:

    python -m unittest discover -s tests -p "test_annular_gap.py" -v
    python -m unittest discover -s tests -p "test_aerodynamics.py" -v

To execute the aerodynamic campaign without depending on the user interface:

    python -c "from archimedefan.aerodynamics import run_aero_campaign; run_aero_campaign('results/aerodynamics', samples=128, seed=50401)"

The output includes exact/numerical gap convergence, 36 gap sensitivity cases,
294 matched curve samples, per-point support status, paired closure draws, raw
scenario rows and summary JSON. Counts are computed from execution, not a
prewritten pass claim. JSON refuses NaN and Infinity.

The next empirical step is a calibrated pressure-flow/shaft-power experiment
with the actual geometry, replicated matched comparisons and an independent
physical rotor qualification. Higher-fidelity CFD should first establish mesh
quality, wall resolution, gap/entry geometry, turbulence and rotating-interface
choices, numerical convergence and comparison with those measurements. A
coarse three-dimensional picture alone would not answer those questions.

## Executed grid with matched shaft input

run_aero_campaign also executes matched_power_comparison: three useful-flow
levels (0.050, 0.065 and 0.075 m3/s), three shaft-power factors (0.8, 1.0 and
1.2 of the equal-blades reference at its documented baseline speed), and six
designs. The resulting 54 attempted matches are saved in
matched_power_scenarios.json and matched_power_scenarios.csv.

Useful flow and shaft input are held equal within each comparison. RPM is
solved separately for every design and is explicitly reported; RPM is **not**
also matched. Unsupported reference states and missing/nonunique model roots
remain unavailable. The archived grid records actual match counts, power
residuals, full model configurations, target-selection basis and matching
geometry contracts.

These are conditional model duty comparisons. A solved speed is neither an
operating recommendation nor a structurally qualified value. The equal-speed
curves and the equal-shaft-power duty grid answer different model questions.
