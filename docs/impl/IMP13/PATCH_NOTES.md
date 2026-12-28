# IMP13 patch notes: changes to files outside the IMP13 allow list

IMP13 may edit app.js (hook lines), the new a11y.js, index.html, app.css, ACCESSIBILITY.md, DEPLOY.md and their tests. The changes below touch files it may not edit, so they
are proposed here and not made on the branch. The same diff is in `plan/impl/IMP13/IMP13_shared_files.diff`; it was checked with `git apply --check` against the branch head,
and the first part was run in a scratch copy of the head (see "Checked" below).

**Needed for a green branch: part 1.** Without it, one existing test fails: `tests/core/test_web_static.py::test_single_file_build_embeds_the_fonts_and_loads_nothing_remote` (it builds the single file, and `web/js/a11y.js` stays a `src` tag in it).

## What each part does

1. `scripts/build_static.py`: inline `a11y.js` into the single file, with a fourth tag count. The tag sits between literature.js and app.js in `web/index.html`, so the order
   in `dist/genoarch.html` is the same as on the site. The same change is needed for every new script of the other groups (firstuse.js, worker.js, progress.js, and so on):
   add each name the same way, or make the script list a loop.
2. `Makefile` and `.github/workflows/ci.yml`: `node --check web/js/a11y.js` after the literature.js line, in the lint target and in the CI lint step.
3. `docs/ADOPTION.md`: the "Accessibility statement" row said "None"; it now names `docs/ACCESSIBILITY.md`.
4. `docs/DESIGN.md`: F28 changed `--ink-3` from `#6b727b` to `#5f666f`. The token table and the contrast paragraph named the old value and the old ratios (ink-3 4.86:1 on bg, 4.16:1
   on accent-tint). The new ratios are 5.81 on bg, 5.41 on surface, 4.97 on accent-tint and 5.20 on warn-tint (computed with the WCAG 2.x formula; `tests/core/test_a11y_contrast.py`).

```diff
--- a/Makefile
+++ b/Makefile
@@ -40,6 +40,7 @@
 	node --check web/js/engine.js
 	node --check web/js/app.js
 	node --check web/js/literature.js
+	node --check web/js/a11y.js
 
 check:            ## lint and test, the same gates as CI
 	$(MAKE) lint
--- a/.github/workflows/ci.yml
+++ b/.github/workflows/ci.yml
@@ -31,6 +31,7 @@
           node --check web/js/engine.js
           node --check web/js/app.js
           node --check web/js/literature.js
+          node --check web/js/a11y.js
       - name: Tests (core, API, JS parity on the mini fixture, real-index smoke test)
         run: python -m pytest -q
       - name: Static build is current (committed method card and data unchanged by the build)
--- a/docs/ADOPTION.md
+++ b/docs/ADOPTION.md
@@ -45,7 +45,7 @@
 | Licences and sources | NOTICE lists six components with terms as read on 2026-11-29. Terms of OMIM, the second disease source and DECIPHER are marked not verified there |
 | Support | Issue tracker of the repository (no SECURITY or SUPPORT file) |
 | Versions and change notice | Engine 0.1.0 in the footer with the HPO releases; the repository has no tag, release or change log |
-| Accessibility statement | None |
+| Accessibility statement | `docs/ACCESSIBILITY.md` (short; known gaps and what was not tested are listed; no conformance claim); linked from the page footer |
 | Evidence base | Solved Phenopacket Store cases as a proxy for undiagnosed cases (Model card). The reported accuracy was measured with the case's own paper in the index (inflated by source-publication overlap); figures with it withheld and what was not tested are in `docs/EVALUATION.md`. Expect lower accuracy on undiagnosed cohorts |
 
 A research-use pilot can be decided from README, NOTICE, Model card and Data card. A clinical-workflow decision cannot: there is no
--- a/docs/DESIGN.md
+++ b/docs/DESIGN.md
@@ -23,14 +23,14 @@
 | --- | --- | --- |
 | `--bg` | `#ffffff` | page, inputs, text on filled controls |
 | `--surface` | `#f6f7f8` | input panel, table headers, notices |
