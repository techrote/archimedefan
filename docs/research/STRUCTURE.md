# Structural screening and numerical verification

**Idealized calculation only. No manufactured rotor has been qualified.** The
software supplies no allowable RPM, strength reserve, factor of safety or
approval to operate a printed part. Example speeds are mathematical scenarios.

## Model and scope

The model is a homogeneous isotropic annulus with free inner and outer radial
surfaces, constant angular speed and small elastic displacement. Default inner
and outer radii, 78 and 80 mm, refer to the laboratory's proxy band and are not
measurements of the existing part. Axial length is 60 mm. Density 1270 kg/m³,
Young's modulus 2 GPa and Poisson ratio 0.38 are illustrative inputs, not
process-specific PETG properties.

Plane stress sets axial stress to zero; it is a thin free-face idealization.
A 60 mm-long narrow annular band is not a thin disc. Plane strain instead sets
axial strain to zero, a constraint that a free finite-length ring does not have.
The two calculations expose a boundary-condition choice and are not bounds on
actual rotor response. Blades, hub, attachment loads, local fillets, bending,
contact, aerodynamic pressure and mounting compliance are absent.

See A. F. Bower, [Applied Mechanics of Solids, section
4.1](https://solidmechanics.org/text/Chapter4_1/Chapter4_1.htm) for distinctions
between plane stress, plane strain and generalized plane strain. The independent
plane-stress benchmark follows P. Kelly, [Solid Mechanics Part II, section 4.4,
Rotating Discs](https://pkel015.connect.amazon.auckland.ac.nz/SolidMechanicsBooks/Part_II/04_ElasticityPolar/ElasticityPolars_Complete.pdf).

## Governing problem and discretization

For displacement \(u(r)\),

\[
\epsilon_r=u',\qquad \epsilon_\theta=u/r,\qquad
\frac{d\sigma_r}{dr}+\frac{\sigma_r-\sigma_\theta}{r}+\rho\omega^2r=0.
\]

The plane-stress constitutive matrix is

\[
C=\frac{E}{1-\nu^2}\begin{bmatrix}1&\nu\\\nu&1\end{bmatrix}.
\]

For plane strain it is

\[
C=\frac{E}{(1+\nu)(1-2\nu)}
\begin{bmatrix}1-\nu&\nu\\\nu&1-\nu\end{bmatrix}.
\]

Linear radial elements use \(B=[N';N/r]\), three-point Gaussian quadrature and

\[
K_e=\int B^TCB\,2\pi rL\,dr,\qquad
f_e=\int N^T\rho\omega^2r\,2\pi rL\,dr.
\]

SciPy's sparse direct solver evaluates \(Ku=f\). Both radial tractions are
natural zero boundary conditions. A solid disc uses \(u(0)=0\). Quadrature
points never lie at the singular origin. Displacements are at nodes; FE stresses
are sampled at element centres. The sampled peak is not the boundary maximum.

The exact displacement for either constitutive matrix is

\[
u=Ar+B/r-kr^3,\qquad k=\rho\omega^2/(8C_{11}),
\]

with \(A,B\) set by the two free radial tractions. For plane stress, inner radius
\(a\), outer radius \(b\),

\[
\sigma_r=\frac{(3+\nu)\rho\omega^2}{8}
\left(a^2+b^2-r^2-\frac{a^2b^2}{r^2}\right),
\]

\[
\sigma_\theta=\frac{\rho\omega^2}{8}
\left[(3+\nu)\left(a^2+b^2+\frac{a^2b^2}{r^2}\right)-(1+3\nu)r^2\right].
\]

The solid-disc implementation uses the bounded solution at \(a=0\).

## Executed verification and repeatable campaign

The ten structural verification tests, 30-case convergence campaign and 30-case
scenario sweep were executed locally. The complete numerical test and research
campaign jobs also passed on [Ubuntu 24.04](https://github.com/techrote/archimedefan/actions/runs/48188908158/job/147911239302)
and [Windows 2022](https://github.com/techrote/archimedefan/actions/runs/48188908158/job/147911239737)
at source commit `1b86d47e4d4d39c82d00e6c92e78ccb7ca301463` on 8 December 2026.
These are reproducible calculation receipts, not physical qualification. The
workflow regenerates numerical files from source and records their provenance.

Run:

~~~sh
PYTHONPATH=src python -m unittest discover -s tests -p 'test_structure.py' -v
PYTHONPATH=src python -c "from archimedefan.structure import structural_campaign; structural_campaign('results/structure')"
~~~

The campaign writes full profiles, convergence CSV and scenario CSV. It includes
inner radii 0, 20 and 78 mm; both constitutive assumptions; 8, 16, 32, 64 and 128
elements. It also compares 1, 2 and 4 mm radial thickness at five hypothetical
speeds, and a seeded 4096-draw slender-ring assumption ensemble.

Every solve reports the linear-system residual, \(2U=u^Tf\), and displacement/
stress errors normalized by \(\rho\omega^2b^3/E\) and \(\rho\omega^2b^2\).
Normalizing by these scales avoids undefined relative error where radial stress
is zero. Zero speed returns zero fields rather than NaN.

Tests independently check the classical expressions, the regular solid-disc
origin, near second-order displacement convergence, the slender-ring limit and
speed/density/modulus/length scalings. They do not test a material failure
criterion. Agreement verifies the discretization of this mathematical problem;
it does not validate a printed rotor.

For the illustrative default at 1000 RPM, the executed local result was:

| Quantity | Calculated value |
|---|---:|
| Ring mass | 0.0756470 kg |
| Polar moment | 0.000472189 kg m² |
| Stored rotational energy | 2.58906 J |
| Analytic boundary hoop-stress peak | 88451.3 Pa |
| 128-element maximum radial displacement | 3.44960e-6 m |

Values are rounded for display; numerical precision is not physical input
accuracy. They apply to the unloaded ideal annulus and its assumed inputs only.
The implementation does not compare them with an assumed filament strength.

## Interpretation and uncertainty

The slender-ring self-mass model is

\[
\sigma_\theta=\rho(\omega R)^2,\quad
m=2\pi RA\rho,\quad I=mR^2,\quad E_{\rm rot}=\tfrac12I\omega^2.
\]

Increasing radial thickness increases centrifugal force and resisting area
together. It does not give a proportional reduction in nominal self-mass hoop
stress. It does increase stored energy. Attaching blades introduces load paths
absent from this argument.

The full geometry's mass and polar inertia may be supplied to
rotor_kinematics(mass_kg, polar_inertia_kg_m2, rpm, eccentricity_m).
The resulting \(F=me\omega^2\) is a synchronous force from a specified centre-of-
mass offset, not from visible runout. It excludes resonance and mount response.

Assigned independent uniform ensemble ranges are saved with the outputs:
density 1150–1400 kg/m³, modulus 1–3 GPa, mean radius 78.5–79.5 mm and hypothetical
speed 990–1010 RPM. Their quantiles describe the chosen assumptions only.
They are not confidence intervals for a printed part.

Excluded effects include process anisotropy, imperfect fusion, voids, residual
stress, moisture, temperature, creep, cyclic loading, fracture and joint
concentrations. Separate physical qualification needs an as-built model,
process-specific coupon/joint evidence and controlled engineering evaluation.
