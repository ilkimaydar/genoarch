# IMP46 patch notes: proposed changes to shared files (created 2026-12-25)

IMP46 added only `packages/genoarch_landscape/` and this file. Nothing below is applied; each item is a proposal for the integration agent or the owner.
Branch `impl-imp46-2026-12-25`, cut from `fix06-shield-2026-12-25`.

## 1. Registry: an `optional` flag on `StageSpec` (packages/genoarch_dag)

Spec section 2 registers node 1 as optional so that a failure there never stops Step 9. `StageSpec` has no such field, so `registry.build_registry` can only
express it through `plan(..., allow_partial=True)`. Proposed change: a boolean field `optional: bool = False` on `StageSpec`, honoured by the planner (an optional stage
may be skipped or may fail without failing the run; its failure becomes a banner). Then `registry.py` passes `optional=True` for `indication_landscape`.
The runner guard that turns a failure into a banner already exists in `genoarch_landscape.engine.run_landscape_guarded`.

## 2. Dossier: a section for S21 and exact texts (packages/genoarch_dossier)

* The dossier package covers S01 to S16. S21 needs a section id and a place after the S15 and S16 sections; `genoarch_landscape.render.section()` returns the
  section as plain data (title, status, as-of dates, banners, per-candidate tables with source, version, retrieval time and as-of date, notices, limits).
* The spec fixes one sentence word for word: "{n} record(s) naming a therapy for {label} ...". The dossier wording guard flags it (rule `treatment_word`). A test in
  this package records that this is the only flagged template. Register the S21 sentences (`genoarch_landscape.templates.TEMPLATES`, spec-exact ones in
  `SPEC_TEXTS`) as exact texts so the guard accepts them unchanged; do not reword the spec sentence.

## 3. Resources registry (packages/genoarch_resources)

`vocab.SOURCE_CATALOGUE` holds the licence letter and as-of support of the S21 sources as the spec states them (Orphadata B, FDA orphan list D, ClinicalTrials.gov B,
Open Targets A, PubMed B, ClinVar B, treatable seed B; DrugCentral C is never called). `genoarch_resources` is not imported because its registry has other entries and
its letter U has no S21 meaning (U is shown as D here). Consider registering the S21 sources there and importing them back. The letters are the spec's (UNVERIFIED by this build).

## 4. Wiring (root files, not edited)

* Makefile and CI: add `packages/genoarch_landscape` to the package test list (`pytest -q -p no:cacheprovider packages/genoarch_landscape`; about 25 s, no network).
* Root `pyproject.toml`: no change needed; ruff 0.4.0 and 0.17.8 pass with the root settings. `tests/spec_examples/ruff.toml` switches all rules off for the five unchanged
  spec reference files only.
* README.md: one line for the new package.

## 5. Questions for the spec owner

1. Orphadata as-of support: spec section 6 says approximate, the example JSON says exact.
2. `s21_rules.maturity` ignores an unknown Orphanet gene association when setting `floor_only`; this package adds it (see README, spec conflicts).
3. Output schema: `trials.union_n` is an integer but cannot be one when trials are not assessed; population `status` allows ABSTAINED although section 5 says node 2 never
   abstains; abstained landscape outputs may carry epidemiology and literature although section 5 says no counts are shown.
4. Handoff block fields (`s09`, `s15`, `l1`) come from the example only; S09, S15 and L1 specifications were not read by this build.
5. Which therapy-status wins when an empty search had one unavailable route (this build: error, then licence, then not assessable)? D-S21-3 and D-S21-6.
