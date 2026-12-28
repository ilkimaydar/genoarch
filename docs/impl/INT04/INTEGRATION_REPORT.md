# INT04 integration report (fourth integration: the public main merged in)

Run date 2026-12-24. Author: INT04. Local only: nothing was pushed, tagged, released, uploaded or e-mailed, no workflow ran, no version is claimed; the clone has no remote. Research use only. No outside request was made.

## 1. Short answer

* Branch `integration-r4-2026-12-24` (head: the commit that adds this report; id in the checkpoint file): `integration-r3-2026-12-23` (b817077) plus a merge commit (e466173) of the public main (`remote-main-2026-12-24`, tip 73da282, five commits of 2026-12-23 made on the owner's account), plus four small commits. Branch `integration-r4-sim-2026-12-24`: r4 plus the 43 SIM01 commits, applied clean. Main of the public repository is untouched; nothing is pushed.
* Totals: INT03 15,206 passed, 0 failed, 77 skipped; INT04 **15,218 passed, 0 failed, 77 skipped** (section 4). One DOM test failed in the first full run and was a page fault (T4 below), fixed and re-run.
* The public main is protected, so the route is a branch and a pull request that the owner approves (section 8).

## 2. What merged

| Remote commit | Content | How it landed |
| --- | --- | --- |
| 738b4e9 shield scan and tighter workflow access | `shield.yml`, `dependabot.yml`, `SECURITY.md` new; `ci.yml`, `hf-space.yml`, `pages.yml` changed | `shield.yml`, `pages.yml` and the `ci.yml` change (`persist-credentials: false`) kept as the remote has them; the other three files conflicted (C8 to C10) |
| 5c33edd, adf1673 docs and README | strict pair beside the inflated values in the data card, model card, README | the integration already held the same figures in fuller form; remote labels merged in (C1 to C4) |
| ceb69cb, 73da282 Method page and chart | third column on the Method page, case counts as numbers | integration's page kept, `Number(b.n)` taken (C5 to C7) |

The remote changed no engine, data or fixture file (`web/js/engine.js`, `core/`, `web/data/`, `tests/fixtures/` are byte-identical between r3 and r4), so the ranking fixture was not regenerated (sha256 `73bcee6e...3595`); the IMP10 byte check passes.

## 3. Conflicts and decisions (full table: `docs/impl/INT04/CONFLICTS.md`)

Seven files conflicted; ten hunks were edited by hand. Rule: the remote's accuracy corrections stay in substance; its workflow permissions, pins and shield workflow stay as it has them; the integration's test steps are added without loosening a permission.

* README, DATA_CARD, MODEL_CARD, `app.js` (C1 to C7): the integration's text and structure kept (it already printed the strict pair with intervals, the caveats and the 2020-or-later figures); added from the remote: the "Correction (December 2026)" label, "internal re-evaluation (23 December 2026), not peer reviewed", "use the withheld figures when quoting accuracy", the model-card pointer, `Number(b.n)`. Not carried: the remote's duplicate README section and its clause "its files are not in this repository" (this tree holds `docs/EVALUATION.md`).
* `dependabot.yml` (C8): the integration's three ecosystems, plus the remote's seven-day cooldown on github-actions.
* `hf-space.yml` (C9): the integration's disabled workflow (`permissions: {}`, no secret, no checkout) won over the remote's hardened publishing job. It loosens nothing, and `test_hf_workflow_cannot_publish_the_static_build` requires it. **Owner decision.**
* `SECURITY.md` (C10): the integration's policy with the remote's Security-tab route and a placeholder that the owner confirms private reporting is on (UNVERIFIED).
* Number check: 71 numeric tokens in the remote's added lines; 69 trace to `docs/EVALUATION.md`, the summary or the integration text; **0.206 and 0.294** (interval of the strict share with confidence of at least 0.5) trace to nothing local and are not in the merged tree (T4).

## 4. Tests, before and after

| Run | INT03 | INT04, as printed |
| --- | --- | --- |
| 13 package sessions (one pytest call each) | 13,361 passed, 77 skipped | 13,361 passed, 77 skipped, 0 failed (per package identical) |
| Root `tests/core tests/guards tests/integration_r1 tests/integration_r2` | 1,198 passed | 1,210 passed (12 new: strict-pair file 7, shield 4, grammar guard of the new file 1) |
| Root DOM suite `tests/js tests/api` | 647 passed in 379 s | first run before the page fix: 646 passed, 1 failed in 425 s; final tree d082677: 647 passed, 1 warning in 283 s |
| Overall | 15,206 passed, 0 failed | **15,218 passed, 0 failed, 77 skipped** |
| Simulation branch | 265 Node, 73 pytest, 1,275 root with sim | 265 Node, 73 pytest, 1,287 root with sim; `node --check web/sim/js/*.js` ok (27 files); root DOM suite on it: 647 passed, 1 warning in 274 s |
| Headless Chrome on `dist/site` (127.0.0.1) | IMP20 41 of 41, IMP21 39 of 39 | IMP20 41 of 41, IMP21 39 of 39; a scratch check of the rendered Method page 7 of 7 (0.613 beside 0.232, 0.658 beside 0.305, three rows say "not measured", no outside request) |

Also: ruff passed; `node --check` ok on 14 `web/js` files; static build exit 0, `git diff --exit-code -- web/data` clean; the repository secret scan 0 findings, 7 allowed, on both trees.

## 5. Failures after the merge, with causes

All four were caused by the merge, not by a module.

1. and 2. `test_the_ci_and_pages_drafts_keep_the_steps_of_the_active_files`, `test_drafts_use_the_commits_the_active_workflows_already_pin`: the public `pages.yml` bumped three action pins (configure-pages v6.0.0, upload-pages-artifact v5.0.1, deploy-pages v5.0.1); the drafts were stale. The page was right; `infra/drafts/pages.yml` and `rollback.yml` take the same pins (99bef86). No workflow was run.
3. `test_workflow_structure[shield.yml]`: the strict rule allows only `GITHUB_TOKEN`; shield passes `SHIELD_DENYLIST` to its reusable workflow. The workflow is the owner's and stays; the test now grants that one secret to that one file, and a new test pins the allowance (empty top-level permissions, one job with `contents: read`, one workflow pinned by commit, one secret by name, never `inherit`) (4e13e10).
4. `test_the_strict_figures_the_page_prints_are_the_documented_ones` (DOM): my first resolution had taken the public page's "0.249 (0.206-0.294)" into the Method page; the interval is in no evidence file. The test is right and the page was wrong; the cell is back to "0.249" (d082677).

## 6. Release checks (udp-repo-release-hygiene, udp-identifier-hygiene, udp-evidence-honesty, udp-scope-guard-audit)

* New test `tests/core/test_strict_pair_beside_headline.py` (kept): every public text file that holds 0.613 or 0.658 (or 61.3% or 65.8%) holds 0.232 or 0.305 (or percent forms) of its own kind within 900 characters; every `metric(...)` row of the Method page built from the method card passes a withheld value, except negative log-likelihood and the calibration error before scaling; each check has a negative control, and removing the strict values from six real files makes it fail.
* Identifier scan, trees and history of both branches (264 commits, 1,612 blobs, scanned before the last docs commit): no e-mail address, token, session id or institutional mail domain in either tree; the proxy keyword is in two lines of `tests/core/test_modelhub_static.py`; history holds 8 reserved-domain e-mail-shaped strings in old versions of `packages/genoarch_qa/tests/test_models.py` and the proxy keyword in three scanner tests. No token. Commit fields (not rewritten): author, 207 generic no-reply on a reserved domain, 49 empty, 3 tool-supplied no-reply on the vendor domain (123d2cb, 66a9169, e719603), 5 GitHub account no-reply relays (the five public commits, already public); committer, 252 generic, 4 empty, 3 vendor, 5 GitHub web-flow.
* Research use only: README 5 mentions, 9 of 12 docs, all 6 pages (7 with `/sim`); the sim page says "SIMULATION. No real account, no real payment, no data leaves this browser."

## 7. Open items

* CI has no jsdom, so the DOM tests skip there; the merged `ci.yml` and the drafts were not run. What the owner's reusable shield workflow scans was not read (it lives in another repository): UNVERIFIED.
* The strict-share interval of the public Method page is unconfirmed; the cooldown covers github-actions only.
* The bundle verifies, but `git clone` of it alone fails: the base commit e719603 is a shallow boundary of this clone (as for the INT02 and INT03 bundles). `git fetch` into a repository with that commit works (tested).
* REPO03 edits the README and roadmap on the same main: this branch changes three phrases in the README evaluation section, so expect a small textual conflict there.
* The CHANGELOG has no line for the shield scan or the workflow hardening. INT03's open items stand.

## 8. What the owner decides

1. Open a pull request from `integration-r4-2026-12-24` to the protected main (never the sim branch). It carries everything of INT02 to INT04 that is public: see INT03 section 9 and INT02 section 11.
2. C9: keep `hf-space.yml` disabled, or restore the remote's publishing job and change the test.
3. C10: confirm private vulnerability reporting is on, then drop the placeholder (and the checklist item).
4. T4: confirm 0.206 to 0.294 from the run files, then add it to `docs/EVALUATION.md` and `LPO.coverage` together.
5. C8: extend the cooldown to pip and docker or not; confirm the three Pages pins in the drafts before activating them.
6. T3: confirm the shield secret is yours and the allowance may stay.
7. Commit e-mail fields (section 6): accept or rewrite before history is pushed.
8. SIM01 decisions 1 to 10 (INT03 section 6), decision 1 first.
