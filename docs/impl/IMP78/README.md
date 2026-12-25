# IMP78: curation workspace and limits view (two static preview pages)

Research use only. Both pages are release-R2 previews built from SYNTHETIC data. They are connected to nothing: no network request, no storage, no cookie, no console output. They give no diagnosis and no advice about any person's care, and nothing on them is a clinical or laboratory result. Every outward step stays a draft.

Specification rows: SB4 row 4g (curation workspace, task SB4-16) and SX3 row 17f (limits view, tasks SX3-11 and SX3-14). Both pages copy the pattern of the report viewer (IMP36): a strict content security policy, one script, text nodes only, fail-closed validation, a contrast check, a no-network check and a jsdom check.

## Files

| File | What it is |
|---|---|
| `web/curation.html`, `web/js/curation.js`, `web/css/curation.css` | the curation workspace |
| `web/limits.html`, `web/js/limits.js`, `web/css/limits.css` | the limits and unknowns view |
| `docs/impl/IMP78/examples/` | the SYNTHETIC demo inputs, each with a top-level `synthetic_notice` |
| `docs/impl/IMP78/make_examples.py` | copies the demo inputs from the specification folder and writes them into the two scripts |
| `tests/core/test_curation_static.py`, `tests/core/test_limits_static.py` | static checks, the Node runners and a round trip through the producing package |
| `tests/js/curation_*.mjs`, `tests/js/limits_*.mjs` | pure-function checks, jsdom checks and one producer check |
| `docs/impl/IMP78/PATCH_NOTES.md` | lines for shared files; written, not applied |

## Walk-through: curation workspace

1. Open `web/curation.html`. The research-use-only line, the "research QA, not clinical validation" caveat and the preview banner come first.
2. "What waits for review" prints the sentence of SB4 section 5: the number of evidence items that await review and are not counted in this classification. A stale item counts as waiting.
3. "Evidence items" lists the items by id, never by strength. Each item shows its evidence first (variant key, criterion code, drafted points as a placeholder, evidence date, citation key, payload hash), then what is recorded on it, then the decision controls.
4. Nothing is preselected: no radio button is checked, the reason list shows its empty placeholder, the points field is empty, and the replay date and policy are empty. Each item offers only the actions its state allows.
5. "Check this draft decision" tests the draft against the rules (an action is chosen, a reason from the closed list unless the action is defer, a lowered value for modify, a current hash, an action that the state allows) and shows the draft record. The record is not stored and not sent. The counts do not change. The reviewer's name and the time come from the signed-in session when the platform is connected; the page asks for neither.
6. "Reason codes" lists the closed reason list. There is no free-text note on this page: a note needs the server-side wording check.
7. "Replay as of a date" folds the recorded events up to a date under the policy you choose and lists counted, pending, stale, rejected and withdrawn items and flags. It shows no total and no classification.
8. "History" lists every recorded event in order, in a named scroll region.

## Walk-through: limits view

1. Open `web/limits.html`. Three buttons choose one SYNTHETIC example: a complete page, a page with one missing card (a draft, release blocked), and a page whose wording check refuses (no page is built).
2. The page is joined from fixed sentences and one plain-language card per kind of limit. It is never generated text. At most twelve kinds are listed; the rest are named by one fixed line.
3. "Page checks" lists what was checked: shape, hash, wording, reading grade, length, the byte-identical research-use notice, and the forbidden keys.
4. "Kinds of limit behind this page" is a staff table. It is left out of print.
5. "Or open an output file" reads one JSON file in the tab (at most 2,000,000 bytes). An output is shown only if it passes every check; otherwise nothing from it is shown and each problem names a rule and a place, never the refused text.
6. Print keeps the research-use-only line on every page and prints a draft page as a draft.

## Demo inputs

The demo inputs are the SYNTHETIC examples of the specification (SX3 17f and SB4 4g), copied by `make_examples.py --from-spec <folder>` and embedded in the scripts by `make_examples.py --embed`. `make_examples.py --check` fails when an embedded block differs from its example file. The 17f input keeps no `lint` block: the seeded wording positives belong to another task (SX3-12). The 4g example keeps only the parts the page reads; its free-text note lists are not copied.

## Task status

