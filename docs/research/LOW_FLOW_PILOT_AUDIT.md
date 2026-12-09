# Independent audit of the four original lower-flow blade pilots

All four original lower-flow attempts completed their declared 2,000 solver
iterations, but **none passes the original velocity-change and residual
criteria**. The independent [terminal auditor](../../scripts/audit_openfoam_rotor_terminals.py)
reconstructed actual input/mesh hashes, both saved states, planar terminal
geometry, pressure, full-face flux closure and the unchanged original gates.
It did not execute a flow solver or reuse the primary aerodynamic reducer.
The [combined receipt](../../results/independent_review/rotor_lowq_originals_audit.json)
retains all four cases, failed and passing gates, fields and evidence hashes.

The fixed speed magnitude is 10 RPM. Delivery is net full-housing volume flow;
pressure is the outlet-minus-inlet area-mean static pressure between the
existing far duct planes. This observable includes duct losses and is not
standardized fan static pressure or the reduced model's ideal blade-passage
pressure. The selected inputs are numerical scenarios, not rotor test
instructions.

| Original case | Delivery, L/s | Velocity L2 change | Velocity maximum change | Maximum final pressure residual | Diagnostic terminal rise, Pa |
|---|---:|---:|---:|---:|---:|
| Banded | 0.1 | 3.0111e-5 | 3.9126e-5 | 2.2983e-7 | +0.000690228458 |
| Banded | 0.3 | 2.1883e-5 | 3.7662e-5 | 3.7311e-7 | −0.000340834727 |
| Same-blade free-tip | 0.1 | 3.3245e-5 | 6.1746e-5 | 2.8929e-7 | +0.000973737810 |
| Same-blade free-tip | 0.3 | 4.4702e-5 | 1.0406e-4 | 5.5203e-7 | +0.000119505116 |

Both velocity-change limits are 1e-5. The significant velocity-component and
pressure residual limits are 1e-7; the table's pressure residual is the largest
initial pressure residual over the final 20 solves. Each case also fails at
least one significant velocity-component residual check. Their pressure-state
change, terminal pressure-state change, delivered-flow, local flux and outlet
reverse-flow checks pass. A finite positive terminal pressure in three cases
does not override the failed criteria or create an accepted performance point.

The inlet pressure again uses the explicitly declared zeroGradient condition,
evaluated from actual owner-cell pressure where the saved optional value is
absent. Unlike the first 0.6 L/s pair's initial reader failure, these four
failures remain failures after a successful reduction: they are failures of
the declared discrete iteration criteria.

The original coarse gap-geometry qualification remains false. The independent
review reports no shaft efficiency, full energy balance, physical pressure
curve or comparison ranking. Neither small conservative-flux imbalance nor
positive pressure is a substitute for iteration and spatial qualification.

Any subsequent continuation must retain its own final iteration budget,
predecessor/copy hashes, source and acceptance result. An accepted continuation
would describe a new completed attempt on the same assumed model; it would
not retroactively change the original four 2,000-iteration classifications.

## Reproduce the independent reduction

With the four immutable raw case directories available:

~~~sh
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 \
python scripts/audit_openfoam_rotor_terminals.py \
  artifacts/lowq482142/banded_q0001/extracted/artifacts/rotor/flow \
  artifacts/lowq482142/banded_q0003/extracted/artifacts/rotor/flow \
  artifacts/lowq482142/free_q0001/extracted/artifacts/rotor/flow \
  artifacts/lowq482142/free_q0003/extracted/artifacts/rotor/flow \
  --output artifacts/review/rotor_lowq_originals_audit.json
~~~

The committed collection concatenates the already executed independent
receipts without rerunning any original case. Its source hashes identify the
same unchanged auditor and its consumed ASCII-field parsers. Absolute paths
identify this execution environment; file hashes identify the underlying
evidence after relocation.

## Independent audit of the fixed-budget positive-pressure continuation pair

A separately budgeted 1,000 additional iterations were executed on fresh copies
of each original 2,000-iteration state. The original attempts retain their
`executed_criteria_not_met` status. This independent review covers the two
0.1 L/s cases through iteration 3,000, using saved states 2,900 and 3,000; it does
not turn their earlier positive diagnostic pressures into accepted old points.

`scripts/audit_rotor_continuation.py` verifies both downloaded archive digests,
every recorded predecessor input/mesh/field hash against the original archive,
and the exact starting U/p/phi preserved outside the solver's purge directory.
The physical boundary data, mesh, viscosity, density, RPM, criteria and solver
settings remain unchanged. Only start/end control entries extend the budget;
there is no automatic further extension. Original and continuation solver logs
match their execution receipts. The independent terminal reader rechecks the
actual saved fields, residuals and pressure/flow observables. The qualified
native-force review separately checks raw replay tables, all original and copied
field hashes, exact executable/library hashes, full moving-wall velocity,
stationary-housing absolute flux and the signed axial torque scaling. Explicit
archive relocation arguments change paths, never evidence bytes or hash gates.

Both reviewed continuations pass every independent original iterative criterion
and native replay check. Their dimensional terminal values are:

| Geometry | Terminal static-to-static rise | Signed shaft input |
| --- | ---: | ---: |
| Banded | +0.690221538 mPa | +5.020608547 μW |
| Same-blade free tip | +0.973726891 mPa | +1.516959183 μW |

Velocity L2 changes over the last 100 iterations are 2.047e-7 and 1.962e-7;
maximum pressure residuals over the last 20 iterations are 1.556e-9 and 1.683e-9.
The independently reconstructed native axial-component changes are 5.019e-9 and
1.783e-8. Stationary-housing absolute flux closes within 4.06e-13 of sector
throughflow even though its relative-frame flux is nonzero on faceted surfaces.

These are coarse, conditional steady laminar numerical observations. They are
not spatially qualified, a physical fan curve, a standardized fan-static metric,
a closed energy balance or a structural operating recommendation. No efficiency
is reported. In particular, comparison of these 10 RPM, 0.1 L/s values with a
1,200 RPM reduced-model scenario would not validate the latter. Axial-cut
transport and reverse-flow observations are audited separately in
[ROTOR_AXIAL_PARTITION_AUDIT.md](ROTOR_AXIAL_PARTITION_AUDIT.md).

Complete independent receipt:
`results/independent_review/rotor_positive_continuation_audit.json`.

```bash
PYTHONPATH=src python scripts/audit_rotor_continuation.py \
  --case-roots CONTINUED_BANDED_ARCHIVE_ROOT CONTINUED_FREE_ARCHIVE_ROOT \
  --predecessor-roots ORIGINAL_BANDED_ARCHIVE_ROOT ORIGINAL_FREE_ARCHIVE_ROOT \
  --qualification results/cfd_toolchain/ci_48209636657/force_qualification.json \
  --saved-field-verification results/cfd_toolchain/saved_field_postprocessing.json \
  --runtime-executable PATH_TO_BYTE_IDENTICAL_QUALIFIED_SIMPLEFOAM \
  --output artifacts/independent_positive_continuations.json
```

The executable and its adjacent libraries are hashed for identity; this audit
does not execute them or solve flow.
