# IMP17 patch notes: changes to shared files (proposed, not applied)

IMP17 adds only `packages/genoarch_intake/` and this note. The shared files below were not edited; an integration agent applies the changes if the
owner wants the package in the repository's checks. What was run, from the repository root: `ruff check core api scripts tests packages/genoarch_intake
packages/genoarch_schema`, the repository's own `python -m pytest -q`, and one pytest call for each package (counts are in the report).

## 1. `requirements-dev.txt` (and possibly `requirements.txt`)

```diff
 -r requirements.txt
 pytest>=8
 httpx>=0.27
 ruff>=0.4
+hypothesis>=6
+jsonschema>=4
+PyYAML>=6
```

`hypothesis` and `jsonschema` are the two lines IMP01 already proposes; they are not repeated if IMP01's patch is applied first. PyYAML is new: it reads
the rule table, the era table, the onset table and the synthetic data file. The brief allowed PyYAML as tooling; the engine needs it at run time, so it is a
runtime dependency of `genoarch_intake` (listed in the package's `pyproject.toml`). If the owner wants the package to stay free of runtime dependencies beyond
pydantic, the tables would have to be shipped as JSON; that is an owner decision (floors are the major versions the tests ran with: PyYAML 6.0.5,
hypothesis 6.177.3; older versions were not tried, UNVERIFIED).

## 2. `.github/workflows/ci.yml` (lint the package and run its tests in their own step)

```diff
       - name: Lint
         run: |
-          ruff check core api scripts tests
+          ruff check core api scripts tests packages/genoarch_intake
@@
       - name: Tests (core, API, JS parity on the mini fixture, real-index smoke test)
         run: python -m pytest -q
+      - name: Tests (packages/genoarch_intake)
+        run: python -m pytest -q packages/genoarch_intake
```

Each package needs its own pytest call: two packages that both have a `tests` package cannot be collected in one session (see IMP01's note). The CI workflow
was not run. The package's conftest refuses outgoing connections, so the step needs no network; set `GENOARCH_PHENOPACKET_STORE_DIR` only on a machine that has a
local Phenopacket Store folder (the three-line store test skips itself otherwise).

## 3. `Makefile`

```diff
 test:             ## pytest: core, API, JS parity on the mini fixture
 	$(PY) -m pytest -q
+	$(PY) -m pytest -q packages/genoarch_intake
@@
 lint:             ## ruff and node --check, as in CI
-	ruff check core api scripts tests
+	ruff check core api scripts tests packages/genoarch_intake
```

## 4. Things the integration agent needs to decide or do (INT01)

* **Bridge.** `genoarch_intake.bridge.convert` turns the browser page's case file (IMP06, version 1.0) into the shipped `CaseSpec` and `CaseIntake`. The shipped
  `triage_raw` returns HOLD_SCHEMA for all 177 IMP06 reference cases because the two shapes differ (the page keeps `f1_case_ref`, `prior_tests_status` and
  `prior_tests` in the intake, IMP01 keeps them in the case; IMP01 requires a `case_id`, `created_year` and `requested_stages`, which the page does not write).
  The bridge derives them (letters-only pseudonymous `case_id`, `created_year` from `intake_year`, `requested_stages` of `["case_intake"]`) and refuses with a
  code otherwise. Decide whether the page should write the IMP01 shape instead.
* **Float years.** The page and the S19 reference accept `intake_year: 2026.0`; the shipped `CaseIntake` (strict integers) refuses it. The bridge reports
  INTAKE_SHAPE_INVALID. One case of the 177 shows it (`intake_year_float_integral`).
* **Fixture copy.** `packages/genoarch_intake/tests/fixtures/s19_reference/` holds verbatim copies of the IMP06 corpus (148,123 bytes) and of four S19
  examples. If the originals move, the copies keep the tests independent; if they should be single-sourced, point `tests/_fixtures.py` at the originals.
* **Engine switch.** `genoarch_intake.engine.triage` is byte-identical to `genoarch_schema.completeness_triage` on 1,899 compared results (`python -m
  genoarch_intake.equivalence`). The table-driven engine does not replace the shipped function; use of either is an integration decision.
* **Ledger and restart models** are separate from IMP01's `RerunReason` (which cannot hold the stage "2a"); IMP01 was not edited.
* **Transcript snapshot and mapper** (c. to g. hand-off): the interface in `genoarch_intake.handoff` has not been agreed with S04 or F4; nothing maps until F4
  supplies a snapshot and a mapper.

## Things that need no change

* The root `pyproject.toml`: the package has its own `pyproject.toml` and `conftest.py`; ruff finds the root settings (line length 160, target py310) by itself.
* `core/`, `api/`, `web/`, `scripts/`, the root `tests/` and `docs/ARCHITECTURE.md` are untouched. `.gitignore`: hypothesis writes its own ignore file inside `.hypothesis/`.
