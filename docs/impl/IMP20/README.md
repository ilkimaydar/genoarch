# IMP20: browser structure viewer (release R1 subset of S10V)

Research use only; not clinical advice. This viewer reads a coordinate file and draws a C-alpha trace. It does not dock, screen, rank compounds or design anything, and a view is a hypothesis about geometry, not evidence of binding, mechanism or diagnosis.

## What is here

| File | Role |
|---|---|
| `web/structure.html` | The page. A separate page, not a section of `index.html` (see "Why a separate page"). |
| `web/js/structview_parse.js` | Parsers (PDB, mmCIF) and the reader for an S10 result. Global `StructViewParse`; no DOM. |
| `web/js/structview.js` | Camera maths, view model, text alternatives, canvas renderer, page controller. Global `StructView`; starts itself on the page. |
| `web/css/structview.css` | Layout. Every colour is `var(--token)` from `app.css`. |
| `web/data/structure_fixtures/` | SYNTHETIC examples (11 files) and `fixtures.js`, which embeds them so that the page makes no request for them. |
| `tests/js/make_structure_fixtures.py` | Writes the fixtures. Deterministic; `python3 -I tests/js/make_structure_fixtures.py --out DIR`. |
| `tests/js/structview_check.mjs`, `structview_dom_check.mjs`, `tests/js/test_structview*.py`, `tests/core/test_structview_static.py` | Tests (below). |

Nothing third-party is added: no library, no font, no image. The existing `app.css` and its typefaces are reused.

## Replacing the renderer later (design decision, not reopened here)

The viewer is written fresh and dependency-free. The drawing sits behind a small interface, `StructView.createCanvasRenderer(canvas, options)`, which returns `{ available, load(model, camera), setView(camera), highlight(spec), describe(), destroy() }` plus `getView`, `setColourMode`, `setPalette`, `resize`, `redraw`, `pick`, `project`. Callers (the page controller, the tests) use only that interface and a plain render model (`buildRenderModel`), never the canvas. A library viewer chosen later by the owner (STR01 recommends Mol*; the owner decides) can replace the renderer without changing callers, provided it implements the same six calls and keeps the text alternatives, which come from the view model and not from the renderer. Vendoring (copying a library into the repository) is also the owner's decision; nothing here assumes it.

## Why a separate page

`index.html` and `app.js` are edited at the same time by other branches (IMP12, IMP13, IMP19). A separate page keeps this work out of their way, lets the page carry its own strict policy (`connect-src 'none'`, no inline script or style, `form-action 'none'`, delivered as a meta tag because static hosting cannot set headers), and matches S10V, which puts the viewer in its own folder outside the single-file build. The only change to a shared file is one navigation link in `index.html`.

## Run it

Serve `web/` from any static server (`python3 -m http.server --directory web 8000`) and open `structure.html`, or open the file directly (checked in Chrome 159 only). Nothing is fetched after the page's own files load. The tests:

    node tests/js/structview_check.mjs                       # 45 checks, no browser, no jsdom
    GENOARCH_JSDOM_PREFIX=/tmp/imp08_jsdom python -m pytest tests/js/test_structview.py tests/js/test_structview_dom.py tests/core/test_structview_static.py

The DOM tests skip when jsdom is not found (jsdom is not a repository dependency). The headless-Chrome run (`IMP20_browser_smoke.py`, a scratch script kept beside the report, not in the repository) checks what jsdom cannot: real pixels, real keys, layout, files.

## Inputs

