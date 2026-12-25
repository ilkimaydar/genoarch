# IMP14 patch notes: changes to shared files (proposed, not applied)

IMP14 adds only `packages/genoarch_gov/` and this note. It is built on branch `impl-imp14-2026-12-23`, which starts from `impl-imp01-2026-12-23`: the
package imports `genoarch_schema` from IMP01, so the IMP01 branch must be merged first (or both together). The shared files below were not edited. What was
run from the repository root: `ruff check packages/genoarch_gov`, `python -m pytest -q packages/genoarch_gov` and `python -m pytest -q` (the root suite);
counts are in the report.

## 1. `requirements-dev.txt`

Already proposed by IMP01 (`hypothesis>=6`, `jsonschema>=4`); IMP14 needs the same two and nothing else. Without hypothesis `conftest.py` skips
`tests/test_properties.py` by itself; without jsonschema the acceptance row A01 is skipped and says so, and `tests/test_golden.py` has a test for that.

## 2. `.github/workflows/ci.yml` (lint, tests and the egress-call guard)

```diff
       - name: Lint
         run: |
-          ruff check core api scripts tests
+          ruff check core api scripts tests packages/genoarch_gov
           node --check web/js/engine.js
@@
       - name: Tests (core, API, JS parity on the mini fixture, real-index smoke test)
         run: python -m pytest -q
+      - name: Tests (packages/genoarch_gov)
+        run: python -m pytest -q packages/genoarch_gov
+      - name: Egress-call guard (outbound calls need a gate call or a reasoned allow comment)
+        run: python packages/genoarch_gov/scripts/check_gov_calls.py core api
```

(Add `packages/genoarch_schema` to the lint line and its own pytest step as IMP01 proposes.) Each package needs its own pytest call: both have a `tests`
package. The guard exits 1 on a finding. Run once, informationally, on the current tree it reported 0 findings in `core` (9 files), `api` (3 files) and
`scripts` (10 files); those folders hold no call to a network library. That result says nothing about code that does not exist yet, and the guard is a lint,
not a boundary (README, "The egress-call guard"). The CI workflow was not run.

## 3. `Makefile`

```diff
 test:             ## pytest: core, API, JS parity on the mini fixture
 	$(PY) -m pytest -q
+	$(PY) -m pytest -q packages/genoarch_gov
@@
 lint:             ## ruff and node --check, as in CI
-	ruff check core api scripts tests
+	ruff check core api scripts tests packages/genoarch_gov
+	$(PY) packages/genoarch_gov/scripts/check_gov_calls.py core api
```

## 4. `docs/ARCHITECTURE.md` (optional one line)

`packages/genoarch_gov: case-governance gate library (gov.check, DUO gate table, signed operator profile, append-only governance log, egress-call guard); depends on pydantic and genoarch_schema; no network, no database; README in the folder.`

## Things that need no change

* The root `pyproject.toml` and `.gitignore`: the package has its own `pyproject.toml` and `conftest.py`; hypothesis writes its own ignore file, and the
  package turns its example database off.
* `core/`, `api/`, `scripts/` and `web/` are untouched. No stage calls `gov.check` yet: wiring the gate into the stages, the attestation service, the
  governance table and the retention purge are other tasks.
