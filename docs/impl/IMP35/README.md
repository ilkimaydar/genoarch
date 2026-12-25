# IMP35: the case board preview (spec SI1)

`web/board.html` is a static page that **connects to nothing** and shows one **SYNTHETIC** case. It is the first build of the case board of stage SI1. It runs no step, loads no real case, holds no account, key or credit, sends no request after its own files have loaded, and stores nothing in the browser. Research use only. Not a medical device. Not for diagnosis.

## What the page shows, top to bottom

1. A banner: preview, connected to nothing, every case value SYNTHETIC.
2. **Not connected**: eleven rows, each saying in words what a full board would take from a server and that this page does not (intake, run, plan, report and similar). Five summary lines start with "Not connected."
3. **Run controls**: "Run all" and "Run selected steps". They are real buttons that can be focused, marked `aria-disabled`, with "(not connected)" in their text. Using one only announces, in the live region, that nothing started and nothing was sent or charged. A legend lists the eight card states.
4. **Eight cards** for a synthetic case, one per state of the SI1 design: Answered, Out of date, Declined to answer, Ready, Not allowed, Error, Running, Replaced by a newer run. A card prints its state as a word first; the border style and the colour come second and third. Parts appear in the fixed order of SI1 (where, banner, verdict, what it does not mean, confidence, evidence, what would change it, method, actions, technical wording, provenance). Each sentence taken from the register is labelled with its message id and either says it is word for word or lists the SYNTHETIC values filled into it.
5. **Roadmap**: 22 steps with the status of `web/data/roadmap.json`, and the line "Connected to this page: No".
6. **Message catalogue**: all 174 rows of the SI1 message register, with search, a status filter, a count line that is announced, and a legend of the five statuses.

## What "true today" means here

The task was to build every register message that is true today and to say on screen what is not connected. Each of the 174 rows gets one scripted status, and the page shows the reason:

| Status | Rows | Rule |
|---|---|---|
| LIVE | 3 | A Step 1 message whose register text is found word for word in `web/js/app.js` today |
| CHANGED | 4 | A Step 1 message whose register text is no longer in `web/js/app.js`; the live page words it differently |
| SPECIFIED | 134 | The register gives exact text; nothing connected to this page produces it. Shown as a specimen |
| HELD | 9 | The register or the spec records the text as untrue or unsettled for some trigger (the SI1 conflict tags K4, K5, K9, K17 and K19, an example time, an example p value, invented numbers), plus SI1-M003, held on this branch for SCOPE02-006. Not used on any card |
| NO_TEXT | 24 | The spec names a code but gives no sentence. The page invents none |

Cards use only LIVE and SPECIFIED messages, with `{name}` placeholders filled from clearly SYNTHETIC values. A validator in `web/js/board.js` refuses a card that leaves a placeholder unfilled, adds a value that no placeholder takes, or names a message that does not exist or may not be used.

## Files

| File | Role |
|---|---|
| `web/board.html`, `web/css/board.css`, `web/js/board.js` | The page: shell with its CSP, styles, and the module (pure functions plus `initPage`) |
| `web/js/board_data.js` | Generated data (one script, so the page needs no request). Do not edit by hand |
| `tests/js/make_board_data.py` | The generator. Reads the register snapshot, `web/data/roadmap.json` and `web/js/app.js` |
| `docs/impl/IMP35/SI1_message_register.snapshot.tsv` | A byte copy of the SI1 message register (174 rows); its SHA-256 digest is printed in the data |
| `tests/js/board_check.mjs`, `tests/js/board_dom_check.mjs` | Node tests and jsdom tests |
| `tests/js/test_board.py`, `tests/core/test_board_static.py` | pytest wrapper for the two Node files; static, wording, contrast and register checks |

## Run and regenerate

    python tests/js/make_board_data.py                      # rewrites web/js/board_data.js; run it again whenever the register snapshot, roadmap.json or app.js changes
    node --test tests/js/board_check.mjs                    # needs only Node
    GENOARCH_JSDOM_PREFIX=<prefix that holds node_modules/jsdom> node --test tests/js/board_dom_check.mjs
    python -m pytest -q tests/core/test_board_static.py tests/js/test_board.py

A pytest regenerates the data and compares it byte for byte with the committed file, so a stale data file fails the tests. To compare the in-repo register copy with the planned register as well, set `GENOARCH_PLANNING_DIR` to the planning folder (the folder that holds `stages/`); without the variable that one comparison is skipped, with its reason printed.

## Accessibility and what was checked

Keyboard operable, visible focus (2 px ring), labelled controls, a polite live region, reduced motion (the page has no animation), no information by colour alone, and a computed contrast of at least 4.5 to 1 for text, taken from the stylesheet by a script and, in a scratch run, from the computed styles in headless Chrome. These are checks of what a script can see. No screen reader and no user test was run, and the page makes no claim of conformance to any standard.

## What this build does not do

Of the SI1 backlog, tasks T01 (tokens and contrast check), T02 (shell, skip links, live region, message renderer) and T06 (board and cards, eight states) are built in part, in preview form and on synthetic data only. Not built: the gate (T03), API client (T04), intake (T05), plan preview and run monitor (T07), as-of control (T08), evidence drawer and method card (T09), report and export (T10), T11 to T15, the CI browser job (T16), the manual accessibility pass (T17) and telemetry (T18). Each of those needs a server or an owner decision. The page prints no accuracy figure, shows no real case and makes no clinical statement.

## Open points for the owner

* SI1-M003 is held here because its text still reads as a prompt to examine specific terms (SCOPE02-006). Decide whether the register text changes; the register copy in this folder is untouched.
* Four Step 1 messages (SI1-M004, M005, M007, M008) no longer match the wording of the live Step 1 page. Decide which wording stays.
* The SI1 owner decisions (D-SI1-x) are not touched.