* **PDB** fixed columns: record 1-6, atom name 13-16, alternate location 17, residue name 18-20, chain 22, number 23-26, insertion code 27, x y z 31-54, occupancy 55-60, B 61-66, element 77-78. **mmCIF**: the `_atom_site` loop (`auth_` items preferred, `label_` as fallback), quoted values and semicolon text blocks. UNVERIFIED: both layouts were written from the implementer's knowledge; plain-text summaries were not available to check them against the wwPDB documents, and no real file was read.
* Only atoms named CA in ATOM records are drawn. Hetero groups (HETATM) are listed with name, chain, number and atom count, not drawn; waters are counted. Only the first model is read, with a warning when there are more.
* **Alternate locations** (documented rule): an atom with no alternate indicator wins; otherwise the highest occupancy (a missing occupancy counts as lowest); a tie goes to the first listed.
* **Breaks** are a chain change, a numbering jump of more than 1, or a C-alpha distance over 5.0 angstroms (IMP20's own heuristic, not taken from a source). They are drawn as dotted connectors and listed in a table; a break is never drawn as a bond.
* **Limits** (IMP20's choices; speed was measured once, on one machine, in one browser): 10 MB, 300,000 atoms, 20,000 residues, 500 hetero groups listed, S10 JSON 1 MB. A file over a limit is refused before drawing, with a message that says so.
* Failed reads leave nothing of the earlier file on screen. The origin choice is reset whenever a new file is read.
* Error codes (stable): `E_EMPTY`, `E_NOT_TEXT`, `E_TOO_LARGE`, `E_TOO_MANY_ATOMS`, `E_TOO_MANY_RESIDUES`, `E_FORMAT_UNKNOWN`, `E_NO_ATOMS`, `E_PDB_LINE_TOO_SHORT`, `E_BAD_COORDINATE`, `E_BAD_NUMBER`, `E_BAD_RESIDUE_NUMBER`, `E_CIF_LOOP`, `E_CIF_FIELDS`, `E_CIF_SYNTAX`, `E_NO_CALPHA`, `E_JSON`, `E_S10_SHAPE`, `E_S10_TOO_LONG`, `E_INTERNAL`. `parseStructure` returns `{ok:false, error:{code, message, line}}`, never a partial structure, never throws. A message may quote up to 12 characters of the offending field.

## Origin, confidence and the S10 result

* The label is "Experimental structure", "Predicted model (a prediction, not an observation)" or "User-supplied prediction (class D, shown only)". Priority: the S10 result (source or tier), then the user's choice on the page, then the file's method field (the method word lists are UNVERIFIED and only as good as the file), then **unknown**, which is treated like a user-supplied file. An unknown origin never reads the confidence column as pLDDT.
* Confidence colouring uses four fixed bands: above 90, 70 to 90, 50 to 70, below 50, with the colours S10V quotes from Mol*. The exact edge values are not stated by S10V; this viewer uses "greater than" at each edge (90 is "confident", 70 is "low", 50 is "very low"). UNVERIFIED against the AlphaFold DB legend.
* For an experimental file the B-factor column is not a confidence; it is shown as a column value and said to be a B-factor.
* An optional S10 result (the example wrapper or the bare output) is read with closed vocabularies; unrecognised values become warnings. The viewer prints `gate.message` verbatim and first; when there is none it prints the codes and "S10 supplied no message text for this stop." and invents no message. `case_id`, ligand names and detector scores are never read or shown (a canary test checks this).
* `no_structure`: no picture. A stop at the structure gate: the model is shown muted and no sites are drawn. A stop at the site gate: candidate sites are dashed and labelled "candidate only, not passed on". An empty site list reads "not resolved" in every state, never "no site". Sites carry rank, basis and the word "prediction". The "no ligands modelled" flag ("a prediction can differ from an experimental map and can leave out ligands and modifications") is shown for every predicted, user-supplied or unknown model. No mutant structure is drawn and no effect of a variant is implied.

## Colour, patterns and accessibility

* Three palettes: standard (S10V colours), high contrast (dark background) and grey ramp. The two non-standard palettes are IMP20's own choices. **No claim of colour-vision safety is made**; no colour-vision simulation was run. (The grey ramp carries lightness only, so it does not depend on hue; that is a property of its design, and test A01 checks that its four steps differ in luminance.) Every band has its own line pattern, width and letter code, chains differ by pattern and by a "Chain X start" label, and the legend and the tables repeat everything in words, so no meaning rests on colour alone.
* Keys, with the same actions as the buttons: Left/Right/Up/Down arrows rotate 15 degrees (Shift: 5), plus and minus zoom by 25 percent, 0 or Home resets. Ctrl, Alt and Meta combinations and Tab are never taken. The wheel zooms only while the view has focus. Drag rotates (touch: sideways only). Click selects the nearest residue. Moves are instant; nothing animates or rotates by itself, so `prefers-reduced-motion` needs no special case (a rule is there anyway).
* Focus order: skip links, navigation, loading controls, examples, clear, the view, its seven buttons, colouring options, palette, markers, residue lookup, then the text sections and the footer. Focus survives re-rendering. The text description (`aria-live="polite"`), the status line (`role="status"`) and the error (`role="alert"`) say what changed. A residue table and a highlighted-residue table carry the facts of the picture.
* Target size at least 24 px (44 px at 899 px wide and below or on coarse pointers); the page reflows to 320 px and tolerates 200 percent text. Checked in headless Chrome only.
* Contrast: a script computes WCAG 2 contrast ratios from the CSS tokens of `app.css` and from the palettes; all text pairs are at least 4.5:1.

## Privacy and scope

No network request is made after the page's own files load; nothing is stored (no cookie, no local or session storage); file names are not shown; there is no field for a patient name or identifier; all text from files and from S10 results enters the page as text, never as markup. The page says so near the file controls. The research-use-only line sits at the top and in the footer.

## Not built (S10V items outside this subset)

A library-based viewer (Mol*), the PAE panel, SVG or PNG export and a print record (only basic print rules exist), the AlphaFold Server link-out card (S10V does not mark it R1), fetching a structure from a database on click or on the server, the request preview and closed host list those need, residue mapping between isoforms (SIFTS), and ligand drawing (ligands are listed, not drawn).

## Not checked

Browsers other than Chrome 159; a screen reader (NVDA, VoiceOver, JAWS); touch hardware; colour-vision simulation; performance on large or slow machines (20,000 residues redrew in 128 ms once, here); any real structure file; the PDB and mmCIF layouts against their official specifications; the method-word lists; the band-edge convention; the invented accession-shaped names P0SYN1, P0SYN2 and P0SYN3 against UniProt.
