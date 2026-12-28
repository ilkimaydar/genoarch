# REPO03: how the earlier work was merged onto the public main

Base: the public main at `73da282` (five commits of 23 December 2026 after `e719603`). Earlier work brought forward:
the evidence correction (REPO01, branch `evidence-correction-2026-12-23`) and the scope README and release hygiene
(REPO02, branch `scope-readme-2026-12-23`). Nothing here was pushed. The numbers in the public text were audited
against the evaluation sources before anything was ported: 131 statements, 120 match, 0 mismatch, 11 could not be
verified from the sources available (listed at the end).

## Files that both sides wrote, and the decision for each

| File | What the public main did | What the earlier work did | Decision |
| --- | --- | --- | --- |
| `README.md` | Corrected the Evaluation section (seven-row table, strict column in bold, 0.318 against 0.232) | REPO01 reworded the intro, the confidence row, the evaluation and the limits; REPO02 rewrote the whole README | Three-way merge, then read by hand. REPO02's layout (status table first) is kept. The Evaluation text is the public main's, because its numbers are right; REPO01 additions that it lacks are added (full-index under-confidence 0.501 against 0.613, refit temperature 0.2478 against 0.1736 in use, the 2020-or-later pair, the open-world note, the link to `docs/EVALUATION.md`). Two edits by hand: the open-world Limits bullet now says 0.285 and 0.245 are in-index values, gives the strict 0.300 and says the gene-removed rate was not repeated; the strict term is named once. The AI-use sentence is unchanged. |
| `SECURITY.md` | Added a short policy: report privately through the Security tab, no public issue | REPO02 added a placeholder policy | The public file is kept byte for byte. REPO02's version is dropped. The security test now checks the public file; the changelog and the adoption guide no longer call the route a placeholder. |
| `.github/workflows/hf-space.yml` | `persist-credentials: false`, exact pins `numpy==2.5.5` and `huggingface_hub==2.8.0`, actions pinned by commit | Removed checkout, build, upload and secret; manual only; prints an error and exits 1 | REPO02's file, because the Space must not mirror the site. It has `permissions: {}` (the public file had `contents: read`), no checkout, no install and no secret, so no permission or pin is weakened. The public protections are kept as a comment for any future publishing job. |
| `.github/workflows/pages.yml` | Read-only default permissions, build job reads, deploy job writes Pages and id-token, actions pinned by commit | Not changed | Byte for byte the public file. |
| `.github/workflows/ci.yml` | `persist-credentials: false` | One more line: `node --check web/js/roadmap.js` | Both kept. |
| `.github/dependabot.yml`, `.github/workflows/shield.yml` | New | Not touched | Byte for byte the public files. |
| `web/index.html` | Not changed | REPO01 changed the meta, About and Legal text; REPO02 added a nav link and a Scope section | Both applied; no overlap. |
| `docs/ADOPTION.md` | Not changed | REPO01 changed the evidence row; REPO02 changed the support and version rows | Both applied; the support row text was adjusted for the public `SECURITY.md`. |
| `docs/DATA_CARD.md`, `docs/MODEL_CARD.md`, `web/js/app.js` | Added the corrected figures | REPO01 added the same figures with different wording | Public wording kept, REPO01 additions ported (see the triage). |

Checked after the merge: `SECURITY.md`, `.github/dependabot.yml`, `.github/workflows/shield.yml` and
`.github/workflows/pages.yml` show no difference from `73da282`.

## REPO01 triage against the public main (26 hunks)

20 UNIQUE (the public text lacked them; ported), 4 CONFLICT (same lines, different wording; the public numbers are
right, so the public text is kept and only what it lacks is added), 2 SUPERSEDED (the public text already says it).

| Status | Hunks |
| --- | --- |
| UNIQUE | README 1, 2, 4; method_card.py 1 to 3; method_card.json 1 to 3; ADOPTION 1; EVALUATION (new file); MODEL_CARD 1, 2, 4; index.html 1 to 3; app.js 1, 5, 6 |
| CONFLICT | README 3 (Evaluation); DATA_CARD 1 (overlap bullet); MODEL_CARD 3 (Evaluation); app.js 4 (Method page Evaluation) |
| SUPERSEDED | app.js 2 (strict constant); app.js 3 (third column in `metric()`) |

No CONFLICT hunk needed a number fixed: every number in the public text matches the evaluation sources.

## What the number audit left open

- Headline values without a strict partner next to them: the Model card tables for the five non-default configurations
  (the strict table for all six is now added just below them); the Model card sentences on the open-world rates 0.285
  and 0.960 and on the next-phenotype simulation; the Method page open-world and simulation paragraphs; and
  `web/data/method_card.json`, which the API serves and which carries only the in-index values. The Method page labels
  all of these as measured with the case's own paper in the index; the strict partner does not exist for 0.285, 0.960 and
  the simulation (not repeated).
- Not verifiable from the sources at hand: the parity figures in the README (10,575 of 10,852 values; 8.9e-16; 16 test
  and 4 edge cases), the largest cohort of 462 cases, the open-world design log (78.7%, 96.7%, 21.3%), the page weight and
  latency figures in `docs/DEPLOY.md` and `docs/ADOPTION.md`, and the sentence "Every reported number comes from a logged
  run" next to the statement that the withheld figures' files are not in the repository. The wording was left unchanged.
- Status snapshot: `web/data/roadmap.json` is REPO02's snapshot of 2026-12-23. Task counts agree with the tracker graph for
  the 28 specifications it covers; spec files S01, S07, S15, SF2 and SL11 changed after the snapshot and were not recounted.
