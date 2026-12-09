# Experimental identifiability and prospective design

This laboratory can plan a conditional comparison; it cannot authorize a rotor
trial. Physical setpoints remain unspecified until the rotor, drive, enclosure
and rig have undergone a separate controlled engineering evaluation. All
numerical observations, covariance matrices and distributions below are
illustrative assumptions. They are not measurements of the existing fan.

## What pressure, flow and shaft torque can identify

Pressure, delivered volume flow, shaft torque and RPM determine a
static-to-static air-power ratio at a documented measurement boundary. Here
\(\Delta p_s=p_{s,out}-p_{s,in}\), not outlet static minus inlet total pressure;
the legacy static-efficiency labels do not establish a standardized fan-static
metric. The planner and generated preregistration explicitly record this
pressure basis. The equations are:

\[
P_s=Q\Delta p_s,\qquad P_{shaft}=\tau\omega,\qquad
\eta_s=\frac{Q\Delta p_s}{\tau\omega}.
\]

These quantities establish a net performance contrast. They do not uniquely
identify the flow mechanism responsible for that contrast. Electrical input
cannot substitute for shaft torque when separating aerodynamic changes from
motor/controller changes. Static and total pressure remain distinct; outlet
kinetic energy is not determined by a single static-pressure reading. The
[measurement method](EXPERIMENTS.md) defines calibration, pressure boundaries,
flow equations, pairing and reduction in detail.

| Registered comparison | Primary observations | What the contrast addresses | What remains confounded |
|---|---|---|---|
| Same RPM and delivered flow | Pressure and shaft torque; actual RPM and flow retained | Pressure and shaft-power changes at that duty | Leakage, section loading, profile losses, windage and outlet kinetic energy |
| Same shaft power and delivered flow | Pressure; torque and RPM separately retained | Static air-power/efficiency difference for equal mechanical input | Different RPM changes every speed-dependent mechanism; equal input does not isolate windage |
| Same RPM and restriction setting | Pressure, flow and shaft torque | Installed-system operating-point change | The two rotors generally operate at different delivered flows |
| Same useful flow and required pressure | Required shaft power and RPM | Mechanical input needed for the same useful duty | Loading, speed and loss distribution can all change |

Use the equal-blades, declared-common-housing reference for the primary ring
contrast. Equal-envelope and equal-clearance references answer different
questions and should retain their own comparison identifiers. A change in hub,
blade span, motor or inlet boundary must not be attributed solely to the ring.

At matched delivered flow, define the measured static residual contrast

\[
\Delta R=\Delta P_{shaft}-Q\,\Delta(\Delta p_s).
\]

This residual includes changes in exit kinetic-energy flux and all power terms
outside useful static air power. It is not a direct measurement of windage.
For example, a positive pressure change with a still larger shaft-power change
could result from more useful loading accompanied by more losses. A negative
residual could be caused by reduced leakage, reduced profile loss, changed swirl
or a different installation interaction. A sufficiently resolved total-pressure
or velocity traverse supplies additional information about the kinetic term.

Even in a two-term idealization,

\[
\Delta R=W-L,
\]

one measured number cannot separately recover added windage W and avoided
leakage-related loss L. Any pair (W+c,L+c) predicts the same residual. More
precise repetitions of that one condition cannot remove this non-identifiability.

Useful independent observations include a calibrated gap-flow or reingestion
measurement, a velocity-field measurement resolving the relevant recirculation,
and a separately characterized ring/housing torque control under comparable
axial flow. A ring-only torque control changes the flow and therefore requires
an explicit transfer model; it is not automatically the windage of the complete
rotor. Drive and bearing tare also require a defined shaft-power boundary and
their own uncertainty. These controls should be chosen for the mechanism claim,
not merely added as more channels.

## Why a speed sweep can fail to separate mechanisms

The executed design-matrix example deliberately assumes two normalized power
contributions:

\[
\Delta R_i=\theta_W s_i^3-\theta_L h_i^{3/2},
\qquad s_i=\omega_i/\omega_0,\quad h_i=\Delta p_i/\Delta p_0.
\]

The cubic speed basis is an assumed turbulent-like windage dependence. The
pressure basis is what an assumed orifice-like leakage flow proportional to
the square root of pressure would imply for pressure times leakage flow. Neither
closure has been established for this fan. Their role here is to test an
identifiability argument, not to fit a physical loss model.

