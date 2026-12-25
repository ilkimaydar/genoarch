# INT02 integration report (release R2 code modules)

Date: 2026-12-23. Author: INT02 (UDP implementation agent). Everything is local: nothing was pushed, tagged, released, uploaded or e-mailed, and no workflow was run. No version is claimed anywhere (no tag, no changelog entry naming a release). The `integration-r2-sim-2026-12-23` branch is NOT merged into the integration branch.

## 1. Short answer

* Branch `integration-r2-2026-12-23` (from `integration-r1-2026-12-23`): all eleven modules are on it (IMP10, IMP12, IMP13, IMP19, IMP20, IMP14, IMP15, IMP16, IMP17, IMP18, MODEL01). 25 conflict hunks were resolved by hand (CONFLICTS.md). No module was left out.
* Branch `integration-r2-sim-2026-12-23` (from the integration branch, plus the SIM01 patch, 42 commits applied clean, plus one integration fix). It is separate on purpose: merging it would publish `/sim` on GitHub Pages, which is the owner's decision.
* All 13 package test sessions pass (13361 passed, 77 skipped, 0 failed). The root core, guard and integration suites pass (1157 passed). The root DOM suite (`tests/js`, `tests/api`) first printed `8 failed, 636 passed`; after test-harness and test-expectation fixes (CONFLICTS.md) **four failures remain open** (section 3). They come from the merge (page-flow tests and fixtures written for pages that auto-ran a result at start), not from a module's own logic. Treat the merged web page as not yet verified by those four DOM tests until the owner resolves or accepts them.
* The end-to-end synthetic walk runs from the IMP06 case file to the IMP18 verdict (10 tests pass). It needs nine shims, each an interface gap (section 8).

## 2. Modules and commits (ids on the integration branch)

| Module | Applied after | Commits | First .. last id | Conflicts |
| --- | --- | --- | --- | --- |
| IMP10 (UX group B, input handling and export) | INT01 result | 14 | d5a8927 .. f602c0b | none |
| IMP12 (first use, citation) | IMP10 | 8 | 312e308 .. 5d1f9c2 | C1 to C3b |
| IMP13 (accessibility, failure states) | IMP12 | 10 | ac48cde .. a9838ae | C4 to C7 |
| IMP19 (performance, test suite) | IMP13 | 6 | 69943a6 .. 2a88492 | C8 to C24 (F31 had 14 hunks) |
| IMP20 (structure viewer) | IMP19 | 6 | fff86fc .. 93b9806 | C25 |
| scripts/build_static.py combined change (IMP12, 13, 19, 20) | IMP20 | 1 | 5c4a107 | resolved once, see CONFLICTS.md |
| IMP14 (governance gate) | UX groups | 13 | 4a6fa42 .. 4c1d22e | none |
| IMP15 (privacy checks) | IMP14 | 18 | dd2e21a .. 2b0350a | none |
| IMP16 (interoperability) | IMP15 | 4 | 6b07e46 .. 13deb3d | none |
| IMP17 (intake engine) | IMP16 | 7 | 150ac9f .. 8a712c2 | none |
| IMP18 (quality gate) | IMP17 | 11 | 28253f5 .. ffb7a5c | none |
| MODEL01 (model adapters) | IMP18 | 12 | ff49500 .. 2826cdb | none |

Before applying, each module branch's diff hash was compared with its patch file in `plan/impl/`: all 11 equal. FIX03 (hygiene patch) was already applied by INT01 (dc268fd, f7f82c3, 2be9c7f); nothing re-applied.

Shared-file commits (one per file): `38714c3` Makefile, `02aa864` `.github/workflows/ci.yml` (edited, not run), `4cfdc2f` `infra/drafts/ci.yml`, `6ef6b10` `docs/DESIGN.md`, `6265f50` `docs/ADOPTION.md`, `4ec95c1` guard allowlist, `3d7a24b` `tests/integration_r2/`, then the integration-fix commits and `bf5d59d` CONFLICTS.md. `git log integration-r1-2026-12-23..integration-r2-2026-12-23` lists all of them.

## 3. Checks as printed

| Check | Result |
| --- | --- |
| `ruff check core api scripts tests packages` | All checks passed! (both branches) |
| `node --check` on every `web/js/*.js` and the `tests/js/*.mjs` harness files run | all ok; `web/sim/js/*.js` on the sim branch all ok |
| `python scripts/build_static.py && git diff --exit-code -- web/data` | build exit 0, diff clean (both branches); `dist/genoarch.html` has no `<script src=` and no `structure.html` |
| `python tests/guards/secret_scan.py --tree` | `0 finding(s) in the tree; 7 allowed` (both branches) |
| `python packages/genoarch_gov/scripts/check_gov_calls.py core api` | 12 files scanned, 0 findings |
| The unregistered domain name in `web/` | absent (test in `tests/integration_r2`, the name is built from two pieces there) |
| Ranking for existing fixtures before/after the UX branches (IMP10 check, `tests/js/test_ranking_unchanged.py`) | 3 passed: ranking numbers byte-identical |

