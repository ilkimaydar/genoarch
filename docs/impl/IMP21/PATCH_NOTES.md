# IMP21 patch notes for the integration step

Branch `impl-imp21-2026-12-23`, from `impl-imp10-2026-12-23`. Patch: `git diff impl-imp10-2026-12-23...HEAD`.

## Where the hub lives, and why

A **separate page, `web/models.html`**, not a section of `index.html`. Reasons: it matches the structure viewer (IMP20); IMP12, IMP13, IMP19 and IMP20 all edit `index.html` and `app.js`, so a hook inside the main page would collide with them; the hub does not need the Step 1 engine; and the page can carry its own strict policy (`connect-src 'none'`). UX02-D01 recommends the hub under Method rather than as a top-level link. This patch puts one top-level link in the navigation; moving it under Method is an owner decision and a one-line change.

## Changed in a shared file (one line)

`web/index.html`, in the main navigation, after the Literature link:

    <a href="models.html">Models and services</a>

`app.js` is not touched (a link with no `data-route` is tolerated). **Expect a textual conflict with IMP20**, which adds its `Structure viewer` link at the same place: keep both lines. The nav then has seven links; check it at 561 to 600 px, where IMP20 saw wrapping.

## Consequences to know

1. **The single-file build keeps a dead link.** `dist/genoarch.html` embeds only `index.html`, so `models.html` is not in it. Same remedy as IMP20, one more line in `scripts/build_static.py` where IMP20's is proposed: `html = html.replace('      <a href="models.html">Models and services</a>\n', "")`. Not applied here (a shared script). The multi-file site and the Hugging Face copy include the page automatically because the build copies `web/` whole; the test `test_the_hub_files_ship_in_both_builds_and_the_committed_data_is_unchanged` checks this and that the build leaves `web/data/model_hub.json` byte-identical.
2. `web/data/model_hub.json` is a new file in `web/data` (about 90 KB). It is not an index file and not a calibration value; the CI step `git diff --exit-code -- web/data` stays clean because no build rewrites it.
3. `tests/js/make_modelhub_data.py` is the source of the two data files. A pytest checks the committed files equal its output.
4. `tests/core/test_web_static.py` is not edited. `test_modelhub_static.py` imports its helpers (`parse`, `remote_resources`, `script_problems`) by file path, so renaming them breaks the new test.
5. `web/sitemap.xml` is not updated (it lists only the site root).
6. The page reads one `localStorage` key written by the simulation pages, `genoarch.sim.v1.state`, read-only. If SIM01 renames the key or the state shape (`session.workspace_id`, `workspaces[id].billing_subject`, `ledger.heads`, `ledger.holds`, `config.billing_enabled`), the credit preview disappears (it hides on anything it does not understand); `tests/js/fixtures/sim01_state.*.synthetic.json` must be regenerated.

## Proposed for files this task may not edit

* **CI and Makefile.** Add `node --check web/js/modelhub.js web/js/modelhub_data.js` next to the other `node --check` lines.
* **README.md / docs/ARCHITECTURE.md** (if kept): one sentence that the models and services page is a preview connected to nothing (see `docs/impl/IMP21/README.md`). No claim about accuracy or clinical use.
* **MODEL01 follow-ups the page prints as open:** no `as_of` field in the stamp; no reason codes for a rejected key or provider limit; the AlphaFold Server registry row predates TERMS01; ABSTAINED versus FAILED for an unreachable model. When MODEL01 changes, update `make_modelhub_data.py` and regenerate.
* **CellGemma wording (closed; corrected here by FIX05 item 2, after FIX04 item 1 corrected the page):** this note first listed it as an open gap. Since SCOPE02-002 the adapter takes a ChEMBL identifier (drug) or a gene symbol (knockdown, cytokine) and nothing else: no structure string, no concentration or other dose, no clinical-treatment kind, an unknown key is refused, and an identifier is checked for its shape only (`packages/genoarch_models/genoarch_models/adapters/cellgemma.py`, `packages/genoarch_models/README.md`). The page says so in its known-gaps list, which `make_modelhub_data.py` generates.

## Things that may break when branches meet

* `models.html` and `modelhub.css` rely on `app.css` classes `.masthead`, `.masthead-inner`, `.inner`, `.nav`, `.brand`, `.skip`, `.footer`, `.ruo-footer`, `.sr-only`, `.status`, `.meta` and the `--mono` variable. Renames there change the hub page.
* The model names (`alphagenome2_api`, `cellgemma_e4b` and so on) are MODEL01's provisional names, shown as such.

## Not changed

`README.md`, `docs/EVALUATION.md`, `NOTICE`, `.github`, the Makefile, `web/js/app.js`, `web/css/app.css`, `scripts/`, index data, calibration values and every scientific number.
