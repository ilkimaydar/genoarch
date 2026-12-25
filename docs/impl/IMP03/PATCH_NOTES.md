# IMP03 patch notes: shared-file changes proposed, not applied

IMP03 added only new files under `packages/genoarch_resources/`, plus `docs/LICENCE_REGISTER.md` (generated) and this note. It did not edit
the root `pyproject.toml`, `Makefile`, `README.md`, `.github/`, `docs/ARCHITECTURE.md`, `requirements-dev.txt`, `web/`, `core/`, `api/`,
`scripts/` or the root `tests/`. The integration agent decides whether to apply the diff below.

## The diff

A plain unified diff (blank context lines are written empty, which `git apply` accepts); apply from the repository root with `git apply -p1`. Checked in this session: `git apply --check` passes on
the branch, and on a scratch export of the branch with the diff applied `make licence-check` printed that the document is current and
the edited `ci.yml` parsed as YAML with the new step after the test step.

```diff
diff --git a/.github/workflows/ci.yml b/.github/workflows/ci.yml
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
+      - name: Licence register document is current (ENG-005)
+        run: PYTHONPATH=packages/genoarch_resources python -m genoarch_resources check
       - name: Static build is current (committed method card and data unchanged by the build)
         run: |
           python scripts/build_static.py
diff --git a/Makefile b/Makefile
--- a/Makefile
+++ b/Makefile
@@ -5,7 +5,7 @@
 EVAL_OUT ?= dist/eval
 PORT ?= 8000

-.PHONY: help install data index calibrate parity static literature test lint check serve docker-build docker-run clean
+.PHONY: help install data index calibrate parity static literature test lint check licence-register licence-check serve docker-build docker-run clean

 help:             ## list the documented targets
 	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | sed -E 's/:[^#]*## /\t/'
@@ -36,14 +36,21 @@
 	$(PY) -m pytest -q

 lint:             ## ruff and node --check, as in CI
-	ruff check core api scripts tests
+	ruff check core api scripts tests packages
 	node --check web/js/engine.js
 	node --check web/js/app.js
 	node --check web/js/literature.js

+licence-register: ## regenerate docs/LICENCE_REGISTER.md from the seed registers of packages/genoarch_resources
+	PYTHONPATH=packages/genoarch_resources $(PY) -m genoarch_resources gen-docs
+
+licence-check:    ## fail when docs/LICENCE_REGISTER.md differs from what the seed registers generate (ENG-005)
+	PYTHONPATH=packages/genoarch_resources $(PY) -m genoarch_resources check
+
 check:            ## lint and test, the same gates as CI
 	$(MAKE) lint
 	$(MAKE) test
+	$(MAKE) licence-check

 serve:            ## API + web app on http://127.0.0.1:$(PORT)
 	PYTHONPATH=core:api uvicorn genoarch_api.main:app --reload --port $(PORT)
diff --git a/docs/ARCHITECTURE.md b/docs/ARCHITECTURE.md
--- a/docs/ARCHITECTURE.md
+++ b/docs/ARCHITECTURE.md
@@ -19,6 +19,7 @@
 | `web/data/literature.json` | Literature records and counts, built by `scripts/build_literature_json.py`; `docs/LITERATURE.md` is generated from it |
 | `web/fonts/` | IBM Plex Sans and Mono (latin woff2) and their SIL Open Font License text, served from the same origin |
 | `scripts/` | Index build, calibration and evaluation, parity check, static build, data download, literature validation and builders |
+| `packages/genoarch_resources/` | Resource register (L02A, L02B and dataset-register TSV files), licence classes and conflict rules, version pins, content-addressed cache client with an injected fetcher, generator and guard for `docs/LICENCE_REGISTER.md`; no network unless `GENOARCH_ALLOW_NETWORK=1` |

 ## Data flow

diff --git a/pyproject.toml b/pyproject.toml
--- a/pyproject.toml
+++ b/pyproject.toml
@@ -25,7 +25,7 @@

 [project.optional-dependencies]
 api = ["fastapi>=0.110", "uvicorn>=0.27", "pydantic>=2.5"]
-dev = ["pytest>=8", "httpx>=0.27", "ruff>=0.4"]
+dev = ["pytest>=8", "httpx>=0.27", "ruff>=0.4", "hypothesis>=6"]

 [tool.setuptools.packages.find]
 where = ["core", "api"]
@@ -38,5 +38,5 @@
 select = ["E", "F", "W", "I"]

 [tool.pytest.ini_options]
-testpaths = ["tests"]
+testpaths = ["tests", "packages/genoarch_resources/tests"]
 pythonpath = ["core", "api"]
diff --git a/requirements-dev.txt b/requirements-dev.txt
--- a/requirements-dev.txt
+++ b/requirements-dev.txt
@@ -2,3 +2,4 @@
 pytest>=8
 httpx>=0.27
 ruff>=0.4
+hypothesis>=6
```

