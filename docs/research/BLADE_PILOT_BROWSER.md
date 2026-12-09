# Fixed blade-pilot evidence card

The Executed CFD tab contains a distinct read-only blade-sector card alongside
the eight archived annular verification cases. It selects only the original
pilot_5291 pair. Later low-flow attempts do not enter that fixed record.

The card reads the source-pinned evidence index, exact original case manifests,
flow reductions, reduction receipts, native wall/force replay audits and force
qualification receipt. It checks every indexed file's length/hash, schema,
manifest and saved-field cross-links, replay runtime identity, actual pressure
summary and signed shaft-work relation. The index hash is pinned in
solver_evidence.py; replacing the evidence and index together requires an
explicit reviewed source change. These consistency checks are not an
authenticated signature or physical qualification.

The UI displays prescribed net housing delivery and RPM from the actual input
manifests, signed terminal static-to-static pressure in mPa, and signed rotor
shaft input in microwatts. Outcomes are read from the committed JSON records,
not hardcoded in JavaScript. It shows native/iterative audit passes separately
from false spatial and physical qualification flags. No efficiency value is
computed or displayed. Terminal pressure includes duct losses and has no
established equivalence to standardized fan static pressure or reduced-model
blade-passage pressure.

Geometry edits, annular case selection and numerical model settings cannot
modify the fixed records. The empty solver_evidence API payload is retained;
geometry, RPM and filesystem overrides are rejected. JSON export includes
the complete fixed inputs, reductions, native audits, qualification receipt,
file hashes and current display/API source provenance.

## Executed API and integrity checks

All nine focused tests passed in the recorded local run, including the actual
HTTP request boundary. The reader reproduces both archived signed outcomes
and the fixed 10 RPM / 0.0006 m³/s inputs. Python compilation and independent
V8 parsing of the JavaScript also pass. The [preflight receipt](../../results/browser/blade_pilot_preflight.json)
records the exact source and index hashes. No new flow solver was run.

The fixed index and byte-identical original case manifests are committed with
the reader. Their prepared-manifest status is retained as historical input
metadata; execution status comes from the linked actual reduction and native
replay receipts. Real-browser interaction checks are prepared for CI; their
execution status must be read from the corresponding browser receipt.

The focused unit suite covers source-pinned index changes, same-length
evidence tampering, a missing indexed file, numeric/schema rejection after a
deliberately re-pinned fixture, inconsistent reduction links, false physical
qualification claims, retained annular case counts and the HTTP input
boundary.

The real-browser qualification includes displayed sign/units against API
values, exact JSON export, index digest, geometry independence, the retained
eight-case annular selector, explicit qualification distinctions and mobile
layout. It can run independently of the older interactive workflows:

~~~sh
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONPATH=src \
python -m unittest discover -s tests -p 'test_blade_pilot_evidence.py' -v

OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONPATH=src \
python scripts/qualify_browser.py --focus blade-pilot --browser both \
  --output artifacts/browser-blade-pilot
~~~
