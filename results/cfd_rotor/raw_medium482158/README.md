# Complete rejected medium-resolution rotor attempts

This archive preserves both complete original outputs from
[GitHub Actions run 48215836498](https://github.com/techrote/archimedefan/actions/runs/48215836498),
source commit `f39a5f34d7105f18ad0383cb82274f31e7e407a2`.
The jobs reached their declared 2,400-second solver timeouts before the
600-iteration endpoint. Both source receipts report return code -9 and
`timed_out: true`; the original failed reports and budgets remain unchanged.
The available complete saved flow states are 300 and 400. No target native
wall/force audit was completed, and no passing spatial comparison is inferred.

| Case | Cells | Original files | ZIP bytes | Raw parts |
|---|---:|---:|---:|---:|
| Banded | 686,400 | 62 | 181,174,920 | 26 |
| Same blades, free tips | 738,624 | 62 | 194,957,384 | 28 |

These were the factor-two refinements of the first accepted matched coarse
condition: full-housing Q=0.0006 m3/s and rotation magnitude 10 rpm. Both original
coarse terminal pressure rises were negative. The unchanged selection rule,
original source archive hashes, initialization records, model inputs and
numerical controls are retained in the CI and case manifests. Numerical inputs
are not physical operating recommendations.

The 124 retained files include the actual generation and flow meshes, warm-start
and geometry preparation records, initial and saved flow fields, full solver
and orchestration logs, source snapshots, numerical failure reports and runtime
package receipt. Raw force history, where present, remains part of the rejected
attempt; retaining it does not qualify a final-state force or efficiency result.
Every original file's bytes are preserved. New ZIP metadata and its member prefix
are normalized and recorded, while all source reports remain verbatim.

## Integrity and reconstruction

Each case's `manifest.json` records every original member, ordered segment,
byte count and SHA-256. `archive_execution_receipt.json` records the actual
CRC/member checks, unchanged original tree and successful reconstruction.
`download_provenance.json` independently checks the expected API artifact
digest, nested ZIP, extracted members and retained archive members. The original
downloader receipt is also retained. All these archive checks passed; they have
no numerical acceptance meaning. The [index](archive_index.json) contains the
complete ZIP hashes, timeout details, measured sampled RSS and predecessor links.

Each raw part is at most 7,000,000 bytes. To reconstruct the banded case:

```sh
python scripts/reassemble_force_evidence.py \
  --manifest results/cfd_rotor/raw_medium482158/banded/manifest.json \
  --output artifacts/rotor-medium482158-banded.zip
```

Use the free-tip manifest to reconstruct its ZIP separately. After extraction,
the flow case is under `evidence/artifacts/refinement/flow/`, with adjacent
mesh-generation and orchestration evidence. The standalone reader checks all
parts and the complete archive before publishing the reconstruction.

The exact download-verification source is retained as `verification_source.py`,
whose hash matches both provenance receipts. Archiving executed no CFD solve,
changed no declared budget or threshold, and rewrote no failure record. The
original accepted coarse files and native overlay remain at
[raw_pilot5291](../raw_pilot5291/README.md). Spatially accepted geometry alone
does not establish a converged medium flow solution or a physical fan result.