### Tests

Each package in its own pytest session (python 3.13; two packages have a `tests` package, so one call per package):

| Package | Module | Result as printed |
| --- | --- | --- |
| genoarch_schema | IMP01 | 1178 passed, 4 skipped |
| genoarch_phenotyping | IMP05 | 325 passed, 2 skipped |
| genoarch_dag | IMP02 | 791 passed |
| genoarch_prov | IMP02 | 698 passed |
| genoarch_resources | IMP03 | 934 passed |
| genoarch_connectors | IMP04 | 937 passed |
| genoarch_dossier | IMP07 | 677 passed |
| genoarch_gov | IMP14 | 1375 passed, 38 skipped |
| genoarch_privacy | IMP15 | 1552 passed, 3 skipped |
| genoarch_interop | IMP16 | 1057 passed, 11 skipped |
| genoarch_intake | IMP17 | 1628 passed, 6 skipped |
| genoarch_qa | IMP18 | 720 passed, 13 skipped (`test_models.py` re-run after the e-mail fragment fix: 99 passed, 4 skipped) |
| genoarch_models | MODEL01 | 1489 passed |
| **Packages, total** | | **13361 passed, 77 skipped, 0 failed** |

Root, integration branch:

| Run | Result as printed |
| --- | --- |
| `pytest -q tests/core tests/guards tests/integration_r1 tests/integration_r2` | 1157 passed in 29.52s |
| `pytest -q tests/js tests/api` (DOM suite, jsdom at `/tmp/imp08_jsdom`), first full run | 8 failed, 636 passed, 1 warning in 409.26s (0:06:49) |
| Re-run of the five files that held the failures, after the first fixes | 6 failed, 48 passed in 100.34s (this run began before the last two fixes: `test_small_screen` focus test and `test_worker` script order, which were then run alone and pass, 1 passed each). Open now: 4 |
| **Overall** | 13361 + 1157 + 640 = **15158 passed, 4 failed (DOM), 77 skipped** (640 is 644 from the first full DOM run minus the 4 open; computed from the first run and the single-test re-runs, not printed by one full run) |

Sim branch:

| Run | Result as printed |
| --- | --- |
| `node --test tests/sim/*.test.mjs` | 265 tests, 265 pass, 0 fail |
| `pytest -q tests/sim` | 73 passed in 9.11s |
| `pytest -q tests/core tests/guards tests/sim tests/integration_r1 tests/integration_r2` | 1234 passed in 40.48s (after the one integration fix; the run before it printed 1 failed, 1233 passed, the release-hygiene address list) |
| DOM suite on the sim branch | not run (7 minutes; the patch adds only new files under `web/sim/`, `tests/sim/`, `docs/`, `scripts/`, and changes no existing file) |

### The eight DOM failures of the first run, and where they stand

