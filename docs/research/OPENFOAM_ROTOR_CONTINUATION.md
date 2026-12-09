# Fixed continuation of the retained lower-flow attempts

The original four 2,000-iteration runs remain independent experiments with
their original failed verdicts. This protocol permits exactly one new
continuation from each complete 2,000 state to total iteration 3,000.
There is no automatic further extension and no change to convergence limits.

The three original cases reviewed before this declaration show steadily
decreasing residuals over the last 1,000 iterations. For example, the banded
Q = 0.0003 m³/s pressure residual falls from about 2.89e−5 at iteration 1,000
to 3.65e−7 at 2,000. This motivates a bounded continuation; it does not assume
that another 1,000 iterations will satisfy every criterion. A fourth source
is accepted for continuation only if the runner proves its complete original
1,900/2,000 fields and normal solver return.

## Exact changes and provenance

The fixed restart runner checks original input, actual mesh, field and
receipt hashes. It requires the original acceptance-criteria dictionary,
the original executable hash, and the completed exact runtime qualification.
It copies the exact saved U, p and phi without interpolation or rescaling.

Only controlDict startTime and endTime change, from 0/2000 to 2000/3000.
startFrom remains startTime. Every physical and numerical dictionary,
boundary field, mesh and output cadence remains unchanged. The original
case is never edited. A separate predecessor_state/2000 copy retains the
starting field bytes even if unchanged purgeWrite 2 removes the working
numeric-time copy after later writes.

The new case records original failed status, source/log/input hashes,
restart controls, iteration endpoints, runtime hashes and the explicit
absence of further automatic extension. It checks the predecessor and
retained starting state again after execution. The final flow reducer uses
the same residual, state-change, pressure, cellwise flux and reversal limits.
The original failed attempt is not relabeled if the continuation succeeds.

## Native force and wall audit

The qualified native audit runs only after the continued flow passes.
It independently verifies actual native geometry, full moving-wall velocity,
frame-appropriate impermeability and the unchanged copied U/p/phi fields.
Native forces are replayed on the last two saved states with the exact
qualified executable and libraries. The CI wrapper also requires the
separate native axial-moment component-change limit of 1e−5.

A passed continuation remains a coarse steady laminar periodic model result.
It does not establish spatial convergence at that duty, a physical fan curve,
stability, noise performance or rotor safety. Finite values in failed final
states remain diagnostics rather than accepted performance points.

## Pinned original artifacts

The ready four-job workflow downloads the original outer GitHub artifact
ZIP through the Actions API with read-only permissions. It checks the exact
previously retrieved SHA-256 and byte count before any extraction, requires
the outer inventory to contain only rotor-evidence.zip, verifies both CRCs,
and records the inner SHA. The pinned outer bytes uniquely fix the inner
archive even when no separate local extraction was possible during a
workspace outage. The source run is 48214225573, source commit
bfa12a8abd1c626cfc87b31aea2f501fb786861a.

| Variant | Q [m³/s] | Original artifact ID |
|---|---:|---:|
| Banded | 0.0001 | 16243786956 |
| Banded | 0.0003 | 16243421459 |
| Same blades, free tip | 0.0001 | 16243985824 |
| Same blades, free tip | 0.0003 | 16241374697 |

scripts/ci_rotor_continuation.py orchestrates the pinned extraction,
scripts/resume_openfoam_rotor.py performs the fixed continuation, and
.github/workflows/rotor-continuation.yml supplies the complete matrix.
Preparation, actual execution, a rejected continuation and accepted
flow/native checks have distinct saved statuses.

The runner's two control-preservation tests and an actual generate-only
preparation of the banded Q = 0.0003 predecessor passed before the local
workspace outage. That preparation solved no flow equations; its source
and case receipts will be retained when the workspace is readable again.
The CI continuation is not claimed executed merely because these files
have been published.
