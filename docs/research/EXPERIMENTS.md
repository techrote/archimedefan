# Experimental method, data reduction and uncertainty

The repository contains no measured fan curve, shaft torque, RPM record, acoustic
calibration or as-built rotor dimensions. All supplied example observations are
labelled **synthetic**. The measurement tools demonstrate a reproducible analysis
workflow; their example differences do not rank the banded concept.

## Define the comparison before collecting data

Use the geometry laboratory's matched blade-span reference to investigate the
effect of the ring. Keep blade shape, count, radial span, pitch, relevant inlet
geometry and housing boundary documented. Removing a ring while changing the
housing bore changes more than one variable. Keep an equal-envelope comparison
as a separate application question, with the change of blade span/flow area
declared. A commercial fan is a useful application benchmark but does not
isolate the ring mechanism if diameter, hub, blade and motor differ.

Specify the comparison target:

| Match | What it can address | What must still be recorded |
|---|---|---|
| RPM and a fixed restriction | Installed-system response | Actual pressure, flow, torque, power and density |
| RPM and flow | Pressure and shaft-power change at that flow | Restriction setting differs and must be tracked |
| Flow and required pressure | Input power needed for the same useful duty | Different RPM may be needed |
| Shaft power and an agreed system | Mechanical-to-fluid comparison | Motor/controller efficiency is separate |
| Electrical power | Whole fan-system energy use | It cannot isolate aerodynamic efficiency |

No automatic affinity-law conversion is applied. Such conversion assumes
similarity and an appropriate operating regime. Do not interpret a single
free-air point as a static-pressure curve, or electrical current as shaft power.

The reducer defaults to matched RPM within a declared 1% numerical tolerance and
an identical restriction label. That tolerance is an analysis setting, not an
instrument specification or an operating recommendation. Callers can instead
require multiple quantities or another explicitly named metric. It returns
no ranked difference when the match fails. For a controlled matched-flow curve comparison, different throttle settings may
be required. Explicitly set require_same_restriction=False and match flow or
pressure as well as any RPM target. The code then retains the different
restriction labels. RPM alone cannot enable this opt-out. Record the common
measurement installation and actual throttle settings in the manifest.

Matching uses point estimates only. The uncertainty of a match and bias from a
remaining difference in RPM, flow or pressure are not propagated. A steep local
curve can make a small tolerated mismatch consequential; use a justified local
response model or tighter measured matching when that effect matters.

## Instrumentation and installation record

A fan performance rig needs independently characterized flow and pressure
measurements and a documented installation. Select the rig and instruments for
the desired uncertainty and loading range after the physical rotor has been
separately qualified. This document does not define a test speed envelope.

| Channel | Meaning in this repository | Evidence to retain |
|---|---|---|
| RPM | Speed magnitude from an independently checked tachometer | Pulses/revolution, timing method, resolution, calibration |
| Static pressure | Signed pressure rise between specified tap planes | Tap positions, zero correction, tubing dynamics and calibration |
| Volume flow | Flow at the documented density/reference plane | Flowmeter/rig calibration, leakage and installation assessment |
| Orifice differential pressure | Positive pressure drop across a calibrated flow element | Geometry, tap arrangement, coefficient/expansibility basis |
| Shaft torque | Torque delivered to the rotor | Torque zero/span calibration and drivetrain losses |
| Voltage and current | Contemporaneous input readings | Electrical boundary, meter calibration and waveform treatment |
| Density | Input air density for the orifice equation | Ambient pressure, temperature, humidity and density calculation |
| Vibration/audio time series | Calibrated physical units or explicit arbitrary units | Sensor mounting, bandwidth, antialiasing, clock and calibration |

For a PWM or appreciably rippled supply, use a synchronized power measurement
or time-resolved mean of \(v(t)i(t)\). Multiplying unrelated average voltage and
current is not generally valid. The current CSV contains settled V/I readings;
it cannot reconstruct an unrecorded electrical waveform.

