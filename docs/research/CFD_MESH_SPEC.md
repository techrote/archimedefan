# Blade-resolved sector mesh: specification and qualification

This is a three-dimensional fluid-domain preparation workflow for the explicit
helical proxy in `geometry.py`. It does not establish fan performance. Both
matched medium and fine meshes have passed OpenFOAM's complete geometry and
topology checks and the independent 1% gap-geometry criterion. The earlier
coarse pair also passed OpenFOAM but remains too coarse for that gap criterion.
Physical rotor qualification remains a separate engineering task.

## Comparison and source geometry

The first pair adds or removes only the co-rotating ring. Both cases retain the
same exposed blade surfaces, blade count, hub exterior, housing inner radius,
duct lengths and numerical boundary locations. The default radii are 20 mm for
the hub, 78 mm for the blade tip, 80 mm for the ring exterior and 81 mm for the
stationary housing interior. Thus the banded clearance is 1 mm and the free-tip
reference clearance is 3 mm. Removing the ring necessarily opens its former
solid volume to fluid; the extra flow area is recorded rather than hidden by
moving the housing or extending the blades. Only the overall 160 mm diameter
and 60 mm axial length have observed provenance; the detailed geometry remains
an unmeasured parametric proxy.

The CAD source uses circumferential arc thickness, a constant axial twist and
a radial sweep. The mesh evaluates the analytic surfaces directly. It does not
import the browser preview or an STL. Main blades are supported; splitters and
the separately generated conventional axial blade family require other mesh
topologies and are rejected by this writer. Likewise, an unbanded
`equal_envelope` or `equal_clearance` comparison is rejected here: this first
CFD contract holds the exposed blades and housing fixed.

The original 8 mm hub bore is filled by an explicitly idealized common core
only over the original hub's axial span. There is no artificial hub or shaft
extension through the duct. The axis remains fluid upstream and downstream.
Both the source configuration and this effective CFD configuration are saved.
The filled-core CFD volume must not replace the original rotor mass in a
structural calculation.

All OpenFOAM coordinates are metres. The rotor occupies z = -0.03 to +0.03 m;
the default inlet and outlet are at z = -0.32 and +0.80 m, respectively. These
are two and five rotor diameters measured from the rotor centre. Domain-length
sensitivity remains necessary for a flow solution.

## Rotation, symmetry and domain topology

The positive source twist increases blade azimuth by 70 degrees between the
negative-z and positive-z ends. Positive-z pumping with negligible inlet swirl
requires negative angular velocity about +z. This is a sign convention for a
numerical model, not an operating-speed recommendation.

The geometry is exactly sixfold periodic. A 60-degree sector therefore removes
five repeated passages without changing this geometric problem. It does
exclude flow modes that break sixfold periodicity, including circumferential
instabilities; a sector solution cannot establish their absence.

Straight radial periodic cuts would intersect the twisted and swept blades.
The cuts instead follow the source helix and sweep halfway between blades.
Their two surfaces are exact 60-degree rotations, including all points and
face connectivity. Outside the rotor, the grid relaxes smoothly towards
uniform radial and angular distributions over one diameter. This changes
grid coordinates only: the housing remains cylindrical and the duct axis
remains open.

The annular blade and gap regions use hexahedral cells. A graded triangular
cross-section near the axis produces conformal prismatic cells in the open
upstream and downstream core. Angular coarsening towards the axis avoids the
needle-shaped cells produced by carrying every blade-passage angular division
all the way to r = 0. No gap cells are deleted. The banded bypass is connected
to the blade passage through the regions around the rotor ends; this is
verified on the fluid adjacency graph without relying on periodic wraparound.

## Why periodic patches are split into axial strips

OpenCFD v1912's ordinary `cyclic` patch infers a rotational transform from
patch geometry. A first implementation used one curved patch on each side.
Equal maximum-radius faces at different axial positions made this inference
ambiguous: OpenFOAM reported incorrect coupled points and apparent
nonorthogonality above 170 degrees, despite exact independent point congruence.

An explicit-angle `cyclicAMI` experiment recovered the correct rotation and
unit weight sums, but the standard cell-determinant diagnostic treated this
coupling differently and flagged cells near the ring ends. The final mesh
uses ordinary, directly matched `cyclic` patches, with one pair per axial
layer. Each strip has one unique outermost face, making the inferred rotation
unambiguous. The writer independently audits the selected maximum-radius
face, its selection margin, the inferred angle and every paired vertex. Face
anchors and internal owner/neighbour ordering satisfy OpenFOAM's conventions.

