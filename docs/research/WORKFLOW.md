# Reproducible research workflow

This laboratory separates geometry, ideal-equation verification, uncalibrated
aerodynamic comparisons and measurement processing. No prototype CAD or calibrated
physical dataset was present at the starting commit. All supplied geometry is a
parametric proxy; the approximately 160 mm diameter and 60 mm depth are the only
dimensions taken from the original prototype notes.

## Environment and entry points

Python 3.12 is the qualification target on Linux and Windows. Install the pinned
numerical packages and then the editable local package:

```sh
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# Windows: .venv\Scripts\activate
python -m pip install -r requirements-lock.txt
python -m pip install --no-deps -e .
python -m archimedefan serve --open
```

`000SETUP.bat` and `000LAB.bat` provide the corresponding Windows source-package
workflow. They require an installed Python interpreter; they are not a native
application distribution. The web application serves its own HTML, CSS and
JavaScript and does not fetch a CDN. It binds to loopback only. Stop it with
Ctrl+C. `--port 8766` selects another local port.

Optional fused CAD uses the installed `openscad` executable. The optional STEP
path requires the separately pinned `requirements-cad.txt` environment and has
its own execution status. Do not infer STEP qualification from preview STL or
OpenSCAD success. The independent CFD runner requires a configured OpenFOAM
installation; its logs record the implementation/version actually used.

## One complete campaign

```sh
python -m archimedefan campaign --out artifacts/run-001 --samples 128 --seed 50401
python -m unittest discover -s tests -v
```

The output directory must be new or empty. This prevents a successful report
from accidentally including leftover files from another source revision. A run
writes source provenance first, then geometry, aerodynamics, annulus elasticity,
synthetic measurement processing and exportable scientific figures. The final
`manifest.json` records artifact paths, byte counts and SHA-256 values. A failed
stage leaves `failure.json` and the completed-stage list; it does not produce a
success claim for the uncompleted stage. A final numerical-source hash check
also rejects a campaign whose source changed during execution.

| Output directory | Contents and interpretation |
|---|---|
| `geometry/` | Eight comparative models, validation, continuous volume/inertia, optional fused-solid audits |
| `geometry_sweep/` | Declared 5,040-combination axes, continuous extrema, accepted/rejected reasons and independent integral checks |
| `aerodynamics/` | Fan scenarios, unsupported points, grid refinement, gap sweep, paired closure draws, equal-power matches and mechanism tradeoff |
| `duty_matching/` | Fixed useful flow/model static-to-static pressure, separately solved speed and shaft input, retained root scans |
| `structure/` | Ideal free-annulus FE/closed-solution verification, boundary assumptions and assigned material/dimension sensitivity |
| `tip_coupling/` | Separate dimensionless free coupling and added-mass counterexample; no identified physical frequencies |
| `measurements/` | Labelled synthetic observations, calibration covariance, paired comparisons, spectral example and nonlinear uncertainty study |
| `experimental_design/` | Assumed paired covariance, effect-specific planning, nonaveraging error floors, detection-assurance verification and preregistration template |
| `figures/` | Standalone scientific figures with scope and source metadata |

The generic campaign does not silently run full-rotor CFD or qualify a physical
rotor. Separate CAD and OpenFOAM runners make external executables and their
status explicit.

The source/evidence bundle checks both the campaign's artifact manifest and its
source hashes before packaging. Run from a Git checkout after tracking any new
source files:

```sh
python -m archimedefan bundle --campaign artifacts/run-001 --out artifacts/research.zip
python -m archimedefan verify-bundle artifacts/research.zip
```

The ZIP contains `source/`, `evidence/` and `bundle-manifest.json`. Extracted source
can run without Git. Package provenance does not attribute an ancestor checkout's
revision to an extracted folder. Internal checks detect inconsistent recorded
bytes; the self-contained manifest is not an authenticated signature.
Large CFD archives are streamed with bounded memory. The builder hashes the
exact bytes written and rejects changes to numerical source or campaign files
during packaging before publishing its output.

## Editable geometry

Use the Geometry tab to edit dimensions, blades, twist, sweep, ring, gap and
splitters. The three free-tip controls expose their changed area, clearance or
stationary bore in a matching table. Independent straight and swept axial
references use their own chord/pitch/section parameters. Their blade-element
performance is explicitly unavailable in this laboratory.

```sh
python -m archimedefan geometry --config configs/geometry-banded.json --out artifacts/my-geometry
python -m archimedefan.geometry_experiments --output artifacts/cad-comparison --fused
python -m archimedefan.cad configs/geometry-banded.json --output artifacts/custom-rotor.fused.stl
```

JSON is the editable parameter source. Preview OBJ and STL comprise closed,
overlapping parts. A Boolean union description does not, by itself, certify
tessellation accuracy. The qualified export report separately checks surface
topology, bounds, volume and polar moment against the continuous proxy. See
[GEOMETRY.md](GEOMETRY.md) for the exact command, resolution, acceptance criteria
and failed or unavailable export paths. These are computational geometry checks,
not manufacturing or structural acceptance criteria.

## Aerodynamic questions and matching

The Fan comparisons tab derives its geometry from the current helical parameter
set. The editable polar/loss coefficients are analyst assumptions. Invalid
incidence, root or other unsupported states remain null; the plot does not join
curves across an unsupported hole.

```sh
python -m archimedefan compare --geometry configs/geometry-banded.json --out artifacts/fan-scenarios.json
python -m archimedefan gap --out artifacts/annular-gap.json
```

Interactive duty tools answer two different questions:

- At the stated common speed and useful flow, how does the efficiency difference
  depend on paired, independently sampled closure assumptions? The complete
  assigned uniform ranges, seed, supported pair count and draws are exported.
