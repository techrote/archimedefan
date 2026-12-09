# A free band can couple blades without fixing their tips

**A co-rotating band is not a grounded blade-tip support.** It can transmit
forces and moments between blades and alter the assembly's deformation, but
its own rigid translation and rotation do not acquire an elastic reaction
from an absent external support. Added band mass also changes inertia.
Consequently neither a blanket increase in all natural frequencies nor a
general reduction in dynamic response follows from adding a band.

The [dimensionless counterexample](../../src/archimedefan/tip_coupling.py)
separates these mechanisms without claiming to identify the actual rotor's
stiffness, modal mass or frequencies. Its [executed results](../../results/tip_coupling/coupling_study.json)
and [figure](../../results/tip_coupling/free_coupling_counterexample.svg) are
distinct from the rotating-annulus stress screen. Neither model qualifies a
physical rotor.

## What the present geometry does and does not establish

The default laboratory proxy has six main helical blades from a 20 mm hub
radius to a 78 mm band inner radius. Its band is 2 mm thick radially, extends
60 mm axially and has an 80 mm outer radius. Blade angular position changes
by 70 degrees along that axial length. These are editable assumptions in
[geometry.py](../../src/archimedefan/geometry.py), not measurements of the
existing print.

The blades therefore join a finite cylindrical band along extended helical
lines. This is not a collection of independent cantilevers whose tips are
clamped to a stationary support. Local blade bending, tip rotations, joint
moments, circumferential/axial shell deformation and hub motion can interact.
The band width is substantial compared with its radius, so a narrow circular
beam formula is not automatically an adequate model either.

Connecting tips can plausibly reduce relative motion under some differential
loads and redistribute load to other blades. It may also change the
collective blade stiffness through rotational continuity at the joints,
even when the band approximately translates or tilts as a rigid body.
The present CAD establishes connectivity, not the magnitude of those effects.
Mesh validity and a fused solid are not material or joint-stiffness evidence.

