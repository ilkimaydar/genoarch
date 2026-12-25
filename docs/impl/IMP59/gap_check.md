# IMP59 gap check: SL10 quality and release gate leftovers (R13-10)

Scope: SL10 tasks 1, 2, 3, 5, 6, 8, 10 and 13 of the R13 pool. The package is `packages/genoarch_release_gate`. Research use only; every fixture is invented.

## Method

1. Read `genoarch_qa` (its source, README and registry data) and the IMP18 report that built it. Probed it by running it on the spec's own examples; the facts below are held by `packages/genoarch_release_gate/tests/test_public_api_and_gap_check.py`.
2. Read the SL10 spec sections 4 (design), 5 (acceptance table), 8 (leakage guard and replay) and 10 (owner decisions), the SL10 example files, and the interface themes TH08, TH11, TH13 and TH23 of the IFC04 table.
3. Built only what `genoarch_qa` lacks. Everything it already does is imported, never copied.

## What `genoarch_qa` already holds (probed)

| Item | Evidence |
| --- | --- |
| Criterion registry | `load_registry()` returns 132 rows: 108 for R1 and 24 for R2. 27 R1 rows (all `STEP-*`) have `test_exists` false, so the engine makes them NOT_RUN. |
| Verdict engine | `evaluate(...)` gives `ABSTAINED_NO_DECISION` with the exact SL10 section 5 message when a row has no valid measurement. |
| Golden schema and compare | `GoldenManifest`, `compare_case` (rules `exact`, `abs_tol`, `rank_set`), `golden_diff`, `apply_update` (default `min_approvers` is 1). |
| Abstention-code map | 12 pairings in `AbstentionMap`; any other pair raises `UNMAPPED`. V01 F15 and theme TH13 stay open. |
| Leakage record and gate rule | `LeakageRecord`, `leakage_gate` (a missing item gives `LEAKAGE_UNSTRATIFIED`), headline-pair check, `lint_release_notes`, `render_numbers_moved`. |
| T1 runner | `t1.run_t1` with stage runners for S03, S04, S09, S13, S14 and S15; it needs `GENOARCH_SPEC_DIR`. The S03 script is slow, so it was not re-run here. |

## Task by task

| Task | Pool id | Status | Basis |
| --- | --- | --- | --- |
| Criterion registry and verdict engine | SL10/1 | BUILT_IN_R12 (IMP18); leftovers BUILT | Added the two-approver default (`approval.py`, D-SL10-3) and the coverage report with the D-SL10-8 switch (`coverage.py`). Registry rows that the `genoarch_qa` README lists as missing (the SF specs, SL specs other than SL10, S16 to S22, and the criteria of the specs still running) are NOT BUILT: their acceptance tests were not read. |
| Golden schema and compare | SL10/2 | BUILT_IN_R12; leftover BUILT | The same approval default. The abstention map stays partial until the owner picks the open pairs (TH13, option b). |
| T1 runner | SL10/3 | BUILT_IN_R12 | No change. Stage bindings beyond the six are NOT BUILT: each needs that stage's own scripts read first. |
| T3 replay and R0 integrity | SL10/5 | BUILT (`t3.py`) | Replay is injected; the default refuses. The `S08-a` measurement passes only for a full cohort of 20 that all reproduce their hash. The R0 integrity check uses S08's words (`reproduced`, `mismatch`, `not_run`). |
| Release-note generator | SL10/6 | BUILT (`release_notes.py`), OWNER flag | The full layout of the SL10 example file, composed over `render_numbers_moved`; the Changed section is written from the pin diff (one line per changed pin). The approved notice text (A9, a draft awaiting review) is a parameter, so the lint reports `RUO_NOTICE_UNSET` until it is supplied. |
| Leakage guard, overlap library | SL10/8 | BUILT (`overlap.py`), OWNER flag | Overlap flags, shares, strata, the Mantel-Haenszel within-disease contrast, per-stratum ECE (15 bins), the record builder, the quote decision (D-SL10-4, D-SL10-2). |
| Model and index registry | SL10/10 | BUILT (`model_registry.py`), LICENCE flag | Aliases `candidate`, `current`, `deprecated`; pinned 40-hex revisions only; lineage; promotion needs an accepted golden diff, a complete leakage record and a licence class other than U; rollback. Licence rows come from a fixture and stay UNVERIFIED. |
| Phase B targets and event corpus | SL10/13 | BUILT (`phase_b.py`), LICENCE flag | Seven rows from the SL10 section 5 table, the corpus builder (a label needs an evidence timestamp after the as-of date) and the readiness table. `claims_allowed` is always false. |

Out of the pool and left out: tasks 4, 7, 9, 11, 12, 14 and 15 of SL10 (fetch scripts, canaries, the PhEval runner, SBOM and signing, Zenodo and the other live-service or model-run work).

## Interface themes followed

- TH11 (hash rules): one hash function, `genoarch_dag`'s `PlainHasher` over canonical JSON; bare hex inside, the `sha256:` prefix only at the edge (`hashing.py`).
- TH08 (licence class vocabulary): `genoarch_resources.LicenceClass` (A to D, and U, which fails closed).
- TH23 (Measured): `genoarch_qa`'s `Measured` is used unchanged.
- TH13 (abstention vocabularies): option (a) now, option (b) after the owner confirms the picks. Not changed here.

## Owner decisions built as defaults

D-SL10-2, D-SL10-3, D-SL10-4 and D-SL10-8, each as the spec's recommended default, labelled `DEFAULT_ASSUMED`, held in `GateSettings`, with a test that another value changes the output. See the package README for the table. A9 wording review has no decision id.

## UNVERIFIED

- Equality of the overlap library with E0's numbers on the real data (not run; only synthetic data is used).
- MLflow's own naming of versions and aliases (not read; SL10's wording only).
- The SL10 section 5 numbers for Phase B rows are copied from the spec; the stage specs they come from were not re-read.
- Licence statements for the label sources and for the first registry entry: fixture only.
- The pip install line in the README (no install was run).
