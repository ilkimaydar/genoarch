# IMP05 patch notes: changes to shared files (proposed, not applied)

IMP05 adds only `packages/genoarch_phenotyping/` and this note. The shared files below were not edited; an integration agent applies the changes if the
owner wants the package in the repository's checks. This branch is stacked on IMP01 (`impl-imp01-2026-12-23`), so the proposals continue
`docs/impl/IMP01/PATCH_NOTES.md`: where a line is already proposed there, it is shown here as context. What was run from the repository root: the lint
command and the test commands these changes would add (counts are in the report). No workflow was run.

## 1. `requirements-dev.txt` (nothing beyond IMP01's two lines)

The package tests need `hypothesis` and `jsonschema`, the two libraries IMP01 already proposes. `numpy` and `pydantic` are in `requirements.txt`.
Without hypothesis the package skips its property test file by itself (`conftest.py`); without jsonschema the schema tests fail at import.

## 2. `.github/workflows/ci.yml` (lint the package and run its tests in their own step)

```diff
       - name: Lint
         run: |
-          ruff check core api scripts tests
+          ruff check core api scripts tests packages/genoarch_schema packages/genoarch_phenotyping
           node --check web/js/engine.js
@@
       - name: Tests (core, API, JS parity on the mini fixture, real-index smoke test)
         run: python -m pytest -q
+      - name: Tests (packages/genoarch_phenotyping)
+        run: python -m pytest -q packages/genoarch_phenotyping
```

If IMP01's patch is not applied, leave `packages/genoarch_schema` out of the lint line. The package's tests that need the real index
(`web/data/index.json.gz`) skip when it is absent; the index is committed, so in CI they run.

## 3. `Makefile`

```diff
 test:             ## pytest: core, API, JS parity on the mini fixture
 	$(PY) -m pytest -q
+	$(PY) -m pytest -q packages/genoarch_phenotyping
@@
 lint:             ## ruff and node --check, as in CI
-	ruff check core api scripts tests
+	ruff check core api scripts tests packages/genoarch_phenotyping
```

## 4. `docs/ARCHITECTURE.md` (optional one line in the package list)

Add: `packages/genoarch_phenotyping: Step 1 deterministic parts (1a lexical text-to-HPO proposer, 1b normalisation, 1d specificity gate), typed s1a/s1b/s1d
outputs and their JSON Schemas; depends on pydantic and numpy, and reads core/ and packages/genoarch_schema; README in the folder.`

## 5. Findings for the integration agent

* **Sessions.** The package has no `tests/__init__.py` and its test files are prefixed `test_phen_`, so it collects in the same pytest session as the
  repository's own tests (`pytest tests packages/genoarch_phenotyping`) and as IMP01's package. Separate steps are still proposed above, to keep the
  repository's own tests free of the two extra libraries.
* **An IMP01 test fails on Python 3.11 and 3.12 (not edited here).** `packages/genoarch_schema/tests/test_no_network.py::
  test_the_main_functions_run_in_a_process_where_the_socket_module_cannot_be_imported` blocks the `socket` module and then imports the package;
  with pydantic 2.14.4 on Python 3.11 and 3.12 the import reaches `importlib.metadata`, which imports `email`, which imports `socket`. It passes on
  Python 3.13.18 (the interpreter IMP01 used). The workflow runs Python 3.12, so applying IMP01's CI step as written would fail there. A scratch run of
  the same subprocess code with `import importlib.metadata` placed before the line that blocks `socket` exited 0 on Python 3.11 (the test file itself
  was not changed). This is a suggestion for IMP01's owner.
* **Python 3.10.** No 3.10 interpreter exists in this environment. The package was run on 3.11, 3.12 and 3.13; its test suite scans every file with
  `ast.parse(feature_version=(3, 10))` and for library names newer than 3.10 (`tests/test_phen_hygiene.py`). Running it on 3.10 is still an open step.
* **Tables follow the index.** `data/aspects.json` and `data/replaced_by.json` are HPO release 2026-12-09; the shipped index is 2026-09-01. When the
  index is rebuilt, rebuild the tables with `tools/build_hpo_tables.py` and the golden files with `tools/make_golden.py`, and review the diffs.
* **Wiring.** Nothing in `api/` or `web/` calls the package. Where Step 1 is wired in is an integration decision (the core `phenopackets.py` remains
  the Step 1 reader).

## Things that need no change

* The root `pyproject.toml`: the package has its own `pyproject.toml` and `conftest.py`, and ruff finds the root settings by itself (line length 160, rules E, F, W, I).
* `core/` is untouched and stays numpy-only; the package imports from it, never the reverse.
* `.gitignore`: hypothesis writes its own ignore file inside `.hypothesis/`.
