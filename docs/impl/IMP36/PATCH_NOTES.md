# IMP36 patch notes for the integration step

Branch `impl-imp36-2026-12-25`, from `fix06-shield-2026-12-25`. Patch: `git diff fix06-shield-2026-12-25...HEAD`.

## Where the viewer lives, and why

A **separate page, `web/report.html`**, like the structure viewer (IMP20) and the models page (IMP21). The main page and `app.js` are edited by several other tasks, so
no hook goes into them. The page needs only the shared stylesheet `css/app.css` for the masthead, footer and skip link.

## Changed in a shared file (one line)

`web/index.html`, in the main navigation, after the Models and services link:

    --- a/web/index.html
    +++ b/web/index.html
    @@ -22,6 +22,7 @@
           <a href="roadmap.html">Roadmap</a>
           <a href="structure.html">Structure viewer</a>
           <a href="models.html">Models and services</a>
    +      <a href="report.html">Report viewer</a>
           <a href="#about" data-route="about">About</a>
           <a href="#legal" data-route="legal">Legal</a>
         </nav>

`app.js` is not touched (a link with no `data-route` is tolerated, as for the two links before it). **Expect a textual conflict** with any other task that adds a nav
link at the same place: keep every line. `tests/core/test_report_static.py` requires exactly one `href="report.html"` in `index.html`, with the line above.

## Proposed for files this task may not edit

* **`scripts/build_static.py`**, next to the lines that strip the structure and models links from the single-file page (about line 135), add:

      html = html.replace('      <a href="report.html">Report viewer</a>\n', "")  # IMP36: separate page, not in the single file

  Until then `dist/genoarch.html` keeps one dead link (`report.html` is not in the single file). The static test passes before and after this line.
* **CI and Makefile (three files).** Two tests fail on this branch until these two lines are added to each of `Makefile` (target `lint`, tab-indented),
  `.github/workflows/ci.yml` and `infra/drafts/ci.yml` (the steps that hold the other `node --check` lines):
  `tests/core/test_release_hygiene.py::test_make_lint_and_ci_syntax_check_every_script_of_the_website` and
  `tests/guards/test_guard_workflows.py::test_ci_draft_installs_from_the_hashed_lock_and_runs_every_gate`. The task did not allow editing those files, so the two failures
  are expected; they are the only failures this branch adds (the root suite was run in parts, see the report).

      node --check web/js/report_view.js
      node --check web/js/report_data.js

* **`tests/browser/test_no_failed_requests.py`** (opt-in, needs Playwright): its `PAGES` list names the five existing pages. Add `"report.html"` to load the new page in a real
  browser as well. The DevTools run of `docs/impl/IMP36/browser_check.mjs` (headless Chrome 159) found no failed request and no console message on it; the Playwright test
  itself was not run because Playwright is not installed here.
* **README.md / docs/ARCHITECTURE.md** (if kept): one sentence that the report viewer is a preview connected to nothing (see `docs/impl/IMP36/README.md`). No claim about
  accuracy or clinical use.
* **`web/sitemap.xml`** lists only the site root and the roadmap; it is not updated.

## Consequences to know

1. `web/data/report_example.synthetic.json` (about 20 KB) is a new file in `web/data`. It is not an index file and not a calibration value; the CI step
   `git diff --exit-code -- web/data` stays clean because no build rewrites it. `web/js/report_data.js` is generated from it by `docs/impl/IMP36/make_report_data.py`;
   a test compares the bytes.
2. The example and `docs/impl/IMP36/s17_report.schema.json` are copies of the S17 specification folder; the test pins their SHA-256. **When IMP30 (`genoarch_report`) lands**,
   compare its JSON schema and its sample with these two copies. If they differ, decide which one is right, then update the copy, the pinned digests in the test and
   `validateReport` together. The viewer does not import any Python package.
3. `tests/core/test_web_static.py` and `tests/core/test_modelhub_static.py` are not edited. `test_report_static.py` imports helpers from both by file path (`parse`,
   `remote_resources`, `script_problems`, `scan_text`, `risky_unnegated`), and the notice constant from `packages/genoarch_dossier/genoarch_dossier/constants.py`
   (that file imports only `hashlib`). Renaming any of these breaks the new test with a clear message.
4. The Node tests live in `tests/js` and are started by `test_report_static.py`; the jsdom file is skipped with a message when jsdom is not installed (same rule as the other
   jsdom tests).
5. The research-use-only line on every printed page uses the `@page` margin box (`@top-center`). That was measured in headless Chrome 159. A browser without margin boxes
   prints the line on the first page only (the report's own notice is there as well). Firefox and Safari were not tested.

## Things that may break when branches meet

* `report.html` and `report.css` rely on `app.css` classes `.masthead`, `.masthead-inner`, `.inner`, `.nav`, `.brand`, `.skip`, `.footer`, `.ruo-footer`, `.sr-only`,
  `.status`, `.error`, `.meta` and the `--mono` variable. Renaming one in `app.css` changes the page without failing a test, except through the contrast and structure checks.
* If `genoarch_dossier.constants.RUO_NOTICE` changes, the notice inside the example report and its pinned prefix must change with it; the test says so.
* The Node tests were run with Node 22.24.0 only; other versions were not tried.

## Not changed

`README.md`, `NOTICE`, `.github`, the Makefile, `scripts/`, `web/js/app.js`, `web/css/app.css`, every other page, index data, calibration values and every scientific number.
