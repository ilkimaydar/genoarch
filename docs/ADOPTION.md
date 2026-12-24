# Adoption notes

Facts below were checked against commit `8da7b0a` on 2026-11-30 by reading the files named in each row and by calling the API
in-process with FastAPI's test client. Minutes are estimates, not timed sessions. Nothing here states that the tool is suitable
for clinical use: it is research use only (README, Legal view).

## Who this page is for

| Adopter | Typical use | Fits |
| --- | --- | --- |
| Clinician-scientist in an undiagnosed disease program | enter one patient's HPO terms, read the ranking, note the result | website or single-file build |
| Laboratory bioinformatician | score many patients, keep machine-readable output | Docker image, local Python |
| Program coordinator or data-governance officer | decide whether the tool may be used for research | NOTICE, Legal view, this page |

## Journey 1: clinician-scientist (website)

1. Open the website. The first screen states the purpose and research use only.
2. Add each phenotype: type text, press Enter on a suggestion (2 actions per term; one term per query). Three fixed example sets are offered.
3. The ranking updates 180 ms after each change; there is no run button.
4. Read genes, diseases, open-world flag, entropy and margin, next phenotypes and evidence. Definitions are on the Method view.
5. Keep the result: the only export is "Copy results as JSON" to the clipboard. There is no print layout, no download and no link that restores the terms; reloading the page clears them.

Six terms take about 14 actions. Estimate: 3 to 5 minutes including reading. A pasted list of HPO ids or labels is not parsed (the
Python search returns no hit for a comma-separated list; the browser search was not tested).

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
| Where does patient input go | Website and single file: analysis runs in the page. The code requests `data/index.json.gz`, optional method files, and posts to `analyze` only when the optional server engine is selected (`web/js/app.js`). Browser storage: only `web/js/intake.js` uses it, and only `sessionStorage`: written when the person presses Save in this browser tab, read when they press Restore (the page also checks at load whether a saved case exists, to offer that button), removed by Forget; the analysis page (`app.js`) makes no storage call. API deployment: terms reach the server for the request; the Legal view says the application does not store them; a host's own access logs are outside the application |
| Third-party requests | None in the page: no external `src` or stylesheet URL; typefaces are in `web/fonts` |
| Licences and sources | NOTICE lists six components with terms as read on 2026-11-29. Terms of OMIM, the second disease source and DECIPHER are marked not verified there |
| Support | Issue tracker of the repository; `SECURITY.md` (its private reporting route is a placeholder until the owner enables it) and `CONTRIBUTING.md`; no SUPPORT file (updated 2026-12-23) |
| Versions and change notice | Engine 0.1.0 in the footer with the HPO releases; `CHANGELOG.md` and `docs/RELEASING.md` exist; the repository has no tag or release yet (updated 2026-12-23) |
| Accessibility statement | None |
| Evidence base | Solved Phenopacket Store cases as a proxy for undiagnosed cases (Model card). The reported accuracy was measured with the case's own paper in the index (inflated by source-publication overlap); figures with it withheld and what was not tested are in `docs/EVALUATION.md`. Expect lower accuracy on undiagnosed cohorts |

A research-use pilot can be decided from README, NOTICE, Model card and Data card. A clinical-workflow decision cannot: there is no
clinical validation and no regulatory pathway statement.

## Known integration gaps

| Need | State |
| --- | --- |
| Paste or import a term list (text, CSV, GA4GH phenopacket) | not available |
| Batch scoring | not available |
| Printable or downloadable result, link that restores terms | not available |
| Ontology and annotation release plus index checksum in every result | `engine` only |
| Flag for unknown or duplicate ids in `query.warnings` | unknown ids only in `query.unresolved`; duplicates silent |
| Single error format | two shapes |
| Pinned container image, published image | not available |
