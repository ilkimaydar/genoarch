# IMP35 patch notes for the integration step

Branch `impl-imp35-2026-12-25`, from `fix06-shield-2026-12-25`. Patch: `git diff fix06-shield-2026-12-25...HEAD`.

## Where the board lives, and why

A **separate page, `web/board.html`**, as with the structure viewer (IMP20) and the models page (IMP21). `index.html` and `app.js` are edited by several branches, so a hook inside the main page would collide with them. The page follows the models-page pattern: its own CSP meta tag (`default-src 'none'`, `connect-src 'none'`, `form-action 'none'`, no inline script or style), a generated data script, no request after load, no browser storage.

## Changed in a shared file (one line)

`web/index.html`, in the main navigation, after the Models and services link:

```diff
       <a href="models.html">Models and services</a>
+      <a href="board.html">Case board</a>
       <a href="#about" data-route="about">About</a>
```

`app.js` is not touched. **Expect a textual conflict** with any branch that adds a link at the same place: keep every line. `test_board_static.py` checks that `board.html` appears on exactly one line of `index.html`, directly after the models line.

## Needed in files this task may not edit

1. **Makefile, `.github/workflows/ci.yml` and `infra/drafts/ci.yml`: add two `node --check` lines to each.** Until they are there, two existing tests **fail by design**, because every file in `web/js` must be listed in all three: `tests/core/test_release_hygiene.py::test_make_lint_and_ci_syntax_check_every_script_of_the_website` and `tests/guards/test_guard_workflows.py::test_ci_draft_installs_from_the_hashed_lock_and_runs_every_gate`. Applying the diff below to the three files makes both pass (88 passed in those two test files; checked on a scratch copy and reverted).

```diff
--- a/.github/workflows/ci.yml
+++ b/.github/workflows/ci.yml
@@ -44,6 +44,8 @@ jobs:
           node --check web/js/structview_parse.js
           node --check web/js/modelhub.js
           node --check web/js/modelhub_data.js
+          node --check web/js/board.js
+          node --check web/js/board_data.js
       - name: Tests (core, API, JS parity on the mini fixture, real-index smoke test)
         run: python -m pytest -q
       - name: Tests (one pytest session for each package under packages/)
--- a/Makefile
+++ b/Makefile
@@ -58,6 +58,8 @@ lint:             ## ruff and node --check, as in CI
 	node --check web/js/structview_parse.js
 	node --check web/js/modelhub.js
 	node --check web/js/modelhub_data.js
+	node --check web/js/board.js
+	node --check web/js/board_data.js
 	$(PY) packages/genoarch_gov/scripts/check_gov_calls.py core api
 
 licence-register: ## regenerate docs/LICENCE_REGISTER.md from the seed registers of packages/genoarch_resources
--- a/infra/drafts/ci.yml
+++ b/infra/drafts/ci.yml
@@ -58,6 +58,8 @@ jobs:
           node --check web/js/structview_parse.js
           node --check web/js/modelhub.js
           node --check web/js/modelhub_data.js
+          node --check web/js/board.js
+          node --check web/js/board_data.js
       - name: Tests (core, API, JS parity on the mini fixture, real-index smoke test, guard tests)
         run: python -m pytest -q
       - name: Tests (one pytest session for each package under packages/)
```

2. **`scripts/build_static.py`: one line, so the single-file build keeps no dead link.** `dist/genoarch.html` embeds only `index.html`, so `board.html` is not in it. Next to the lines for `structure.html` and `models.html`:

```diff
+    html = html.replace('      <a href="board.html">Case board</a>\n', "")  # IMP35: separate page, not in the single file
```

3. **README.md / docs/ARCHITECTURE.md** (if kept): one sentence that the case board is a preview connected to nothing and shows a synthetic case (see `docs/impl/IMP35/README.md`). No claim about accuracy or clinical use.

## Consequences to know

1. **`web/js/board_data.js` is generated.** `tests/js/make_board_data.py` builds it from `docs/impl/IMP35/SI1_message_register.snapshot.tsv`, `web/data/roadmap.json` and `web/js/app.js`; a pytest regenerates it and compares bytes. Changing the roadmap statuses, or the Step 1 wording in `app.js`, makes that test fail until the generator is run again (some LIVE rows would become CHANGED, or the reverse). That is intended: the page must not state a status the files no longer support.
2. **Four register messages for Step 1 (SI1-M004, M005, M007, M008) are not in `app.js` any more**, so they are shown as CHANGED and used on no card. Three (M006, M009, M010) are found word for word and shown as LIVE.
3. **SI1-M003 is held on this branch** (SCOPE02-006 concern, the text prompts to examine named terms). Its register note was reworded in the generated data (the register copy is untouched), because `tests/core/test_scope_wording.py` scans every file in `web/` and would otherwise fail on the note. The reword is `NOTE_FIXES` in the generator.
4. The register snapshot is a byte copy of the planned register (SHA-256 printed in the data). Two tests compare it with the planning copy when `GENOARCH_PLANNING_DIR` names the planning folder (the folder that holds `stages/`); without the variable both skip, with a reason. No path to a workspace is written in the repository.
5. `tests/core/test_web_static.py` is not edited. `test_board_static.py` imports its helpers (`parse`, `remote_resources`, `script_problems`) by file path, so renaming them breaks the new test.
6. The page text contains no storage API name, so `tests/docs_user` F15 (only `intake.js` and `modelhub.js` may touch storage) still holds. Do not add one to `board.js`.
7. A headless Chrome run (Playwright, system Chrome) was made as a scratch check outside the repository: 41 checks, all passed (own requests only, no console or CSP error, focus ring of at least 2 px on every tab stop, contrast computed from rendered styles, no motion, no sideways scroll at four widths, forced colours keep the borders). It is not a CI job; that is SI1-T16. axe-core was not run, and no screen reader or user test was run.
8. `web/sitemap.xml` is not updated (it lists the site root and the roadmap page only). `board.html` carries `noindex`, as a preview of a page that is connected to nothing.
9. **The added link makes the main navigation wrap at 768 px.** A scratch check in headless Chrome at ten widths from 320 to 1280 px found no horizontal overflow with the link, and no change in the number of rows at the other widths; at 768 px the navigation goes from one row to two (masthead height 53 px to 76 px). Decide whether that is acceptable or shorten a label.

## Things that may break when branches meet

* `board.html` and `board.css` rely on `app.css` classes `.masthead`, `.masthead-inner`, `.inner`, `.nav`, `.brand`, `.skip`, `.footer`, `.ruo-footer` and `.sr-only` and on its fonts. Renames there change the board.
* The roadmap step names and statuses on the cards come from `web/data/roadmap.json`; the generator reads that file at build time only.
* The inactive buttons use `aria-disabled="true"` and stay focusable. Browser-test tools that refuse to click such elements need a forced click or the keyboard.

## Not changed

`README.md`, `docs/EVALUATION.md`, `NOTICE`, `.github`, the Makefile, `web/js/app.js`, `web/css/app.css`, `scripts/`, index data, calibration values and every scientific number.
