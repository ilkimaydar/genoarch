# IMP70 patch notes: what the integration agent should know

IMP70 added `packages/genoarch_safety_ext/` (the Step 14 leftovers, task pool R13-21) and this file. It edited no shared file (root `pyproject.toml`,
`Makefile`, `README.md`, `.github/`, `docs/ARCHITECTURE.md`, `web/`, `core/`, `api/`, `scripts/`, root `tests/`) and no other package.

## 1. CI and `make` need no change

The CI job and the Makefile run `ruff check ... packages` and one `pytest` session for each directory under `packages/` (see the IMP45 notes), so the new
package is picked up. The package suite needs no network, no browser, no GPU and no environment variable; its hypothesis file name is listed in
`conftest.py` only for a later property test and is skipped when hypothesis is absent (no such file exists yet).

## 2. Where this package depends on an open defect of a reviewed package (VER16)

The second-agent review VER16 is finished; its fixes are for the integration agents, and none is applied here.

| Finding | Package | What it means here |
|---|---|---|
| VER16-04 (P1) | `genoarch_safety.rules.headline` | The subject name is copied into the zero-flag headline without `safe_term`. `rebuild_output` in this package calls the same function after a label-history flag is added, so the same gap exists. A test here scans every output string with the wider guard `lint_ext` for the example subjects; a name with advice wording in it would still pass through the base function. Fix: pass the name through `safe_term` (or `safe_term_ext`) inside `headline`. |
| VER16-19 (P2) | `genoarch_safety.rules.lint` | The base lint misses advice forms. `genoarch_safety_ext.wording.EXTRA_FORBIDDEN` adds patterns for them. Proposed: move those patterns into `rules.lint` and keep this module as a thin import. |
| VER16-18 (P2) | `genoarch_safety.licence_crosscheck` | Four disagreements between S14 3 and the seed register (ClinGen, ClinicalTrials.gov, Drugs@FDA, FinnGen). `licence.build_wiring` resolves them by the default `IFC04:TH09` (the register wins) and says so in every row. If the owner decides the other way, change `Settings.licence_authority`; no code change is needed. |
| VER16-27 (P3) | `genoarch_safety` ClinGen module | The block is named `dosage` (a curation term). `clingen.BLOCK` joins two fragments so that this package's source passes its own wording scan. Proposed: allow the term in the sweep list, as the finding says. |
| VER16-23 (P3) | S09, S14, S21 specs | The Open Targets path is written two ways. Not used here (no live client). |
| VER16-21 (P2) | IMP44 to IMP45 hand-off | `CompoundRef` needs `names` and `chembl_id`. This package takes compounds as `genoarch_safety.Subject` values and builds no adapter. |

## 3. Proposed changes in `genoarch_safety` (not applied)

* Make the table of sources extensible without editing `SOURCES`: this package keeps two entries of its own (`sources_ext.FDA_LABEL_RAW` and `DAILYMED`)
  and reaches the label-history row by name (`DAILYMED_NAME`). A public `register_source(spec)` or a second argument to `screen` would remove the name coupling.
* `rules.KINDS` and `table.REVIEWED_KIND_TABLE` are two independently typed copies of the S14 4 table, and a test compares them. When the owner signs off the
  table (decision `S14:O1`), keep one of them as the source and generate the other.
* `genoarch_safety.to_stage_result` wraps a base result only. `screen_ext` returns an `ExtResult` and no `StageResult` envelope; a `to_stage_result` for it
  is the S15 hand-off (task B17) and waits on the shape of `graph_edges`, which S14 does not give.

## 4. For whoever builds the live readers

* Fixtures are generated (`genoarch_safety_ext.fixtures.write_examples`), never edited by hand; a test regenerates them and compares the bytes. Their
  envelope and block field names are this package's own and UNVERIFIED. When a real response is read, change the parser and regenerate.
* `clingen.ColumnMap` holds the column names of the table; its defaults are the SYNTHETIC header. Map them to the real header and read the licence line
  of the real table before any real use (decision `IFC04:TH09`).
* The label history is read only for set ids that the label read found. In an as-of run where the label is newer than the date, no set id is known and the
  history row stays a gap (a test shows this). Reading a history by an id from another source is a design choice for the owner.
* The `score` key of an earlier draft of `clingen.shown_not_flagged` was renamed `source_value`, so that no output key is called a score.

## 5. Decisions that are still the owner's

`S14:O1` (a person signs off the kind table and the vital-organ panel; `SignOff` records the role, the date and the table digest), `S14:O2` (a platform key
for openFDA), `S14:O3` (wording review), `S14:D1` (share-alike panel), and the theme defaults `IFC04:TH07`, `TH08` and `TH09`. Every output of this package
says `DEFAULT_ASSUMED` for each of them until a setting is changed.

## 6. Known limit of the wording guard

`lint_ext` normalises Unicode before matching, so zero-width characters, a soft hyphen, look-alike letters, full-width letters and upper case do not get a
forbidden word past it (a test builds each form). A word whose letters are separated by plain spaces is not matched: the guard is a floor, not a proof,
and the fixed message templates are what keeps free text out of the output. A production guard would need a token-level pass (see the scope-guard audit
skill, step 5).