The input column static_pressure_pa means **static-to-static** pressure rise,
\(p_{s,out}-p_{s,in}\), between the recorded tap planes. This differs from
outlet static minus inlet total pressure, a fan-static observable used in the
[rotating-shroud experiment of Akhtar et al.](https://www.mdpi.com/2504-186X/10/3/27),
section 2.1. Legacy metric keys such as shaft_static_efficiency remain for API
compatibility: they calculate \(Q(p_{s,out}-p_{s,in})/(\tau\omega)\), not a
standardized fan-static efficiency. Do not put a published total-to-static
pressure into this column without a separately documented conversion.

The schema, reduction and comparison preserve observable_contract, which names
the pressure equation and marks standardized fan-pressure/efficiency equivalence
as unestablished. MeasurementConfig.pressure_station_reference and
flow_station_reference record the actual planes and density reference, or the
explicit default not_supplied. Supplying descriptions does not verify them.
The reducer does not infer kinetic-pressure subtraction, pressure recovery,
density conversion or a division of total flow between blade passage and outer
gap. An orifice result is volume flow at the supplied upstream density, whose
mapping to delivered fan flow must be established separately.

Static and total pressure differ by kinetic contributions. Equal duct area does
not remove outlet swirl or nonuniform-velocity effects. One outlet velocity
sample cannot reconstruct total-pressure fluid power. A thrust observation
cannot supply volumetric flow, static pressure or efficiency on its own. The
[independent protocol review](EXPERIMENT_REVIEW.md) gives the control-volume,
mechanism-discrimination and systematic-effect records needed for comparison.

The relevant current standard scopes are [ISO 5801:2017 and its 2025
amendment](https://www.iso.org/standard/56517.html) and
[ANSI/AMCA 210-25 / ASHRAE 51-25](https://www.amca.org/publish/publications-and-standards/amca-standards/amca-%EF%BB%BFstandard-210-07-laboratory-methods-of-testing-fans-for-certified-aerodynamic-performance-rating.html).
Their public summaries identify standardized fan performance testing. This
software and suggested record structure do not establish compliance. Detailed
rig design and conformity assessment require the applicable full standard.

## Flow equation and quantities

Two explicit methods are supported:

- calibrated_volume: the CSV contains a calibrated volume-flow indication.
  Scale and offset corrections and their uncertainties remain explicit.
- orifice: the CSV contains a positive differential pressure and the
  configuration supplies the geometry, density, discharge coefficient and
  expansibility.

The second method evaluates upstream volume flow

\[
Q=\frac{C\epsilon A_o}{\sqrt{1-\beta^4}}
\sqrt{\frac{2\Delta p_o}{\rho}},\qquad
A_o=\pi d^2/4,\quad\beta=d/D.
\]

C and epsilon are supplied inputs; there is no hidden assumption that a
home-built orifice has a particular calibrated coefficient. The default C=0.61
and all default uncertainties are illustrative. The equation alone does not
implement the geometry, tap, Reynolds-number, straight-run, flow-regime or
installation requirements of [ISO 5167-1:2022](https://www.iso.org/standard/79179.html)
or [ISO 5167-2:2022](https://www.iso.org/standard/79180.html). These standards exclude
pulsating flow from their stated scope. Use a characterized measuring system,
not the equation's algebra, to establish the suitability of a flow measurement.

Derived quantities are

\[
P_{\rm air,static}=Q\Delta p_s,\quad
P_{\rm shaft}=\tau\,2\pi n/60,\quad P_{\rm electric}=VI.
\]

The orifice equation returns upstream volume flow at the supplied density. Use
flow and pressure referred to a documented compatible fan measurement boundary;
no mass-to-volume, density-plane, compressibility or standard-volume conversion
is inferred. A flowmeter reporting standard volume needs an explicit conversion
and uncertainty budget before its values enter this physical-volume equation.

Shaft static efficiency is \(P_{\rm air,static}/P_{\rm shaft}\).
Wire-to-air static efficiency is \(P_{\rm air,static}/P_{\rm electric}\).
The latter includes drive losses. Missing torque leaves shaft efficiency
unavailable. Nonpositive denominators produce explicit unavailable values,
not infinity or a manufactured zero efficiency. Negative pressure/flow and
efficiencies above unity trigger interpretation flags rather than being clipped.

The estimate for each group is the mean of the *per-repeat derived quantity*.
In particular mean(VI) is not replaced with mean(V) times mean(I).

## Repeat design and uncertainty model

Each CSV row represents an independent settled repeat, not one sample from a
high-rate acquisition stream. Group rows by specimen and operating point.
Randomize A/B order within independent blocks and use pair_id for genuinely
matched blocks. Recording a long correlated time series does not create that
many independent repetitions. Check settling and stationarity from retained
time records, then retain the raw observations and processing choices.

Type A standard uncertainty of a group mean is the sample standard deviation
of that derived quantity divided by sqrt(number of independent repeats).
For a single repeat it is unknown: the software leaves Type A and combined
uncertainty unavailable.

Type B calibration parameters use corrected = scale * indicated + offset.
Their uncertainties are *standard* uncertainties of the calibration parameters.
They are common to all observations from one calibration session and do not
shrink with repeat count. A full covariance matrix is assembled from explicitly
named correlations and checked for positive semidefiniteness. Invalid matrices
are rejected even when entries have very small or mixed numerical units.

The mean estimator is differentiated with respect to calibration parameters.
With sensitivity vector J and covariance Sigma,

\[
u_B^2=J\Sigma J^T,\qquad u_c^2=u_A^2+u_B^2.
\]

This follows the covariance form in [NIST TN 1297, Appendix
A](https://www.nist.gov/pml/nist-technical-note-1297/nist-tn-1297-appendix-law-propagation-uncertainty).
Type A and Type B describe how components are evaluated, not synonyms for
random and systematic effects; see [NIST
terminology](https://www.nist.gov/pml/nist-technical-note-1297/nist-tn-1297-appendix-d1-terminology).

For B-A, the common-calibration contribution uses
\((J_B-J_A)\Sigma(J_B-J_A)^T\). A common additive offset cancels in the
difference of that same directly measured quantity. It need not cancel in an
efficiency ratio or other derived metric: cancellation requires equal A/B
sensitivities to that parameter. A common scale uncertainty generally does not
cancel either. This is not permission to
declare unrelated instruments or changing zero drift fully correlated.
One report requires a single explicitly identified calibration session.

The output separately records calibration_evidence.status. Default examples
remain illustrative_assumptions; missing references are explicitly identified.
Even supplied references are marked not independently verified. Entering zero
standard uncertainty with an absent calibration reference does not establish
exact physical measurement. Comparison outputs retain specimen/point identities,
the calibration session and evidence status.

Complete matched pair_ids use the variation of paired differences. Disjoint
groups use added group-mean Type A variances under their explicitly stated
independence assumption. When pair IDs overlap only partially, the reducer
retains the observed group-mean contrast and shared Type B contribution but
leaves Type A, combined and expanded uncertainty unavailable. The output records
pair counts and partially_paired_covariance_not_modelled. Neither complete
pairing nor independence describes that input. Use a preregistered complete-pair
analysis or an appropriate partially paired covariance model; do not erase known
pair IDs to make the warning disappear.

The reason is numerical, not just a labelling preference:
\(\operatorname{var}(\bar B-\bar A)=\operatorname{var}(\bar B)+
\operatorname{var}(\bar A)-2\operatorname{cov}(\bar A,\bar B)\).
An exact eight-outcome example with two repeats per group, one negatively
correlated shared pair and two independent unmatched observations has true
contrast variance 1.5; the independent-groups calculation gives 1. With a
positively correlated shared pair the corresponding contrast variance is 0.5.
Thus the fallback is not even consistently conservative. These are invented
unit-variance examples, not measured instrument statistics. The focused
regression and results/independent_review/partial_pairing_example.json preserve
the finite enumeration. The alternative Type B uncertainty obtained by treating
calibrations as independent remains a separate reported comparison.

Expanded intervals use a stated coverage factor, default k=2, without claiming
a 95% confidence level. [NIST's reporting
guidance](https://www.nist.gov/pml/nist-technical-note-1297/nist-tn-1297-7-reporting-uncertainty)
requires attention to the distribution and coverage interpretation. Near-zero
orifice pressure, denominator singularities and large uncertainty can invalidate
first-order propagation. The code rejects zero orifice pressure in uncertainty
reduction and flags proximity to the pressure uncertainty scale. Unmodelled
installation bias and prototype variability are not included.

Efficiency ratios are also flagged when their denominator power is within five
stated standard uncertainties of zero. This heuristic identifies an unreliable
linearization, not a physical operating limit. Such a flag is retained in group
comparisons. It does not make the other ratios physically validated. The
orifice-flow Type B calculation has an independent analytical sensitivity check
for pressure, density, coefficient, expansibility and both diameters.

## CSV, API and reproducibility

The blank header template is configs/measurement_template.csv. Required text
fields are record_id, data_kind, specimen_id, point_id, restriction_id and
calibration_session. data_kind must be synthetic or measured; mixed data kinds
are rejected. pair_id is optional. Each record_id is unique. Sensor column names
carry units. No automatic conversion from ambiguous units is attempted.

The required numerical fields are rpm, static_pressure_pa, voltage_v,
current_a, and the selected flow-method column. torque_nm is optional.
One group must have one restriction label, one specimen and one point.
Unknown columns, nonfinite values, missing required channels, duplicate record
IDs, repeated pair IDs within a group and unrelated calibration sessions fail
explicitly. All JSON is serialized without NaN or Infinity.

Python API:

~~~python
from archimedefan.measurements import (
    MeasurementConfig, parse_measurements_csv, reduce_measurements,
    compare_measurement_groups, synthetic_csv_text, measurement_demo,
)
rows = parse_measurements_csv(synthetic_csv_text())
report = reduce_measurements(rows, MeasurementConfig())
comparison = compare_measurement_groups(report, 0, 3, matching={"rpm": 0.01})
measurement_demo("results/measurements")
~~~

The browser can use synthetic_csv_text() and demo_rows() without temporary files.
MeasurementConfig accepts its JSON-serialized nested calibration dictionaries.
The run-manifest template records provenance beyond the tabular observations:
as-built specimen, CAD/source identity, installation, instrumentation, calibration,
electrical boundary, ambient conditions, repeat/block definition and exclusions.
It is a record aid, not a certification checklist.

The deterministic teaching generator creates 48 synthetic rows, three
hypothetical restrictions, two arbitrarily labelled specimens and eight paired
blocks per point. Its seed is saved. It is deliberately not labelled a
simulation of banded versus conventional fan performance.

The campaign also executes measurement_uncertainty_study: two cases with 65,536
assumed multivariate-normal calibration draws each. The covariance matrices,
correlations, parameter names/means, PCG64 seeds, factorization, first four draws
and a SHA-256 of all little-endian float64 parameter draws are recorded. These
are analyst-assigned Type B distributions, not fitted instrument statistics.
The approach illustrates distribution propagation discussed in [JCGM 101:2008,
Supplement 1](https://www.bipm.org/en/doi/10.59161/jcgm101-2008); no conformance or
physical coverage claim is made.

At the nominal synthetic point, voltage/current scale errors have assigned
correlation +0.6 and pressure/flow scale errors -0.25. First-order efficiency
standard uncertainty was 0.0026967058; the executed sampled dispersion was
0.0026981158, a relative difference of 0.0523%. An eight-batch estimate of Monte
Carlo sampling variation was 0.00000784, so this discrepancy is small compared
with the numerical sampling variation. No sampled denominator was invalid.

The second mathematical case places current near its assumed zero uncertainty
boundary, with a stated correlation between voltage scale and current offset.
10,524 of 65,536 draws (16.06%) had an invalid input-power denominator, and a
further 34.02% had positive power within one stated standard uncertainty of zero.
The first-order ratio is correctly flagged for nonlinear assessment. No
unconditional Monte Carlo standard uncertainty is reported for this case;
quantiles of retained positive-power draws are explicitly conditional.

These fractions describe the chosen mathematical draws only. Normal calibration
approximations have unbounded tails; a finite sampled dispersion does not prove
that an exact ratio moment exists or that those tails represent an instrument.
A physical inference near zero requires a justified measurement model and
input distribution, not rejection of inconvenient draws. This study verifies
behaviour of the reduction method; it does not imply any rotor performance
advantage.

## Spectra and what they do not measure

time_series_spectrum validates increasing, approximately uniform timestamps and
computes a Hann-window Welch power spectral density with 50% overlap and constant
detrending. Its use of density scaling follows the [SciPy Welch
documentation](https://docs.scipy.org/doc/scipy-1.10.1/reference/generated/scipy.signal.welch.html).
The PSD retains the declared units squared per Hz. A physical unit requires a
calibration reference; otherwise the result is in arbitrary units.

An optional fixed-speed order axis divides frequency by RPM/60. This is not
variable-speed order tracking: that requires a tachometer and angle-domain
resampling. No A weighting, dBA, sound power, balance grade or mechanical
acceptance is inferred. A synthetic spectrum demonstrates a known tone and
harmonic plus seeded noise; tests verify recovered frequency, order and energy.

For a physical comparison, preserve sensor position, microphone chain, room,
background, mounting and sampling method. A change in an arbitrary-unit spectrum
can reveal a repeatable change in that measurement chain, but it cannot establish
an absolute acoustic rating or a safe rotor condition.
