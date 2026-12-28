# IMP20 patch notes for the integration step

What this branch changes in files that other branches also edit, and what it proposes for files it was not allowed to edit. Branch `impl-imp20-2026-12-23`, from `impl-imp10-2026-12-23`.

## Changed in a shared file (one line)

`web/index.html`, in the main navigation, after the Literature link:

    <a href="structure.html">Structure viewer</a>

`app.js` already tolerates a link with no `data-route` (its loop sets `aria-current` only where the route matches), so `app.js` is not touched. IMP12, IMP13 and IMP19 also edit `index.html`; if the merge conflicts on the navigation, keep both sides.

Consequences to know:

1. The nav has six links instead of five. In headless Chrome the main page did not scroll sideways at any of the eleven widths tried (320 to 1280 px), but at 561 and 600 px the links now wrap under the site name (they sat beside it before); at 640 px and above they are as before. Nothing is hidden.
2. **The single-file build keeps a dead link.** `dist/genoarch.html` embeds only `index.html`; the viewer is not part of it (as S10V specifies), so the new link would point at a file that is not there. Proposed one-line change in `scripts/build_static.py`, not made here because that script is outside this task's scope, next to the other `html = html.replace(...)` lines for the single file:

        html = html.replace('      <a href="structure.html">Structure viewer</a>\n', "")

   The multi-file site (`dist/site`) and the Hugging Face copy (`dist/hf-space`) include the viewer automatically, because the build copies `web/` whole. Checked with `python scripts/build_static.py --out <temp dir>`.
3. `web/sitemap.xml` lists only the site root; the viewer was not added to it.

## Proposed for files this task may not edit

* **CI and Makefile.** Add `node --check web/js/structview.js web/js/structview_parse.js` next to the other `node --check` lines, and `node tests/js/structview_check.mjs` if node checks are run outside pytest. The pytest wrappers already run in the normal `pytest` invocation (the DOM ones skip without jsdom, like the existing DOM tests).
* **`tests/core/test_web_static.py`** reads only `index.html` and three scripts. `tests/core/test_structview_static.py` applies stricter rules to the viewer's own files; it could be folded into the older test or left as is.
* **README.md / docs/ARCHITECTURE.md** (if kept): one sentence that the structure viewer is a separate page with a renderer interface (see `docs/impl/IMP20/README.md`). No claim about accuracy or clinical use is made or needed.
* **Hosting headers.** The page's policy is a meta tag because static hosting cannot set headers; `frame-ancestors` and `report-uri` cannot be set that way. If hosting ever allows headers, send the same policy as a header and add `frame-ancestors 'none'`.

## Things that may break when branches meet

* `tests/js/structview_check.mjs` check A01 reads the colour tokens (`--ink`, `--ink-2`, `--bg`, `--surface`, `--accent`, `--accent-tint`, `--warn`, `--warn-tint`, `--rule-strong` and others used in `structview.css`) from the first `:root` block of `web/css/app.css`. If IMP13 renames or moves them (for example for a dark theme), A01 fails and names the token; the fix is in the test or in `structview.css`, not in the viewer's logic.
* `structview.css` also relies on `app.css` classes `.masthead`, `.masthead-inner`, `.nav`, `.brand`, `.skip`, `.footer`, `.meta`. Renames there change the viewer page.
* Fonts: the viewer page requests the typefaces named by `app.css` (all on the same host); the policy allows `font-src 'self'`.
* Page weight: `fixtures.js` is about 135 KB because it embeds the eight synthetic examples as text, the complex twice (PDB and mmCIF). If the owner wants a lighter page, drop two examples or load them on click from the folder (that adds a request and would need a policy change).

## Not changed

`README.md`, `docs/EVALUATION.md`, `NOTICE`, `.github`, the Makefile, `web/js/app.js`, `web/css/app.css`, `scripts/`, index data, calibration values and every scientific number.
