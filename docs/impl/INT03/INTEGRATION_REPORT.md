# INT03 integration report (third integration, release R1 preview)

Run date 2026-12-24. Author: INT03. Everything is local: nothing was pushed, tagged, released, uploaded or e-mailed, no workflow ran, no version is claimed, and the clone has no remote. Research use only.

## 1. Short answer

* Branch `integration-r3-2026-12-23` (from `integration-r2-2026-12-23`, ffb9994): the four open DOM failures of INT02 are closed, the IMP21 model hub is merged, one page defect found by the merge is fixed. 0 failed tests.
* Branch `integration-r3-sim-2026-12-23`: r3 plus the 43 INT02 sim commits (SIM01 plus one fix), clean. Not merged into r3: merging publishes `/sim` on GitHub Pages.
* Totals: INT02 15,158 passed, 4 failed; INT03 **15,206 passed, 0 failed, 77 skipped** (section 4).

## 2. Changes since INT02 (commits on r3)

| Commit | What |
| --- | --- |
| bd5220d | idle-time abstention test (fix 1) |
| 3b6fc5e | Retry scenario (fix 2) |
| 23d1ddd | page-ranking fixture regenerated (fix 3, two tests) |
| 1f2ccbe, d5560e2 | IMP21 model hub (its two commits, one conflict) |
| 1112b55 | single-file build drops the `models.html` link (IMP21 note) |
| fdb0d0a, 1061df9, 02b534b | `node --check` for the two IMP21 scripts in Makefile, CI file (edited, not run), CI draft |
| 6116bf1 | ruff line wraps in my test changes |
| 5edfec4 | main navigation may wrap (page defect, section 5) |
| two docs commits | conflict log, this report |

## 3. The four failures, with causes

1. **Idle-time abstention test.** The page is correct. The empty start (IMP12) runs `run()` on the empty list, which writes `hidden` on a results block that is already hidden; the scenario's MutationObserver logs that write and the scenario read the block then, so the first logged state was `hidden`. A probe (attribute, old value, time) showed one such record about 200 ms after boot, then `hidden` and `data-status` set together at the first ranking (`pending`), then `answered` after the idle time. The test now requires the first shown state to be `pending`, allows `hidden` only as one leading entry, and requires a final state at the end. No page file changed.
2. **Retry scenario.** The page is correct. The scenario waited for a ranking after Retry; the empty start draws none. It now waits for what a user sees (Retry gone, inputs on, no error, HPO release in the footer), checks the list is empty and the examples are on, then chooses an example and checks a ranking comes.
3. **Two page-ranking tests.** The fixture predates IMP12. Proof before regenerating (13 synthetic lists, both pages): the IMP10 byte check (`tests/js/test_ranking_unchanged.py`) passes; `engine.js`, `index.json.gz`, `calibration.json` and `method_card.json` are byte-identical between df8f0ad and r3, and `core/` has no change; the old page reproduces the old fixture 13 of 13; between old and merged page 451 table rows are identical, 13 disease rows differ by one inserted "possible duplicate" note each, the 13 summaries have identical number tokens once IMP12's added sentence is removed, and the 13 exports differ by one added key, `data_notice.knowledge`, in a leaf-by-leaf comparison. **Fixture file sha256, old `7c3e13a30f6442b76b77a8e69e6eb7e13d28d6e2ad018dc18e98590d04f8a07a` (92,509 bytes); new `73bcee6ed8b4ce3a4baaafb25039ae421febdc541fc8773380b6dee180463595` (98,285 bytes).** The new fixture keeps one digest per list of the old rows' number tokens and a new test recomputes them.

## 4. Tests, before and after

| Run | INT02 | INT03, as printed |
| --- | --- | --- |
| 13 package sessions (one pytest call each) | 13,361 passed, 77 skipped | 13,361 passed, 77 skipped, 0 failed (per package identical to INT02) |
| Root `tests/core tests/guards tests/integration_r1 tests/integration_r2` | 1,157 passed | 1,198 passed (run twice) |
| Root DOM suite `tests/js tests/api` | 8 failed, 636 passed (first run); 4 open after fixes | 647 passed, 1 warning in 379.06 s (final code tree, 5edfec4); the run before the nav change: 647 passed in 467.30 s |
| Five files that held the failures | 6 failed, 48 passed | 60 passed in 118.97 s |
| **Overall** | 15,158 passed, 4 failed | **15,206 passed, 0 failed, 77 skipped** |

