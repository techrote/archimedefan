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
normal-thickness estimates. Mesh audit checks finite coordinates, positive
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
moving and stationary geometry. For the conventional references, edit the
accompanying JSON and regenerate the supplied tessellated OpenSCAD model.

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

Before an execution-host outage, the initial implementation passed 22 geometry
tests. The default preview had 7,884 vertices and 15,744 triangles including the
separate housing. An actual coarse OpenSCAD Boolean render used 8 radial,
16 axial and 48 circumferential subdivisions. Independent STL audit reported
one connected closed surface, no boundary, nonmanifold, degenerate or
inconsistently oriented edges, and bounds of 160 × 160 × 60 mm. Its volume was
183,328.884 mm³ versus 183,210.891 mm³ for the continuous proxy, a +0.0644%
difference. The raw local STL was not recovered through the offline executor at
that checkpoint; repeatable campaign artifacts supersede that witness.

After the host recovered, 32 geometry tests passed, including both conventional
families and campaign failure handling. A subsequent CAD diagnostic exposed a
first-order volume bias in OpenSCAD's default twisted extrusion of thin blades:
a two-blade test differed by +1.1748% at 32 axial slices and +0.2549% at 128 slices.
An independent handedness check recovered +70.000009 degrees for +70 degrees.

The audited export helper now obtains a planar Boolean section from OpenSCAD,
then twists that section with four side triangles around each rotated half-step
midpoint. This symmetric construction is intended to remove the directional
triangle-diagonal bias. Its exact reference volume is section area times axial
length. Dedicated untwisted, handedness-symmetry, annular-topology and convergence
tests accompany it. This helper was added immediately before another execution
host outage, so the current CI/campaign artifacts, rather than the earlier
32-test witness, determine its execution status.

Direct F6/CLI twisted extrusion of the editable SCAD source retains OpenSCAD's
own tessellation. Use the Python render_openscad helper for the symmetric,
independently audited research mesh. No output is a structural qualification.

Reproduce lightweight checks and all editable models:

    PYTHONPATH=src python -m archimedefan.geometry_experiments --output artifacts/geometry

Require actual fused OpenSCAD runs, independent STL audits and a baseline
resolution comparison:

    PYTHONPATH=src python -m archimedefan.geometry_experiments --output artifacts/geometry --fused --previews

The campaign writes JSON inputs, editable/tessellated SCAD models, optional OBJ
previews, a family CSV, explicit matching contracts, mesh convergence records,
fused CAD logs when requested, and SHA-256 hashes. Missing or failed CAD exports
do not count as passes. Results describe mesh and CAD verification only.