In particular, this cubic windage law is **not** the laboratory's laminar
Couette annulus screen. At fixed geometry and viscosity, that model has torque
proportional to angular speed and windage power proportional to its square.
Pure laminar Poiseuille leakage instead has flow proportional to pressure
difference and leakage power proportional to its square. The added finite-entry
cases, the reduced fan's mixed resistance closure and a real rotor need their
own model assessment; no one power law is assumed to cover all of them.

Along an affinity-like path h=s², both columns become proportional to s³.
The matrix has rank one. It identifies only a combination of amplitudes, however
many repetitions or speed points are collected on that path. The software
returns the null-space direction and leaves the two-parameter covariance
unavailable; it does not present a pseudoinverse as a unique physical estimate.

The executed examples give:

| Invented dimensionless design | Matrix rank | Condition number | Interpretation within the chosen two-term model |
|---|---:|---:|---|
| Affinity-like speed sweep | 1 | Unavailable because singular | Windage and avoided-leakage amplitudes cannot be separated |
| Fixed-speed pressure/throttle variation | 2 | 3.612 | The selected basis columns are distinguishable |
| Speed sweep plus independently calibrated mechanism channels | 2 | 4.274 | Additional information removes the mathematical degeneracy |
| Pure-laminar two-term counterexample, columns s² and −s⁴ | 2 | 8.070 | The same chosen speed levels are full rank for these different assumed mechanisms |

The last row is an executed counterexample to a universal claim about speed
sweeps. Along h=s², ideal laminar Couette windage and Poiseuille leakage-power
terms scale as s² and s⁴, respectively, so their columns need not coincide.
The resulting parameter-error correlation is still 0.9661 under the example's
independent unit-noise assumption. Full rank does not guarantee precise
parameter separation. This two-term reference is not a fit to the fan model
or physical measurements.

These are not attainable fan setpoints. Full rank is necessary for this linear
fit, but it does not establish that the assumed loss decomposition is correct.
Changing throttle can also change windage, blade loading, swirl and separation.
Adding nuisance terms may restore non-identifiability. Inspect residuals and
out-of-sample conditions, retain alternative closures, and make the unresolved
mechanism uncertainty visible.

## Preregister the comparison and sweep

The generated preregistration_template.json is an analysis commitment template,
not a completed physical test plan. It contains no physical operating setpoints.
Complete these choices before inspecting the comparison outcomes:

- Name one primary geometry pair and primary duty cell. Record the as-built
  specimen identities, common boundaries and changes between references.
- Select the useful efficiency difference that would matter for the application.
  Record it in fractions and percentage points; 0.01 is one percentage point.
- Declare whether the primary estimand is at matched RPM/flow or matched shaft
  power/flow. Register actual matching tolerances and quantify local response
  bias from the tolerated mismatch. The planner checks nominal means only.
- Select attainable, separately qualified speed levels and independent throttle
  conditions for secondary mechanism investigation. Retain actual measured
  values; do not replace them by an unverified affinity-law normalization.
- Define independent settled A/B blocks. Balance AB and BA order, randomize their
  sequence and record environmental, installation and calibration-session
  identifiers. Randomizing order cannot remove a persistent installation bias.
- Set the complete-block count from the chosen effect, covariance and calibration
  assumptions. Register missing-pair, instrument-fault, settling and matching
  rules without looking at the A/B effect. Preserve excluded observations and
  reasons. Engineering abort criteria remain a separate prerequisite.
- Allocate the error-rate budget across preregistered primary contrasts. Treat
  other cells as exploratory unless the multiplicity plan explicitly covers
  them. Do not stop or extend collection because an emerging effect is nearly
  significant; a sequential design would need a separate registered analysis.