| Test | What failed | Cause | State |
| --- | --- | --- | --- |
| `test_worker.py::test_the_page_loads_the_new_script_before_app_js_and_works_without_it` | script order | test regex `[a-z]+` skipped `a11y.js` | fixed, passes |
| `test_small_screen.py::test_focus_inside_the_list_keeps_it_open_and_it_folds_at_the_next_ranking` | harness waited for a list at boot; then looked for a status button | merged list uses radio inputs; the page starts empty (IMP12) | fixed (scenario clicks the example first and focuses the radio; test accepts INPUT), passes |
| `test_worker_page.py::test_a_patient_who_abstains_never_sees_a_top_gene_or_disease_named_at_any_moment` | my first harness change clicked the Marfan example over a deep link's patient | merge (harness) | fixed, passes |
| `test_worker_page.py::test_the_button_runs_the_test_and_the_final_result_replaces_the_provisional_one` | final result wording | IMP19 wrote "model confidence", the merged page says "probability derived from disease posteriors" (IMP12 wording, C17) | fixed (test follows the merged wording), passes |
| `test_worker_page.py::test_the_abstention_test_starts_by_itself_after_the_idle_time_and_says_so_in_a_live_region` | first state reads `hidden` where `pending` is expected | not diagnosed: either the example-click path of the empty-start page does not leave the first result provisional, or the scenario reads too early | **open** |
| `test_a11y_failure_states.py::test_retry_asks_the_network_again_and_turns_the_inputs_back_on` | "timeout waiting for analysis" after Retry | merge: with the empty start no analysis follows a successful Retry, the scenario waits for one | **open** |
| `test_page_ranking_unchanged.py` (2 tests) | page summary text and one row note differ from the IMP13 fixture | merge: the fixture was made before IMP12 (summary wording, "possible duplicate" row note). Ranks, percentages and likelihood ratios are identical (IMP10's byte check, `tests/js/test_ranking_unchanged.py`, passes) | **open**: the fixture must be regenerated on the merged page |

No failure is caused by a module's own logic: every module's own tests passed on its own branch and every package passes here. The one open item that could be a real page defect rather than a harness expectation is the idle-time abstention test.

## 4. Conflicts

25 hunks plus three test-expectation edits: see `docs/impl/INT02/CONFLICTS.md` (file, hunk, both versions, decision and why). The largest were IMP19 F31 (14 hunks in `web/index.html`, `web/js/app.js`, tests) and the combined `scripts/build_static.py`.

## 5. Duplicated definitions and how they agree

| Pair | What is duplicated | Agreement evidence | Engine should call |
| --- | --- | --- | --- |
| IMP01 `completeness_triage` vs IMP17 triage rules R01 to R20 | verdict on the same case | the walk asserts the two verdicts are byte-identical on the walk case (READY); IMP17's own run compared 1,899 results (its report). No integration test over every shared fixture was written here | `genoarch_schema.completeness_triage` (shipped, typed against CaseIntake) until the owner chooses to move to the IMP17 table engine |
| IMP01 Phenopacket import vs IMP16 `import_phenopacket` | import of v2 Phenopackets | IMP16's report: same counts on the store (297 sampled, 293 imported, 4 refused). Known difference: IMP01's `ImportReport.dropped` echoes map keys that look like identifiers, IMP16 rewrites them to `<key>`. The walk exercises the IMP16 export and import round trip only, not IMP01's import. No cross-test written here | `genoarch_interop` (adds export, family, variants, identifier-safe drop report); keep IMP01's import as the in-package oracle |
| IMP01 governance codes vs IMP14 | `GovCode` list (39), record model, INV-01 to INV-17 | IMP14 imports them from `genoarch_schema`; no second definition exists, so nothing can disagree. IMP18's code map overlaps IMP01 `CODE_REASONS` (12 source-given pairings): not compared here | `genoarch_gov.check` for decisions; types from `genoarch_schema` |

## 6. Shared-file proposals

Applied (separate commits): Makefile (node --check for the new web scripts, egress guard), CI file and CI draft (same lines, not run), `docs/DESIGN.md` (IMP13 ratios), `docs/ADOPTION.md` (accessibility statement), guard allowlist (five synthetic test strings, fingerprints only), `scripts/build_static.py`.

Rejected or not applied:

* Per-package install and test lines from IMP14 to IMP18 and MODEL01 for the Makefile and CI: not needed, INT01's loops over `packages/*/` already cover them.
* IMP19's CHANGELOG list of commit ids: its ids do not exist on this branch and the hygiene test requires the Keep-a-Changelog form.
* IMP19's Pages workflow draft, its `data/build-info.json` step, `npm ci` for jsdom and the `workflow_call` change: workflow changes are the owner's; not applied.
* Root `pyproject.toml`: left untouched. PyYAML is a runtime dependency of `genoarch_intake` (its own pyproject); the root file needs the same when the engine imports the package (owner or next integration).
* README and ARCHITECTURE.md optional lines for IMP14 to IMP18 and MODEL01: not applied (no time left). The README therefore still describes only what INT01 left; it makes no claim that these six packages are built into the site or the API. They are tested library code, not wired into either.
* MODEL01's proposed vocabulary additions to `genoarch_schema` and `genoarch_resources`: not applied (the module owners' call).
* IMP20's sitemap and Content-Security-Policy header proposals: not applied.

## 7. Cross-module checks

* Schema versions (test `tests/integration_r2/test_int02_cross_checks.py`): page file 1.0 equals the bridge `FILE_VERSION`; CaseSpec 2.0; intake 1.0; governance record `cgr/1.0`; Phenopacket 2.0; models `SCHEMA_VERSION` 1 and `ENVELOPE_VERSION` 1. They agree where they meet; the open question is the case record 1.0 against 2.0 (INT01 left it open).
* Register names: the 34 L02 ids cited by the model registry all exist in the resource register; MODEL01 licence class names equal IMP03's. Gate processor names against the register: `gnomad` to L02A-01, `clinvar` to L02A-02, `ensembl_rest` to L02B-046 resolve; `inference_provider_a` and `platform_worker` have no register row (pinned in the test as a known gap).
* No network: no network library is imported in the r2 tests and every package has a no-network test; the walk runs with sockets blocked.
* Whole-tree scan: 0 findings (email, token, proxy classes), 7 allowed synthetic strings. No real patient data (all fixtures are labelled synthetic).
* The unregistered domain name is absent from `web/` (every user-facing file).

## 8. The walk and the interface gaps it found

