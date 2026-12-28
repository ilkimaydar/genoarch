# IMP02 proposed changes to shared files

Status: PROPOSAL. Nothing in this file has been applied; the branch `impl-imp02-2026-12-23` changes no existing file. The implementation brief keeps the
root `pyproject.toml`, `Makefile`, `README.md`, `.github/`, `docs/ARCHITECTURE.md`, `web/`, `core/`, `api/`, `scripts/` and the root `tests/` out of reach, so
the edits an integration step would need are written here as diffs. The hunks were produced by editing copies of the four files and running `diff -u`.

Why these edits: the two new packages (`packages/genoarch_dag`, `packages/genoarch_prov`) are not linted or tested by the current gates. CI lints
`core api scripts tests` and the root `pyproject.toml` sets `testpaths = ["tests"]`, so a plain `python -m pytest -q` never collects `packages/`.

## 1. CI: lint and test the packages (recommended)

```diff
--- a/.github/workflows/ci.yml
+++ b/.github/workflows/ci.yml
@@ -27,12 +27,14 @@
         run: pip install -r requirements-dev.txt
       - name: Lint
         run: |
-          ruff check core api scripts tests
+          ruff check core api scripts tests packages
           node --check web/js/engine.js
           node --check web/js/app.js
           node --check web/js/literature.js
       - name: Tests (core, API, JS parity on the mini fixture, real-index smoke test)
         run: python -m pytest -q
+      - name: Tests (workflow orchestration and provenance packages)
+        run: python -m pytest -q -p no:cacheprovider packages/genoarch_dag packages/genoarch_prov
       - name: Static build is current (committed method card and data unchanged by the build)
         run: |
           python scripts/build_static.py
```

The packages are tested as a second step so that the root test configuration (`testpaths`, `pythonpath`) stays as it is. Each package ships a `conftest.py` that puts
its own directory (and its sibling packages) on `sys.path`, so no install step is needed.

## 2. Makefile: the same two gates for local use

```diff
--- a/Makefile
+++ b/Makefile
@@ -34,9 +34,10 @@
 
 test:             ## pytest: core, API, JS parity on the mini fixture
 	$(PY) -m pytest -q
+	$(PY) -m pytest -q -p no:cacheprovider packages/genoarch_dag packages/genoarch_prov
 
 lint:             ## ruff and node --check, as in CI
-	ruff check core api scripts tests
+	ruff check core api scripts tests packages
 	node --check web/js/engine.js
 	node --check web/js/app.js
 	node --check web/js/literature.js
```

## 3. Dev dependency: Hypothesis (optional but recommended)

```diff
--- a/requirements-dev.txt
+++ b/requirements-dev.txt
@@ -2,3 +2,4 @@
 pytest>=8
 httpx>=0.27
 ruff>=0.4
+hypothesis>=6
```
```diff
--- a/pyproject.toml
+++ b/pyproject.toml
@@ -25,7 +25,7 @@
 
 [project.optional-dependencies]
 api = ["fastapi>=0.110", "uvicorn>=0.27", "pydantic>=2.5"]
-dev = ["pytest>=8", "httpx>=0.27", "ruff>=0.4"]
+dev = ["pytest>=8", "httpx>=0.27", "ruff>=0.4", "hypothesis>=6"]
 
 [tool.setuptools.packages.find]
 where = ["core", "api"]
```

Four property tests call `pytest.importorskip("hypothesis")` and are skipped without it; the seeded random-DAG, random-failure and random-damage tests always run.
Both `conftest.py` files register a Hypothesis profile (`database=None`, derandomized), so runs are repeatable. Hypothesis creates a `.hypothesis/` folder that
carries its own `.gitignore`, so no `.gitignore` edit is needed.

## 4. Alternative to section 1: one pytest invocation

Setting `testpaths = ["tests", "packages"]` in the root `[tool.pytest.ini_options]` makes a plain `python -m pytest -q` collect everything. A combined run of
`python -m pytest tests packages/genoarch_dag packages/genoarch_prov -q -p no:cacheprovider` collected and passed with no module-name conflicts, so this is possible;
it is not recommended, because the root run then waits for the package tests, and the root `pythonpath` and fixtures were not designed for them.

## 5. Deliberately not proposed

- A ruff `src` setting that lists the package directories. With `src = ["packages/genoarch_dag", "packages/genoarch_prov"]` ruff reports `I001` in 28 files
  (fixable with `--fix`), because its import sorter then treats `genoarch_*` as first-party and moves them into their own block; with the root configuration
  unchanged, as committed, `ruff check core api scripts tests packages` passes.
- Adding the packages to `[tool.setuptools.packages.find]` or to the root dependencies. Each package has its own `pyproject.toml` (name, version `0.1.0`,
  `dependencies = []`); installing them as distributions, and the order in which `genoarch_dag` should import `genoarch_prov` and IMP01's `genoarch_schema`,
  belong to the integration step.
- Root `README.md` and `docs/ARCHITECTURE.md` text about `packages/`: left to the integration agent, who knows the final package list.

## 6. Checks that these edits would pass (run on the branch, nothing pushed)

- `ruff check core api scripts tests packages` with the unchanged root configuration.
- `python -m pytest -q` at the root (the existing suite), then `python -m pytest -q -p no:cacheprovider packages/genoarch_dag packages/genoarch_prov`.