- At a fixed useful flow and shaft input, what different numerical speed does
  each geometry require under those same nominal closures? The speed is solved
  separately; power residuals and unavailable roots remain visible.

Do not read scenario quantiles as physical uncertainty intervals. In particular,
a range concentrated on large ring windage coefficients will change the median
comparison by construction. The deterministic mechanism map avoids weighting a
scenario ensemble, but its contour still depends on an uncalibrated model.

The ring-gap tab solves a fully developed concentric laminar base flow and shows
its exact solution and refinement. A physically unstable or developing flow can
still have a well-converged base-flow calculation. The external-solver benchmark
is specified in [OPENFOAM_BENCHMARK.md](OPENFOAM_BENCHMARK.md); generated case files
alone are never labelled executed CFD.

## Structural and measurement boundaries

```sh
python -m archimedefan structure --config configs/structure_annulus.json --elements 128 --out artifacts/annulus.json
python -m archimedefan reduce my-observations.csv --config my-calibration.json --out artifacts/reduced.json
python -m archimedefan reduce my-observations.csv --config my-calibration.json --reference-group 0 --candidate-group 3 --matching '{"rpm":0.01}' --out artifacts/paired.json
```

The last command's shell quoting is for a POSIX shell; use appropriate quoting
in a different shell. The Measurements tab offers the same
operations without command-line quoting.

Every observation row requires `data_kind=synthetic` or `data_kind=measured`.
The software refuses to mix those categories. Supplying `measured` records the
user's label; it does not authenticate an instrument or calibration certificate.
Supply actual calibration references, units, uncertainty and correlations before
interpreting an experiment. Separate electrical and shaft efficiencies are
reported, and missing shaft torque remains missing. One independent settled
repeat is one row; raw DAQ samples are not independent repeats.

The annulus calculation contains no strength allowables, safe-speed calculation
or complete rotor attachment model. The measurement examples contain no physical
fan observations. Read [STRUCTURE.md](STRUCTURE.md) and
[EXPERIMENTS.md](EXPERIMENTS.md) before interpreting either output.

The Study design tab and `python -m archimedefan plan --config
configs/experiment_design.json --out artifacts/planned-study.json` expose a
prospective paired comparison. Its assumed covariance, nominal observations,
effect size and nonaveraging error floor determine the planning result. With a
Type B floor, the detection calculation is marginal assurance under assigned
bias distributions; it is not conditional frequentist power for one unknown
fixed calibration error. More repeats cannot identify separate leakage and
windage mechanisms from a rank-deficient design. See
[EXPERIMENT_DESIGN.md](EXPERIMENT_DESIGN.md) for the executed examples and scope.

## Qualification and provenance

The GitHub Actions workflow runs the numerical suite and complete campaign on
Linux and Windows, fused CAD audits, real Chromium/Firefox interactions, and the
independent OpenFOAM benchmark. Jobs upload raw records even when a check fails.
Inspect each job's conclusion: a passing numerical job does not imply that the
CFD or CAD job passed. CI artifacts expire; selected source-controlled numerical
records and the documented commands provide the durable research record.

Provenance records the Python/package environment, Git revision and dirty state,
and individual source hashes. Git revision alone is insufficient for an edited
working tree. Seeds reproduce the assigned scenarios under the recorded numerical
environment; timestamps and platform-specific binary artifacts need not be
byte-identical. The scientific values and tolerance-based verification checks
are the reproducibility targets.

Generated SVGs carry title, units, legend, scope and embedded calculation/source
metadata. Export the complete JSON alongside a figure when discussing a result.
The claim ledger in [EVIDENCE.md](EVIDENCE.md) distinguishes geometric consequences,
related external experiments, uncalibrated scenarios and unanswered questions.

## Reproduce a continuation without an expiring CI download

The original rejected lower-flow cases are retained as complete segmented
archives in the repository. After installing the numerical environment and the
documented Linux OpenFOAM dependencies, this example reconstructs one exact
predecessor and executes the declared single continuation:

```sh
python scripts/reassemble_force_evidence.py --manifest results/cfd_rotor/raw_lowq482142/banded_q0003/manifest.json --output artifacts/banded-q0003-original.zip
python -m zipfile -e artifacts/banded-q0003-original.zip artifacts/banded-q0003-original
python scripts/fetch_openfoam_maintenance.py --output artifacts/runtime
python scripts/resume_openfoam_rotor.py --source-case artifacts/banded-q0003-original/evidence/artifacts/rotor/flow --output artifacts/banded-q0003-continued --project-directory artifacts/runtime/prefix/usr/lib/openfoam/openfoam1912 --qualification-json results/cfd_toolchain/ci_48209636657/force_qualification.json --timeout 1800
```

Use fresh output paths. This runs 1,000 additional iterations, from the preserved
2,000 state to the fixed endpoint 3,000. It retains the original rejected status,
checks the qualified runtime and exact input/mesh/field hashes, and preserves a
separate immutable starting-state copy. It does not relax the original gates
or automatically extend again. A new execution must pass its own checks; the
stored historical pass is not assigned to a reproduction automatically.

Run the separate native audit only after the continued flow passes, following
[the continuation protocol](OPENFOAM_ROTOR_CONTINUATION.md). The same archived
predecessor can be inspected without executing a solver. See [archive
reconstruction and integrity](NUMERICAL_EVIDENCE_ARCHIVES.md) for all cases.

## Fixed useful flow and model pressure

The separate `duty` command and browser **Match flow and pressure** action solve
one speed per geometry, holding useful flow and the reduced model's
static-to-static pressure target. `campaign` also executes the 54-point default
duty grid and retains every supported-point root scan. See
[DUTY_MATCHING.md](DUTY_MATCHING.md) for observable definitions, numerical root
qualification and the difference from equal shaft input.
