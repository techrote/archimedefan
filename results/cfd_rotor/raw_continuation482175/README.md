# Complete rotor continuation evidence

This directory preserves all four actual continuation outputs from
[GitHub Actions run 48217576009](https://github.com/techrote/archimedefan/actions/runs/48217576009),
source commit `7d0aae1ae83c61343208bba232264fddb6b8876c`.
The fixed continuation from iteration 2000 to 3000 passed the declared flow,
native wall/geometry and load-change protocols in each case. It used the
original saved fields; the original failed attempts and their reports remain
separately retained. No automatic further extension is represented here.

| Case | Prescribed full-housing Q (m3/s) | Original files | ZIP bytes |
|---|---:|---:|---:|
| banded_q0001 | 0.0001 | 99 | 42,638,606 |
| banded_q0003 | 0.0003 | 99 | 42,961,607 |
| free_q0001 | 0.0001 | 99 | 45,523,402 |
| free_q0003 | 0.0003 | 99 | 45,534,937 |

The 396 retained files include each complete continued flow case, preserved
2000 state and predecessor receipts, actual 2900/3000 fields, native C/V fields
and qualified force replay outputs, copied native postprocessing case, source
snapshots, full logs, orchestration receipts and the runtime package receipt.
Every source file is preserved byte-for-byte; ZIP metadata and the archive
prefix are normalized and stated in the manifest.

Passing iterative/native checks is distinct from spatial convergence. These
remain coarse, laminar, periodic diagnostic calculations with an explicit
geometry exception. The original gap-fidelity limitation remains, and the
receipts mark spatial and physical fan qualification false. A retained force
table does not establish a completed energy balance or physical efficiency.
The prescribed rotation and flow are numerical inputs, not operating limits.

## Provenance and reconstruction

Each full ZIP is retained as seven raw binary parts of at most 7,000,000 bytes.
The [index](archive_index.json) lists every complete archive hash, source
artifact identifier, predecessor link and original/current numerical status.
Each case directory contains a full member/segment manifest, the executed
archive/reassembly receipt, the independent downloaded-artifact provenance
receipt, and the original downloader receipt. All outer/nested ZIP CRCs,
individual member hashes and actual segment reconstructions passed.

For example:

```sh
python scripts/reassemble_force_evidence.py \
  --manifest results/cfd_rotor/raw_continuation482175/banded_q0001/manifest.json \
  --output artifacts/rotor-continuation482175-banded-Q0.0001.zip
```

Use each case's own manifest and extract the resulting ZIPs into separate
directories. The continued case is under
`evidence/artifacts/continuation/flow/`, and its native replay evidence is under
`evidence/artifacts/continuation/native_target/`. The shared segment reader
checks every part and the complete archive before publishing its output.

The original failed 2000-iteration attempts are preserved at
[raw_lowq482142](../raw_lowq482142/README.md). The source-run fields inside the
continuation's `ci_execution.json` identify those predecessor artifacts; the
current continuation run/source head are recorded in this archive's index and
manifest. The exact download-verification source used here is retained as
`verification_source.py`, with matching source hashes in each provenance receipt.

Archiving executed no flow solver and changed no source report. See the
[archive protocol](../../../docs/research/NUMERICAL_EVIDENCE_ARCHIVES.md)
for the implemented integrity checks and the distinction between archive
integrity and numerical acceptance.
