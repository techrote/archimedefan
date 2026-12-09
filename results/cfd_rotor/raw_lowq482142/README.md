# Low-flow evidence: durable binary checkpoint

Two complete original case archives have been uploaded: banded at prescribed
Q=0.0003 m3/s and the same-blade free-tip reference at Q=0.0001 m3/s.
Each contains all 57 files from its original downloaded evidence tree.
Both original numerical outcomes are `executed_criteria_not_met`; these are
retained failed attempts, not eligible fan performance points.

The [binary checkpoint receipt](BINARY_CHECKPOINT.json) records the exact ZIP
sizes, SHA-256 digests, ordered part names, Git blob digests and source artifact
identifiers. Each ZIP consists of three raw parts. Concatenate its part01,
part02 and part03 files in that order, then verify the reconstructed byte count
and SHA-256 against the receipt before extraction.

All archive/member checks, actual reassembly, and the independent link from the
outer CI artifact through the extracted members completed locally. The executor
transport disconnected during publication. The complete per-member manifests
and execution receipts remain saved locally, and publication will resume when
that connection recovers. The free-tip Q=0.0003 archive is also verified locally
but its binary parts have not yet been published in this checkpoint; the fourth
artifact remains pending. This notice describes publication status only and
does not change any original numerical outcome.

The source run is
[48214225573](https://github.com/techrote/archimedefan/actions/runs/48214225573),
commit `bfa12a8abd1c626cfc87b31aea2f501fb786861a`.
