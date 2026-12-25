# INT05 integration report (REPO03 port, UX03 and SEC01 fixes)

Run 2026-12-24 from 02:36 (sandbox clock). Local only: nothing pushed, tagged, released, uploaded or e-mailed; no workflow ran. Research use only. I sent no request to an outside service (headless Chrome tried one Google host itself; the proxy refused it).

## 1. Short answer

* `integration-r5-2026-12-24` (the commit that adds this file; code frozen at 06f1ea5): r4 (1c51883), the merge of REPO03's `scope-readme-r3-2026-12-24` (tip 4779159, merge commit 5074efd), then 8 commits. `integration-r5-sim-2026-12-24` (ea6a83d plus a documentation merge of r5): r4-sim plus r5 and one harness line; SIM01's labelled-simulation guarantees unchanged.
* **15,228 passed, 0 failed, 77 skipped** (INT04: 15,218). Public main untouched.

## 2. REPO03 merge (CONFLICTS.md)

22 files and 42 hunks conflicted (UX03-03 predicted 8): REPO03 re-ported REPO01 and REPO02, which the integration already held. REPO03's text stays where it adds a paired strict value; the integration's where it is code or fuller. Five files changed in substance: README Limits bullet (strict abstain rate 0.300 beside 0.245), a CHANGELOG bullet, a comment in `hf-space.yml` (still disabled), `docs/REPO03_CONFLICTS.md`, `tests/core/test_evidence_pair.py`.

## 3. Fixes

* **UX03-02 (P1), closed.** In Chrome 159 Getting started read "could not be computed": with the worker, the page thread holds a search-only engine. `workedExample` now awaits the page backend. jsdom has no Worker, hence the miss. New: a Node test of the worker-shaped state and 5 opt-in real-Chrome tests; the old code fails 2 of the 5 and all 4 Node tests.
* **UX03-07, found by that run, closed:** the index download overwrote a failure sentence in the status line.
* **UX03-01, 05 closed; 04 partly:** "calibrated" is gone from the Genes note and "How to read this", which say the confidence runs too high without the case's own paper (0.318 against 0.232). Method page: dated correction, why the overlap inflates, strict files not in the repository, why 0.090 is not better calibration. The strict share answered gets 0.206 to 0.294: one minus the abstain row of E0b_results.tsv (checksum equals `docs/EVALUATION.md`).
* **UX03-10 closed as a file:** `infra/drafts/pages.yml` gets a `browser` job before build and deploy; inert until copied; Playwright installs without hashes.
* **SEC01-005, 006, 028 closed; 001, 002, 027, 029 partly:** test fixtures joined at run time; the Legal view names the unverified OMIM, Orphanet and DECIPHER terms; the Space card drops its MIT line. All 51 rows: `INT05_findings_closed.tsv` (CLOSED 14, PARTLY 6, OPEN_OWNER 9, NOT_CHANGED 22).

## 4. Tests (as printed; INT04 in brackets)

* 13 package sessions, summed: 13,361 passed, 77 skipped [same].
* Root: 1216 passed in 63.80s (0:01:03) [1,210 passed]. DOM: 651 passed, 1 warning in 393.02s (0:06:33) [647 passed]. Real Chrome, opt-in: 5 passed in 8.15s.
* Sim branch: Node 265 pass, 0 fail; tests/sim 73 passed; root 1220 passed; DOM 651 passed, 1 warning [265 Node, 73 pytest, 1,287 root with sim, 647 DOM].
* Smoke: IMP20 41 of 41 checks passed; IMP21 39 passed, 0 failed, 39 checks [IMP20 41/41, IMP21 39/39].

Suites ran at code freeze (r5 06f1ea5, sim ea6a83d); later commits change only documentation and a test docstring. The first final run failed one test: my conflict log named 0.613 and 0.658 without 0.232 and 0.305; fixed. Ruff, `node --check`, static build, data diff clean; secret scan 0 findings.

Screens: `screens/`, real Chrome, each checked by eye.

## 5. Hygiene

Scan at code freeze of the tree (1,084 files), the history of both branches and 289 commit headers: no personal e-mail address, token, session id, institutional mail domain or proxy address (test fixtures only). Author fields: 235 reserved or no-reply, 49 empty, 5 GitHub relays (public commits, unchanged). Four public commits carry a session link (adf1673, ceb69cb, 5c33edd, e719603); removing it needs a force-push to protected history, so they stay (owner's call). None of INT05's does.

## 6. Owner decisions (recommendation first)

1. Pull request from `integration-r5-2026-12-24`, not the sim branch; strip session trailers on squash.
2. `hf-space.yml`: keep disabled; delete the HF_TOKEN secret. SECURITY route: confirm private reporting, then drop the placeholder. Cooldown: extend to pip and docker (support UNVERIFIED here).
3. Pages: copy the draft once Playwright is in a hashed lock, or confirm the ruleset requires CI and Shield.
4. Commit fields: accept; rewriting is yours.
5. LIC01, SIM01 decisions 1 to 10 (1 first); shield secret allowance.
6. Not run, UNVERIFIED: merged `ci.yml`, the drafts, what the shield scans.

## 7. Bundle and patch

`INT05_integration.bundle` is thin: it needs a repository holding commit e719603da6c7e1127840bfabb78c3d1818aa4a8d. Verify passes there; a fetch into a public-repository clone gives both heads; a plain clone fails. Patch: three disjoint parts (about 3.5 MB each); `git apply` on 73da282 gives the r5 tree.