Blocking controls specified nuisance variation within a block; randomization
addresses order effects under its own assumptions. This distinction follows
the [NIST discussion of randomized block designs](https://www.itl.nist.gov/div898/handbook/pri/section3/pri332.htm).
The natural unit for the primary contrast is the paired block, consistent with
[NIST's paired-observation analysis](https://www.itl.nist.gov/div898/handbook/prc/section3/prc311.htm).
High-rate samples from one settled record are not additional independent blocks.

Repeated runs of one rotor pair address that specimen pair. They do not estimate
variation among printed builds. A claim about a manufacturing process needs
independently built specimens and a hierarchical variance/experimental-unit
model. Neither longer time records nor more swaps of the same two rotors provide
that missing replication.

Failure to detect a difference is not evidence of equivalence. Equivalence needs
preselected bounds and an appropriate separate analysis. Detecting a nonzero
effect also does not establish that its magnitude exceeds the selected minimum
detectable difference: the latter is the effect used to calculate detection
performance in advance.

## The prospective uncertainty and detection calculation

ExperimentDesignConfig supplies nominal reference and candidate observations in
the fixed order [static pressure, volume flow, shaft torque, RPM]. The full 8×8
repeat covariance describes one independent A/B block, including within-rotor
channel correlations and cross-rotor pairing. The selectable covariance builder
uses a common within-rotor correlation matrix and a declared pairing coefficient;
the public config also accepts a different justified full covariance matrix.

The efficiency gradient is evaluated analytically. For the paired contrast
D=ηB−ηA, combine the two gradients into J=[−JA,JB]. Then

\[
\sigma_D^2=J\Sigma_{block}J^T.
\]

A separate 8×8 covariance describes four common calibration gains followed by
four common offsets. Both rotors share each gain/offset within the declared
session. For gains, the contrast sensitivity is JB·xB−JA·xA, component by
component; for offsets it is JB−JA. This preserves partial common-mode
cancellation rather than treating the two calibrations as independent. A
separate differential standard uncertainty represents any additional justified
non-averaging contrast component. Its default is an assumption, not measured
installation bias. The covariance convention follows the
[NIST law of propagation of uncertainty](https://www.nist.gov/pml/nist-technical-note-1297/nist-tn-1297-appendix-law-propagation-uncertainty).

With assigned non-averaging uncertainty uB, the prospective standard uncertainty
after N independent blocks is

\[
u_N=\sqrt{\sigma_D^2/N+u_B^2}.
\]

The main calculation assumes all covariance parameters are known and uses a
mean-zero Gaussian distribution for the repeat-mean error and for the assigned
non-averaging error. For a two-sided decision threshold c=z(1−α*/2)uN and a
specified alternative effect δ, its rejection probability is

\[
\pi_N(\delta)=1-\Phi\!\left(z_{1-\alpha^*/2}-\delta/u_N\right)
 +\Phi\!\left(-z_{1-\alpha^*/2}-\delta/u_N\right).
\]

Here α*=α/m is the Bonferroni allocation for m registered primary contrasts.
An integer search finds the first N meeting the selected target. It separately
reports the limiting value obtained by replacing uN with uB. If that limit is
below the target, it returns no attainable count. If the limit exceeds the
target but the search bound is too small, it reports that different condition.

With zero non-averaging uncertainty, this is the known-variance normal planning
problem. [NIST's sample-size discussion](https://www.itl.nist.gov/div898/handbook/prc/section2/prc222.htm)
emphasizes that the effect, error-rate choices and variance assumption must be
supplied; there is no universal count. This implementation evaluates both tails
rather than relying only on the usual normal sample-size approximation.

**With a nonzero Type B floor, the calculation is marginal design assurance
under assigned error distributions. It is not frequentist conditional power
for an arbitrary fixed unknown calibration bias.** A mean-zero calibration
assumption is not a demonstrated bound on bias. The stated false-positive
probability holds in the hypothetical model in which those errors follow the
assigned distributions across campaigns; it need not hold conditional on one
fixed bias. Changing the target effect holds the supplied local uncertainty
model fixed. If the nominal observations or calibration sensitivities would
change materially, update them too.

The code also computes a separate repeat-only paired-t comparison using the
noncentral t distribution, with N−1 degrees of freedom and noncentrality
δ√N/σD. This accounts for estimating repeat variance from Gaussian independent
paired differences, but deliberately excludes the Type B floor. A mixture of
sample variance and calibration error is not silently assigned an exact t
distribution. The implementation uses
[SciPy's documented noncentral-t distribution](https://docs.scipy.org/doc/scipy-1.17.0/reference/generated/scipy.stats.nct.html)
and is independently checked by integrating over the defining normal and
chi-square variables.

Ratio denominators within five marginal standard uncertainties of zero are
refused for this first-order planner. That is a numerical-model suitability
screen, not an operating rule. The separate nonlinear measurement study shows
why denominators near zero require an explicit distribution model.

## Executed design study

The example nominal efficiencies are 0.40 and 0.41. The assigned paired-repeat
standard deviation is 0.01621287. Shared calibration contributes 0.00014457 to
the contrast, and an additional assigned differential uncertainty of 0.002
produces a total non-averaging floor of 0.00200522. With one primary contrast,
two-sided α=0.05 and target assurance 0.8, the calculation first reaches the
target at 31 independent paired blocks. This is an illustrative calculation,
not a recommended physical count. The separate repeat-only t calculation gives
23 blocks because it answers a different question that omits the Type B floor.

The executed 27-scenario study varies the detectable difference, pairing
correlation and differential floor. At pairing correlation 0.6:

| Selected difference | Additional differential standard uncertainty | Calculated blocks | Limiting assurance |
|---:|---:|---:|---:|
| 0.5 percentage points | 0 | 82 | Approximately 1 |
| 0.5 percentage points | 0.2 percentage points | Unreachable | 0.7049 |
| 1 percentage point | 0 | 21 | Approximately 1 |
| 1 percentage point | 0.2 percentage points | 31 | 0.9988 |
| 1 percentage point | 0.6 percentage points | Unreachable | 0.3846 |
| 2 percentage points | 0 | 6 | Approximately 1 |
| 2 percentage points | 0.2 percentage points | 6 | Approximately 1 |
| 2 percentage points | 0.6 percentage points | 18 | 0.9146 |

The common-calibration component remains present even in rows where the
additional floor is zero. Nominal candidate pressure is adjusted in this sweep
so each chosen contrast matches the selected difference while the other nominal
channels are held fixed. This is a mathematical scenario construction, not a
prediction that a rotor will produce that pressure.

Eight independent scalar Monte Carlo checks, each with 65,536 draws, verify the
Gaussian rejection probability for null and alternative effects at selected
block counts. The largest observed discrepancy from the analytical value is
2.80 binomial Monte Carlo standard errors. Seeds, draw hashes, counts and
analytical/simulated probabilities are retained. These checks verify probability
arithmetic; they do not validate actual noise distributions or physical effects.

## Pilot variance uncertainty changes the answer

A small pilot does not supply an exact repeat variance. The study uses the
[normal-model chi-square interval for standard deviation](https://www.itl.nist.gov/div898/handbook/prc/section2/prc231.htm)
to illustrate this additional uncertainty. Holding the example pilot SD at
0.01621287 and using a 90% interval under independent Gaussian differences:

| Illustrative pilot pairs | SD interval | Required counts at the two SD bounds |
|---:|---:|---:|
| 8 | 0.01144–0.02914 | 16–98 |
| 16 | 0.01256–0.02330 | 19–63 |
| 32 | 0.01346–0.02056 | 21–49 |

These pilot counts are examples, not recommended sample sizes. The intervals
do not include calibration, unmodelled installation bias or manufacturing
variation. Planning at an upper SD bound is one explicit sensitivity choice;
it is not a guarantee of power after adding other unknown components. A pilot
that selects operating points or effect direction also changes the confirmatory
design and should be kept separate from the registered comparison unless a
valid adaptive procedure was specified in advance.

## API and reproducible outputs

~~~python
from dataclasses import replace
from archimedefan.experimental_design import (
    ExperimentDesignConfig, plan_paired_efficiency_experiment,
    experimental_design_study,
)

config = ExperimentDesignConfig()
plan = plan_paired_efficiency_experiment(config)
alternative = plan_paired_efficiency_experiment(replace(
    config, minimum_detectable_efficiency_difference=0.02,
    target_power=0.9,
))
study = experimental_design_study("results/experimental_design")
~~~

The result retains full input covariances and their channel order, nominal
matching, sensitivity vectors, conditional power/assurance curves, calibration
floor, exact search status and the separate t-model diagnostic. JSON configs
round-trip through ExperimentDesignConfig(**config_dict). Unknown or invalid
covariances and unmatched nominal comparisons are rejected.

Outputs include design_study.json, default_design_config.json,
preregistration_template.json, design_scenarios.csv, power_frontiers.csv and
conditional_design_study.svg. The figure includes its assumption scope and
points to the full JSON record. The numerical record contains no NaN or
Infinity. The tests cover analytical gradients, paired/shared covariance,
Gaussian tails, independent noncentral-t integration, search boundaries,
calibration floors, matching contracts, invalid ratios, matrix rank and
reproducible seeded execution.