-| `--ink`, `--ink-2`, `--ink-3` | `#14171a`, `#4a5159`, `#6b727b` | text, secondary text, placeholders and control borders |
+| `--ink`, `--ink-2`, `--ink-3` | `#14171a`, `#4a5159`, `#5f666f` | text, secondary text, placeholders and control borders |
 | `--rule`, `--rule-strong` | `#d9dde1`, `#b7bec6` | dividers; table header rule, neutral button borders |
 | `--accent`, `--accent-tint` | `#1f4e79`, `#e8eef5` | links, focus ring, Present; selected row, hover |
 | `--warn`, `--warn-tint` | `#8a4b00`, `#fbf1e3` | abstain note and errors only |
 
 Contrast (WCAG 2.x, computed from these values): ink 17.99:1 on bg, ink-2 8.04:1, accent 8.66:1, warn 6.09:1 on
-warn-tint, ink-3 4.86:1 on bg. ink-3 is used for text on bg only (4.16:1 on accent-tint). Control borders use ink-3
-because rule-strong is 1.88:1 against bg. Light theme only.
+warn-tint, ink-3 5.81:1 on bg, 5.41:1 on surface, 4.97:1 on accent-tint and 5.20:1 on warn-tint (tests/core/test_a11y_contrast.py).
+Control borders use ink-3 because rule-strong is 1.88:1 against bg. Light theme only.
 
 ## Type
 
--- a/scripts/build_static.py
+++ b/scripts/build_static.py
@@ -126,6 +126,7 @@
     b64 = base64.b64encode((data / "index.json.gz").read_bytes()).decode("ascii")
     b64 = "\n".join(b64[i:i + 4096] for i in range(0, len(b64), 4096))
     lit_js = (web / "js" / "literature.js").read_text().replace("</script", "<\\/script")
+    a11y_js = (web / "js" / "a11y.js").read_text().replace("</script", "<\\/script")
     html = html.replace('<link rel="stylesheet" href="css/app.css">', f"<style>\n{css}</style>")
     payload = (f'<script type="application/octet-stream" id="ga-index">\n{b64}\n</script>\n'
                f'<script type="application/json" id="ga-calibration">{inline_json(cal)}</script>\n'
@@ -137,7 +138,8 @@
     html, n1 = re.subn(r'<script src="js/engine\.js"></script>', lambda m: payload + f"<script>\n{eng_js}</script>", html)
     html, n2 = re.subn(r'<script src="js/app\.js"></script>', lambda m: f"<script>\n{app_js}</script>", html)
     html, n3 = re.subn(r'<script src="js/literature\.js"></script>', lambda m: f"<script>\n{lit_js}</script>", html)
-    if n1 != 1 or n2 != 1 or n3 != 1:
+    html, n4 = re.subn(r'<script src="js/a11y\.js"></script>', lambda m: f"<script>\n{a11y_js}</script>", html)
+    if n1 != 1 or n2 != 1 or n3 != 1 or n4 != 1:
         raise SystemExit("script tags not found in index.html")
     single = out / "genoarch.html"
     single.write_text(html)
```

## Checked

* `git apply --check` of the diff against the branch head: clean.
* Part 1 applied to a scratch copy of the head: the test that fails on the branch passes there (counts in the report).

## Not changed, for the integration agent to know

* `README.md` and `docs/EVALUATION.md`: no number or claim of either is touched.
* The footer link to the accessibility statement is a GitHub blob URL of the same form as the Data card link (`.../blob/main/docs/ACCESSIBILITY.md`). It resolves only after the
  branch is merged and pushed, which is the owner's step.
* `dom_check.mjs` (tests/js) had four selectors changed because each Present/Absent control is now a radio input and not a button: `[data-k][data-status]` and
  `input[type='radio']:checked`. A group that adds its own harness steps for the status control must use the same selectors.
* `web/js/a11y.js` detects browser features when the page starts. A test harness that boots the page must give the window `fetch`, `DecompressionStream`, `Blob` (with `stream`),
  `Response`, `TextEncoder` and `TextDecoder`; `dom_check.mjs` already does, and `ReadableStream` is not needed (it is judged by the stream a Blob gives).
