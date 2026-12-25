# IMP77 patch notes for the integration step

Branch `impl-imp77-2026-12-25`, from `integration-r12-2026-12-25`. Patch: `git diff integration-r12-2026-12-25...HEAD`. Every shared file below is **unchanged** on this branch; the lines are
written here for the integration agent.

## Where the editor lives, and why

A **separate page, `web/pedigree.html`**, on the pattern of `web/models.html` (IMP21), `web/board.html` (IMP35) and `web/report.html` (IMP36): its own strict policy
(`connect-src 'none'`, no inline script or style), its own stylesheet and script, no hook in `index.html` or `app.js`. It needs only `css/app.css` for the masthead, footer and skip link.

## The intake page is not rebuilt

The brief lists `web/intake.html`, `web/js/intake.js` and `web/css/intake.css` as files to create, and asks for new files only. **They already exist on the base branch** (commit 6829599,
IMP06, with `web/js/intake_rules.js`, `web/data/case_intake.schema.json` and four test files). They were not touched. S19 task 12 is therefore counted as built earlier; the new intake tests
(`tests/js/intake_s19_form_check.mjs`, `tests/core/test_intake_static.py`) read the existing page and list what it still lacks against S19 tasks 12 and 16. The one change the editor needs
there is a hint line under the Pedigree list (the list has no help text today), with a link to the new page:

    --- a/web/intake.html
    +++ b/web/intake.html
    @@ -263,7 +263,8 @@
             <div class="field">
               <label for="f-pedigree">Pedigree</label>
    -          <select id="f-pedigree" data-key="pedigree" data-enum="pedigree"></select>
    +          <select id="f-pedigree" data-key="pedigree" data-enum="pedigree" aria-describedby="h-f-pedigree"></select>
    +          <p class="hint" id="h-f-pedigree">Whether a family tree exists, and in what form. <a href="pedigree.html">Build or check one in the pedigree form editor</a> (a preview that stores nothing).</p>
             </div>
           </section>

`tests/core/test_intake_static.py` passes before and after this change (it records which of the two states the page is in).

## Changed in a shared file (one line)

`web/index.html`, in the main navigation, after the Report viewer link:

    --- a/web/index.html
    +++ b/web/index.html
    @@ -24,6 +24,7 @@
           <a href="models.html">Models and services</a>
           <a href="report.html">Report viewer</a>
    +      <a href="pedigree.html">Pedigree editor</a>
           <a href="#about" data-route="about">About</a>

`app.js` is not touched (a link with no `data-route` is tolerated). **Expect a textual conflict** with any other task that adds a nav link at the same place: keep every line.
`tests/core/test_pedigree_static.py` accepts zero or one `href="pedigree.html"` in `index.html`. Check the nav at 561 to 600 px, where it wraps.

## Proposed for files this task may not edit

* **`scripts/build_static.py`**, next to the lines that strip the other separate pages (about line 138), add:

      html = html.replace('      <a href="pedigree.html">Pedigree editor</a>\n', "")  # IMP77: separate page, not in the single file

  Until then, and only after the nav line above is added, `dist/genoarch.html` keeps one dead link.
* **CI and Makefile (three files).** Two existing tests fail on this branch until this line is added to each of `Makefile` (target `lint`, tab-indented),
  `.github/workflows/ci.yml` and `infra/drafts/ci.yml` (the steps that hold the other `node --check` lines):
  `tests/core/test_release_hygiene.py::test_make_lint_and_ci_syntax_check_every_script_of_the_website` and
  `tests/guards/test_guard_workflows.py::test_ci_draft_installs_from_the_hashed_lock_and_runs_every_gate`.
  (The same two already fail on the base branch for `board.js`, `board_data.js`, `report_view.js` and `report_data.js` in `.github/workflows/ci.yml`; the integration agent adds those lines too.)

      node --check web/js/pedigree.js

* **`tests/browser/test_no_failed_requests.py`** (opt-in, needs Playwright): add `"pedigree.html"` to its `PAGES` list.
* **README.md / docs/ARCHITECTURE.md** (if kept): one sentence that the pedigree editor is a preview connected to nothing (see `docs/impl/IMP77/README.md`). No claim about accuracy or clinical use.
* **`web/sitemap.xml`** lists only the site root; it is not updated.

## Consequences to know

1. The page ships `web/pedigree.html`, `web/js/pedigree.js`, `web/css/pedigree.css` and nothing in `web/data`: the synthetic example is a constant in the script, and
   `docs/impl/IMP77/pedigree_demo.synthetic.json` is its copy (a test keeps them equal). The golden output `pedigree_demo.golden.json` is regenerated with
   `node tests/js/pedigree_parity_run.mjs golden`.
2. The checks are a port of `packages/genoarch_pedigree` (`validate.py`). `test_pedigree_static.py` runs the page and the package on 37 families in a child process and compares code,
   severity, ids, message, hint and order, and the CaseSpec members and id map. If the package changes a message or a code, that test fails and the page must follow. The package is not
   imported into the test process and not edited.
3. The page's id rule is **stricter** than the package's: ids must be the coded member ids of `genoarch_schema` (`P`, `F`, `M`, `S1` to `S99`; IFC04 TH03 option a), because a free token could carry a
   short surname (the comment at `MemberId` says so). The package accepts any short token. The parity run passes the package's pattern as an option; one test shows the two rules differ on a short surname.
4. Decisions built under the spec's recommended default and labelled DEFAULT_ASSUMED (one settings object, `DEFAULT_SETTINGS` in the script; tests show that another value changes the output):
   D-S16-8 size cap 12 and attestation before import (export off: the page has no download, copy or share control), D-S16-7 form and import first, no canvas editor, no GPL code, D-S16-6 browser first
   (this page computes no segregation).
5. The jsdom tests need jsdom (see `tests/js/conftest.py`) and skip with a message without it. The Node tests were run with Node 22.24.0 only.

## Things that may break when branches meet

* `pedigree.html` and `pedigree.css` rely on `app.css` classes `.masthead`, `.masthead-inner`, `.inner`, `.nav`, `.brand`, `.skip`, `.footer`, `.ruo-footer`, `.sr-only`, `.status`, `.error`, `.meta`
  and the `--mono` variable.
* If `packages/genoarch_pedigree` renames a check code or `genoarch_interop.build_pedigree` changes its pseudonym order, the parity test fails with the case name.
* `web/js/pedigree.js` is plain browser script (no module syntax) and uses no lookbehind, so it parses in older Safari.

## Not changed

`README.md`, `NOTICE`, `.github`, the Makefile, `scripts/`, `web/js/app.js`, `web/css/app.css`, `web/index.html`, `web/intake.html`, `web/js/intake.js`, `web/css/intake.css`, every other page,
index data, calibration values and every scientific number.