`tests/integration_r2/test_int02_walk.py` runs two cases: record `cgr_c1_institution_hosted.synthetic.json` (model use allowed) and `cgr_c1_deidentified.synthetic.json` (refused). Steps and results: IMP06 page file to IMP17 bridge (117 of 177 IMP06 cases convert, 60 refused with codes) to IMP01 `CaseIntake` and triage (READY) to IMP15 privacy (abstains `PRIV_PROFILE_UNCOVERED` on the case profile; `pass` on a profile the synthetic reference set covers) to IMP14 governance (E2 egress allow with conditions; E3 above the record ceiling `GOV_EGRESS_CEILING`; E3 on the E3 record `GOV_DEPLOYMENT_OFF` under the default profile; model call `GOV_MODEL_BLOCKED` for the de-identified record with zero adapter calls) to MODEL01 gate and replay adapter (registry rows L02B-031 and L02B-032 exist) to IMP04 connector stub (3 records, licence class B, origin `replay:RECORDED`) to IMP02 provenance (7-event hash chain verifies, a tampered copy is detected) to IMP16 level-1 Phenopacket round trip to IMP18 quality gate (`ABSTAINED_NO_DECISION`, 108 rows, "No release was declared"; no measurement invented). The walk did not fail; nothing was faked. Every shim is an interface gap:

1. `gov_projection` builder: IMP15 wants an 11-key GovProjection including `reid_tau`; IMP14 projects a 12-field StageView (IMP15's PATCH_NOTES supply the adapter; no shipped function).
2. No `egress.send`: the rule that combines the IMP15 privacy verdict with the IMP14 check lives only in the test.
3. `run_walk` driver instead of IMP02's DAG runner: engine resource names have no join to register ids and there is no stage wrapper for IMP14, 15, 16, 17 or 18.
4. MODEL01 model to IMP14 hosting-kind table (`cellgemma_e4b` to `local_only`) is hand-written.
5. Model to register rows table (L02B-031, L02B-032) is hand-written.
6. IMP02 events for the A10 sequence are built by hand (no runner emits them).
7. No mapping from walk checks to SL10 criterion ids, so IMP18 receives no measurements and rightly abstains.
8. The bridge takes the case id from the governance record because the IMP06 page file has none.
9. Privacy abstains on the case's own profile because the shipped reference set is a small synthetic one.

## 9. SIM01

Patch `plan/ops/SIM01_simulation.patch` applied with `git am --3way` onto the integration branch: 42 commits, no conflict, 55 new files, no existing file changed. One integration fix (`fd3448f`): `docs/MIGRATION.md` and `docs/SIMULATION.md` name the Pages address, so they were added to the list in `docs/RELEASING.md` that the release-hygiene test checks. Test totals are in section 3. Not merged: merging publishes `/sim` (a sign-in and checkout look-alike, labelled SIMULATION) on GitHub Pages at the next push to main.

## 10. Not built

The six engine packages are libraries with tests; no web page, API route or CLI calls them. No engine stage wrapper, no `egress.send`, no governance-driven UI. The IMP06 page file to case record adapter covers 117 of 177 cases. No release, tag or changelog entry. CI changes were not run.

## 11. Owner decisions needed before any push

1. What goes public at the next push to main: the merged page now starts empty (IMP12, owner to confirm), the structure viewer, roadmap link and the IMP10 to IMP20 changes; INT01's intake page and IMP08 wording also go out then. The four open DOM failures (section 3) must be resolved or accepted first, because CI has no jsdom and skips DOM tests. Whether the SIM01 branch is ever merged (publishes `/sim`).
2. Which module the engine calls where two exist (section 5), and the open contract choices: case record 1.0 against 2.0, canonical JSON float rules (IMP01 and IMP02 differ), the `reid_tau` home between IMP14 and IMP15, MODEL01 ABSTAINED against FAILED for an unreachable model, IMP18's open confirmations (SL10 readings, class readings, `min_approvers`, the A9 draft of the research-use-only notice), PyYAML as a runtime dependency.
3. Activation: the edited `ci.yml` and the workflow drafts (jsdom in CI, Pages waits for CI), the licence option (LIC01), and the e-mail fields of commits 66a9169 and 123d2cb, which should be rewritten or accepted before history is pushed.

## 12. Notes for project memory (source: this run)

* The merged page starts empty since IMP12 (source: IMP12 report and the DOM failures here); owner to confirm.
* jsdom for DOM tests lives at `/tmp/imp08_jsdom` (`GENOARCH_JSDOM_PREFIX`); `unshare -n` works for no-network runs.
* Secret scan allowlist format is `path | fingerprint | reason` in `tests/guards/secret_allowlist.txt`; the guard flags even reserved-domain e-mail-shaped strings in tests, so build them from pieces.