The independent rotating-annulus calculation contains no blade bending or
attachment load path. Its small calculated radial displacement cannot be used
as evidence of increased blade rigidity, reduced vibration or a guaranteed
running clearance. In a different rotating-shroud fan, Neshat et al. explicitly
included load-dependent deformation and compared aerodynamic/structural
calculations with measurements before examining leakage topology
([2026 study](https://www.mdpi.com/2504-186X/11/3/38)).
That is relevant method context, not validation or calibration of this proxy.

## Why stiffness and mass compete

For an undamped, unprestressed linear model,

\[
K\phi=\omega^2 M\phi,\qquad
\omega^2=\frac{\phi^T K\phi}{\phi^T M\phi}.
\]

The generalized mass/stiffness eigenproblem is described in
[Bower, Applied Mechanics of Solids, section 8.2.10](https://solidmechanics.org/text/Chapter8_2/Chapter8_2.htm).
Adding a passive elastic component can increase strain energy for a specified
admissible deformation while also increasing its kinetic energy. The quotient,
and the mode shapes themselves, can change in either direction. A deformation
that strains the added material little can receive appreciable added inertia.

Free rigid-body motion has zero elastic strain energy. The corresponding
stiffness nullspace is an essential continuum constraint; see the
[MoFEM eigen-elasticity derivation](https://cdash.eng.gla.ac.uk/mofem/html/tutorial_eigen_elastic.html).
A model that replaces the ring by zero tip displacement removes that freedom
and describes a different support condition.

A real spinning rotor additionally needs the appropriate prestress, effective
geometric stiffness and gyroscopic/Coriolis terms. Schematically,

\[
M\ddot q+[C+G(\Omega)]\dot q+K_{\rm eff}(\Omega)q=f(t).
\]

The current counterexample contains none of those spin-dependent terms.
It also omits damping and aerodynamic forcing. A shifted frequency can move
closer to or farther from excitation; frequency alone does not determine
vibration amplitude, fatigue, noise or safety.

## A deliberately unidentified coupling model

Let \(q_i\) be one axial tip coordinate for each of \(N\) identical blades at
\(\theta_i=2\pi i/N\). The hub reference is prescribed, and each blade is assigned
unit effective stiffness and mass in that coordinate. The band has no external
support.

At one circular reference section, the axial components of rigid translation
and two small rigid tilts span

\[
H=[\,1,\cos\theta,\sin\theta\,].
\]

The full three-dimensional rigid body has other motions; they are not degrees
of freedom of this axial-coordinate model. Define the orthogonal projector

\[
P=I-H(H^TH)^{-1}H^T.
\]

A positive coupling energy can be written

\[
U_c=\frac{\kappa}{2}\min_a\|q-Ha\|^2
   =\frac{\kappa}{2}q^TPq.
\]

This is a passive free-carrier coupling surrogate. The internal carrier can
translate and tilt to minimize the elastic departures; it is not connected
to ground. It is **not** a constitutive law for the actual band. In particular
it assigns one stiffness to every remaining differential pattern, whereas an
elastic ring/shell has mode-dependent stiffness.

With an independently assigned added mass ratio \(\mu\),

\[
K=I+\kappa P,\qquad M=(1+\mu)I,\qquad \kappa,\mu\ge0.
\]

The solver constructs the projector using QR orthogonalization and calls
SciPy's symmetric generalized eigensolver. Static responses come from an
independent linear solve. No tip displacements are set to zero.

The exact solution follows from \(P^2=P\) and \(PH=0\):

\[
\frac{\omega_{\rm free\ pattern}}{\omega_0}
   =\frac{1}{\sqrt{1+\mu}}\quad(3\text{ patterns}),
\qquad
\frac{\omega_{\rm differential}}{\omega_0}
   =\sqrt{\frac{1+\kappa}{1+\mu}}\quad(N-3\text{ patterns}),
\]

where the isolated-blade reference \(\omega_0=\sqrt{k_b/m_b}\) is unknown
for the prototype. A differential family's frequency increases only when
\(\kappa>\mu\) within this surrogate.

The static inverse is

\[
K^{-1}=(I-P)+\frac{P}{1+\kappa}.
\]

Thus a unit uniform load retains unit response in this model; a pure
differential pattern has compliance ratio \(1/(1+\kappa)\).
For a unit point load at one of the equally spaced tips, the loaded-tip
compliance ratio is

\[
\frac{3}{N}+\frac{1-3/N}{1+\kappa}.
\]

These are verified statements about the surrogate. The actual long helical
joints can constrain tip rotations and change effective blade stiffness,
which this model holds fixed. **Its unchanged uniform response and its three
mass-lowered frequencies are not predictions for the actual fan.**

The added mass ratio is mass per chosen coordinate divided by the assumed
effective blade mass. A CAD total mass divided by total blade mass does not
automatically supply that modal ratio. No density or material modulus is
silently selected, and no conversion to Hz or a rotor speed is offered.

## Executed numerical counterexamples

The campaign executed a declared grid of 20 cases:
\(\kappa=0,0.25,1,4,16\) and \(\mu=0,0.25,1,4\), with \(N=6\).
The grid is a set of chosen examples, not a probability distribution.
The default \(\kappa=4,\mu=1\) gives:

| Dimensionless quantity | Executed result | Meaning within this model |
|---|---:|---|
| Three free-band-motion pattern frequency ratios | 0.707107 | Added inertia lowers these normalized frequencies |
| Three differential pattern frequency ratios | 1.581139 | Coupling dominates added mass for these patterns |
| Uniform-load compliance ratio | 1.000000 | No grounded support has been introduced |
| Differential-load compliance ratio | 0.200000 | Relative deformation is reduced under this load pattern |
| Loaded-tip compliance ratio for one point load | 0.600000 | Load is redistributed; the tips are not fixed |

For \(\kappa=0.25,\mu=1\), all normalized frequencies are below the uncoupled
value, although differential static compliance is reduced to 0.8.
This is a concrete counterexample to equating increased differential stiffness
with an increase in every frequency.

Across the 20 cases, the largest relative eigenvalue discrepancy from the
closed form was \(9.11\times10^{-15}\), the largest generalized eigen residual
was \(7.23\times10^{-16}\), and the largest relative static-response discrepancy
was \(7.61\times10^{-15}\). These are numerical verification errors, not
estimates of physical modelling uncertainty.

Six executed tests independently check uniform/sine/cosine null motions,
mass-only frequency scaling, exact eigenvalue multiplicities, positive
coupling energy via an analytic best-fit plane, cyclic symmetry, static load
redistribution and input/provenance handling. A large-coupling static check uses
a conditioning-dependent floating-point tolerance; it does not set a physical
design criterion.

## Reproduction and interpretation record

~~~sh
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONPATH=src \
python -m unittest discover -s tests -p 'test_tip_coupling.py' -v

PYTHONPATH=src python -c "from archimedefan.tip_coupling import tip_coupling_campaign; tip_coupling_campaign('results/tip_coupling')"
~~~

The editable configuration is
[tip_coupling.json](../../configs/tip_coupling.json).
The campaign stores full matrices, mode vectors, normalized static responses,
closed-form checks and source/runtime provenance. The
[execution receipt](../../results/tip_coupling/execution_receipt.json) records
the verification result and artifact hashes.

The physical rigidity claim remains **plausible for specified deformation
patterns but unquantified for this design**. A physical assessment needs
as-built geometry, joint and process-specific constitutive evidence, a
justified hub/shaft/support model, and comparison with controlled deformation
or modal observations. None of the normalized results is a strength reserve,
an operating limit or approval to run a printed rotor.
