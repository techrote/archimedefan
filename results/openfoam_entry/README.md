# Executed finite-end OpenFOAM evidence

`finite_end_evidence.json` contains 22 completed final-study cases: 18 pass the declared iteration/flux criteria and 4 remain rejected for outlet reversal. Spatial sensitivity and the separate long-throat recovery screen are retained. `finite_end_rows.csv` is a compact numerical table; `finite_end_comparison.svg`/PNG are reproducible plots. Methods and interpretation are in `docs/research/OPENFOAM_ENTRANCE.md`.

Each `raw_cases/*.zip` preserves actual mesh, input fields/dictionaries, final solver U/p/phi, full logs, original status/audit receipts and execution sources where recorded. It also contains an `archive_content_sha256.json` inventory. Archive hashes and sizes are in the corresponding top-level receipt. `archive_integrity.json` records actual CRC, member-inventory and SHA-256 checks for every archive. Duplicate cell-profile CSVs are omitted because the actual fields and mesh reproduce them.

`development_history.json` adds five complete historical witnesses, including the original interrupted N32 rotating state, unresolved sharp-inlet grids and failed protocol/30 RPM pilots. Their status does not contribute to the 22 final-study case count. Original preliminary reports are kept verbatim under `development_reports/`. The final rotating N32 case is an explicit fresh-directory restart from the preserved 3100 state, not an uninterrupted 6000-iteration run.

Verify the complete delivered archive collection from the repository root:

```bash
python scripts/verify_openfoam_entry_archives.py
```

Extract each ZIP into its own fresh case directory, preserving its files. No absolute local path in a provenance receipt is required to read the contained inputs or fields. The independent audit script accepts a case directory directly. Re-running the original campaign uses fresh output directories and the documented official OpenFOAM 1912 environment; reading an archive does not itself rerun or validate the flow.

The model is a continuous rotating cylinder and stationary housing throat with explicit chambers. It does not model blades, finite rotating ring end faces, prototype reingestion, noise, rotor stability or structural safety.
