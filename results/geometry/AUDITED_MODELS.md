# Actual audited CAD exports

[audited_cad_models.zip](audited_cad_models.zip) contains all eight comparative
rotor families as actual executed fused STL outputs, with matching editable
OpenSCAD source, parameter JSON, individual audits and the complete execution
witness. The archive is 9,362,539 bytes; its SHA-256 is
`f88113cf0fe6633b888ae9d7a763449aae09c533507aae7b2b9a37904ee4db56`.
The [archive receipt](audited_cad_models_archive.json) records every member's
size, hash and original source path. All members and ZIP CRCs were checked.

The included families are banded, small splitters, large splitters, same exposed
blades and housing, same rotor envelope, same blades and nominal clearance,
and the separate straight/swept conventional axial designs. STL and SCAD
coordinates are **millimetres**. The stationary housing is separate from the
rotor solid; same-blade and same-clearance rotor files are identical while
their housing parameters differ.

All eight families passed individually in the recorded attempts. The retained
full local campaign still records its interruption; this archive does not
rewrite that outcome. The geometric checks concern manifold topology, bounds,
volume and polar volume moment within the declared 0.5% discretization gate.
No manufacturing process, material strength, safe speed or physical rotor is
qualified, and no qualified STEP file is included.

The helical editable SCAD has a different direct-render twist tessellation from
the audited symmetric-loft exporter. Its source comments and the archive
README explain that distinction. After editing parameters, use the repository's
audited exporter and inspect the new receipt:

```sh
python -m archimedefan.cad path/to/parameters.json --output edited-model.stl
```

The actual STL files in this archive are the hash-matched audited outputs.
Their corresponding JSON configurations can be edited in the laboratory;
conventional axial configurations include the browser's geometry-family wrapper.
