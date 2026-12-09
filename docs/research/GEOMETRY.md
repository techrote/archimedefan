# Parametric geometry and comparison contracts

## What these models represent

The repository originally contained observations and a design rationale, not the
prototype CAD. The only geometric dimensions available from that account are
approximately 160 mm outside diameter and 60 mm depth. Every hub, bore, wall,
blade-count, pitch, sweep, clearance and splitter dimension in this laboratory is
an explicit research assumption.

The primary geometry is a helicoidal, broad-blade proxy. It is suitable for
controlled numerical questions about a co-rotating band and for preparing later
measurements. It is not a recovered model of the printed rotor, a description of
a commercial fan, or a qualified printable rotor.

The independent conventional family supplies two moderate-solidity axial
references. Their chord, section and pitch differ from the broad helical proxy;
they are deliberately excluded from isolated ring-effect comparisons and from
the current helical aerodynamic screen.

## Coordinates and blade construction

Geometry configuration uses millimetres, with the rotation axis along z. Returned
engineering metrics use explicit SI suffixes. The default axial interval is
−30 to +30 mm.

For a main blade, the cylindrical mid-surface is

    theta(r,z) = phase + twist*(z/L + 1/2) + sweep*(r-r_h)/(r_t-r_h)
    position(r,z) = [r*cos(theta), r*sin(theta), z]

Twist and sweep are converted from degrees to radians in the Python builder.
Positive twist increases theta counter-clockwise when viewed from +z as z
increases. For positive-z throughflow and negligible inlet swirl, the relative
velocity has circumferential component minus Omega*r. Aligning that relative
velocity with the default positive-slope helical surface therefore uses negative
Omega about +z. A three-dimensional solver may instead reverse twist or
throughflow, but must state that choice. The reduced aerodynamic screen uses
speed magnitudes and does not by itself establish a three-dimensional rotation
sign convention.

The two blade faces have angular offsets ±t(r)/(2r). Thus t is circumferential
arc thickness, not thickness normal to the helical surface. The first-order
local normal thickness is

    t_normal = t / sqrt(1 + (r*twist/L)^2 + (r*sweep/(r_t-r_h))^2)

This local thin-surface estimate is reported explicitly. It is not a shortest
distance proof for every triangulated face and is not a fabrication tolerance.

Smooth radial collars increase arc thickness near the hub and outer tip. Their
cubic ramp is x²(3−2x) over the chosen collar span. They are thickened junction
regions, not true three-dimensional fillets. A true fillet, motor attachment,
mechanical capture, thermal isolation geometry and motor cooling passages need
separate design work.

Main blades penetrate the hub and rotating band by the specified join overlap.
These concealed overlaps make Boolean unions connected. Analytic mass and
inertia calculations exclude overlaps; simply summing preview component
volumes would double-count them.

Outer splitters start at r_t−f(r_t−r_h), where f is the selected span fraction.
They follow the same twist and radial sweep and are placed evenly between the
main blades. They attach only to the band, so removing the band while retaining
these splitters is rejected.

## Default geometric assumptions

| Parameter | Default | Provenance / interpretation |
|---|---:|---|
| Outside rotor diameter | 160 mm | Approximate prototype observation |
| Axial envelope | 60 mm | Approximate prototype observation |
| Hub / bore diameter | 40 / 8 mm | Unmeasured proxy; no shaft-fit claim |
| Ring radial thickness | 2 mm | Unmeasured proxy |
| Main exposed blade span | 20–78 mm radius | Derived from assumed hub/ring |
| Blade count | 6 | Unmeasured proxy |
| Arc thickness | 2.4 mm | Unmeasured proxy |
| Axial twist | 70° | Unmeasured proxy |
| Radial sweep | 20° | Unmeasured proxy |
| Root/tip collar addition | 0.8 mm over 4 mm | Geometric thickening only |
| Join overlap | 0.6 mm | Concealed Boolean-union overlap |
| Ring-to-housing radial gap | 1 mm | Unmeasured nominal clearance |
| Housing radial wall | 3 mm | Geometry only |
| Small / large splitter span | 20% / 40% of exposed span | Experimental cases, not optimality claims |
| Minimum wall screening input | 0.8 mm | Editable geometric input, not a process qualification |
| Minimum clearance screening input | 0.25 mm | Editable geometric input, not an operating clearance |

