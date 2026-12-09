# Retaining complete numerical evidence

`scripts/archive_numerical_evidence.py` preserves complete source trees without
running a solver, changing a field or rewriting an outcome report. It accepts
successful, failed and incomplete attempts. A successful archive check means
that the retained bytes match the source; it has no numerical acceptance meaning.

## What is preserved and verified

Every regular source file is included, including inputs, exact meshes, source
snapshots, logs, execution receipts, saved fields, force histories and failure
reports. The source directory must be nonempty and contain no symbolic links.
The destination must be fresh and outside the source tree. Files are hashed
before copying and again afterward; a changed inventory aborts the operation.
Every ZIP member is checked against its original SHA-256 and size, and all ZIP
CRCs are checked. ZIP timestamps and file permissions are normalized; file
contents remain unchanged. The normalized archive metadata is stated explicitly.

The complete ZIP is split into ordered raw segments of at most 7,000,000 bytes.
The manifest records each segment's position, size, SHA-256 and expected Git
blob digest, and the full archive's size and SHA-256. The existing standalone
segment reader then performs an actual reconstruction and full comparison.
The temporary reconstruction is removed after verification; the complete ZIP
and all parts remain. The execution receipt distinguishes these integrity
checks from any scientific result.

The manifest also inventories the actual `U`, `p` and `phi` files in numeric
state directories. It records missing fields and preserves incomplete states.
The zero directory is identified separately. Original status/error values from
known numerical reports are copied as observations, with their source hashes.
An unreadable report is retained as raw bytes with a read error; it is not
replaced with a fabricated result. A missing final state or rejected numerical
case is therefore still archivable.

## Usage

After reconstructing an original rotor ZIP into a fresh directory, an example
archive command is:

```sh
python scripts/archive_numerical_evidence.py \
  --source recovered/banded/flow \
  --output artifacts/archives/banded-case \
  --label banded-case \
  --workflow-run-id 48209217795 \
  --evidence-kind original_rotor_case
```

Use the exact source-tree path and workflow metadata for the evidence being
preserved. `--source-commit` optionally records an exact 40-character source
commit. For newly downloaded CI evidence, using the whole extracted artifact
subtree also retains orchestration logs, executable receipts and runtime
package checksums that can sit outside the flow-case directory. Each independent
variant, prescribed flow and mesh level receives its own archive label.

The output contains `manifest.json`, `archive_execution_receipt.json`, a complete
ZIP and its numbered `.partNN` segments. The raw segments and the two JSON
receipts are sufficient for durable reconstruction. Do not publish both a
complete ZIP and its segments unless a separate direct-download file is useful.

```sh
python scripts/reassemble_force_evidence.py \
  --manifest artifacts/archives/banded-case/manifest.json \
  --output recovered/banded-case.zip
```

The segment reader uses Python 3.10 or later and the standard library. The
archive writer additionally uses the repository's two standard-library archive
helpers; it does not require OpenFOAM. The segment reader's historical filename
does not restrict it to force data. Both scripts support the documented
`sha256_segmented_binary_v1` format.

## Executed archive controls

[generic_archiver_validation.json](../../results/cfd_toolchain/generic_archiver_validation.json)
records two executed checks of the generic writer. The actual original banded
case retained all 40 member hashes exactly, including both 1900 and 2000 states,
and passed ZIP and segment-reconstruction checks. A separate, explicitly
synthetic interruption fixture retained its failed status and a state missing
`p` and `phi`; the writer did not synthesize those fields. A nested destination
was rejected before it was created. No numerical solver was executed in these
controls. The synthetic fixture is archive-control data, not CFD evidence.

## Existing complete archives

The [original rotor pilot archive](../../results/cfd_rotor/raw_pilot5291/README.md)
retains the original coarse cases and the later native replay overlays as
separate evidence. The [native force verification archive](../../results/cfd_toolchain/raw/README.md)
retains the exact completed eight-case force-qualification CI artifact. Actual
[audited CAD exports](../../results/geometry/AUDITED_MODELS.md) retain the
individual fused geometry outputs with corresponding parameters and receipts.

Saved-field replay output must retain its link to the original field hashes,
qualified runtime and exact auditor source. An archive cannot turn a converged
iteration history into spatial convergence, establish physical fan performance,
or qualify a manufactured rotor.

## Download-to-archive provenance

`scripts/verify_downloaded_evidence.py` checks a downloaded GitHub artifact
against its expected outer SHA-256, checks that the nested evidence ZIP matches
the outer ZIP member, and compares every nested member with both the extracted
file and the new archive's manifest. It checks CRCs, exact member sets and
individual hashes. This was executed for all four original low-flow attempts;
[their complete archive](../../results/cfd_rotor/raw_lowq482142/README.md)
retains 228 source files and every original failed numerical outcome.

Normalized archive metadata can change the ZIP's digest while preserving every
source file. The separate download provenance receipt records both digests and
checks the exact member correspondence. It does not infer numerical acceptance.

The separately retained
[continuation campaign](../../results/cfd_rotor/raw_continuation482175/README.md)
preserves complete 3000-state calculations and their actual native replay
outputs, including the predecessor failures and unchanged 2000 restart states.
Explicit nested ZIP filename options let the same download verifier check
this artifact format. Each campaign retains its exact verification source
snapshot, whose hash matches its executed provenance receipts.