What each part is for:

| Change | Why |
|---|---|
| `ruff check ... packages` in CI and `make lint` | The package is lint-checked with the repository's own rules (line length 160, rules E, F, W, I). |
| `testpaths` gains `packages/genoarch_resources/tests` | `python -m pytest -q` at the root then runs both suites. Package test files are all named `test_res_*.py`, so no module name clashes with the root `tests/`. |
| `hypothesis>=6` in the dev extra and `requirements-dev.txt` | The package tests use property tests. Only 6.177.3 was run here; the lower bound 6 is not tested. |
| CI step and `make licence-check` | ENG-005 guard: exits non-zero when `docs/LICENCE_REGISTER.md` differs from what the seed registers generate. `make licence-register` rewrites it. |
| Row in `docs/ARCHITECTURE.md` | Lists the new module. |

## Other things the integration agent should know

1. **Seeds.** `packages/genoarch_resources/seed/` holds byte-identical copies of `L02A_data_resources.tsv` and `L02B_models_services.tsv` from
   `plan/licences/` (129 rows). Dataset registers are not copied: other agents were still editing them while this package was built
   (`DS06_register.tsv` changed three times between 17:46 and 17:51 on 2026-12-23). To put them in the generated document, copy them into
   `seed/` or pass `--register` for each file, run `make licence-register`, and update what assumes the two seed files: the 129-row and
   class-count assertions in `tests/test_res_real_files.py` and the summary block of the README (the SYNTHETIC goldens do not change).
2. **Plan folder tests.** Tests that read the real registers use `GENOARCH_PLAN_DIR` (default `/home/claude/udp/plan`) and skip with a clear
   message when it is absent, as in CI. The seed-based tests always run.
3. **No network in tests.** `tests/conftest.py` clears `GENOARCH_ALLOW_NETWORK` and blocks sockets for every test. Do not set that variable
   in CI. `HttpFetcher` was exercised only against `httpx.MockTransport`, never against a live server (UNVERIFIED against live services).
4. **IMP09 guards.** The SYNTHETIC register, the goldens and several tests contain 64-character hexadecimal sha256 digests. A
   high-entropy guard may flag them; they are checksums, not secrets, and should go on the allowlist. A stub guard for the generated
   document can call `python -m genoarch_resources check`. No email address, token or proxy host is in any file; `tests/test_res_hygiene_and_style.py`
   scans every package file for those classes.
5. **A10 seed source.** A10 sections 7.1 and 8 (task 7) plan a SQL seed (`db/seed/resource.sql`) as the source of the generated document. This
   package generates from the TSV registers instead; a converter to SQL is not built.
6. **Python versions.** The tests ran on Python 3.11.18. Python 3.10 compatibility (`requires-python >=3.10`) was checked only by parsing
   every file with `ast.parse(feature_version=(3, 10))`; CI uses 3.12.
7. **Install.** `pip install -e packages/genoarch_resources` needs pydantic and httpx only. A wheel built offline from a copy of the package
   carries the data files (`data/licence_rules.tsv`, `data/l02_overrides.tsv`).
8. **Tool caches.** The tests make a `.hypothesis/` folder in the working directory; Hypothesis puts its own ignore file inside it, so the
   root `.gitignore` needs no change.
