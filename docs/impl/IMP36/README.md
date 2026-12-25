# IMP36: research findings report viewer (release R1 preview)

Research use only. A static page that shows one research findings report (the S17 section 2 contract): eight sections, the claims in them with their evidence
references, the limits and abstentions, the sign-off state, a research-use-only banner and a print stylesheet. It decides nothing, calls no server, stores
nothing and reads no file except one the researcher opens in the tab. No diagnosis is asserted anywhere on the page.

## Files (all new; one line is added to `web/index.html`)

| File | What it is |
|---|---|
| `web/report.html` | The page. Strict policy meta tag (no network, no inline script or style), skip link, one h1, controls, "Viewer checks", the report body, live status region. |
| `web/js/report_view.js` | The viewer: `validateReport` (fails closed), claims, evidence index, viewer checks, `renderReport`, `renderRefusal`, `initPage`. Text nodes only. |
| `web/js/report_data.js` | The embedded SYNTHETIC example, generated from the JSON by `make_report_data.py` (a test compares the bytes). |
| `web/data/report_example.synthetic.json` | Byte-for-byte copy of the S17 example report. Digest in the section below. |
| `web/css/report.css` | Own colour tokens (measured by a test), state words with border styles, print rules including the page margin box. |
| `tests/js/report_view_check.mjs`, `tests/js/report_view_dom_check.mjs` | Node tests of the pure functions; jsdom tests of the page. |
| `tests/core/test_report_static.py` | Static checks (policy, no network, no storage, no credential, contrast by script, wording, build) and the runner for the two Node files. |
| `docs/impl/IMP36/s17_report.schema.json` | Copy of the S17 JSON Schema. The static test validates the example against it. |
| `docs/impl/IMP36/make_report_data.py` | Writes `report_data.js`; `--check` compares. |

## What the page does

1. **Validates first.** `validateReport(report)` returns `{ok, errors}`; each error has a code, a JSON pointer and a message that names a rule or a place, never the
   text it refused. Any error means a refusal block and nothing else from the report is shown (no partial page). Checks: the 14 parts and the eight fixed section
   titles; the research-use-only notice; the eight fixed statements; the verdict rule `monotone_downgrade_v1`; `composed_guarantee` and `end_to_end_guarantee` equal
   to `none_claimed`; live-review rows need a matching live sign-off row; non-live rows carry no decision, class or reviewer; an unvalidated variant name prints
   nothing; summary counts equal the rows; every pin and ledger reference exists; a number shown with a calibrated label needs a guarantee other than none;
   forbidden keys anywhere; wording families with the 60-character negator window (a stand-in for the S17 assembler, not the guard).
2. **Shows claims with evidence.** Each claim (verdict, hypotheses, variant tiers, live review, coverage statements) is printed with its references
   (`prov_event:N`, `pin:N`, `ledger:SNN`, an evidence view hash, `coverage_source:...`). A pin, ledger or view-hash reference that points inside the report is an
   in-page link; `prov_event` and coverage-source references point into the run record, which is not part of the file, so they print as text with a note saying so.
   A number with no recorded reference prints "Not shown: no evidence reference is recorded for this number."
3. **States are words.** Live, candidate, stale, abstained, needs second review, not reviewed, withdrawn, refused: the word is always printed and the border style
   differs too (solid, dashed, double), so nothing rests on colour.
4. **Opens a file.** A JSON file from this computer, read with FileReader in this tab, at most 2,000,000 bytes. The file name is never shown. Invalid files give the
   refusal block; a "Show the embedded example again" button restores the example.
5. **Prints.** `@page` margin box repeats the research-use-only line on every page; `.rp-printhead` and the report's own notice sit at the top of page 1 in every
   browser; controls, links and the checks list are left out.

## Measured in a real browser (headless Chrome 159, Linux, synthetic example)

`docs/impl/IMP36/browser_check.mjs` loads the page over loopback and reports, per width (320, 390, 768 and 1280 px): no horizontal overflow of the page (the tables scroll
inside their own regions), a lowest text contrast of 6.09 over 770 visible text nodes (no node under 4.5), no interactive target under 24 px and none under 44 px up to
860 px. Keyboard: the first Tab stop is the skip link, every one of the 35 Tab stops shows a 2 px solid ring, the skip link moves focus to the main region, and an evidence link
moves focus to its target. The page made requests only to its own origin (its page, two style sheets, two scripts, four font files), wrote nothing to storage or cookies, and
raised no console message or policy violation. Printing the page to PDF gave 13 pages, each with the research-use-only line in the top margin (the opt-in test repeats this).
Chrome itself tried once to reach a Google update host during these runs; that is not a request of the page (the page's own request list is above) and the sandbox refused it.

## Provenance of the example

The example and the schema are copies of the S17 specification folder (`S17_examples`). SHA-256 of `report_example.synthetic.json`:
`a36daa8a62cedec5736cd9df89684067427b3e06c422e4cc0c39ec5630ad05a3`; of `s17_report.schema.json`:
`c297f050f671186fa1d379efe2503c6f6cecd4a750c48332abd59c9fb39ae499`. The test pins both: a change must be a decision. The notice in the example equals
`genoarch_dossier.constants.RUO_NOTICE` (the test loads that file by path); its SHA-256 starts `0379e00fc64c`, the prefix S17 section 5 quotes.
Every gene, coordinate, number, hash and reviewer in it is invented.

## Run the tests

    python -m pytest -q tests/core/test_report_static.py
    node --test tests/js/report_view_check.mjs
    GENOARCH_JSDOM_PREFIX=/tmp/imp08_jsdom node --test tests/js/report_view_dom_check.mjs     # jsdom installed outside the repository
    GENOARCH_BROWSER_TESTS=1 python -m pytest -q tests/core/test_report_static.py -k printed  # opt-in: headless Chrome and pdftotext
    python docs/impl/IMP36/make_report_data.py --check

## Not done, and UNVERIFIED

* **IMP30 (`genoarch_report`) was built in parallel and was not available.** The viewer is shaped by the S17 text, its example and its schema. If the package's
  JSON differs, the schema copy and `validateReport` are the two places to compare. UNVERIFIED until the two are run against each other.
* **Browsers.** Print and layout were measured in headless Chrome 159 only (see the report). Firefox and Safari print the research-use-only line on the first page only
  if they lack margin boxes: UNVERIFIED. No screen reader was used (NVDA, JAWS, VoiceOver, TalkBack: not tested). No axe run: axe-core was not installed.
* **No production wording guard.** The page's lint is a stand-in that mirrors the S17 families; the S17 assembler stays the guard.
* **No signing, no export, no upload, no case data.** The page opens a file; it never writes one. Exports listed inside a report are shown as text only.
* **Single-file build.** `dist/genoarch.html` embeds `index.html` only, so the new nav link would be dead there until the one-line build change in `PATCH_NOTES.md` is applied.
