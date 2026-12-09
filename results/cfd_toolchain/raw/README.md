# Complete native-force CFD evidence archive

The five binary segments preserve the exact GitHub Actions artifact from
[run 48209636657](https://github.com/techrote/archimedefan/actions/runs/48209636657),
artifact 16241110120, executed at source commit
`dd7e83a8287ca5d736a108619c5790e448416f2a`.

This archive contains all eight actual qualified annular cases: meshes,
initial and converged fields, input dictionaries, native force/moment histories,
solver logs, manifests and the official-runtime download receipt. It remains
available in the repository after the hosted CI artifact expires.

The outer archive is 34,730,592 bytes, with SHA-256
`5ae2bd4b3b55f263598ae372569d11b14033fd4010832db0e6fe27ef318f79e1`.
Each segment is below 10 MB; `manifest.json` records its order, byte offset,
size and SHA-256.

From the repository root, using Python 3.10 or later:

```sh
python scripts/reassemble_force_evidence.py --output artifacts/native-force-ci48209636657.zip
python -m zipfile -e artifacts/native-force-ci48209636657.zip artifacts/native-force-outer
python -m zipfile -e artifacts/native-force-outer/force-evidence.zip artifacts/native-force-complete
```

The inner archive contains `artifacts/force-qualification/` and
`artifacts/openfoam-maintenance/download_receipt.json`. The reassembler checks
every segment and the whole archive before publishing the output, and refuses
to overwrite an unrelated existing file. Only Python's standard library is
needed. The source, runtime hashes, numerical gates and limitations are
documented in [OPENFOAM_FORCE_QUALIFICATION.md](../../../docs/research/OPENFOAM_FORCE_QUALIFICATION.md).

These are exact annular solver-verification cases. They do not qualify a fan's
performance or a physical rotor's structural safety.
