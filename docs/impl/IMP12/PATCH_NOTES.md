# IMP12 patch notes: changes this branch could not make itself

Files this task may not edit (Makefile, .github, core/, api/, Dockerfile, README.md, docs/EVALUATION.md, NOTICE) and what the integration step should do about them.
Nothing below was applied or run.

## 1. Syntax check of the new script (Makefile `lint`, `.github/workflows/ci.yml` Lint step)

`web/js/firstuse.js` is a new script that `web/index.html` loads. The two lists of `node --check` lines name three scripts. Add a fourth line to each:

    node --check web/js/firstuse.js

`tests/js/*.mjs` are also checked by hand in this branch (`node --check tests/js/*.mjs`); CI does not list them.

## 2. Container image: opt in to server detection (F22)

The page now asks for the optional API (`health`) only when its `<head>` holds `<meta name="genoarch-server" content="detect">`. The shipped `web/index.html` has no
such tag, so the container image, which serves the API next to the page, would no longer show the "Compute with" switch. Proposed line in `Dockerfile`, after
`COPY web ./web` (GNU sed, as in the Debian-based Python image; UNVERIFIED: no image was built here):

    RUN sed -i 's|<head>|<head>\n<meta name="genoarch-server" content="detect">|' web/index.html

`docs/DEPLOY.md` says the same in words; a host that copies `web/` into `GENOARCH_WEB_DIR` can add the tag to its copy.

## 3. Method card generator (F04, F16, F19)

`web/data/method_card.json` is written by `scripts/build_static.py` from `core/genoarch_core/method_card.py` and the calibration file, and two tests compare the committed
file with the generated one. This branch therefore did not edit the JSON. The additions that belong to the Method page (gene calibration error row, the note on the missing gene
reliability plot, the note under the all-configurations table, the release sentence, the reference list) are written by `web/js/firstuse.js` (`afterMethod`). If the
generator is opened later, they can move into the card.

## 4. Build script (deviation, small)

`scripts/build_static.py` is outside this task's list. It got one additive change: it inlines `web/js/firstuse.js` into `dist/genoarch.html` like the three other scripts
(one more `re.subn`, one more count in the existing check). Without it the single-file build would keep a `<script src>` and the existing test
`test_single_file_build_embeds_the_fonts_and_loads_nothing_remote` fails. `tests/core/test_web_static.py` lists `firstuse.js` in the scripts it scans.

## 5. Not changed, still to do by the owner

* README.md says nothing about the example list that used to open on first load, so it needs no change for F05. It and `docs/DEPLOY.md` (Cloudflare section) still
  name the unregistered domain in deployment text that is not part of the page; the page text has none (a test checks every file under `web/`).
* `CITATION.cff` has the author entry `AUTHORS NAME` (to be replaced) and the comment placeholders `ARCHIVE_DOI_TO_BE_ADDED` and `RELEASE_TAG_TO_BE_ADDED`. No tag and no
  release were created; the validity of the file against the CFF schema was not checked (no validator was available).
* The tool version shown in "Cite this" is the engine constant (`0.1.0`, the same as `pyproject.toml`); the index metadata holds no tool version.
