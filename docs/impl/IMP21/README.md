# Models and services page (IMP21), release R1 preview

A separate page, `web/models.html`, that shows what the platform's model and service hub would look like and says plainly that **nothing is connected in this release**. It calls no provider, makes no request, creates no account and asks for no real key. Research use only; no clinical claim.

## What it does today

| Part | Behaviour |
| --- | --- |
| Hub | Twelve entries in four doors (runs here, runs on your key, you run it elsewhere, not offered here): the five matrix entries (CellGemma, AlphaGenome 2, AlphaFold Server, MedGemma 2, Antigravity Science) and the other hosted models UX02 lists. Each row says NOT CONNECTED. |
| Gate card | One per entry, eleven headed sections in a fixed order: where it runs, who may use it, what it is for and not for, licence, rules, what would be sent, steps only the researcher can take, gated weights, no pooling or proxy, limits, links. Each card has a disclosure table of every source and status it used. |
| Key panel | A key typed here is held in a closure for the page session only: never written to storage, cookie, address or history; never logged; redacted from any message; the field is removed once the key is held; cleared on Remove, on `pagehide` and after 60 idle minutes (a proposal, shown as UNVERIFIED). It is sent nowhere. |
| Run plan | Units, tissue and cell-type inputs, the hold arithmetic and the funding rule. The run button is always disabled and the reasons are listed in words. |
| Credit preview | Hidden unless the simulation pages (SIM01) have left their state in `localStorage` under `genoarch.sim.v1.state`. It only reads that key; it never writes. |
| AlphaFold Server | Prepares plain text from a sequence the researcher types (or a synthetic example) to paste into the provider's own page. Opens nothing; links are ordinary anchors the researcher clicks. |
| Provenance stamp | An empty example of the stamp format; no result exists. |
| States | The abstained and unavailable wordings W1 to W14 (UX02 option A). |
| Known gaps | The gaps UX02 listed for MODEL01 are printed on the page, not hidden. |

## Files

| File | Role |
| --- | --- |
| `web/models.html` | Page shell with its own strict policy (`connect-src 'none'`, no inline script or style). |
| `web/js/modelhub.js` | Schema validator, views of the data, key store, credit preview, hand-off sheet, DOM controller. No network code. |
| `web/js/modelhub_data.js` | The data as a script, so the page needs no request. Generated; a test checks it equals the JSON byte for byte. |
| `web/data/model_hub.json` | The data. The canonical copy. |
| `web/css/modelhub.css` | Styles with their own colour tokens (the contrast test reads them). |
| `tests/js/make_modelhub_data.py` | Holds all page content; `python tests/js/make_modelhub_data.py` rewrites the two data files. |
| `tests/js/modelhub_check.mjs`, `tests/js/modelhub_dom_check.mjs`, `tests/js/test_modelhub.py`, `tests/core/test_modelhub_static.py` | Tests. The DOM file needs jsdom (see `tests/js/conftest.py`) and skips without it. |
| `tests/js/fixtures/sim01_state.*.synthetic.json` | Synthetic extracts of the simulation's state, made by running SIM01's own engine. |

## Data schema (`genoarch-model-hub`, version 1.0)

Every statement on the page is a **field**:

    { "text": "...", "source": "plan/<file> [section or row id]", "status": "VERIFIED_PRIMARY | SECONDARY | UNVERIFIED" }

A link is `{ "label", "url", "source", "status" }` with an https address that has no query string or fragment. `source` must begin with a path listed in the top-level `source_files`. Where the plan files give no value the text says `unknown`; a price, quota or limit is shown only when a register row has it, otherwise its status is UNVERIFIED.

Status meanings:

* **VERIFIED_PRIMARY**: a licence-register row records that the provider's own page was read. It is not legal advice.
* **SECONDARY**: from a plan document or proposal (A2, UX02, the TERMS01 proposals, the compute plan) or interface wording; no provider page was read for it.
* **UNVERIFIED**: not read, unreadable, in conflict between sources, or unknown. Do not rely on it.

Top level: `schema`, `schema_version`, `release`, `snapshot_date`, `note`, `statuses`, `source_files`, `page`, `doors` (four, fixed order), `entries`, `byok`, `run_plan`, `credits`, `stamp`, `states`, `afs`. Each entry has the fields `name, job, gate_state, licence_short, who_pays, whose_terms, who_may_use, for_use, not_for, licence_text, registry, date_read, sent, never_sent, provider_limits, release_note, status_line`, the lists `rules, researcher_steps, owner_only, links`, and the optional `gated_weights, no_pooling, no_proxy_rule` (a field or null), plus `id`, `door`, `matrix` and `connected` (must be false). `GenoarchModelHub.validateData(data)` returns `{ ok, errors, fields }` and the tests mutate the data to show each rule fires.

To change a statement: edit `tests/js/make_modelhub_data.py`, run it, commit the two data files with the generator. The static test fails if they differ.

## What this does not do

No provider call, key check, account, sign-in, purchase or run. No result card, evidence drawer or export block. No active attestation or notice-acceptance control (nothing is connected, so there is nothing to accept). No clinical-text support screen. No tissue or cell-type combobox against an ontology. Wording option A only for the states. No screen-reader or axe pass was done; the headless Chrome checks and the contrast test are the evidence for accessibility.
