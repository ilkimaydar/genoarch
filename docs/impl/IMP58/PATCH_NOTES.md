# IMP58 patch notes: shared-file changes proposed, not applied

IMP58 added only new files under `packages/genoarch_refdata_runtime_ext/` and this note. It did not edit the root `pyproject.toml`, `Makefile`, `README.md`,
`.github/`, `docs/ARCHITECTURE.md`, `web/`, `core/`, `api/`, `scripts/` or the root `tests/`. The package runs and tests without any shared-file change.
The lines below are proposals for the integration agent; they are written as lines to add, not as a unified diff, and they were not applied or tried against the shared files.

## 1. Test the package (CI or Makefile)

Each package has its own `tests` package, so run one package per pytest process (two packages in one session would share the module name `tests`):

```
python -m pytest -q -p no:cacheprovider packages/genoarch_refdata_runtime_ext
```

The suite refuses sockets, writes nothing inside the repository (one test uses the pytest temporary directory), runs hypothesis with a fixed seed and 50 examples, and took 5 to 35 seconds on a loaded shared machine on Python 3.12 and 3.13.

## 2. Check the worked example and the acceptance gates (CI step)

```
cd packages/genoarch_refdata_runtime_ext
PYTHONPATH=.:../genoarch_schema:../genoarch_dag:../genoarch_prov:../genoarch_resources:../genoarch_interop:../genoarch_connectors \
  python -m genoarch_refdata_runtime_ext.worked_example | cmp - examples/worked_example.golden.json
PYTHONPATH=.:../genoarch_schema:../genoarch_dag:../genoarch_prov:../genoarch_resources:../genoarch_interop:../genoarch_connectors \
  python -m genoarch_refdata_runtime_ext.acceptance
```

`cmp` exits non-zero when the bytes differ; `acceptance` exits 1 on any FAIL and prints NOT RUN for AT3 and AT7 (they need tasks outside this scope).

## 3. Lint

`ruff check packages` (already proposed in IMP03's notes) covers this package; it passes with ruff 0.17.8 and 0.4.0 under the repository's settings (line length 160, rules E, F, W, I).

## 4. Docs and registers (words, not code)

- `docs/ARCHITECTURE.md`: one line under the packages list naming `genoarch_refdata_runtime_ext` (SF5 and SF6 leftovers, research use only, no network).
- Root `README.md`: no change needed.
- `docs/LICENCE_REGISTER.md`: no change from this package. It reads no register row and writes none; the reconciled class U of SF5 4.2 is kept apart from the register's single-row classes (IFC04 TH08 and TH09).

## 5. Things the integration agent should decide, not apply

- `meter.MeterEvent` is an integration shim for the SL06 `usage_event`; IMP33's `genoarch_replay` carries a second shim for the same event. Merge them when SL06 exists.
- `genoarch_schema` and `genoarch_dag` each define a `StageStatus` enum with equal values. `ClaimTable` uses the `genoarch_dag` one; compare by value across the boundary.
- A shared limiter (`SharedLimiter`) and cache (`SingleFlightCache`) exist here only as library objects. Wiring them into `genoarch_connectors` transports is a change to that package and was not made.
