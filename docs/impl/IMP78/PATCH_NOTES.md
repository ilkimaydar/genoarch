# IMP78 patch notes: lines for shared files (written, not applied)

This branch adds two pages, each with one script. It changes no shared file. The base is the branch integration-r12-2026-12-25. In that base the Makefile and infra/drafts/ci.yml already hold the syntax-check lines of the board and report pages (lines 61 to 64 of each), and the nav and the build script already hold their links and strip lines (index.html lines 25 and 26, build_static.py lines 137 and 138). `.github/workflows/ci.yml` holds none of the four board and report lines: its last check is modelhub_data.js (line 46). The lines below follow the layout of VER17_ci_patch_note.txt of review VER17.

1. Makefile (lint target; after line 64, the report_data.js check; each line starts with one tab)
	node --check web/js/curation.js
	node --check web/js/limits.js

2. .github/workflows/ci.yml (after line 46, the modelhub_data.js check; ten spaces of indent). The first four lines are the board and report lines that this base lacks; the last two are this branch's
          node --check web/js/board.js
          node --check web/js/board_data.js
          node --check web/js/report_view.js
          node --check web/js/report_data.js
          node --check web/js/curation.js
          node --check web/js/limits.js

3. infra/drafts/ci.yml (after line 64, the report_data.js check; ten spaces of indent)
          node --check web/js/curation.js
          node --check web/js/limits.js

4. scripts/build_static.py (after line 138, the report.html line; same style)
    html = html.replace('      <a href="curation.html">Curation workspace</a>\n', "")  # IMP78: separate page, not in the single file
    html = html.replace('      <a href="limits.html">Limits view</a>\n', "")  # IMP78: separate page, not in the single file

5. web/index.html (the nav; after line 26, the Report viewer line; other page branches insert at the same place, so expect a merge conflict there; keep every line)
      <a href="curation.html">Curation workspace</a>
      <a href="limits.html">Limits view</a>

6. Optional: tests/browser/test_no_failed_requests.py, the PAGES list: add "curation.html" and "limits.html". Not run here: that folder is outside this task's brief.

Guard tests, checked in a scratch copy that was reverted:
- On the unchanged base, tests/core/test_release_hygiene.py::test_make_lint_and_ci_syntax_check_every_script_of_the_website already fails, because .github/workflows/ci.yml lacks the four board and report lines. That failure is not caused by this branch.
- tests/guards/test_guard_workflows.py::test_ci_draft_installs_from_the_hashed_lock_and_runs_every_gate passes on the base and fails on this branch until lines 1 and 3 are applied.
- With lines 1 to 3 applied, both files pass: 88 passed (tests/core/test_release_hygiene.py and tests/guards/test_guard_workflows.py).

Why line 4 matters: without it dist/genoarch.html keeps one link to each page, and neither page is inside that file. The static tests of both pages check the single file for a link to their own page, so they fail when line 5 is applied without line 4.

The checks of this branch hold no absolute path of a working machine. A test that compares the demo inputs with the specification folder reads the folder named by GENOARCH_SPEC_DIR and is skipped when it is not set.