Patch names are `cyclicMinus_NNN` and `cyclicPlus_NNN`. Field dictionaries can
use a `cyclic.*` regular expression with `type cyclic`. The other patches are
`inlet`, `outlet`, `housing`, `rotorHub`, `rotorBlade`, and, in the banded case,
`rotorBandInner`, `rotorBandOuter`, `rotorBandEnds`. The `rotorZone` cell zone
extends beyond both rotor ends so that every cell owning a rotor wall lies
inside it. Its exact cell list and physical bounds are available in the mesh.
Boundary conditions and MRF properties are supplied by the aerodynamic case
writer; the mesh writer supplies only the minimal dictionaries needed by
`checkMesh`.

The OpenFOAM source and documentation distinguish directly coupled cyclic
patches, their transformation inference and AMI rotation-angle handling:
[cyclic documentation](https://doc.openfoam.com/2212/tools/processing/boundary-conditions/rtm/derived/coupled/cyclic/),
[cyclic implementation](https://api.openfoam.com/2212/cyclicPolyPatch_8C_source.html),
[AMI implementation](https://api.openfoam.com/2212/cyclicAMIPolyPatch_8C_source.html).
These references explain the method; actual compatibility here is established
by the saved v1912 execution logs, not by assuming identical behaviour across
OpenFOAM variants or releases.

## Geometry fidelity and resource requirements

Passing global CAD volume or inertia tests does not establish narrow-gap
fidelity. A 96-sided polygon at an 80 mm radius has a maximum radial sag of
about 0.043 mm, already 4.3% of a 1 mm gap. Even a watertight STL can therefore
be unsuitable as a CFD boundary without additional refinement.

This workflow audits the faceted ring/housing surfaces separately. It bounds
the represented radial clearance using the minimum radii on the actual
face-centre triangulations. The adopted geometric target is a maximum bound
deviation of 1% of the nominal clearance. It is a mesh-geometry criterion;
it does not imply 1% accuracy in pressure, torque or flow.

An isotropic 0.125 mm mesh, corresponding to eight radial cells across the
1 mm banded gap, would require approximately 15.5 million cells in that gap
alone for the full circumference and 60 mm rotor length. At the same cell
size the 3 mm free-tip region would require approximately 46.0 million cells.
The formula is pi(R_housing² - R_tip²)L/h³; these are geometric counts, not
measured solver allocations. An anisotropic 384-by-80-by-8 grid uses only
245,760 full-annulus gap cells; retaining the same radial spacing in the free
reference gives 737,280 cells. Such anisotropy still requires quality and
solution-refinement checks.

The published refinement presets scale all requested radial, angular and
axial counts. The graded core changes its conformal subdivision as it refines.
The default now uses 34 axial rotor cells, so that the medium preset is
demonstrated to meet the 1% gap-geometry target at factor 2. The medium and
fine counts below are verified by actual execution. The 34-cell factor-1
default is a planned count; the executed earlier coarse pair used 32 axial
cells. None of these mesh counts denotes a solved flow field.

| Preset | Banded sector cells | Same-blade sector cells | Banded radial gap cells | Equivalent banded full annulus |
|---|---:|---:|---:|---:|
| Factor 1 | 86,664 | 93,192 | 4 | 519,984 |
| Factor 2 | 686,400 | 738,624 | 8 | 4,118,400 |
| Factor 3 | 2,302,344 | 2,478,600 | 12 | 13,814,064 |

The free case has three times as many radial gap cells at the same nominal
radial spacing. The original pre-execution 0.8 to 2.5 KiB-per-cell memory
estimate is preserved in archived manifests. After the measurements below,
the live planning allowance was raised to 1.5 to 3.0 KiB per fluid cell for a
full flow solver, excluding fixed process baseline. This remains an
unmeasured solver allowance. The actual coarse `checkMesh` processes used
approximately 174 and 181 MiB in sampled RSS; medium/fine measurements provide
a much better mesh-resource basis. The memory-metadata change does not alter
cell coordinates, connectivity or any geometry criterion.

## Executed coarse evidence and retained failures

![Matched fluid-cell cross sections and outer-gap detail](../../results/cfd_mesh/mesh_sections.svg)

The figure is generated from actual cell faces by
`python scripts/plot_sector_mesh.py`; it is a geometry view, not a flow-field
visualization. The adjacent JSON records its resolution and audits.

The first accepted pair used the explicit 32-cell axial-rotor resolution in
`configs/geometry_cfd_sector_coarse32.json`. It predates the 34-cell default.
The raw mesh files, manifests, checksums and logs remain reproducible from
that resolution and the recorded source parameters. The small committed
witness in `results/cfd_mesh/coarse_execution_witness.json` includes the
unabridged manifests and receipts; `results/cfd_mesh/logs/` contains the
OpenFOAM logs.

| Executed check | Banded | Same exposed blades, no ring |
|---|---:|---:|
| Fluid cells | 85,416 | 91,560 |
| `checkMesh -allGeometry -allTopology` | Pass | Pass |
| Maximum nonorthogonality | 60.09 degrees | 60.09 degrees |
| Maximum skewness | 0.898 | 0.898 |
| Sampled peak RSS | 177,840 KiB | 185,056 KiB |
| External check elapsed time | 1.72 s | 3.35 s |
| Gap-geometry bound relative deviation | 4.04% | 1.35% |

Both cases have one connected fluid region, positive volumes and face
tetrahedra, correctly matched cyclic points and valid patch topology. In the
banded case the external volume agrees with the independent signed-pyramid
volume to the printed precision; the faceted domain volume differs from the
continuous analytic domain by -0.0432%. The gap audit is stricter for the
intended leakage question and still marks this pair `refinement_required`.
No pressure-flow or torque result is attached to this coarse qualification.

Rejected attempts are retained in the local experiment artifacts: the
ambiguous whole-patch transform, excessive farfield stretching, initial
missing finite-volume dictionaries, and the AMI/ordering diagnostic cases.
An early report parser also rejected a number followed by sentence
punctuation; the parser was corrected rather than treating missing receipts
as successful checks. These are numerical-method development records, not
evidence about the physical fan.

## Executed medium and fine qualification

All four refined cases passed on source commit
`27f533bbcebc24e38305433aaff4ce680c8ce37b`,
[workflow run 48203851737](https://github.com/techrote/archimedefan/actions/runs/48203851737).
The [factor-2 artifact](https://github.com/techrote/archimedefan/actions/runs/48203851737/artifacts/16236558954)
and [factor-3 artifact](https://github.com/techrote/archimedefan/actions/runs/48203851737/artifacts/16237279573)
contain complete manifests and execution receipts. Their ZIP checksums,
individual manifest and receipt hashes, independent audit results and measured
resource use are committed in
`results/cfd_mesh/refinement_execution_witness.json`; the full native
`checkMesh` logs are retained alongside the earlier coarse logs.

| Executed case | Fluid cells | Gap cells radially | Maximum gap-bound deviation | `checkMesh` peak RSS [KiB] | Mesher peak RSS [KiB] |
|---|---:|---:|---:|---:|---:|
| Banded, factor 2 | 686,400 | 8 | 0.9605% | 954,000 | 450,128 |
| Same blades, factor 2 | 738,624 | 24 | 0.3202% | 1,018,784 | 475,236 |
| Banded, factor 3 | 2,302,344 | 12 | 0.4269% | 3,042,264 | 1,242,340 |
| Same blades, factor 3 | 2,478,600 | 36 | 0.1423% | 3,260,232 | 1,327,712 |

The represented banded radial-clearance bounds are 0.990395 to 1.009481 mm
at factor 2 and 0.995731 to 1.004214 mm at factor 3. Both satisfy the separately
declared 1% geometric gate. The global continuous-volume error falls from
about -0.01074% to -0.00478% across these levels. These are geometric errors,
not pressure or torque uncertainties.

Every refined case has one connected fluid region, retained outer bypass
cells and rotor-wall owners inside `rotorZone`. Maximum paired-vertex mismatch
is at most 5.01e-17 m; the inferred rotational-angle error is at most
6.67e-16 rad. The unique-face selection margin exceeds 83 micrometres in
the finest grid. The external OpenFOAM volume agrees with independent
signed-pyramid integration within 1.2e-12 relative. All input mesh-file hashes
agree between export manifest and executed external-check receipt.

The medium and fine maximum nonorthogonality values are 60.00 and 59.97
degrees; maximum skewness is about 0.847. Minimum cell determinants are
0.002148 and 0.001328, respectively, above the checked 0.001 threshold.
Maximum aspect ratios are 54.14 and 61.62. The smallest determinant becomes
less favourable in the finer graded core, which is a reason to retain these
quality observations alongside nominal cell counts.

Mesh generation took 11.5 to 12.1 seconds for the medium pair members and
52.5 to 56.9 seconds for fine; external checks took 6.2 to 6.6 and 21.2 to
22.8 seconds, respectively, on the recorded CI runners. A descriptive fit to
the four `checkMesh` memory measurements is approximately 66 MiB plus
1.29 KiB per cell. It is not a flow-solver memory model. A full three-dimensional
solve needs additional fields and matrices, so its actual allocation and
runtime must be measured separately; the fine free-tip planning allowance
can exceed a nominal 7 GiB runner before fixed process overhead.

The independent evidence collector can be rerun after extracting the two
downloaded ZIPs into `artifacts/cfd-sector-ci/factor2` and `factor3` and placing
the ZIP files next to those directories:

```bash
python scripts/collect_sector_mesh_evidence.py --run-id 48203851737 --artifact-ids 16236558954 16237279573
```

This successful mesh qualification establishes a practical, reproducible
route to a blade-resolved study. It does not establish solution convergence,
appropriate physical closures or an aerodynamic ranking.

## Reproduce the meshes and audit them

From the repository root, with NumPy and SciPy installed:

```bash
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONPATH=src python -m archimedefan.cfd_mesh --refinement 2 --output artifacts/sector/banded/factor2
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONPATH=src python -m archimedefan.cfd_mesh --refinement 2 --unbanded --output artifacts/sector/same-blade/factor2
```

For factor 3, add `--max-logical-cells 3000000`; this explicit allocation
budget prevents accidentally generating a large mesh on a constrained host.
The plan computes cell counts without allocating the cross-section topology,
so the budget is checked before any large mesh arrays are created. Domain
endpoints must enclose the full source rotor.
`--geometry-config` accepts a bare `GeometryConfig` JSON;
`--resolution-config` accepts a `SectorResolution` JSON instead of the preset.
The prototype rejects unsupported splitter/reference topologies before
allocation. Small unit-test meshes are for connectivity checks and do not
satisfy the CFD fidelity criteria.

For an apt-installed OpenFOAM distribution with its bashrc under
`/usr/share/openfoam`, run:

```bash
python scripts/verify_sector_mesh.py artifacts/sector/banded/factor2 --openfoam-prefix /
python scripts/verify_sector_mesh.py artifacts/sector/same-blade/factor2 --openfoam-prefix /
```

Omit `--openfoam-prefix` if the OpenFOAM environment has already been sourced,
or point it to a user-owned package extraction. The script executes
`checkMesh -case CASE -allGeometry -allTopology`, records input checksums,
captures its log and samples process RSS. OpenFOAM can return exit code zero
while reporting failed mesh checks, so the wrapper also requires the literal
`Mesh OK.` result. It never runs a flow solver.

The generated manifest's numerical screen and gap-geometry status must both
pass before the mesh is accepted for a comparative flow study. Independent
checks include signed subvolumes, area closure, fluid connectivity, exact
periodicity, rotor-wall cell-zone ownership and the analytic domain volume.
The executed OpenFOAM receipt is a separate record and must match the mesh
file hashes; an export-time `not_executed_at_export` field is not a substitute
for that receipt. Larger jobs should preserve logs and manifests even when
generation, timeout, memory or solver checks fail.

## Required flow-study gates

Before interpreting a rotor calculation, validate the same solver's rotating
frame and angular coupling against a cylindrical Couette/Poiseuille reference.
Changing only the numerical frame must preserve the physical solution and
wall torque. This is separate from the already available annular-gap and
finite-entry benchmarks. The blade case then needs explicit inlet/outlet
conditions, fluid properties, laminar or turbulence assumptions and signed
rotation. No operating limit follows from a low-Reynolds-number diagnostic.

Report total housing flow separately from blade-passage and outer-gap flow.
Both matched cases can use the same imposed total inlet flow, but the removed
ring changes how that flow distributes internally. Integrate pressure and
viscous torque over all rotor patches, apply the sector multiplier explicitly,
and verify the sign of shaft work against the analytical rotation benchmark.
Mass, angular-momentum and energy balances must include inlet/outlet fluxes,
housing reactions, rotor work and dissipation in a consistent physical frame.

Pressure and torque differences need convergence in residuals and monitored
integrals, sensitivity to domain length and at least two accepted spatial
resolutions. Use the available third resolution to test whether an asymptotic
trend actually exists before reporting an observed order or Richardson
estimate. The changing graded-core topology and anisotropy should be included
in that interpretation. A coarse/fine difference is a numerical uncertainty
indicator, not a validation against a physical fan. Unsteady full-annulus
simulation and controlled measurements remain necessary for claims about
stall, noise, vibration, transient loading or real prototype efficiency.
