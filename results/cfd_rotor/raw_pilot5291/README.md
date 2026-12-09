# Complete original helical rotor pilot cases

This directory preserves the original two coarse 60-degree sector cases from
GitHub Actions run [48209217795](https://github.com/techrote/archimedefan/actions/runs/48209217795).
Each reconstructed ZIP contains all 40 files from its original `flow/` directory:
initial fields, all mesh files, model and numerical dictionaries, source snapshots,
checkMesh and solver logs, input and execution receipts, native force histories,
and the complete `1900` and `2000` states, including `U`, `p`, `phi` and metadata.
All file contents are unchanged. ZIP timestamps and permissions are normalized;
this changes archive metadata, not case bytes.

| Case | Compressed bytes | Complete ZIP SHA-256 |
|---|---:|---|
| Banded | 15,175,098 | `73db1d4ceb857780ab35ac2edb43b0d7cbdecf55839b8884c2317fa3483b88b2` |
| Same exposed blades, free tips | 16,209,306 | `64d0872bc492568468e3329f09db4e595459fe6c59922edd910002b4f393a865` |

Each ZIP is retained as three raw binary segments, each at most 7,000,000 bytes.
The per-case `manifest.json` records ordered offsets, segment and full-archive
hashes, every original member hash, and the packaging script hash.
`archive_execution_receipt.json` records the actual successful member/CRC
verification, unchanged source inventory and exact reconstruction. Those are
archive-integrity checks; they add no physical or numerical qualification.

## Reconstruct the original files

From the repository root, run the existing standard-library segment reader with
an explicit manifest. The reader name reflects its first force-verification use;
it supports the same documented segmented-binary format used here.

```sh
python scripts/reassemble_force_evidence.py \
  --manifest results/cfd_rotor/raw_pilot5291/banded/manifest.json \
  --output artifacts/rotor-pilot5291-banded.zip
python scripts/reassemble_force_evidence.py \
  --manifest results/cfd_rotor/raw_pilot5291/same_blade_free_tip/manifest.json \
  --output artifacts/rotor-pilot5291-same_blade_free_tip.zip
```

Extract the two ZIPs into **different** directories; both contain a `flow/` case
root. The reader verifies every segment and the complete archive before
publishing the output and refuses to overwrite an unrelated existing file.
Python 3.10 or later is sufficient; OpenFOAM is not required for reconstruction.

## Preserve the original outcome

The original solver returned zero after 2,000 iterations in both cases. The
original `rotor_study.json` records `execution_failed` because its subsequent
scalar patch reader did not reconstruct the zeroGradient inlet-pressure patch,
which omits an explicit value. Its error message mentioned uniform patch values,
but that wording did not identify the actual missing-value condition. The later
reader reconstructs only a declared zeroGradient patch from its owner cells.
The original report is preserved verbatim. Later corrected read-only field reductions and
qualified native-force replays are separate results; they do not rewrite these
original case files. Raw force histories here are retained for provenance and
must be interpreted with the later executable/force-replay qualification.

These are deliberately coarse low-Reynolds-number diagnostic states with a
specified full-housing flow of 0.0006 m3/s and rotation magnitude 10 rpm. Neither
value is an operating recommendation. The coarse geometry fails the stricter
gap-fidelity gate, and the cases do not establish spatial convergence, a real
fan pressure-flow characteristic or a safe physical rotor. The common idealized
hub bore is closed within the rotor span; the computational geometry and
periodic-mode restrictions are recorded in each original case manifest.

The packaging operation is reproducible with
`scripts/archive_rotor_pilot_fields.py --source-pilot-root <original-pilot-root>
--output <fresh-directory>`. It reads the source cases, hashes them before and
after copying, checks all ZIP CRCs and member hashes, and executes exact segment
reassembly. It does not execute OpenFOAM or modify the source cases.

## Actual qualified saved-field replay outputs

[native_replay_overlays.zip](native_replay_overlays.zip) preserves the separate
native audits of these exact original saved states. It contains both actual
`C` and `V` fields, replayed force and moment tables, logs, cadence-only copied
control dictionaries, the exact auditor main-source snapshot, same-commit
helper snapshots, force qualification and separate flow reductions.

The 4,800,368-byte ZIP SHA-256 is
`699c11e858911b2feaccbaefaca66ccf3e609603deb6138a8ac0759e3e304aaf`.
The [overlay manifest](native_replay_overlays_manifest.json) records all 28
members and links both original archives. Every declared native output hash,
auditor source hash, original-field reference and ZIP member hash was checked.
The original audit did not separately hash imported helper modules; the overlay
identifies those as same-commit snapshots instead of claiming independent
runtime provenance for each helper.

The overlay is evidence for native geometry, wall conditions and saved-field
load extraction under the independently qualified runtime. It does not add
spatial convergence or physical fan validation. Original source cases and
saved fields were not changed, and archiving executed no flow solver.
