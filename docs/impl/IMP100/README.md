# IMP100: SI1 case-board screens on synthetic data (preview)

Research use only. Not a medical device. Not for diagnosis. Every page here is a **preview**: it connects to nothing, calls no server, holds no account, no credits and no
real case, and starts nothing. Every case, number, date and hash on it is **SYNTHETIC, not a real person**. Branch `impl-imp100-2026-12-25`; spec `SI1 - Case board and
front-end design`; tasks SI1-T01 to SI1-T14, T16, T18 (T15 and T17 belong to IMP99).

## What is here

| Piece | Files |
|---|---|
| Shared shell, tokens, renderer, wording lint | `web/css/si1_screens.css`, `web/js/si1_core.js` |
| Page generator (one JSON file per screen in, one page and one data script out) | `docs/impl/IMP100/make_si1_pages.py` |
| Screens | `web/si1_gate.html` (T03), `si1_evidence.html` (T09), `si1_asof.html` (T08), `si1_runs.html` (T11), `si1_export.html` (T10, text only), `si1_account.html` (T13, text only), `si1_review.html` (T12, text only) |
| Screen data | `web/data/si1_<screen>.synthetic.json` (each carries `synthetic_notice`) |
| Screen scripts | `web/js/si1_<screen>.js`; the generated `web/js/si1_<screen>_data.js` embeds the data and the register rows the screen uses |
| API client and problem mapper (T04, no transport) | `web/js/si1_client.js` |
| OpenAPI conventions check and breaking-change gate (T14) | `docs/impl/IMP100/si1_openapi_gate.py` |
| Tests | `tests/js/si1_*_check.mjs` (jsdom, node), `tests/core/test_si1_core_static.py`, `tests/core/test_si1_openapi_static.py` |
| Lines for shared files | `docs/impl/IMP100/PATCH_NOTES.md` |

Regenerate the pages with `python3 docs/impl/IMP100/make_si1_pages.py`; a test fails when a committed page or data script differs from the generator output. The generator
reads the committed register snapshot (`docs/impl/IMP35/SI1_message_register.snapshot.tsv`), refuses a held row, a changed row and a row with no text, and copies a message
word for word.

## Rules every screen follows

* Each visible string has a source: a register row (`SI1-Mnnn`), a section of the spec, a label of one of the six wireframes, or one of seven fixed preview sentences in the
  core. With `GENOARCH_PLANNING_DIR` set to the folder that holds `stages/`, the static test finds every label in the spec or in the named wireframe, except the departures recorded
  in `LABEL_DEPARTURES` of `tests/core/test_si1_core_static.py` (three strings of the evidence screen, SCOPE03-001 and SCOPE03-012: the wording follows the scope guard and the wireframe
  keeps the older wording); the test fails for any other missing label and for a recorded departure that is no longer needed.
* The renderer itself writes a few words that are in none of those: "Register message ... word for word", "Filled values (SYNTHETIC): ...", "(not connected)", "Skip to content",
  "On this page", "Loaded. ...", and the page title suffix "(preview) - Genoarch". They describe the page, not the case.
* Binding acts (accept terms, attest) are inert buttons; no script ticks a box, picks a choice (one declared default: the as-of mode, latest releases) or presses a button.
  The as-of rule has no preselected value because the default is an owner decision.
* The wording lint in the core is a **stand-in** for the SL10 lint (SI1 section 5, item 7); it lists the words a screen must not print and the three exact sentences that deny them.
* Page tests: `GENOARCH_JSDOM_PREFIX=<folder with node_modules/jsdom> node --test tests/js/si1_*_check.mjs`. Python: `pytest tests/core/test_si1_*_static.py`.

## UNVERIFIED

How any page looks or behaves in a browser (no browser was available; the tests use jsdom); the drawer beside the card and as a dialog by width (not built); screen readers and
axe-core (not run); the stand-in resolver rules of the as-of page against SF5; the completeness rules of the gate against SF1 to SF3; the 403 code table of the client against a live
API; the OpenAPI rules against the OpenAPI 3.1 text and RFC 9457. Not built: plan preview and run monitor (T07), intake (T05), the confirm, sign-off, lock, delete and balance
controls (no label exists for them in the register or the spec), telemetry counters (D-SI1-5 is an owner decision; the default, none, holds).
