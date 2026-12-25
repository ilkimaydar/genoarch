# IMP01 patch notes: changes to shared files (proposed, not applied)

IMP01 adds only `packages/genoarch_schema/` and this note. The shared files below were not edited; an integration agent applies the changes
if the owner wants the package in the repository's checks. The files themselves were not edited or run; what was run, from the repository
root, is the lint command and the two test commands these changes would add (`ruff check core api scripts tests packages/genoarch_schema`,
`python -m pytest -q`, `python -m pytest -q packages/genoarch_schema`), and all three passed (counts are in the report).

## 1. `requirements-dev.txt` (the package tests need two more libraries)

```diff
 -r requirements.txt
 pytest>=8
 httpx>=0.27
 ruff>=0.4
+hypothesis>=6
+jsonschema>=4
```

`pydantic>=2.5` is already in `requirements.txt`. The floors for the two new lines are the major versions the package tests ran with
(hypothesis 6.177.3, jsonschema 4.26.0); older versions were not tried (UNVERIFIED). Without hypothesis the package skips its property test
files by itself (`conftest.py`); without jsonschema the schema tests fail at import, so install both in CI.

## 2. `.github/workflows/ci.yml` (lint the package and run its tests in their own step)

```diff
       - name: Lint
         run: |
-          ruff check core api scripts tests
+          ruff check core api scripts tests packages/genoarch_schema
           node --check web/js/engine.js
@@
       - name: Tests (core, API, JS parity on the mini fixture, real-index smoke test)
         run: python -m pytest -q
+      - name: Tests (packages/genoarch_schema)
+        run: python -m pytest -q packages/genoarch_schema
```

A single `pytest tests packages/genoarch_schema` also collects (1,342 tests were collected in one run), but separate steps keep the
repository's own tests free of the two new libraries. Give every package its own pytest call: two packages that each have a `tests`
package (the layout the brief asks for) cannot be collected in one session. A dummy second package was tried and failed with
`ModuleNotFoundError: No module named 'tests.test_x'`. The repository's own `tests/` has no `__init__.py`, so it can share a session with one
package. The CI workflow was not run (no workflow is run in this task).

## 3. `Makefile` (same two changes for developers)

```diff
 test:             ## pytest: core, API, JS parity on the mini fixture
 	$(PY) -m pytest -q
+	$(PY) -m pytest -q packages/genoarch_schema
@@
 lint:             ## ruff and node --check, as in CI
-	ruff check core api scripts tests
+	ruff check core api scripts tests packages/genoarch_schema
```

## 4. `docs/ARCHITECTURE.md` (optional one line in the package list)

Add: `packages/genoarch_schema: shared typed contracts (CaseSpec v2, CaseIntake and S19 triage, governance record, stage and run records,
canonical JSON, Phenopacket subset, JSON Schemas); depends on pydantic only; README in the folder.`

## Things that need no change

* The root `pyproject.toml`: `packages/genoarch_schema` has its own `pyproject.toml` and `conftest.py`, and ruff finds the root settings by itself.
* `core/` and `api/` are untouched; `core/genoarch_core/phenopackets.py` stays the Step 1 reader. The package's `from_phenopacket` is a second,
  stricter importer (it refuses on a contradiction or a wrong version and reports dropped paths); which one the web and API paths use is an
  integration decision.
* `.gitignore`: hypothesis writes its own ignore file inside `.hypothesis/`.
