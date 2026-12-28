# IMP07 patch notes: changes to shared files (proposed, not applied)

IMP07 adds only `packages/genoarch_dossier/` and this note. No shared file was edited. An integration agent applies the changes below if
the owner wants the package in the repository's checks. The files themselves were not edited or run. What was run, from the repository
root, is the lint command and the two test commands these changes would add: `ruff check core api scripts tests packages/genoarch_dossier`,
`python -m pytest -q` and `python -m pytest -q packages/genoarch_dossier`. Their results are in the report. The CI workflow itself was not
run (no workflow is run in this task).

## 1. `requirements-dev.txt` (one more test library, optional)

```diff
 -r requirements.txt
 pytest>=8
 httpx>=0.27
 ruff>=0.4
+hypothesis>=6
```

The package needs no runtime dependency (`dependencies = []`). Its tests use pytest and, for `tests/test_properties.py`, hypothesis; the
floor is the major version the tests ran with (hypothesis 6.177.3; older versions were not tried, UNVERIFIED). Without hypothesis the
package's `conftest.py` skips that one file by itself, so the line is optional. If the IMP01 notes are applied too, the line is already there.
No `jsonschema` or `pyyaml` is needed by this package.

## 2. `.github/workflows/ci.yml` (lint the package and run its tests in their own step)

```diff
       - name: Lint
         run: |
-          ruff check core api scripts tests
+          ruff check core api scripts tests packages/genoarch_dossier
           node --check web/js/engine.js
@@
       - name: Tests (core, API, JS parity on the mini fixture, real-index smoke test)
         run: python -m pytest -q
+      - name: Tests (packages/genoarch_dossier)
+        run: python -m pytest -q packages/genoarch_dossier
```

Give every package its own pytest call: two packages that each have a `tests` package (the layout the brief asks for) cannot be collected in
one session, as the IMP01 notes also found. With both packages the lint line lists both folders and CI has one test step per package. The
repository's own `tests/` has no `__init__.py`, so it keeps its own session as it does today.

## 3. `Makefile` (same two changes for developers)

Recipe lines in a Makefile start with a tab character; `<TAB>` below stands for it, so that this note itself holds no tab.

```diff
 test:             ## pytest: core, API, JS parity on the mini fixture
 <TAB>$(PY) -m pytest -q
+<TAB>$(PY) -m pytest -q packages/genoarch_dossier
@@
 lint:             ## ruff and node --check, as in CI
-<TAB>ruff check core api scripts tests
+<TAB>ruff check core api scripts tests packages/genoarch_dossier
```

## 4. `docs/ARCHITECTURE.md` (optional one line in a package list)

Add: `packages/genoarch_dossier: research findings dossier generator (S17 renderer): JSON, Markdown and self-contained HTML from stage results,
with PII, wording and numbers guards; standard library only; README in the folder.` The file has no package list today, so the line needs a
home the owner picks.

## Things that need no change

* The root `pyproject.toml`: `packages/genoarch_dossier` has its own `pyproject.toml` (no ruff section) and `conftest.py`; ruff finds the
  root settings (line length 160, rules E, F, W, I) by itself. The root `pytest` settings (`testpaths = ["tests"]`) are unaffected.
* `.gitignore`: hypothesis writes its own ignore file inside `.hypothesis/`; `__pycache__`, `.pytest_cache` and `.ruff_cache` are already listed.
* `core/`, `api/`, `web/` and `scripts/` are untouched. The package never imports them, and it imports nothing from `genoarch_schema`.
