# IMP18 patch notes: changes to shared files (proposed, not applied)

IMP18 adds only `packages/genoarch_qa/` and this note. The shared files below were not edited; an integration agent applies the changes if the
owner wants the package in the repository's checks. The package imports `packages/genoarch_schema` (IMP01), so this patch is relative to the
branch `impl-imp01-2026-12-23` and needs IMP01 applied first.

## 1. `requirements-dev.txt` (the package tests need two more libraries; IMP01's note adds the same two)

```diff
 -r requirements.txt
 pytest>=8
 httpx>=0.27
 ruff>=0.4
+hypothesis>=6
+jsonschema>=4
```

`pydantic>=2.5` is already in `requirements.txt`. The tests ran with hypothesis 6.177.3, jsonschema 4.26.0 and pydantic 2.14.4; older versions were
not tried (UNVERIFIED). Without hypothesis the package skips its two property-test files by itself (`conftest.py`); without jsonschema the schema
tests are skipped at import and the T1 runner reports S09-AT1 as NOT_RUN. The package itself imports pydantic and `genoarch_schema` only, so it keeps
the A10 dependency rule. The T1 runner runs the stage specs' own example scripts in a sandbox; those scripts import numpy and scipy, so the
environment that runs `python -m genoarch_qa t1` needs both (the IMP18 environment had numpy 2.5.5 and scipy 1.18.1). `scipy` is not in the
repository's requirements; CI does not run the T1 runner, so it is not added here.

## 2. `.github/workflows/ci.yml` (lint the package, run its tests in their own step)

```diff
       - name: Install
-        run: pip install -r requirements-dev.txt
+        run: pip install -r requirements-dev.txt -e packages/genoarch_schema -e packages/genoarch_qa
       - name: Lint
         run: |
-          ruff check core api scripts tests
+          ruff check core api scripts tests packages/genoarch_qa
@@
       - name: Tests (core, API, JS parity on the mini fixture, real-index smoke test)
         run: python -m pytest -q
+      - name: Tests (packages/genoarch_qa)
+        run: python -m pytest -q packages/genoarch_qa
```

`genoarch-schema` is a local package, not on PyPI: install it before `genoarch-qa` (or put both folders on `PYTHONPATH`; `conftest.py` does that
for the tests). Give each package its own pytest call (two packages that each have a `tests` package cannot be collected in one session, as IMP01
found). Without `GENOARCH_SPEC_DIR` the tests that read the spec-owned example folders skip (13 tests); CI has no copy of `plan/stages`, so those
stay skipped there. The CI workflow was not run in this task.

Two things stay out of CI on purpose: the mutation self-check (`python tools/selfcheck.py`, several minutes) and the T1 runner over the real
examples (`python -m genoarch_qa t1 SPEC_DIR`, about a minute of processor time and three minutes of wall clock on the loaded machine; it needs the spec folders).

## 3. `Makefile` (same changes for developers)

```diff
 test:             ## pytest: core, API, JS parity on the mini fixture
 	$(PY) -m pytest -q
+	$(PY) -m pytest -q packages/genoarch_qa
@@
 lint:             ## ruff and node --check, as in CI
-	ruff check core api scripts tests
+	ruff check core api scripts tests packages/genoarch_qa
```

## 4. `docs/ARCHITECTURE.md` (optional one line in the package list)

Add: `packages/genoarch_qa: release-1 slice of the SL10 quality gate (criterion registry for S01 to S15, verdict engine, golden comparison,
leakage record, wording checks, T1 runner over the spec examples, numbers-moved generator); depends on pydantic and genoarch_schema; README in the folder.`

## 5. For the owner (decisions that are not file edits)

* The four readings of SL10 section 2 where the text is silent are listed in `packages/genoarch_qa/README.md` and in the docstring of
  `genoarch_qa/rules.py`; the verdict engine follows them.
* `min_approvers` for a golden update defaults to 1 and is a parameter of `apply_update`; SL10 asks for a named approver and a reason, and a
  second approver for a changed snapshot (SNAPSHOT_UNAPPROVED). Set the number the owner wants.
* The approved research-use-only notice (spec A9) is a draft awaiting legal review, so `lint_release_notes` takes it as a parameter and reports
  RUO_NOTICE_UNSET (NOT_RUN, OWNER_INPUT_MISSING) until it is supplied.
* The abstention-code map holds only the twelve pairings a source gives (V01 F15 is open); every other stage code raises UNMAPPED.
