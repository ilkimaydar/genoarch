# Adoption notes

Facts about the website were re-read on 2026-12-23 against the branch `impl-imp19-2026-12-23` (base commit `df8f0ad`) by reading the files
named in each row. The API facts in Journey 2 (latency, limits, error shapes) come from the check of 2026-11-30 at commit `8da7b0a` (not in
this clone), which used FastAPI's test client; they were not repeated, and `core/` and `api/` were not part of this refresh. Minutes are
estimates, not timed sessions. Nothing here states that the tool is suitable for clinical use: it is research use only (README, Legal view).

## Who this page is for

| Adopter | Typical use | Fits |
| --- | --- | --- |
| Clinician-scientist in an undiagnosed disease program | enter one patient's HPO terms, read the ranking, note the result | website or single-file build |
| Laboratory bioinformatician | score many patients, keep machine-readable output | Docker image, local Python |
| Program coordinator or data-governance officer | decide whether the tool may be used for research | NOTICE, Legal view, this page |

## Journey 1: clinician-scientist (website)

1. Open the website. The first screen states the purpose and research use only.
2. Add each phenotype: type text and press Enter on a suggestion (2 actions per term; one term per query), or paste identifiers
   (`HP:0001166`, `HP_0001166`, `HPO:0001166`), one term name per line, or a GA4GH Phenopacket (JSON) into the same box; the line under the box
   says which. Three fixed example sets are offered.
3. The ranking updates 180 ms after each change; there is no run button. In a browser that allows a Web Worker the first ranking comes
   without the abstention test: it is marked provisional, names no top gene or disease and cannot be exported. The test then runs in the
   background once the list has not changed for 0.7 s, or when "Run abstention test now" is pressed (Settings can switch the automatic start
   off). Without a worker the page does both steps in one go, as before. The ranking and the probabilities are the same numbers either way.
4. Read genes, diseases, open-world flag, entropy and margin, next phenotypes and evidence. Definitions are on the Method view.
5. Keep the result: "Download JSON", "Download CSV", "Copy results as JSON", the browser's Print command (the page has a print style sheet),
   "Make a link to this list" (opt-in; the list travels in the address fragment) and "Load saved results" for a file made by Download JSON.
   The page stores nothing itself: reloading clears the terms unless a link or a saved file is used.

Six terms take about 14 actions typed. Estimate: 3 to 5 minutes including reading. The count and the estimate were made before pasting
was added and were not repeated; pasting a list is one action for any number of terms.

## Journey 2: laboratory bioinformatician (API)

1. `docker compose up --build` or `make install && make serve`; open `/docs`.
2. Convert the patient record to HPO ids. The API accepts ids only (`HP:0001166`, lower case `hp:` accepted); labels and bare numbers give HTTP 422. There is no phenopacket or CSV reader.
3. `POST /analyze` once per patient. In-process latency with 100 null samples was 416 ms; with 500 it was 1,949 ms. There is no batch route.
4. Limits: at most 200 present ids, 500 absent ids, `null_samples` at most 500, `top_k` at most 200. Duplicate ids are merged without a warning. Unknown ids are listed in `query.unresolved` with HTTP 200; input with no valid id gives 422.
5. Errors come in two shapes: `detail` is a string for engine errors and a list of objects for schema errors.
6. Results carry `engine` (`genoarch-engine 0.1.0`) but not the ontology release, annotation release or index checksum. `GET /health` returns the ontology and annotation releases and the counts.

CORS allows any origin; the application has no authentication and no rate limit (see Security in docs/DEPLOY.md for edge rules).
Estimate: 20 to 40 minutes to a scripted batch, mostly id conversion and result flattening.

## Journey 3: program coordinator or data-governance officer

| Question | Answer and where to check |
| --- | --- |
| Intended use | Research use only, not a medical device: Analyze header, Legal view, footer, README, API `/health` |
| Where does patient input go | Website and single file: analysis runs in the page. The code requests `data/index.json.gz`, optional method files and `data/build-info.json` (the commit the site was built from, if the host has the file), starts `js/worker.js` as a same-origin Web Worker where the browser allows one, and posts to `analyze` only when the optional server engine is selected (`web/js/app.js`, `web/js/progress.js`). Browser storage: two scripts use it. `web/js/intake.js` uses `sessionStorage`: written when the person presses Save in this browser tab, read when they press Restore (the page also checks at load whether a saved case exists, to offer that button), removed by Forget. `web/js/modelhub.js` (the Models page) reads one `localStorage` key with `getItem` and writes or removes nothing. The analysis page (`app.js`) and `progress.js` make no storage call. API deployment: terms reach the server for the request; the Legal view says the application does not store them; a host's own access logs are outside the application |
| Third-party requests | None in the page: no external `src` or stylesheet URL; typefaces are in `web/fonts` |
| Licences and sources | NOTICE lists six components with terms as read on 2026-11-29. Terms of OMIM, the second disease source and DECIPHER are marked not verified there |
| Support | Issue tracker of the repository; `SECURITY.md` (its private reporting route is a placeholder until the owner enables it) and `CONTRIBUTING.md`; no SUPPORT file (updated 2026-12-23) |
| Versions and change notice | Engine 0.1.0 in the footer with the HPO releases and the short commit the site was built from (`unknown` where the host has no build file); `CHANGELOG.md` and `docs/RELEASING.md` exist; the repository has no tag or release yet (updated 2026-12-23) |
| Accessibility statement | `docs/ACCESSIBILITY.md` (short; known gaps and what was not tested are listed; no conformance claim); linked from the page footer |
| Evidence base | Solved Phenopacket Store cases as a proxy for undiagnosed cases (Model card). The reported accuracy was measured with the case's own paper in the index (inflated by source-publication overlap); figures with it withheld and what was not tested are in `docs/EVALUATION.md`. Expect lower accuracy on undiagnosed cohorts |

A research-use pilot can be decided from README, NOTICE, Model card and Data card. A clinical-workflow decision cannot: there is no
clinical validation and no regulatory pathway statement.

## Known integration gaps

| Need | State |
| --- | --- |
| Paste or import a term list (text, CSV, GA4GH phenopacket) | in the page: identifiers, one term name per line and a pasted Phenopacket (F10, F11). CSV and batch input: not available |
| Batch scoring | not available |
| Printable or downloadable result, link that restores terms | in the page: Download JSON and CSV, print style sheet, opt-in link, Load saved results (F13, F20). Through the API: not available |
| Ontology and annotation release plus index checksum in every result | in the page: a provenance block in the result and its exports (F15). API result: not re-checked in this refresh |
| Flag for unknown or duplicate ids in `query.warnings` | unknown ids only in `query.unresolved`; duplicates silent |
| Single error format | two shapes |
| Pinned container image, published image | not available |
