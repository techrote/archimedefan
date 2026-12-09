# Inspecting the executed OpenFOAM evidence

The laboratory's **Executed CFD** tab reads the eight committed annular
base-flow executions. It displays their saved velocity profiles alongside the
closed-form annular solution. Loading this tab does not launch a solver, and
editing the Geometry tab does not change these fixed cases.

The record contains six radial-refinement cases (16, 32 and 64 radial cells for
each of two annuli) and two additional angular refinements. The finest narrow
case is reused as the third angular level; it is counted once. The velocity
curves come from the archived CSV values, averaged across cells at the same
radial level. The listed L2 errors remain the original all-cell-sample norms.
Throughflow comes from the pressure-corrected face flux, phi, rather than
integration of the displayed curves.

## Integrity and interpretation

Before displaying evidence, the backend checks the raw ZIP's SHA256 and byte
count against the execution receipt. The analytic equation module must match
the hash recorded for the executed benchmark. The independent audit must name
the exact summary embedded in that archive. Each selected CSV is checked for
its expected columns, finite values, radial count and increasing radius.
Hashes establish consistency with the supplied receipt; they are not an
authenticated signature.

The repository declares LF equation and interface source line endings on
every platform, including Windows. Other evidence files retain their exact
recorded bytes, including CSV files written with CRLF. The reader does not
silently normalize a changed equation file.

The analytic overlay is evaluated at the saved mesh-derived radial locations.
No archived OpenFOAM velocity is replaced by an analytic value. If evidence is
missing or inconsistent, the viewer reports that state and does not synthesize
a solver result. The API accepts no geometry, boundary-condition or file-path
overrides for this operation.

The 0.2% bulk verification gate applies to the finest radial case for each
annulus. Coarser cases deliberately retain their larger errors. The audit
verifies a low-Reynolds-number annular base flow; it does not validate a
blade-resolved fan, finite ring ends, turbulence, acoustics, or structural
safety. See [the benchmark method](OPENFOAM_BENCHMARK.md) and
[the independent review](OPENFOAM_AUDIT.md).

## Export and reproduce

The JSON download includes all eight cases, their boundary inputs, original
verification rows, source hashes and the independent audit. An exported SVG
also embeds the complete calculation record and the selected case identifier.
The desktop laboratory serves only local assets and these archived records.

Run the independent solver again with:

```sh
python scripts/run_openfoam_annulus.py --angle-study --output artifacts/new-openfoam
python scripts/audit_openfoam_evidence.py --case-root artifacts/new-openfoam --output artifacts/new-openfoam-audit.json
```

These commands require an installed compatible OpenFOAM environment. A new
execution is separate evidence; it does not silently overwrite the committed
archive shown by the viewer.
