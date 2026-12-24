# IMP13 patch notes: changes to files outside the IMP13 allow list

IMP13 may edit app.js (hook lines), the new a11y.js, index.html, app.css, ACCESSIBILITY.md, DEPLOY.md and their tests. The changes below touch files it may not edit, so
they are proposed here and not made on the branch. The first one is needed for the branch to be green: without it three existing tests fail, because the new script
`web/js/a11y.js` is not inlined into the single-file build.

## 1. scripts/build_static.py: inline a11y.js (needed)

`scripts/build_static.py` replaces the three script tags it knows by inline scripts and stops when a tag is missing. The fourth tag `<script src="js/a11y.js">` stays as
a `src` in `dist/genoarch.html`, which then loads nothing when the file is opened alone, and `tests/core/test_web_static.py::test_single_file_build_embeds_the_fonts_and_loads_nothing_remote`
(and two build tests that read the same output) fail. The same change is needed for every new script of the other groups (firstuse.js, worker.js, progress.js): add
each name the same way.

```diff
@@ lit_js = (web / "js" / "literature.js").read_text().replace("</script", "<\\/script")
+    a11y_js = (web / "js" / "a11y.js").read_text().replace("</script", "<\\/script")
@@ html, n3 = re.subn(r'<script src="js/literature\.js"></script>', lambda m: f"<script>\n{lit_js}</script>", html)
+    html, n4 = re.subn(r'<script src="js/a11y\.js"></script>', lambda m: f"<script>\n{a11y_js}</script>", html)
-    if n1 != 1 or n2 != 1 or n3 != 1:
+    if n1 != 1 or n2 != 1 or n3 != 1 or n4 != 1:
```

The tag sits between literature.js and app.js in `web/index.html`, so the order in the single file is the same as in the site.

## 2. Makefile and .github/workflows/ci.yml: check the new script

Add after the `node --check web/js/literature.js` line of the `lint` target and of the CI lint step:

```diff
+	node --check web/js/a11y.js
```

## 3. docs/ADOPTION.md line 48

```diff
-| Accessibility statement | None |
+| Accessibility statement | `docs/ACCESSIBILITY.md` (short, with known gaps and what was not tested; no conformance claim); linked from the page footer |
```

## 4. docs/DESIGN.md (tokens and contrast)

F28 changed `--ink-3` from `#6b727b` to `#5f666f`. Line 26 of the token table names the old value and lines 31 to 33 give the old ratios.

```diff
-| `--ink`, `--ink-2`, `--ink-3` | `#14171a`, `#4a5159`, `#6b727b` | text, secondary text, placeholders and control borders |
+| `--ink`, `--ink-2`, `--ink-3` | `#14171a`, `#4a5159`, `#5f666f` | text, secondary text, placeholders and control borders |
```

and in the contrast paragraph: ink-3 is 5.81:1 on bg, 5.41 on surface, 4.97 on accent-tint and 5.20 on warn-tint (computed by `tests/core/test_a11y_contrast.py`), so the sentence
"ink-3 is used for text on bg only (4.16:1 on accent-tint)" no longer holds.

## 5. Not changed, for the integration agent to know

* `README.md` and `docs/EVALUATION.md`: no number or claim of either is touched.
* The footer link to the accessibility statement is a GitHub blob URL of the same form as the Data card link (`.../blob/main/docs/ACCESSIBILITY.md`). It resolves only after the
  branch is merged and pushed, which is the owner's step.
