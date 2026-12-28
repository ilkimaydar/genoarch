# IMP19 patch notes: edits to shared files that this branch does not make

Branch `impl-imp19-2026-12-23` (F31, F32, F35, F36). Everything below is a proposal for an integration agent or the owner. Nothing here was applied to
`scripts/`, `.github/`, `Makefile`, `core/`, `api/` or the root `pyproject.toml`.

## 1. `scripts/build_static.py`: put `js/progress.js` and the build id into the single file

`web/index.html` now loads `js/progress.js` before `js/app.js`. The single-file build inlines only the three scripts it knew, so in `dist/genoarch.html` the
tag `<script src="js/progress.js">` stays a relative reference (the page still works: `app.js` falls back to its earlier path when `GenoarchProgress` is
missing, tested in `tests/js/test_worker_page.py`; but then there is no download progress, no build id and no small-screen controls). The contract test
`test_single_file_build_embeds_the_fonts_and_loads_nothing_remote` is written to follow the build: with the diff below applied it demands no script tag at all,
without it it allows exactly this one.

Tested on a scratch copy of the repository (`git archive` of this branch plus the diff): the build runs, `dist/genoarch.html` holds no `<script src=`,
inlines `progress.js`, and with `GENOARCH_BUILD_COMMIT=<40 hex>` in the environment carries `<script type="application/json" id="ga-build">`. Not run on a CI runner.

```diff
--- a/scripts/build_static.py
+++ b/scripts/build_static.py
@@ -22,6 +22,7 @@
 import argparse
 import base64
 import json
+import os
 import re
 import shutil
 import sys
@@ -126,10 +127,14 @@
     b64 = base64.b64encode((data / "index.json.gz").read_bytes()).decode("ascii")
     b64 = "\n".join(b64[i:i + 4096] for i in range(0, len(b64), 4096))
     lit_js = (web / "js" / "literature.js").read_text().replace("</script", "<\\/script")
+    prog_js = (web / "js" / "progress.js").read_text().replace("</script", "<\\/script")  # F31: download progress, the worker hand-over, the build id, small screens
     html = html.replace('<link rel="stylesheet" href="css/app.css">', f"<style>\n{css}</style>")
     payload = (f'<script type="application/octet-stream" id="ga-index">\n{b64}\n</script>\n'
                f'<script type="application/json" id="ga-calibration">{inline_json(cal)}</script>\n'
                f'<script type="application/json" id="ga-method">{inline_json(card)}</script>\n')
+    build = os.environ.get("GENOARCH_BUILD_COMMIT", "").strip().lower()  # F36: set by the deploy workflow (github.sha); absent for a local build
+    if re.fullmatch(r"[0-9a-f]{7,40}", build):
+        payload += f'<script type="application/json" id="ga-build">{inline_json({"format": "genoarch-build", "commit": build})}</script>\n'
     lit_file = data / "literature.json"
     lit_text = lit_file.read_text(encoding="utf-8") if lit_file.exists() else ""
     if lit_text.strip():  # an empty file is treated like a missing one; invalid JSON stops the build
@@ -137,7 +142,8 @@
     html, n1 = re.subn(r'<script src="js/engine\.js"></script>', lambda m: payload + f"<script>\n{eng_js}</script>", html)
     html, n2 = re.subn(r'<script src="js/app\.js"></script>', lambda m: f"<script>\n{app_js}</script>", html)
     html, n3 = re.subn(r'<script src="js/literature\.js"></script>', lambda m: f"<script>\n{lit_js}</script>", html)
-    if n1 != 1 or n2 != 1 or n3 != 1:
+    html, n4 = re.subn(r'<script src="js/progress\.js"></script>', lambda m: f"<script>\n{prog_js}</script>", html)
+    if n1 != 1 or n2 != 1 or n3 != 1 or n4 != 1:
         raise SystemExit("script tags not found in index.html")
     single = out / "genoarch.html"
     single.write_text(html)
```

The single file has no `js/worker.js`, so it analyses on the page's own thread. Inlining the worker as a Blob URL is possible in principle; it was not
built or tested (UNVERIFIED) and would need `worker-src blob:` wherever a content security policy exists.

## 2. Pages deploy waits for CI, and writes `data/build-info.json`

The full draft is `plan/impl/IMP19/proposed_pages_workflow.yml.txt` (outside the repository). In short:

* `.github/workflows/pages.yml`: a first job `ci` that calls `./.github/workflows/ci.yml` (which then needs `workflow_call:` under `on:`), `build` needs `ci`,
  `deploy` needs `build`. IMP09's `infra/drafts/pages.yml` makes the same change; apply that one or this one.
* In the build job, after `python scripts/build_static.py` and the `git diff --exit-code -- web/data` step:
  `printf '{"format":"genoarch-build","commit":"%s"}\n' "$GITHUB_SHA" > dist/site/data/build-info.json`. The Hugging Face workflow needs the same line for
  `dist/hf-space/data/`. A host without the file shows `build unknown` in the footer and one 404 in the console.
* `.github/workflows/ci.yml`: `npm ci --prefix tests/js --ignore-scripts` before the tests, so that the DOM tests (jsdom) run in CI instead of being skipped.
  This needs `tests/js/package-lock.json` (create with `npm install --package-lock-only --ignore-scripts --prefix tests/js`, then commit).
  Add `node --check web/js/worker.js web/js/progress.js` to the lint step (the `Makefile` `lint` target as well).

## 3. What the integration agent must know about the page changes

* `web/js/app.js` hooks are small and local (search for `GP`, `state.backend`, `isPending`, `armNull`, `runNull`, `updatePending`, `exportBlocked`, `loadBuild`).
  New logic is in `web/js/progress.js` and `web/js/worker.js`. IMP12 (firstuse.js) and IMP13 (a11y.js) touch the same page: merge by hand where
  `renderResults`, `boot()` or the `<script>` order in `index.html` meet; the order must keep `engine.js`, `literature.js`, `progress.js`, then `app.js`.
* A new page state: `#results[data-status="pending"]` (the first result of a worker analysis, before the abstention test). In it no top gene or disease is
  named, `#result-announce` is not updated and the three export controls refuse. Any script or test that reads `data-status` must treat `pending` as not final.
* `renderResults(keep)`: pass `true` only for the in-place replacement of a provisional result; the keyboard position inside the tables is then restored.
* The page-side engine in worker mode is a light copy (`GenoarchProgress.lightEngine`): it holds the term and disease names and counts for the search box, the
  paste planner and the export, not the ancestor tables. Code that uses another engine field on the page thread must say so in `LIGHT_FIELDS` of `web/js/worker.js`
  (`tests/js/test_worker.py` scans `app.js` for fields that the light copy lacks).
* DOM tests: `GENOARCH_DOM_WORKERS=1` runs the whole existing DOM suite with the worker path. Scenarios that replace `Engine.prototype.analyze` in the page
  (`open_world_patched`, `focus_when_folded`) force the page thread with `workers: false`, because a patch made in the page cannot reach the worker.