These defaults are not manufacturing recommendations. Neither a material
strength nor an allowable RPM is embedded in geometric validation.

## Why there are three free-tip controls

Removing a finite-thickness rotating band cannot simultaneously preserve
blade radius, stationary housing bore, rotor outside envelope and running gap.
The laboratory makes each change visible.

| Family | Blade tip radius | Housing inner radius | Free-tip gap | Ring external gap | Purpose |
|---|---:|---:|---:|---:|---|
| banded | 78 mm | 81 mm | Absent | 1 mm | Baseline proxy |
| banded_small_splitters | 78 mm | 81 mm | Absent | 1 mm | Added outer 20% splitter |
| banded_large_splitters | 78 mm | 81 mm | Absent | 1 mm | Added outer 40% splitter |
| conventional_equal_blades | 78 mm | 81 mm | 3 mm | Absent | Remove band, preserve exposed blade surfaces and housing |
| conventional_equal_envelope | 80 mm | 81 mm | 1 mm | Absent | Preserve rotor envelope and nominal running gap |
| conventional_equal_clearance | 78 mm | 79 mm | 1 mm | Absent | Preserve exposed blade span and nominal gap, move housing |

The equal-blade control retains the same tip collar on the exposed blade,
including its thickness profile; it does not silently simplify the blade when
removing the band. The equal-envelope control has about 5.56% more swept annular
area with the defaults. That area change must not be credited to removal of the
ring. The equal-clearance control changes the stationary boundary and therefore
cannot be treated as identical installation geometry.

These free-tip controls remain broad helical blades. They are controlled
references for the mechanism, not optimized conventional products.

Three separate area metrics make the remaining flow-domain distinction explicit.
`open_section_area_m2` is the geometric open blade-passage annulus after subtracting
blade and splitter sectors. `outer_gap_area_m2` is the annulus outside the rotating
band, or outside the free blade tips. `total_housing_open_section_area_m2` adds
those two areas. All three exclude the entire hub footprint, including its bore;
they do not model flow through an unoccupied shaft bore. At the default equal-blade
comparison, removing the band increases total open housing section by exactly
the removed ring cross-sectional area, while open blade-passage area remains
identical. These geometric areas neither allocate flow between the passages and
outer gap nor establish effective aerodynamic area.

## Independent conventional axial references

The separate ConventionalConfig family uses six cylindrical airfoil sections
spanning radii 20–80 mm, with chord increasing from 20 to 28 mm and pitch decreasing
from 55° to 25° measured from the circumferential direction. Spanwise solidity
ranges approximately 0.95 to 0.33. The straight reference has zero sweep; the swept
reference has 15° of radial sweep.

The symmetric thickness distribution derives from the NACA four-digit geometry:

    y/c = 5*t_c*(0.2969*sqrt(u) - 0.1260*u - 0.3516*u^2
                + 0.2843*u^3 - 0.1015*u^4)

The default thickness ratio is 0.12. An explicitly documented u^4 correction
sets a blunt 0.8 mm trailing edge. Sections are wrapped onto constant-radius
cylinders so the stated rotor radius and running gap remain exact. Blunting and
cylinder wrapping alter the original planar NACA profile. The original NACA
report's large-Reynolds-number measurements do not validate these small-fan
section polars.

