# INT03 conflict log

Branch `integration-r3-2026-12-23`, from `integration-r2-2026-12-23` (INT02, commit ffb9994). One conflict hunk came up in the model hub merge; the four open DOM failures of INT02 were test-side and are recorded after it. Ids on this branch differ from the module's own ids; the module id is given in the second column.

## Model hub merge (IMP21)

The IMP21 branch `impl-imp21-2026-12-23` has two commits on `impl-imp10-2026-12-23` (df8f0ad). Its base commits are the IMP10 commits of the module branch, and the integration branch holds the same changes under other ids (INT02 applied them as new commits), so a merge would have replayed IMP10 a second time. The two IMP21 commits were therefore cherry-picked (`git cherry-pick 2a7cf65 f819df0`), after a local fetch of that branch (no remote is configured in this clone). The IMP21 patch file touches 15 files, 14 of them new; the only shared file is `web/index.html`.

| Id | Module commit | File and hunk | Both versions | Decision and why |
| --- | --- | --- | --- | --- |
| C1 | IMP21 2a7cf65 (now 1f2ccbe) | `web/index.html`, main navigation, after the Literature link | HEAD: `roadmap.html` (Roadmap) and `structure.html` (Structure viewer, IMP20); IMP21: `models.html` (Models and services) at the same place | all three kept in that order, before About. The nav now has eight links (three in-page routes, three pages, About, Legal); the IMP21 note said "seven" because it did not count the Roadmap link. Wrapping at 561 to 600 px was known since INT02 and is not made worse by a one-line label; see the open items in the report |

No other hunk conflicted: `web/models.html`, `web/js/modelhub.js`, `web/js/modelhub_data.js`, `web/css/modelhub.css`, `web/data/model_hub.json`, `tests/` and `docs/impl/IMP21/` are new files, and the second IMP21 commit (tests) applied clean.

## Shared-file proposals of IMP21 (separate commits, one per file)

| File | Proposal | Applied |
| --- | --- | --- |
| `scripts/build_static.py` | one `replace` line so `dist/genoarch.html` carries no dead link to `models.html` (consequence 1 of the IMP21 patch notes) | yes, 1112b55; build exit 0, `git diff --exit-code -- web/data` clean, neither `models.html` nor `structure.html` in the single file |
| `Makefile`, `.github/workflows/ci.yml`, `infra/drafts/ci.yml` | `node --check` for `web/js/modelhub.js` and `web/js/modelhub_data.js` | yes, fdb0d0a, 1061df9, 02b534b. Without them two tests failed after the merge (`test_make_lint_and_ci_syntax_check_every_script_of_the_website`, `test_ci_draft_installs_from_the_hashed_lock_and_runs_every_gate`). The CI file is edited, not run |
| `README.md`, `docs/ARCHITECTURE.md` | one sentence that the models and services page is a preview connected to nothing | no: the README of this tree describes only built and tested features, and the page is described on its own screen and in `docs/impl/IMP21/README.md`. Left to the owner |

## The four open failures of INT02 (test side only, no page file changed)

| Id | Test | Cause | Decision | Commit |
| --- | --- | --- | --- | --- |
| T1 | `test_worker_page.py::test_the_abstention_test_starts_by_itself_after_the_idle_time_and_says_so_in_a_live_region` | the empty start of IMP12 runs `run()` on the empty list, which writes `hidden` on the already hidden results block; the scenario's MutationObserver logs that write as a state `hidden` before the first result. Probe: one `hidden` record about 200 ms after boot (old value hidden, no `data-status`), then `hidden` and `data-status` together at the first ranking (read `pending`), then `answered` | the page is correct (first shown result provisional); the test takes the first shown state, requires it to be `pending`, allows `hidden` only as one leading entry, and requires a final state at the end | bd5220d |
| T2 | `test_a11y_failure_states.py::test_retry_asks_the_network_again_and_turns_the_inputs_back_on` | the scenario waited for a ranking after Retry; the empty start draws none | the scenario waits for the Retry button to go and the inputs to come on; the assertion "the example list is shown again" became "the list is empty, the example buttons are on, and choosing one gives a ranking" | 3b6fc5e |
| T3 | `test_page_ranking_unchanged.py` (two tests) | the fixture was made before IMP12 (summary wording, "possible duplicate" note on 13 disease rows, `data_notice.knowledge` in the export) | regenerated only after the proof in the commit message and the report (engine, index and calibration files byte-identical, IMP10 byte check passes, old page reproduces the old fixture 13 of 13, every rank, percentage and likelihood-ratio token equal); old file sha256 `7c3e13a3...a07a`, new `73bcee6e...3595`; the new fixture keeps per-list digests of the old numbers and a test recomputes them | 23d1ddd |
| T4 | ruff E501 in the lines above | line limit 160 | lines wrapped | 6116bf1 |
