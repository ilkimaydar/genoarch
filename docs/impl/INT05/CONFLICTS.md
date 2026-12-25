# INT05 conflict log (merge of the REPO03 scope-readme port into the integration)

Merge: `scope-readme-r3-2026-12-24` (13 commits, tip 4779159, built on the public main 73da282) into `integration-r5-2026-12-24` (from `integration-r4-2026-12-24`, 1c51883); merge commit 5074efd. Rule from the brief: where REPO03's corrected public text carries the paired strict numbers, keep it; where the integration has code, keep the integration. Research use only.

**Why 22 files and 42 hunks, not the 8 hunks of UX03-03.** UX03-03 merged the five public commits with the integrated files. REPO03 re-ported REPO01 and REPO02 onto the public main, while this integration already held the earlier REPO01 and REPO02 branches; the same passages therefore collided in files the public commits never touched (changelog, citation file, Makefile, contributing guide, release guide, tests). The merge changed only five files in substance: `README.md` (one hunk), `CHANGELOG.md`, `.github/workflows/hf-space.yml` (a comment), and the new `docs/REPO03_CONFLICTS.md` and `tests/core/test_evidence_pair.py`; everything else resolved to the integration's version, which already held the same figures.

No strict value was dropped: after the merge `tests/core/test_evidence_pair.py` (REPO03) and `tests/core/test_strict_pair_beside_headline.py` (INT04) both pass.