Also: ruff all checks passed; `node --check` ok on the new scripts; static build exit 0 and `git diff --exit-code -- web/data` clean; `secret_scan.py --tree` 0 findings, 7 allowed. IMP21's own tests: `node --test` 50 of 50 and 22 of 22; `pytest` 40 passed (run on the sim branch; on r3 they sit inside the suites above). Sim branch: `node --test tests/sim/*.test.mjs` 265 of 265; `pytest tests/sim` 73 passed; root suites with sim 1,275 passed; `node --check web/sim/js/*.js` ok. The DOM suite was not run on the sim branch (it adds only new files and one doc line).

## 5. Model hub merge and the page check

IMP21 (a separate page, `web/models.html`) was fetched from its local clone and cherry-picked, because a merge would replay IMP10, whose commits sit under other ids here. One conflict: the nav in `web/index.html` (all three links kept, `CONFLICTS.md` C1). The shared-file proposals that tests need were applied. Headless Chrome against the merged multi-file build (`dist/site`, 127.0.0.1 only): IMP20's script 41 of 41 PASS and IMP21's 39 of 39 PASS, as in their own runs; the models page makes no request after its own files.

The nav now has eight links. At 561 px the index page scrolled sideways (scrollWidth 592, one link clipped); one CSS property (`.nav { flex-wrap: wrap }`) fixed it: no sideways scroll at 320, 390, 561, 600, 768, 1024 and 1280 px (one machine, one browser).

## 6. SIM01 branch and the owner decisions it needs

Main is untouched. Decisions, from `plan/ops/SIM01_report.md` section 6: (1) serve the simulation from GitHub Pages at all (Pages deploys on every push to main without waiting for CI; the report's pick: serve it with the banner, remove it before any real charge); (2) link to it from the site; (3) domain order; (4) server route A, B or C; (5) prices and names are examples; (6) six test-card numbers from memory, UNVERIFIED; (7) keep or strip plan-document names on public screens; (8) review two step labels against the research-only guard; (9) lint does not `node --check` `web/sim`; (10) smaller choices. New: the IMP21 credit preview reads SIM01's `localStorage` state (`genoarch.sim.v1.state`); the key and the five field names it reads exist in the SIM01 code (search), but a state written by SIM01 was not fed to the reader end to end.

## 7. Release checks (udp-repo-release-hygiene, udp-identifier-hygiene)

* Tree, both branches: the repository scan 0 findings, 7 allowed. My scan of every tracked text file: no e-mail address, token, session id or institutional mail domain; the proxy keyword is in two lines of IMP21's `test_modelhub_static.py` (scanner pattern and a constructed negative input on a reserved domain); the owner's name is in the licence line only. The unregistered domain name (INT02 section 7) is in no file under `web/`.
* History of both branches (every text blob): 8 reserved-domain e-mail-shaped strings in older versions of `packages/genoarch_qa/tests/test_models.py` (synthetic, built from pieces in the tree since INT02); the proxy keyword in three scanner tests. No token.
* Commit e-mail fields (not rewritten; owner decision): of all commits on both branches, 49 author and 4 committer fields are empty and 3 carry a tool-supplied no-reply relay address (66a9169 and 123d2cb, the pair INT02 named, and e719603, already on main); all others, my 13 among them, carry the generic no-reply on a reserved domain. No personal address.
* Research-use-only: README (5 mentions), 9 docs and every `web/*.html` page, including `web/sim/index.html`, state it. The sim page says "SIMULATION. No real account, no real payment, no data leaves this browser."; the models page says it is connected to nothing.

## 8. Open items

* CI has no jsdom, so DOM tests skip there; the edited CI file was not run.
* The fixture name still says `before_imp13` (kept so no reference breaks).
* README and ARCHITECTURE do not mention the models page; the six engine packages are still unwired libraries (INT02 section 10).
* IMP21 prints its own gaps on the page: no `as_of` in the stamp, no reason codes for a rejected key, CellGemma wording, the AlphaFold Server row predates TERMS01, ABSTAINED against FAILED.
* Chrome's background calls to a Google account host were refused by the sandbox proxy; the pages' own request lists show only own files.

## 9. What the owner decides

1. INT02 section 11 stands (public content of the next push, which module the engine calls, activation, LIC01); the push now also carries the models page, its nav link and the wrapping nav.
2. IMP21: placement (top-level link or under Method), the 60-minute key idle limit, counsel review of the no-endorsement line, ABSTAINED or FAILED, TERMS01 for L02B-018, the CellGemma gating conflict, OD-039, OD-022b.
3. SIM01 decisions 1 to 10 (section 6), decision 1 first.
4. The three relay-address commit fields: accept or rewrite before history is pushed.