Source: Jacobs, Ward and Pinkerton, NACA Technical Report 460,
[The characteristics of 78 related airfoil sections](https://ntrs.nasa.gov/citations/19930091108).

This family has no aerodynamic-result adapter to the helical screening model.
Its output explicitly reports unavailable_for_this_geometry_family. A later
comparison needs appropriate section/cascade data, Reynolds-number handling and
a consistent loading model. Showing an airfoil shape is not validation of its
fan performance.

## Volume, mass and polar inertia

For non-overlapping helical angular sectors, volume integrates exactly as

    V_blades = L * N * integral(t(r), dr)
    J_volume_blades = L * N * integral(t(r)*r^2, dr)

The ring and hub use annular-cylinder formulas. Polynomial quadrature is split
at collar boundaries so the cubic thickness ramps are integrated consistently.
The exposed interval starts at the hub surface and ends at the ring bore or
free tip; the hidden CAD overlap is excluded.

STL checks are independent of those formulas: each outward triangle and the
origin define a signed tetrahedron. Summing tetrahedral volume, first moment,
and quadratic moments gives the exported volume, centroid and polar volume
moment. Tests check exact polygonal annuli, translation by the parallel-axis
theorem, mirrored handedness and refinement convergence.

The conventional section family integrates its cross-sectional area over radius.
The cylindrical coordinate mapping has unit volume Jacobian in the unwrapped
circumferential coordinate, so the same area integral applies. Its r²-weighted
integral supplies polar volume moment.

The mass outputs remain null until density is supplied:

    mass = density * volume
    polar inertia = density * polar volume moment

Supplying density assumes a uniform material with no print void fraction. It
does not add material strength, anisotropy, fatigue or thermal properties.
Centred symmetric nominal geometry also does not prove a manufactured rotor is
balanced.

## Geometry validation and manufacturing limits

Validation rejects nonfinite inputs, unknown fields, Boolean values used as
numbers, invalid integer counts, an absent blade span, insufficient nominal
hub/band walls, invalid overlaps, intersecting angular blade sectors and
unsupported unattached splitters. It reports nominal housing gaps and local
normal-thickness estimates. Continuous stationary roots of the piecewise
polynomial thickness and passage functions drive acceptance; endpoints and
interior extrema are all checked. A fixed radial sample does not decide whether
an edited near-threshold configuration passes. Mesh audit checks finite coordinates, positive
signed volume, edge incidence, consistent orientation and degenerate triangles.

Those checks establish a reproducible computational geometry contract. They do
not address print process capability, support strategy, layer adhesion,
dimensional shrinkage, surface roughness, bore fit, balance, centrifugal growth,
blade deflection, bearing runout, thermal expansion, crack propagation or
fragment containment. A manufacturing-specific clearance and tolerance stack
must include the actual rotor, shaft, bearing and housing measurements.

The inlet and outlet edges of the helical proxy remain blunt. Root collars do
not replace a fillet study. There is no complete motor mount. These omissions
are visible model limitations, not details silently assumed safe.

## Preview, CAD and interchange are distinct

The browser uses individually closed triangulated components: hub, blades,
splitters, rotating ring and stationary housing. Joins deliberately overlap.
OBJ preserves named parts. The binary preview STL header states that its
components overlap. Neither preview format is labelled a fused manufacturing
mesh.

The editable OpenSCAD export carries parameters and constructs a Boolean-union
rotor when rendered. Set export_part to rotor, housing or assembly to separate
moving and stationary geometry. Direct OpenSCAD F6/CLI twist tessellation is an
independent approximation; it is not the audited STL produced by the Python
export command. The source header states this distinction and the audited
command. For the conventional references, edit the accompanying JSON and
regenerate the supplied tessellated OpenSCAD model.

The audited helical path first uses OpenSCAD to compute the actual planar union
of hub, ring, blade and splitter sections. It then rotates that section through
axial layers and divides each side quad symmetrically through its midpoint.
This removes a directional diagonal bias observed in thin twisted blades.
The triangulated caps come from the actual Boolean section, so the shaft bore
and connected blade-to-hub/ring joins are retained. The resulting surface must
be a closed, outward-oriented single connected component. Independently
integrated STL volume and polar volume moment must both agree with the
continuous proxy within 0.5%. This gate concerns numerical geometry only.

The conventional axial path uses an actual OpenSCAD three-dimensional Boolean
union of its component meshes. Symmetric side quads and chordwise cylindrical
end-cap strips preserve the section curvature under refinement. It passes the
same independent volume and polar-moment gate. Its blade geometry remains an
unmatched comparison family with no current aerodynamic adapter.

OpenSCAD uses clockwise face ordering viewed from outside, whereas the Python
mesh audit uses right-handed outward normals. The exporter reverses triangle
winding accordingly. See the [official OpenSCAD language manual](https://files.openscad.org/documentation/manual/The_OpenSCAD_Language.html).

The optional CadQuery path constructs a continuous axial twist from a polygonal
radial profile and requires a valid single rotor solid before writing STEP.
It is optional and must be separately executed on the chosen host. The initial
local STEP attempt was killed with exit 137; that is a failed resource-limited
attempt, not a successful qualification. CadQuery itself notes that twisted
extrusions can involve complex calculations in its
[official API documentation](https://cadquery.readthedocs.io/en/stable/classreference.html).

## Executed evidence and repeatable campaign

The geometry suite includes executed continuous-extrema, sweep and export tests. Tests cover strict
configuration validation, topology, signed-volume and polar-moment integration,
comparison contracts, conventional cylindrical section construction, symmetric
twist convergence, export gate failures and browser JSON round trips. The
integrated GitHub Actions run for a particular commit is authoritative for that
commit; a local result is not silently promoted to a different revision.

Actual OpenSCAD runs exposed a discretization failure that topology alone would
have missed. In a two-blade 70-degree diagnostic with no sweep or collars,
ordinary twisted extrusion produced relative volume errors of approximately
+4.56%, +1.17% and +0.255% for 8, 32 and 128 axial layers. The symmetric twist
construction instead converges quadratically on its prism regression case;
8, 16 and 32 layers give about -0.194%, -0.0486% and -0.0121%. Opposite twist
handedness produces the same volume. These are geometric discretization tests,
not fluid simulations.

Executed medium-resolution helical family exports give the following errors
against continuous analytic geometry. Every listed surface is a single closed,
outward-oriented component with no nonmanifold edges.

| Family | Volume error | Polar volume moment error |
|---|---:|---:|
| Banded | -0.1146% | -0.2078% |
| Small splitters | -0.1233% | -0.2218% |
| Large splitters | -0.1201% | -0.2177% |
| Equal blades | +0.0092% | +0.3642% |
| Equal clearance | +0.0092% | +0.3642% |
| Equal envelope | +0.0469% | +0.4538% |

The fine banded export gives -0.0333% volume and -0.0810% polar-moment error.
Conventional axial surfaces use a different discretization; after correcting
cylindrical end caps, the executed swept reference at 12 radial, 24 chordwise
and 128 circular subdivisions gives -0.0871% volume and -0.2395% polar-moment
error. Resource-killed exports are recorded as failures, even when an earlier
or later export of the same parameters succeeds. See the result records for
exact resolutions, hashes and individual outcomes.

Reproduce lightweight checks and all editable models:

```sh
PYTHONPATH=src python -m archimedefan.geometry_experiments --output artifacts/geometry
```

Require actual fused OpenSCAD runs, independent STL audits and a baseline
resolution comparison:

```sh
PYTHONPATH=src python -m archimedefan.geometry_experiments --output artifacts/geometry --fused --previews
```

The campaign writes JSON inputs, editable/tessellated SCAD models, optional OBJ
previews, a family CSV, explicit matching contracts, mesh convergence records,
fused CAD logs when requested, and SHA-256 hashes. Its summary is checkpointed
as each family completes. Missing, killed or inaccurate CAD exports do not count
as passes; exported geometry status remains independent of physical qualification.

### Audit an edited geometry

Export the browser's geometry JSON, edit the dimensional parameters, then run:

```sh
PYTHONPATH=src python -m archimedefan.cad edited.json --output artifacts/edited.fused.stl
```

The command writes the source SCAD, a round-trippable parameters JSON, the fused
STL and an audit JSON. A bare JSON object selects the helical family. The browser
conventional wrapper, with geometry_family set to conventional_axial_unmatched
and parameters inside config, selects the separate axial family automatically.
For an older bare conventional config, pass --family conventional explicitly.
The exporter returns a nonzero exit status if rendering, closed-surface
qualification or the volume/polar-moment gate fails. Resolution flags permit a
controlled convergence study; a finer mesh is not automatically accepted.

An edited helical example with 85-degree twist, 2.8 mm blade arc thickness,
2.5 mm band and a 25%-span outer splitter was actually exported and passed with
-0.0384% volume and -0.0885% polar-moment error. That example checks the custom
configuration workflow; it is not a recommended rotor design.

No successful STEP export has yet been demonstrated. Editable JSON/OpenSCAD,
OBJ component previews and audited fused STL form the executed interchange
workflow. A STEP deliverable must be separately executed and checked before it
can be reported as available.

## Extended design-space study

The executed 5,040-case [geometry sweep](GEOMETRY_SWEEP.md) varies band thickness,
housing gap, blade count, twist and splitter geometry. It preserves rejected
cases and their reasons, independently checks volume and polar moment, and
includes six actual fused CAD exports. Its acceptance region concerns nominal
geometric inputs; no material, operating or physical manufacturing limit is
inferred.
