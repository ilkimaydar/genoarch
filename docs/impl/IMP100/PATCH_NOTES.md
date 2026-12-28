# IMP100 patch notes: lines for shared files that this branch does not edit

Research use only. IMP100 added pages, scripts, styles, data, tests and one generator. It edited **no existing file** and added **no navigation link** (the brief for this
branch; IMP98 owns the board files). Every line below is a proposal for the integration agent or the owner. None of it has been applied or run.

## 1. Three files that must list every new script (a test that already fails at the base asks for this)

`tests/core/test_release_hygiene.py::test_make_lint_and_ci_syntax_check_every_script_of_the_website` asks that `Makefile` and `.github/workflows/ci.yml` hold a
`node --check` line for every script under `web/js/`. It already fails at this branch's base (the first script it names is `curation.js`, from another branch), so this
branch does not make it newly fail; it adds 16 scripts the test will also ask for. `infra/drafts/ci.yml` is not read by that test but lists the same checks, so it gets the
same lines (whether another guard reads it is UNVERIFIED). Lines are given for the three files; none is applied.

`Makefile`, after the line `node --check web/js/report_data.js` (tab indent):

```
+	node --check web/js/si1_core.js
+	node --check web/js/si1_client.js
+	node --check web/js/si1_gate.js
+	node --check web/js/si1_gate_data.js
+	node --check web/js/si1_evidence.js
+	node --check web/js/si1_evidence_data.js
+	node --check web/js/si1_asof.js
+	node --check web/js/si1_asof_data.js
+	node --check web/js/si1_runs.js
+	node --check web/js/si1_runs_data.js
+	node --check web/js/si1_export.js
+	node --check web/js/si1_export_data.js
+	node --check web/js/si1_account.js
+	node --check web/js/si1_account_data.js
+	node --check web/js/si1_review.js
+	node --check web/js/si1_review_data.js
```

`infra/drafts/ci.yml`, after the line `node --check web/js/report_data.js` (ten spaces):

```
+          node --check web/js/si1_core.js
+          node --check web/js/si1_client.js
+          node --check web/js/si1_gate.js
+          node --check web/js/si1_gate_data.js
+          node --check web/js/si1_evidence.js
+          node --check web/js/si1_evidence_data.js
+          node --check web/js/si1_asof.js
+          node --check web/js/si1_asof_data.js
+          node --check web/js/si1_runs.js
+          node --check web/js/si1_runs_data.js
+          node --check web/js/si1_export.js
+          node --check web/js/si1_export_data.js
+          node --check web/js/si1_account.js
+          node --check web/js/si1_account_data.js
+          node --check web/js/si1_review.js
+          node --check web/js/si1_review_data.js
```

`.github/workflows/ci.yml`: the same ten-space lines, after its last existing `node --check web/js/...` line (owner-applied, OWN05-255).

## 2. A second CI step for the OpenAPI gate (SI1-T14)

Proposed step, after the Lint step of `infra/drafts/ci.yml` and `.github/workflows/ci.yml`. A committed OpenAPI document exists:
`packages/genoarch_interop_ext/openapi/openapi.v1.json` (in the tree since commit e30d01d, below the base of the IMP100 branch; the draft skeleton in the planning folder is a separate
planning file). The gate prints 27 findings on the committed document (21 on the draft skeleton) and exits 1, so the step cannot block a build until those 27 are answered
or recorded: treat them as the starting baseline. The gate has no baseline option, so a step that compares the printed count or an allow-list is still to be written
(UNVERIFIED). The base document for the `diff` line would be the copy of the same file on the main branch. Not applied, not run:

```
+      - name: OpenAPI conventions and breaking-change gate
+        run: |
+          python docs/impl/IMP100/si1_openapi_gate.py check packages/genoarch_interop_ext/openapi/openapi.v1.json
+          python docs/impl/IMP100/si1_openapi_gate.py diff path/to/openapi.base.json packages/genoarch_interop_ext/openapi/openapi.v1.json path/to/CHANGELOG.md
```

The committed document is JSON, so this step needs no PyYAML; PyYAML is imported only when a `.yaml` file is read (the draft skeleton). Check that the hashed lock holds PyYAML before
reading YAML in CI (UNVERIFIED).

## 3. Navigation and the single-file build

No link was added to `web/index.html`, `web/board.html` or any other page. Pages carry a copy of the site header nav (without `aria-current`), as `web/board.html` does.
If the integration agent adds a link, `tests/core/test_board_static.py` asserts that `web/index.html` holds exactly one `href="board.html"` and the exact two lines
`Models and services` then `Case board`; insert only after the `Case board` line. For each link added, add a matching removal line to `scripts/build_static.py` beside
line 137 so the single-file build holds no dead link, for example:

```
+    html = html.replace('      <a href="si1_gate.html">Sign-in preview</a>\n', "")  # IMP100: separate preview page, not in the single file
```

(the link text is the integration agent's choice; the label shown here is an example, not text from the register or the spec).

## 4. The pages

| Page | Title (unique across `web/*.html`) | Task | Spec screens |
|---|---|---|---|
| `web/si1_gate.html` | Sign-in, terms and case limits (preview) - Genoarch | SI1-T03 | SC02, SC03, SC04 |
| `web/si1_evidence.html` | Evidence drawer and method card (preview) - Genoarch | SI1-T09 | SC12, SC13 |
| `web/si1_asof.html` | As-of control (preview) - Genoarch | SI1-T08 | SC09 (as-of part) |
| `web/si1_runs.html` | Runs, replay and compare (preview) - Genoarch | SI1-T11 | SC14 |
| `web/si1_export.html` | Export and release confirmation (preview) - Genoarch | SI1-T10 (part) | SC17, SC18 (text only) |
| `web/si1_account.html` | Account (preview) - Genoarch | SI1-T13 (part) | SC19 (text only) |
| `web/si1_review.html` | Review and sign-off (preview) - Genoarch | SI1-T12 (part) | SC15 (text only) |

`docs/user/PREVIEW_PAGES.md` does not exist in this base (`docs/user/` holds INDEX.md and the user guides); if the integration agent creates a list of preview pages, the
table above is the content: each page is a preview that connects to nothing, shows a synthetic case, and starts nothing.

## 5. Decisions and held rows this branch depends on

* OWN05-230 and OWN05-231: message statuses. The generator refuses the held rows (SI1-M003, M031, M041, M085, M134, M138, M153, M157, M163) and the changed rows (M004, M005,
  M007, M008) and any row with no text. Nothing here shows one of them. When the owner decides, the generator needs only its two lists changed.
* The as-of default (on or before, or strictly before) is an owner decision (SF5 leaves it open): the as-of page preselects neither.
* D-SI1-5 (telemetry): the default, none, is what this branch holds; no counter code exists.
* Titles must stay unique (`tests/core/test_page_titles.py`); the generator holds the seven titles.
* Shared tests forbid storage and network words even in comments of any `web/js/*.js` or `web/*.html` (other than the two pages that use storage on purpose). New page
  scripts must avoid those words; `tests/core/test_si1_core_static.py` scans for them.
