# Independent audit of actual rotor-plane axial transport

Two saved blade-pilot pairs were independently reduced at the actual internal
mesh plane `z=0`: the original 0.6 L/s pair and the accepted 0.1 L/s continuation
pair, each at the same declared 10 RPM magnitude. No flow equations were solved
by this audit. The results are in
`results/independent_review/rotor_axial_partition_audit.json` and
`results/independent_review/rotor_positive_axial_partition_audit.json`.

## What was checked

`scripts/audit_rotor_axial_partition.py` reads the original ASCII polyMesh and
saved pressure-corrected `phi`. Its own planar shoelace formula supplies face
areas and centroids; it does not call the aerodynamic specialist's polygon
reducer. It independently selects all internal faces whose vertices lie on the
plane, checks their owner/neighbour cell vertical extents, and orients flux with
`sign(Sf_z)` toward positive z. The actual field dimensions, MRF origin/axis and
angular velocity, declared input hashes, mesh hashes and every primary CSV face
record must match. Because the checked frame axis is normal to this plane,
`(Omega cross Cf) dot Sf` is zero here. This is a checked geometric fact for
these cases, not a general rule for other cuts or frames.

Both pairs pass. Each banded plane contains 624 faces and each free-tip plane
816; each has 528 blade-passage faces. Maximum independent centroid disagreement
is 3.17e-14 m and maximum relative area disagreement 1.24e-12. Every signed face
flux agrees. Total cut flux differs from requested delivery by less than
7.26e-11 relative at 0.6 L/s and 4.45e-10 at 0.1 L/s; it also closes the actual
outlet flux within 7.19e-10. Declared audit thresholds are recorded in each JSON.

## Numerical observations and scope

The bins follow actual mesh vertex rings: 20–78, 78–80 and 80–81 mm. The banded
78–80 mm bin is solid and has no fluid faces. Polygonal area is integrated
without rescaling to the area of a circular annulus.

| Delivered flow | Geometry | Net axial flux outside blade tip, m³/s | Fraction of delivery |
| --- | --- | ---: | ---: |
| 0.6 L/s | Banded | +5.80940773e-8 | +0.00968235% |
| 0.6 L/s | Same-blade free tip | +1.11033630e-5 | +1.85056049% |
| 0.1 L/s | Banded | −4.72886871e-8 | −0.04728869% |
| 0.1 L/s | Same-blade free tip | +1.49926130e-6 | +1.49926130% |

At 0.1 L/s every banded outer-gap face carries reverse axial flux on this cut.
The banded blade-passage net flux consequently exceeds delivered flow by about
0.0473%, without violating conservation. Both blade passages contain forward
and reverse faces: reverse flux magnitudes are 7.24410e-6 and 1.04770e-5 m³/s for
banded and free tip respectively. The free-tip outer bins also contain both
signs. JSON retains each positive sum, reverse magnitude and net sum separately.

The boundaries are polygonal vertex-ring topology, not exact circular-radius
clipping. Actual polygon chords in the nominal 80–81 mm bin extend 20.96 μm
inside its 80 mm inner circle; the free 78–80 mm bin extends 20.39 μm inside
78 mm. These distances describe mesh geometry. They are not estimates of flow
error. No face crosses the declared vertex-ring bins.

One signed axial cut does not identify pressure-side-to-suction-side tip leakage,
a trajectory returning into the blades, mixing losses, transient stability or
physical fan benefit. In particular, a negative outer-gap cut flux is not by
itself a quantified reingestion measurement. The plane data do not qualify
spatial accuracy or validate the reduced closure model at a different Reynolds
number, flow, RPM or pressure station. All physical and spatial qualification
flags remain false.

## Reproduction

Run against preserved primary partition JSON files; they identify original
case roots and matching face CSVs. Relocate the complete archive before running
if necessary, preserving all original bytes.

```bash
PYTHONPATH=src python scripts/audit_rotor_axial_partition.py \
  PATH_TO_PRIMARY_BANDED/axial_partition.json \
  PATH_TO_PRIMARY_FREE/axial_partition.json \
  --output artifacts/independent_axial_partition.json
```

The receipt records audit source hashes, Python/NumPy versions, original input
hashes, primary result hashes, numerical thresholds and all resulting bins.
