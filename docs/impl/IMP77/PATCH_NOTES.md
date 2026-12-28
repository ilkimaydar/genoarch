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

`tests/core/test_intake_static.py` and `tests/js/intake_s19_form_check.mjs` pass before and after this change (the first prints which of the two states the page is in). The change was applied to the page for one run and then reverted with `git checkout`: with it, those two files plus `tests/core/test_web_intake.py` give 28 passed and 15 of 15 Node tests; without it, the same. The audit lists the eleven other controls that have no hint paragraph today (the two HPO paste boxes, `f-sex`, `f-pheno-source`, `f-affected-relatives`, `f-parental-consanguinity` and five sample questions); S19 task 16 stays PARTIAL, and its clinical reviewer pass is an owner action that is not done.

## Lines for the integration agent (written, not applied)

Same form as `VER17_ci_patch_note.txt` of the second-agent review VER17. Nothing under `.github`, `Makefile`, `scripts/` or `web/index.html` was edited on this branch. On the base branch
(`integration-r12-2026-12-25`) `Makefile` and `infra/drafts/ci.yml` already hold the `node --check` lines of `board.js`, `board_data.js`, `report_view.js` and `report_data.js`;
`.github/workflows/ci.yml` does not (it ends its list at line 46), as the VER17 note says. Both nav lines of board and report are in `web/index.html` already.

1. `Makefile` (line 64 holds the `report_data.js` check; add after it; the line starts with one tab)

       node --check web/js/pedigree.js

2. `.github/workflows/ci.yml` (line 46 holds the `modelhub_data.js` check; add after it; ten spaces of indent). Add the four lines of VER17 note item 2 first
   (`board.js`, `board_data.js`, `report_view.js`, `report_data.js`), then

       node --check web/js/pedigree.js

3. `infra/drafts/ci.yml` (line 64 holds the `report_data.js` check; add after it; ten spaces of indent)

       node --check web/js/pedigree.js

4. `scripts/build_static.py` (after line 138, the `report.html` line; same style as lines 135 to 138)

       html = html.replace('      <a href="pedigree.html">Pedigree editor</a>\n', "")  # IMP77: separate page, not in the single file

5. `web/index.html`, line 26 holds the Report viewer link (line 25 the Case board link); add one line after it. If branches are merged in another order, keep every nav line.

       <a href="pedigree.html">Pedigree editor</a>

   (six spaces of indent, like the lines around it; `app.js` is not touched, a link with no `data-route` is tolerated; check the nav at 561 to 600 px, where it wraps.)

Why line 4 matters: without it `dist/genoarch.html` keeps a link to `pedigree.html`, which is not inside that file. `tests/core/test_pedigree_static.py::test_the_page_files_ship_in_both_site_builds_and_the_committed_files_are_unchanged`
now fails when line 5 is applied and line 4 is not (checked once on a copy: the single file then holds one dead link).

**Tests that fail on this branch until line 1 to 3 are applied** (verified by running them on the branch at its last commit):

* `tests/core/test_release_hygiene.py::test_make_lint_and_ci_syntax_check_every_script_of_the_website` (stops at `Makefile`, `pedigree.js`; after that it stops at `.github/workflows/ci.yml` for the four VER17 lines)
* `tests/guards/test_guard_workflows.py::test_ci_draft_installs_from_the_hashed_lock_and_runs_every_gate` (stops at `infra/drafts/ci.yml`, `pedigree.js`)

Also for the integration step: `tests/browser/test_no_failed_requests.py` (opt-in, needs Playwright) has a `PAGES` list; add `"pedigree.html"`. README.md and docs/ARCHITECTURE.md: one sentence at most that the
pedigree editor is a preview connected to nothing (see `docs/impl/IMP77/README.md`); no claim about accuracy or clinical use. `web/sitemap.xml` lists only the site root and is not updated.

## The join with the producing packages (VER17 finding V17-IMP36-001: load the producer's own sample into the page)

`test_the_ped_files_that_the_producing_packages_ship_are_read_by_the_page_as_pinned_and_what_the_page_writes_is_read_back_by_the_package` loads the six PED files that the repository ships into the page and into
`packages/genoarch_pedigree`, and the PED text the page writes back into the package.

| PED file (producer) | package | page |
|---|---|---|
| `genoarch_pedigree/examples/syn_f1.ped`, `genoarch_pedigree/tests/fixtures/example.ped` | accepted, 9 people, no finding | accepted, same 9 rows, same findings, written text read back to the same rows |
| `genoarch_interop` fixtures `trio`, `quartet_two_affected`, `trio_with_genotype_columns` | accepted (ids such as `SYN-P` pass its token rule) | **refused, `E_ID_SHAPE`** (the ids are not coded member ids) |
| `genoarch_interop` fixture `two_families` | refused, `E_PED_MULTIPLE_FAMILIES` | refused, same code |

The second row is a **known, fail-closed gap**, pinned by `KNOWN_JOIN_GAP` in the test, as V17-IMP36-001 is for the report viewer. Nothing wrong is shown; the person is told to rename each person to a code.
Owner decision (default shipped: strict): accept any package-valid token on import and re-code the people to `S1`, `S2` ... in file order, so that the page keeps no file token and shows none.
That would let the page read the interop samples; it needs a contract decision first (the page cannot tell a made-up code from a short surname, which is why it is strict). The intake side was joined the same way:
`tests/js/intake_s19_form_check.mjs` loads the three sample inputs of `packages/genoarch_intake` into the intake page loader (all three read, same verdict as the package's output file) and the schema-violation sample (refused, field paths only).
It also feeds the pedigree editor's suggestion (`pedigree`, `affected_relatives`, `parental_consanguinity`) into the intake form's own file loader and rule R16.

## Consequences to know

1. The page ships `web/pedigree.html`, `web/js/pedigree.js`, `web/css/pedigree.css` and nothing in `web/data`: the synthetic example is a constant in the script, and
   `docs/impl/IMP77/pedigree_demo.synthetic.json` is its copy (a test keeps them equal). The golden output `pedigree_demo.golden.json` is regenerated with
   `node tests/js/pedigree_parity_run.mjs golden`.
2. The checks are a port of `packages/genoarch_pedigree` (`validate.py`). `test_pedigree_static.py` runs the page and the package on 30 families (all 19 structural codes; 21 of them give CaseSpec members) in a child process and compares code,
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
