# Rejected actual medium rotor attempts

Both declared factor-two target cases executed their mesh checks,
qualified-runtime native-cell-centre initializer and actual simpleFoam
solve. Both were terminated by the unchanged 2,400-second solver budget
before reaching the declared 600 iterations. Their only final complete
saved states are 300 and 400. The source campaign is Actions run 48215836498,
commit f39a5f34d7105f18ad0383cb82274f31e7e407a2.

`summary.json` and each `rejection_audit.json` retain exact budget records,
last begun/completed iterations, checkpoint U/p/phi hashes, source/input
provenance and finite last-log residual diagnostics. Original receipts are
copied byte for byte. The last-log excerpt is an explicitly partial excerpt;
the full original log SHA-256 is in the unchanged solver receipt and the
complete log remains in the raw artifact archive.

The read-only check called the existing frozen
`scripts/run_openfoam_rotor.py:inspect_case` with the original manifest and
`write_reduction=False`. It refused both incomplete endpoints with the
recorded exception. No manifest, boundary, numerical scheme, threshold or
field was altered, and no flow solve was rerun. The final twenty logged
pressure solves also retain residual maxima above the unchanged 1e-7 gate.
These residuals are diagnostic evidence of unfinished convergence, not a
substitute for the missing complete endpoint/state audit.

Neither case entered target native wall/load replay. These targets are
excluded from pressure/shaft-input plots and provide no grid-independence,
spatial-error interval, physical performance ranking or rotor qualification.
See `docs/research/OPENFOAM_ROTOR_RESULTS.md` for the exact table and the
68-versus-32 axial-cell refinement distinction.
