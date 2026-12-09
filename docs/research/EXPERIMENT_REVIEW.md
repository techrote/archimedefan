# Independent scientific and experimental-method review

This review concerns the integrated source at
f0df28042cd266ec1321b5be26680ebd10962e1f and the separate geometric-area
definitions introduced in fd318773e5eca2e34f5c4e941122dd26e37d4fac. It supplies
interpretation checks and improvements to the research protocol. It does not
authorize physical rotor operation or supply a test-speed envelope.

## Findings and disposition

| Question | Review finding | Required interpretation |
|---|---|---|
| Are pressures commensurate? | The measurement column and reduced blade model use static-to-static pressure. External tap-plane, recovery and flow-reference mappings are absent. | Preserve explicit pressure-observable metadata. Do not equate these outputs with a published or standardized fan-static curve. |
| Does more open area establish more useful flow? | Geometry now separates blade-passage and outer-gap areas. Neither area determines the signed flow through it. | State which area and which flow quantity appear in a velocity or power calculation. |
| Does a net efficiency difference identify the ring mechanism? | Aggregate pressure, flow and shaft torque constrain a net contrast, not a unique leakage/windage decomposition. | Add independent mechanism observations or leave the mechanism unresolved. |
| Does the uncertainty calculation cover unknown bias? | Shared calibration covariance is propagated; missing installation, reference-plane and model effects are not thereby quantified. | Report the stated budget, unquantified effects and distribution assumptions separately. |
| Can an ideal ring calculation establish running clearance or safety? | The annulus excludes blades, supports, axial displacement, load-dependent gap geometry and material failure. | Use it to verify the mathematical calculation and scaling only. |

The pressure clarification is implemented in measurement schema, reduction,
comparison, experimental-design and preregistration metadata. Numerical
measurement equations are unchanged. The area distinction is geometric;
the ring-bypass and free-tip loss descriptions remain separate modelling
assumptions. Nothing in this review converts a conditional scenario into a
measured fan result.

## Pressure stations and energy boundary

For the supplied measurement reducer, define

\[
\Delta p_{ss}=p_{s,out}-p_{s,in},\qquad
\eta_{ss}=\frac{Q\Delta p_{ss}}{\tau\omega}.
\]