| # | File | Hunk | REPO03 side | Integration side | Decision | Reason |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | `.github/workflows/ci.yml` | 1 | adds one `node --check web/js/roadmap.js` line to the public file | eleven `node --check` lines (intake, roadmap, firstuse, a11y, progress, worker, structview, modelhub) | INT04 (code) | superset of the REPO03 line; the public `persist-credentials: false` is in both and no permission changes |
| 2 | `.github/workflows/hf-space.yml` | 1 | a comment listing the protections to keep if a publishing job returns (pins by commit, `persist-credentials: false`, minimal permissions, exact versions) | nothing after the explanation (the workflow is disabled: `permissions: {}`, no secret, no checkout) | both: INT04 file plus the REPO03 comment | comment only; the file still publishes nothing, which `test_hf_workflow_cannot_publish_the_static_build` requires (owner decision on the publication route stays open) |
| 3 | `CHANGELOG.md` | 1 | bullet on the protection the public main already has (dependabot, shield, read-only pages jobs, `persist-credentials: false`); release-files bullet without the commit-message check | release-files bullet, ARCHITECTURE-HF bullet, commit-message check bullet | both: INT04 bullets plus the REPO03 protection bullet | the protection bullet is a true statement about the public main that INT04's text lacked; nothing of INT04 dropped |
| 4 | `CHANGELOG.md` | 2 | nothing | note on the DOI parentheses fix in `docs/LITERATURE.md` | INT04 | a change of this tree that REPO03's base does not have |
| 5 | `CITATION.cff` | 1 | shorter `message` | `message` that names the HPO paper and research use only | INT04 | fuller; both say the author list and DOI are placeholders |
| 6 | `CITATION.cff` | 2 | nothing | two owner-step comments (archive DOI, release tag) | INT04 | keeps the placeholders visible |
| 7 | `CITATION.cff` | 3 | keywords only | keywords plus the HPO 2024 reference (PubMed 37953324, record read 2026-11-29) | INT04 | the reference was checked earlier; REPO03's base has none |
| 8 | `CONTRIBUTING.md` | 1 | nothing | rule: never commit a token, key, password, address or proxy host | INT04 | guard tests and the commit-message check rest on it |
| 9 | `CONTRIBUTING.md` | 2 | nothing | hash-pinned install and lock-file sections | INT04 | the lock files exist only in this tree |
| 10 | `CONTRIBUTING.md` | 3 | nothing | commit-message section and `make hooks` | INT04 | the hook exists only in this tree |
| 11 | `Makefile` | 1 | .PHONY without install-locked, licence, hooks targets | longer .PHONY line | INT04 | targets exist only in this tree |
| 12 | `Makefile` | 2 | test target comment without packages | comment names the per-package pytest sessions | INT04 | describes what `make test` does here |
| 13 | `Makefile` | 3 | one `node --check` line | eleven `node --check` lines, `check_gov_calls.py`, licence-register and licence-check targets | INT04 | code; superset |
| 14 | `README.md` | 1 | 'and there is no code to run for it' | 'also holds tested library code ... the website and the API do not use it' | INT04 | REPO03's sentence is false on this tree (the packages exist); INT04's states what is code and what is not |
| 15 | `README.md` | 2 | Correction paragraph, then a table of 7 rows with the strict column in bold, then the same notes | Correction label, the same paragraph facts, a table with the strict column plus two rows labelled 'not measured' (before temperature scaling, random sets), 2020-or-later pair, run name | INT04 | both carry the strict values 0.232 and 0.305 beside the headline 0.613 and 0.658, with intervals; INT04's text holds every REPO03 figure and the extra labelled rows; the strict-pair tests pass on it |
| 16 | `README.md` | 3 | adds 'both with the case's own paper in the index; with the paper withheld the rate is 0.300, and the gene-removed rate was not repeated' | bare 0.285 and 0.245 in the Limits bullet | REPO03 | the only hunk where REPO03 carries a paired strict value that INT04's text lacks (REPO03 audit: 0.285 and 0.245 stood without a partner) |
| 17 | `README.md` | 4 | nothing (its base has no packages) | table of the thirteen packages and `web/intake.html` | INT04 | tree facts |
| 18 | `core/genoarch_core/method_card.py` | 1 | licence sentence 'derived from HPO release files ...' | licence sentence built from the `derived` text, names OMIM, Orphanet and DECIPHER terms | INT04 | code; `web/data/method_card.json` is generated from it and the build leaves it byte-identical |
| 19 | `docs/ADOPTION.md` | 1 | Support row, versions row, 'Accessibility statement: None' | placeholder route in the Support row, build id in the versions row, `docs/ACCESSIBILITY.md` | INT04 | tree facts (SECURITY.md here keeps its placeholder; the accessibility file exists) |
| 20 | `docs/ARCHITECTURE.md` | 1 | nothing | rows for the package folders, guard tests, drafts and lock files | INT04 | tree facts |
| 21 | `docs/DATA_CARD.md` | 1 | overlap bullet with the lower-bound sentence and the EVALUATION link | the same counts (5,346 of 6,726; 2,368 of 3,619), the same lower bounds, the same link | INT04 | same facts and numbers; INT04's wording already had them |
| 22 | `docs/DEPLOY.md` | 1 | static hosts request `health` on every load; Pages not gated by CI | opt-in server detection (UX01 F22), build id, analysis thread, Pages not gated by CI | INT04 | the page behaviour changed in this tree; the 'not gated' sentence is in both |
| 23 | `docs/DEPLOY.md` | 2 | nothing | after-deploy checklist items 5 and 6 (build id, provisional ranking, tag) | INT04 | tree facts |
| 24 | `docs/EVALUATION.md` | 1 | nothing | section 'Reproducing the evaluation' (archive not deposited, DOI to be assigned) | INT04 | the section is true and states what is not yet available |
| 25 | `docs/MODEL_CARD.md` | 1 | link to EVALUATION.md after 'immaterial' | refit note, location of `calibration_strict.json`, the page stops without a valid calibration file | INT04 | superset; the link style differs only |
| 26 | `docs/MODEL_CARD.md` | 2 | strict table of six configurations (30 cells) and metrics with the paper in the index | the same table cell for cell, the strict further metrics (top-3, MRR, AUROC, 24.9% answered, 57.0% correct, 0.318 against 0.232), open-world strict rate | INT04 | INT04 holds more of the strict values; no number differs |
| 27 | `docs/MODEL_CARD.md` | 3 | duplicate-entry caveat in one line | duplicate-entry caveat with how the page marks it | INT04 | fuller |
| 28 | `docs/RELEASING.md` | 1 | lists `web/index.html (About, Contact)` among the files that hold the site address | no such line | INT04 | `test_public_addresses_appear_only_in_the_files_the_releasing_guide_lists` fails with the line: this tree's `web/index.html` holds no address |
| 29 | `requirements-dev.txt` | 1 | nothing | hypothesis, jsonschema | INT04 | the packages need them |
| 30 | `scripts/build_static.py` | 1 | nothing | two lines that drop the structure and models links from the single file | INT04 | code (IMP20, IMP21) |
| 31 | `tests/core/test_release_hygiene.py` | 1 | one-piece proxy-host pattern | pattern assembled from fragments so no file spells it | INT04 | the one-piece spelling would trip the scanners |
| 32 | `tests/core/test_release_hygiene.py` | 2 | nothing | three commit-message files in the list | INT04 | files exist only here |
| 33 | `tests/core/test_release_hygiene.py` | 3 | asserts a private route in SECURITY.md (the public file) | asserts the placeholder route of this tree's SECURITY.md | INT04 | this tree keeps its SECURITY.md (owner decision C10 of INT04); the test follows the file |
| 34 | `tests/core/test_release_hygiene.py` | 4 | nothing | detector self-tests built from fragments | INT04 | test code |
| 35 | `tests/core/test_web_static.py` | 1 | four scripts checked for inline code | seven scripts | INT04 | covers the scripts added here |
| 36 | `tests/core/test_web_static.py` | 2 | nothing | worker script loads only the engine by a relative literal | INT04 | test of F31 |
| 37 | `tests/core/test_web_static.py` | 3 | comment 'everything is inline' | same assert, comment points to build_static.py | INT04 | comment only |
| 38 | `web/data/method_card.json` | 1 | licence text of REPO03 | licence text of the `derived` variant | INT04 | generated file; follows method_card.py (hunk above); build then leaves it unchanged (`git diff --exit-code -- web/data` clean) |
| 39 | `web/index.html` | 1 | no links to the structure and models pages | two nav links | INT04 | pages exist only here |
| 40 | `web/js/app.js` | 1 | public Analyze text: 'model confidence' labels, abstain wording | integrated Analyze text: pending state, 'probability derived from disease posteriors', open-world sentence with AUROC | INT04 | code; the integrated page already has no 'calibrated confidence' beside the top gene (UX03-01 repaired on this side) |
| 41 | `web/js/app.js` | 2 | public Method text: dated Correction paragraph, 3-column table with inline strict strings (including 0.249 with 0.206-0.294), 'everything below was measured with the paper in the index' | integrated Method text: `LPO` table, 'ruo-strong' paragraph, per-block labels | INT04 code and labels, then edited by hand (commit f027545) | the dated 'Correction (December 2026)' lead was added back; the interval 0.206-0.294 is added only because the E0b file supports it (abstain row, one minus its ends) and docs/EVALUATION.md now states it |
| 42 | `web/js/app.js` | 3 | footer without the build id; no strict variant of the data line | footer with the build id; strict-variant data line | INT04 | code |

Hunks listed: 42.

## Resolution after the merge that changed a decision

* `docs/RELEASING.md` hunk (row 28): first taken from REPO03, then removed in the merge commit after `tests/core/test_release_hygiene.py` failed (1 failed, 60 passed in the targeted run); the line named a file that holds no address in this tree.

## Files that merged without a conflict

The merge touched 41 files of REPO03; apart from the 22 above, every REPO03 change was already in the integration byte for byte (checked by `git diff --cached --stat` against `integration-r4-2026-12-24`: 5 files differ, 99 insertions, 1 deletion before this log).
