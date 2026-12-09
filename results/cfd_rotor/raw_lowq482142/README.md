# Original low-flow rotor attempts

This archive retains complete original outputs from GitHub Actions run
[48214225573](https://github.com/techrote/archimedefan/actions/runs/48214225573),
source commit `bfa12a8abd1c626cfc87b31aea2f501fb786861a`.
The original numerical reports are retained without edits. All four original
attempts are preserved here, including their failed acceptance outcomes.

| Case | Prescribed full-housing Q (m3/s) | Original numerical outcome | Files | ZIP bytes |
|---|---:|---|---:|---:|
| Banded | 0.0001 | `executed_criteria_not_met` | 57 | 18,760,587 |
| Banded | 0.0003 | `executed_criteria_not_met` | 57 | 18,782,845 |
| Same blades, free tips | 0.0001 | `executed_criteria_not_met` | 57 | 19,981,618 |
| Same blades, free tips | 0.0003 | `executed_criteria_not_met` | 57 | 19,921,382 |

All four solvers reached 2,000 iterations with return code zero and no timeout.
Their original declared convergence criteria were not met. Solver completion
and archive integrity do not make their terminal diagnostic pressures eligible
pressure-flow performance points. No curve or geometry ranking is inferred.
The coarse gap-fidelity and periodic-model limitations also remain.

Each case contains all files from its downloaded evidence tree: original
flow and generation meshes, initial and 1900/2000 fields, dictionaries, full
logs, force histories, source snapshots, numerical reductions, CI orchestration
receipts and the runtime package receipt. Failed numerical reports are preserved.
The new ZIP metadata and member prefix are normalized and documented; every
original file's bytes remain identical.

## Integrity and reconstruction

Each ZIP is retained as three raw segments of at most 7,000,000 bytes. Its
`manifest.json` records every member and segment size/hash, the original outcome
observations and the actual saved-state inventory. `archive_execution_receipt.json`
records successful ZIP CRC/member checks, unchanged source files and exact
segment reconstruction. `download_provenance.json` independently links the
expected outer artifact digest, its nested ZIP, every extracted member and
every archived member. The [index](archive_index.json) provides full archive
hashes and artifact identifiers.

For example, reconstruct the banded case with:

```sh
python scripts/reassemble_force_evidence.py \
  --manifest results/cfd_rotor/raw_lowq482142/banded_q0003/manifest.json \
  --output artifacts/rotor-lowq482142-banded-Q0.0003.zip
```

Use the corresponding manifest for each other case. Extract each ZIP into a
separate directory. Its case is under `evidence/artifacts/rotor/flow/`; the
neighboring generation mesh and orchestration/runtime receipts are retained.
The segment reader verifies every part and the complete archive before
publishing the reconstructed output.

The executed writer and independent download-chain verifier are
`scripts/archive_numerical_evidence.py` and
`scripts/verify_downloaded_evidence.py`. Neither executes a numerical solver
or changes a source report. See the
[archive protocol](../../../docs/research/NUMERICAL_EVIDENCE_ARCHIVES.md)
for the reproducible method and its control checks.

The historical `BINARY_CHECKPOINT.json` records an intermediate publication
interruption. The complete four-case index and per-case manifests supersede
that temporary state; the original numerical reports remain unchanged.

The exact download-verification source used for these four receipts is retained
as `verification_source.py`; its SHA-256 matches each receipt. The current
general helper additionally accepts explicit nested artifact filenames for
other numerical campaigns.