The historical API names contain static_efficiency, but their meaning is this
static-to-static ratio. Outlet static minus inlet total pressure is a different
observable. Akhtar et al. explicitly discuss that distinction when comparing
cascade reasoning with their measured fan curves
([2025 study, section 2.1](https://www.mdpi.com/2504-186X/10/3/27)).
Do not correct by \(\rho(Q/A)^2/2\) until the inlet station, reference area,
velocity distribution and appropriate pressure definition have been established.
The software performs no such correction.

For a stationary incompressible control surface, the mechanical-energy flux
contains

\[
\int_A \left(p+\tfrac12\rho|\mathbf u|^2\right)
          \mathbf u\cdot\mathbf n\,dA.
\]

This is a control-surface flux, not a complete energy balance: wall/stress work,
shaft work and dissipation still need the chosen balance. The time average
applies to the complete integrand. Products of separate mean values can omit
covariance and fluctuating kinetic-energy terms. A static-tap mean and one
axial velocity sample do not determine the integral. Equal inlet/outlet area
does not eliminate swirl or nonuniform-profile effects.

Record an installation drawing with the pressure planes, tap averaging,
flowmeter plane, density reference, leakage paths and shaft-torque boundary.
Document whether the delivered-flow measurement includes duct leakage or flow
that bypasses the intended useful boundary. Preserve the raw pressure channels,
their polarity and calibration corrections. Comparing a model with a rig
requires an explicit mapping of those stations, not matching units alone.

## Geometric area and signed flow are separate quantities

The helical geometry laboratory reports:

| Geometry field | Definition | What it does not determine |
|---|---|---|
| open_section_area_m2 | Blade annulus minus blade/splitter axial-section occupancy | Net housing flow, gap flow or effective hydraulic area |
| outer_gap_area_m2 | Housing annulus outside the band, or outside free blade tips | Direction, recirculation strength or a leakage discharge coefficient |
| total_housing_open_section_area_m2 | Sum of the two open sections | A uniform velocity or allocation of flow between regions |

The entire hub footprint, including its bore, is excluded. These constant-z
sections do not apply automatically to the separate conventional axial-blade
CAD family. Equal-blades controls preserve blade-passage area, while removing
the band increases total housing open area.

At one cross-section, with the same positive axial convention and consistent
density assumptions,

\[
Q_{\rm net}=\int_{A_{\rm blade}}u_z\,dA+
             \int_{A_{\rm gap}}u_z\,dA.
\]

A negative gap contribution means the gross forward blade-passage flow can
exceed net delivered flow. If forward and reverse flow coexist in the gap,
retain both \(Q^+=\int\max(u_z,0)\,dA\) and
\(Q^-=\int\max(-u_z,0)\,dA\); their difference is net flow, while either magnitude
contains information that a net value loses. For varying density, use mass-flux
integrals and document conversion to volume flow.

The reduced fan model assigns a band-bypass closure and balances gross flow
against delivered flow within that closure. Its conventional free-tip case has
an assumed energy-loss term without an independently predicted tip-leakage
volume. Neither should be advertised as a measured flow allocation. A larger
total housing area cannot be inserted into the blade-passage velocity equation
without changing the model.

## Observations that can discriminate the proposed mechanisms

The practical sequence below concerns information to collect after separate
physical qualification. It contains no prescribed physical setpoints.

| Investigation | Measurements and controls | Discriminating result and remaining limitation |
|---|---|---|
| Net performance contrast | Common blade geometry/housing; paired pressure, delivered flow, torque and RPM; defined pressure stations | At matched RPM/flow, compare pressure and input power separately. At matched shaft power/flow, compare pressure and retain changed RPM. Neither condition isolates a loss mechanism. |
| Gap transport or reingestion | Direction-resolving velocity measurement across the gap and accessible upstream/downstream regions; spatial/phase coverage and density record | Integrate signed flux with spatial uncertainty; resolve reverse/forward contributions and where fluid returns. A single velocity or smoke image cannot quantify leakage volume. |
| Exit kinetic-energy change | Calibrated total-pressure/velocity traverse capable of resolving swirl and nonuniformity, with an adequate sampling model | Constrains part of the difference between useful static power and shaft power. Missing components or inaccessible near-wall regions remain explicit. |
| Ring/housing drag contribution | Defined torque boundary, independently characterized drive/bearing tare and a separate ring/housing control under documented axial flow | Can constrain a drag term only with a transfer model for the changed flow. Subtracting a no-flow ring-only torque is not automatically the rotor's operating windage. |
| Loading and deformation | As-built gap/lip/end-face geometry and independently measured load-dependent radial/axial displacement where feasible | Tests whether geometry changes accompany a changed flow topology. The radial annulus model cannot supply the missing axial displacement. |

The 2025 Akhtar experiment is useful method context: it held overall flow and
pressure fixed while varying solidity, then used LDV and PIV to examine local
leakage and reingestion. It illustrates why matched overall performance does not
imply an unchanged local flow field. Its geometry, operating conditions and
results are not calibration data for this laboratory.

Neshat et al. studied a different rotating-shroud fan using coupled steady
aerodynamic/structural calculations followed by unsteady flow calculations,
with comparisons to measurements
([2026 study](https://www.mdpi.com/2504-186X/11/3/38)).
Their treatment of deformation and actual gap topology motivates measuring
those quantities here. It does not validate the present ideal annulus or
justify importing their material properties, speeds or performance changes.

For optical methods, record the unresolved components, access restrictions,
reflection masks, probe orientation, calibration, timing and spatial integration
weights. An azimuthal-symmetry assumption must be tested or retained as an
uncertainty/model assumption. Rotor-phase samples and long records do not create
independent manufactured specimens or independent A/B blocks.

## Systematic-effect ledger before an effect-size claim

Type A and Type B identify methods of evaluating uncertainty; they are not
synonyms for random and systematic error. Known corrections and remaining
uncertainty must be distinguished
([NIST TN 1297 terminology](https://www.nist.gov/pml/nist-technical-note-1297/nist-tn-1297-appendix-d1-terminology)).
A mean-zero Gaussian assigned to a nonaveraging component is a planning
assumption, not evidence that an unknown physical bias is bounded by that
distribution.

| Effect to resolve | Evidence or correction to retain | If unresolved |
|---|---|---|
| Pressure zero/span and drift | Before/after references, temperature, time and shared-calibration identity | Do not assume perfect A/B cancellation merely because one instrument was used. |
| Pressure installation/recovery | Tap geometry, station placement, averaging and station-to-station assessment | Keep comparison specific to that installation; no universal fan-static claim. |
| Flow boundary and density | Calibration, actual versus reference volume, leakage balance and density calculation | Delivered-flow equivalence remains unverified. |
| Torque tare and electrical boundary | Shaft location, tare dependence, synchronized power treatment | Do not attribute drive/bearing/controller changes to aerodynamic efficiency. |
| Residual duty mismatch | Actual Q, RPM or power; local response slopes with their uncertainty | A tolerance check on means does not quantify matching-induced bias. |
| Drift, specimen and installation variation | Balanced AB/BA blocks, repeated installations and independently built specimens as required by the target population | State whether the conclusion concerns one pair, one installation or a manufacturing process. |

Correct an identified systematic effect when the correction is justified and
carry the correction's uncertainty. Leave an unsupported effect explicitly
unquantified rather than choosing a convenient small standard uncertainty.
The implemented calibration covariance and nonlinear-ratio checks address the
entered model only. Their finite intervals cannot certify budget completeness.

The design planner's Gaussian floor yields marginal assurance across its
assigned distributions. It does not guarantee a frequentist false-positive
rate for one arbitrary fixed calibration bias. A selected detectable difference
and conditional block count therefore belong alongside the complete covariance,
nominal observations, match definition and bias ledger. No universal repeat
count follows from the laboratory.

## Structural interpretation and final reviewer record

The ideal annulus calculation verifies isotropic small-strain equations for
specified radial/axial constraints. Plane stress and plane strain are distinct
assumptions, not validated bounds for the finite band. Centrifugal self-stress
does not include blade loads, joint concentrations, axial bending or actual
running-clearance changes. Stored rotational energy and eccentricity force are
kinematic quantities, not allowable values or evidence of safe operation.

Before interpreting a comparative result, retain a short reviewer record:

- Geometry pair, common boundaries, changed dimensions and as-built evidence.
- Pressure observable, measurement stations, flow/density reference and area
  definitions used in every derived velocity or power.
- Matching estimand, actual mismatch, slope-related bias treatment and
  independent experimental unit.
- Calibration/correction evidence, covariance, distribution assumptions and
  effects left unquantified.
- Net performance result separately from the evidence for leakage, windage,
  swirl, noise or deformation mechanisms.
- Numerical verification separately from physical validation and separate
  mechanical qualification.

Finite-entry annular CFD is reviewed separately when its mesh and boundary
studies are complete. It cannot supply the missing physical rotor measurements.
The already executed periodic baseline audit need not be rerun to establish
these distinctions.