| Task | Status |
|---|---|
| SB4-16 curation workspace | BUILT as a static preview. Not built: the free-text note, the chain check, a real writer. |
| SX3-11 unmapped ledger code | BUILT under DEFAULT_ASSUMED, decision SX3-D7, option (a). |
| SX3-14 printable page | BUILT: print rules and an audience check. A manual accessibility pass is UNVERIFIED. |
| SX3-04, SX3-07 case lookup (5c) | NOT BUILT: no permitted file; needs pinned tables and a corpus (owner and licence items). |

## Defaults assumed (DEFAULT_ASSUMED)

Each has one named constant and one test that shows another value changes the output.

| Decision | Constant | Default | Other value |
|---|---|---|---|
| SX3-D7, unmapped ledger code | `UNMAPPED_CODE_POLICY` in `limits.js` | `fixed_line`: a fixed no-card line, the page is a draft, release is blocked | `refuse_page`: no page |
| SB4-D6, reviewer policy | `REVIEW_POLICY` in `curation.js` | `single` | `two_person` (the replay takes it as an input) |
| SB4-D7, raising strength | `RAISE_RULE` in `curation.js` | `lower_only` | `raise_within_ruleset_max` (needs a ruleset maximum that no specification text gives) |
| Written form of the output hash | `OUTPUT_HASH_SCHEME` in `limits.js` | `sx3_example` | `platform` |

## Spec conflicts and differences from the producing packages (review VER17 lesson)

The page of a producer's own sample must open it. Tests load the producing package's output into each page.

- Output hash. The SX3 examples hash with the Python `json.dumps` form (an integral float prints as 1.0, non-ASCII is escaped). The casebook package hashes with the platform canonical JSON (1.0 prints as 1, text is raw). The limits page accepts either form on a file and writes the first by default. With the platform form its join equals the package's golden views byte for byte.
- Citation field. The SB4 fixture names it `citation_key`; the curation package names it `citation_ref`. The page reads exactly one of the two.
- Event fields. The SB4 fixture names the time `t`; SB4 section 2 and the package name it `at`. The package entries also carry `prev_hash`, `hash` and `note_digest`. The page accepts all of them and does not check the chain.
- Rule ids `S17F-NOCARD` and `S17F-LINT` appear in the examples only; the section text does not name them.
- The 17f section 2 field list is shorter than the example output, which adds `profile`, `audience`, `asof` and `cards_used`. The page follows the example.

## Accessibility and print

Checked by script: landmarks, one h1, heading order, unique ids, labels for every control, native controls in the tab order, a focus ring, text contrast of 4.5 to 1 and edge contrast of 3 to 1 for every token pair, target sizes of 28 and 44 pixels, no fixed pixel boxes, reduced-motion and forced-colour rules present, state words that also differ by border, a named focusable scroll region whose caption sits outside it, and the research-use-only line on every printed page when the opt-in Chrome test is run.

Not checked (UNVERIFIED): a screen reader, axe in a browser, Firefox and Safari, a genuine forced-colours rendering (review VER17 found that its own run proved nothing), reading by real users, and the print margin box outside Chrome.

## Run the checks

```
node --test tests/js/limits_check.mjs tests/js/curation_check.mjs
GENOARCH_JSDOM_PREFIX=<folder with jsdom> node --test tests/js/limits_dom_check.mjs tests/js/curation_dom_check.mjs
python -m pytest -q -p no:cacheprovider tests/core/test_limits_static.py tests/core/test_curation_static.py
python docs/impl/IMP78/make_examples.py --check
```

Set `GENOARCH_SPEC_DIR` to the folder that holds the specification examples to compare the demo inputs with a fresh copy. Set `GENOARCH_BROWSER_TESTS=1` for the print test in headless Chrome.

## Integration shims and limits

- The wording lint, the reading-grade count and the SHA-256 of the limits page are ports of the reference example script. They stand in for the shared wording guard and are labelled so. The syllable counter is approximate (UNVERIFIED).
- The curation page does not import the reference package: its fold, replay and action table are a port, and a test compares them with the package on a live workspace.
- No server, no writer and no reviewer identity exist here. A real decision needs the signed-in session, the position check and the audit entry of the platform.
