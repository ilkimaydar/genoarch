# IMP06 patch notes: proposed changes to shared files (NOT applied)

Work package IMP06 adds the case intake page (S19 front end) as new files only. It was not allowed to edit shared files, so everything below is a
proposal for the integration agent. Nothing in this file has been applied to the branch `impl-imp06-2026-12-23`.

New files in this work package (all under the rules of the brief; nothing else was changed):

- `web/intake.html`, `web/css/intake.css`, `web/js/intake.js` (DOM wiring only), `web/js/intake_rules.js` (pure rules), `web/data/case_intake.schema.json`
- `tests/js/intake_rules_check.mjs`, `tests/js/test_intake_rules_js.py`, `tests/core/test_intake_schema.py`, `tests/core/test_web_intake.py`,
  `tests/core/test_intake_contrast.py`, `tests/browser/test_intake_browser.py` (opt-in), `tests/fixtures/intake/` (S19 reference corpus, three golden files)
- this file

## 1. Proposed changes to shared files

The diff in section 1.7 is one block. It applies cleanly to the committed branch (`git apply --check` passed). With it applied to a scratch copy
the four test files `tests/core/test_web_static.py`, `test_build_static.py`, `test_web_intake.py` and `test_intake_contrast.py` pass, `ruff check
scripts` passes, `python scripts/build_static.py` exits 0, `dist/site` and `dist/hf-space` keep the link and `dist/genoarch.html` has no mention of
`intake.html`; in a real Chrome the new nav link opens the intake page and the Method link still routes (hash `#method`, `aria-current` follows).

### 1.1 Link to the page (`web/index.html`)

One line in the main nav, between Analyze and Method. The link has no `data-route`, so `app.js` leaves it alone (it only sets `aria-current` on
links that have one). The intake page already links back to `index.html#analyze` and the other views.

### 1.2 Privacy paragraph (`web/index.html`, Legal view) - NEW COPY, owner and counsel to approve

The intake page's research-use-only notice ends with the A9 sentence "See the Data Handling Statement." No such statement exists in the repository
yet. Until it does, the page points to "Privacy on the Legal page", and the Legal page says nothing about intake. The proposed paragraph says what the
page does, and every sentence in it is checked by a test: nothing is sent (the browser test fails on any request to another origin and checks that
the page's Content Security Policy refuses one), a file is made only on Download, `sessionStorage` is written only on the Save button, and no cookie,
local storage or IndexedDB entry is ever made (`STORAGE_JS` in the browser test). The paragraph does not link to the intake page because the same
text is embedded in the single-file build, where the link would be dead.

### 1.3 Single-file build (`scripts/build_static.py`)

`dist/genoarch.html` embeds `index.html` only; it has no `intake.html` beside it, so the nav link of 1.1 would be dead there. One line removes it
from that build only. It is a no-op while 1.1 is not applied.

### 1.4 CI and Makefile lint

`node --check` for the two new scripts, next to the existing three. `ruff check core api scripts tests` already covers the new test files.

### 1.5 Test dependency

`tests/core/test_intake_schema.py` needs `jsonschema` (tests only; it validates the case file against the Draft 2020-12 schema and compares the page schema
with the S19 reference schema). It uses `pytest.importorskip`, so without the package those tests are skipped, not failed: add `jsonschema>=4` to
`requirements-dev.txt` and to the `dev` extra, or the CI run silently loses 24 tests. The opt-in browser test also needs `playwright` (Python) and
Chrome or Chromium; it is skipped unless `GENOARCH_BROWSER_TESTS=1`, and is not proposed for CI. Two of its tests also need `GENOARCH_AXE_JS`, the path of a
local copy of `axe.min.js` (axe-core, MPL-2.0: it is not in the repository and no test downloads it); without that variable they are skipped.

### 1.6 Documents

- `docs/ADOPTION.md` says "No browser storage calls exist in `web/js`." That stops being true: `web/js/intake.js` writes `sessionStorage` when the person
  presses Save in this browser tab, reads it when they press Restore (and once at load, to know whether to offer that button) and removes the entry with
  Forget. The proposed sentence says so precisely. This is the statement a data-governance officer reads; it must be changed together with shipping
  the page.
- `docs/ARCHITECTURE.md`: three rows for the new files. `docs/DESIGN.md`: one sentence.

### 1.7 The diff

```diff
diff --git a/.github/workflows/ci.yml b/.github/workflows/ci.yml
index 32128ba..1c8036d 100644
--- a/.github/workflows/ci.yml
+++ b/.github/workflows/ci.yml
@@ -31,6 +31,8 @@ jobs:
           node --check web/js/engine.js
           node --check web/js/app.js
           node --check web/js/literature.js
+          node --check web/js/intake_rules.js
+          node --check web/js/intake.js
       - name: Tests (core, API, JS parity on the mini fixture, real-index smoke test)
         run: python -m pytest -q
       - name: Static build is current (committed method card and data unchanged by the build)
diff --git a/Makefile b/Makefile
index 829677b..5fc93ba 100644
--- a/Makefile
+++ b/Makefile
@@ -40,6 +40,8 @@ lint:             ## ruff and node --check, as in CI
 	node --check web/js/engine.js
 	node --check web/js/app.js
 	node --check web/js/literature.js
+	node --check web/js/intake_rules.js
+	node --check web/js/intake.js
 
 check:            ## lint and test, the same gates as CI
 	$(MAKE) lint
diff --git a/docs/ADOPTION.md b/docs/ADOPTION.md
index 3e6a441..6bdae1c 100644
--- a/docs/ADOPTION.md
+++ b/docs/ADOPTION.md
@@ -40,7 +40,7 @@ Estimate: 20 to 40 minutes to a scripted batch, mostly id conversion and result
 | Question | Answer and where to check |
 | --- | --- |
 | Intended use | Research use only, not a medical device: Analyze header, Legal view, footer, README, API `/health` |
-| Where does patient input go | Website and single file: analysis runs in the page. The code requests `data/index.json.gz`, optional method files, and posts to `analyze` only when the optional server engine is selected (`web/js/app.js`). No browser storage calls exist in `web/js`. API deployment: terms reach the server for the request; the Legal view says the application does not store them; a host's own access logs are outside the application |
+| Where does patient input go | Website and single file: analysis runs in the page. The code requests `data/index.json.gz`, optional method files, and posts to `analyze` only when the optional server engine is selected (`web/js/app.js`). Browser storage: only `web/js/intake.js` uses it, and only `sessionStorage`: written when the person presses Save in this browser tab, read when they press Restore (the page also checks at load whether a saved case exists, to offer that button), removed by Forget; the analysis page (`app.js`) makes no storage call. API deployment: terms reach the server for the request; the Legal view says the application does not store them; a host's own access logs are outside the application |
 | Third-party requests | None in the page: no external `src` or stylesheet URL; typefaces are in `web/fonts` |
 | Licences and sources | NOTICE lists six components with terms as read on 2026-11-29. Terms of OMIM, the second disease source and DECIPHER are marked not verified there |
 | Support | Issue tracker of the repository (no SECURITY or SUPPORT file) |
diff --git a/docs/ARCHITECTURE.md b/docs/ARCHITECTURE.md
index 5ba9c7f..0c37a23 100644
--- a/docs/ARCHITECTURE.md
+++ b/docs/ARCHITECTURE.md
@@ -15,6 +15,9 @@
 | `api/genoarch_api/` | FastAPI app and Pydantic models; mounts `web/` at `/` |
 | `web/js/engine.js` | JavaScript port of `engine.py` (browser and Node) |
 | `web/js/app.js`, `web/index.html`, `web/css/app.css` | Static web app (Analyze, Method, Literature, About, Legal); interface rules in `docs/DESIGN.md` |
+| `web/intake.html`, `web/js/intake.js`, `web/css/intake.css` | Case intake page (S19 front end): coded form, completeness check, case file download and load; the script only wires the DOM |
+| `web/js/intake_rules.js` | Pure rules of the intake page: S19 schema check and completeness triage, identifier check, form validation, case file read and write (UMD, tested under Node against the S19 reference) |
+| `web/data/case_intake.schema.json` | JSON Schema (Draft 2020-12) of the case file the intake page writes; kept in step by hand with `intake_rules.js` and `packages/genoarch_schema` |
 | `web/js/literature.js` | Pure helpers of the Literature page: link builder, filter, stable sort, CSV and RIS text (no DOM, tested under Node) |
 | `web/data/literature.json` | Literature records and counts, built by `scripts/build_literature_json.py`; `docs/LITERATURE.md` is generated from it |
 | `web/fonts/` | IBM Plex Sans and Mono (latin woff2) and their SIL Open Font License text, served from the same origin |
diff --git a/docs/DESIGN.md b/docs/DESIGN.md
index c429146..a224cd8 100644
--- a/docs/DESIGN.md
+++ b/docs/DESIGN.md
@@ -2,7 +2,7 @@
 
 The interface is a tool page, not a product page: the analysis workspace is the home route and nothing sits between
 the visitor and it. This file records the rules that `web/css/app.css`, `web/index.html` and `web/js/app.js` follow,
-so that later changes stay consistent.
+so that later changes stay consistent. The case intake page (`web/intake.html`, `web/css/intake.css`) builds on the same tokens and rules.
 
 ## Principles
 
diff --git a/pyproject.toml b/pyproject.toml
index 12b57f2..d7ce5ce 100644
--- a/pyproject.toml
+++ b/pyproject.toml
@@ -25,7 +25,7 @@ Issues = "https://github.com/ilkimaydar/genoarch/issues"
 
 [project.optional-dependencies]
 api = ["fastapi>=0.110", "uvicorn>=0.27", "pydantic>=2.5"]
-dev = ["pytest>=8", "httpx>=0.27", "ruff>=0.4"]
+dev = ["pytest>=8", "httpx>=0.27", "jsonschema>=4", "ruff>=0.4"]
 
 [tool.setuptools.packages.find]
 where = ["core", "api"]
diff --git a/requirements-dev.txt b/requirements-dev.txt
index 011d8ac..2ae6741 100644
--- a/requirements-dev.txt
+++ b/requirements-dev.txt
@@ -1,4 +1,5 @@
 -r requirements.txt
 pytest>=8
 httpx>=0.27
+jsonschema>=4
 ruff>=0.4
diff --git a/scripts/build_static.py b/scripts/build_static.py
index e3be7cc..c29d9bc 100644
--- a/scripts/build_static.py
+++ b/scripts/build_static.py
@@ -120,6 +120,7 @@ def main() -> int:
     (hf / "README.md").write_text(HF_README.format(hpo=kb.meta.get("ontology_version")))
 
     html = (web / "index.html").read_text()
+    html = html.replace('      <a href="intake.html">Case intake</a>\n', "")  # the single file has no intake.html beside it
     css, n_fonts = embed_fonts((web / "css" / "app.css").read_text(), web / "fonts")
     eng_js = (web / "js" / "engine.js").read_text().replace("</script", "<\\/script")
     app_js = (web / "js" / "app.js").read_text().replace("</script", "<\\/script")
diff --git a/web/index.html b/web/index.html
index 6bdb7f6..fa9104a 100644
--- a/web/index.html
+++ b/web/index.html
@@ -16,6 +16,7 @@
     <a class="brand" href="#analyze">Genoarch</a>
     <nav class="nav" aria-label="Main">
       <a href="#analyze" data-route="analyze">Analyze</a>
+      <a href="intake.html">Case intake</a>
       <a href="#method" data-route="method">Method</a>
       <a href="#literature" data-route="literature">Literature</a>
       <a href="#about" data-route="about">About</a>
@@ -216,6 +217,7 @@
     <p>The software is provided under the MIT license, “as is”, without warranty of any kind.</p>
     <h2>Privacy</h2>
     <p>In this page the analysis runs entirely in your browser: the phenotype terms you enter are not sent anywhere. The page loads no third-party resources and uses locally hosted typefaces. When the optional server mode is used, terms are sent to the Genoarch API for the request only and are not stored by the application.</p>
+    <p>The case intake page of the website also runs entirely in your browser: what you enter is not sent anywhere. It makes a case file only when you choose Download, and keeps a case in the open browser tab only when you choose Save in this browser tab; closing the tab removes it. It sets no cookies and uses no other browser storage. Enter coded information only: never names, dates of birth, record numbers or contact details.</p>
     <h2>Data sources</h2>
     <p>This product uses the Human Phenotype Ontology (<a href="https://hpo.jax.org">hpo.jax.org</a>). The release versions in use are shown in the page footer and on the Method page. Term labels, synonyms and is_a links are copied unchanged for the Phenotypic abnormality subtree only (19,178 of 19,894 current terms); the Data card lists every change. See the <a href="https://human-phenotype-ontology.github.io/license.html">HPO license terms</a>.</p>
     <ul>
```

## 2. Observations that need a decision but are not in the diff

1. `.btn.neutral` in `web/css/app.css` has a `--rule-strong` border (1.88:1 against white; WCAG 1.4.11 asks 3:1 for a boundary that identifies a control).
   The analysis page uses that class (for example Reset). `web/css/intake.css` overrides it on the intake page only. Proposal for `app.css`:
   `.btn.neutral { color: var(--ink-2); border-color: var(--ink-3); }` (4.86:1 on white).
2. The shared main nav links are 40 px high below 860 px width (the intake page's own controls are 44 px; every target is at least 24 px, which is the
   WCAG 2.2 AA minimum). The footer links are 24 px high on this page because `intake.css` sets `min-height: 24px`; on the analysis page they are not
   measured here.
3. `web/sitemap.xml` lists only the home page. Adding `intake.html` is not proposed until the page is wired to F1 and the next stages: it would invite
   search engines to a form that cannot yet start an analysis.
4. `web/intake.html` carries a strict Content Security Policy as a `<meta>` element (`default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self';
   img-src data:; connect-src 'self'; base-uri 'none'; form-action 'none'`). `index.html` has none. The same policy cannot be added to `index.html` because the
   single-file build inlines its CSS and scripts. A header-level policy for the API server is a deployment choice and was not touched.
5. A9 Appendix A is draft copy that "requires review and adaptation by a qualified attorney before publication". The page shows it word for word with
   "Genoarch" for `[PLATFORM]`, and adds one line that points to the Legal page. The Legal page's own research-use-only text is shorter and differs; the owner
   decides whether to bring them into line.
6. The case file carries `research_use_only` as the one-sentence statement that `web/js/engine.js` already uses (checked equal by a test), not the full A9
   banner. A9 says the banner goes "at the head of every exported result"; whether a case file counts as an exported result is for the owner.
7. The three checkboxes in section 8 are a confirmation on this page that gates Download and Save. They are not an F1 or SF1 attestation record: nothing is
   written to F1, no `attestations[]` entry is made, and the page never prefilled, stores or reloads them (tests check each). Their wording is new copy and
   falls under OWNER DECISION D-SF1-5 (who attests, wording reviewed by the research office and counsel).
8. The data-use record status (`f1_gate`) is a choice the person makes on the page (default Not known). The page cannot read F1. A file with `f1_gate: OPEN`
   proves nothing; the integration step must read the real F1 record and ignore this field.
9. The case file is not in the shape of IMP01's canonical models (`packages/genoarch_schema`, built in parallel; this note comes from a read-only look at
   its working copy on 2026-12-23, not from a merged tree). The page writes the S19 reference shape, which the brief names: `case_spec` with
   `schema_version` "1.0" and eight keys (`present_phenotypes`, `absent_phenotypes`, `onset_hpo`, `sex`, `inheritance`, `variants` as strings, `assembly`), and
   `case_intake` with twelve keys, among them `f1_case_ref`, `prior_tests_status` and `prior_tests`. IMP01's `CaseSpec` has `schema_version` "2.0", requires
   `case_id`, `created_year` and `requested_stages`, uses `phenotype_terms` (objects with `hpo_id` and `status`), `inheritance_models` (a list) and `variants`
   (objects), and holds `f1_case_ref`, `prior_tests_status` and `prior_tests`, which its `CaseIntake` does not. A scratch run that is not a committed test
   (it needs the other agent's folder): IMP01's `triage_raw` returned HOLD with HOLD_SCHEMA for all 177 corpus cases; with those three keys taken out, the
   intake block of every one of the 117 corpus cases that S19 accepts validated against IMP01's `CaseIntake` (`schema_version` "1.0" on both). So the intake
   half agrees except for where three keys live, and the spec half needs a conversion or a change on one side. Values were not compared, only field names and
   whether validation passes. Which shape is canonical is for the owner and the integration agent. The rules in `intake_rules.js` and the models are kept in
   step by hand; after any change on either side, run the 177 cases again (`tests/js/test_intake_rules_js.py` does this for the JavaScript side).

## 3. New user-facing copy for owner approval

All of it is new wording unless it is listed in C1. The text is extracted from the source at the commit of this branch; wording changes later should be
made in the source files named in each part. Where a message has an SI1 register id it is word for word and is marked.

### C1. Word for word from approved sources (no new wording)

| Text | Source | Where it appears |
| --- | --- | --- |
| "RESEARCH USE ONLY - NOT FOR CLINICAL USE" (with the em dash of the source) and the four paragraphs below it, "Genoarch" for [PLATFORM] | A9 Appendix A, Research-Use-Only notice (draft copy, attorney review required by A9) | first section of the page, above the form |
| "Analysis is paused because this case's data-use record (step F1) is not marked open. Nothing was run. Complete or open the record in F1, then submit the intake again." | SI1-M095 (HOLD_F1_GATE) | completeness panel when the verdict is Hold for that reason |
| "There is nothing to analyse yet: the case has no phenotype terms and no variants. Add at least one coded phenotype term or one variant, then submit again." | SI1-M096 (HOLD_NOTHING_TO_ANALYSE) | completeness panel, same |
| "The intake was rejected because some fields are not allowed or not coded. Only the field paths are listed, not their values. Replace them with coded choices and submit again." | SI1-M097 (HOLD_SCHEMA) | completeness panel; also the second sentence of the refusal of a case file that does not match the schema |
| "A genome or variant list can point to you or your relatives even without a name; removing identifiers cannot fully prevent that. This case stays on this device unless you choose otherwise." | SI1-M128 (GENOME_WARNING) | note at the start of section 3, Variants |
| "This needs your attestation in this session." | SI1-M110 | the item of the error summary when only the three statements are missing |
| "Nothing was sent off your device." | SI1-M017 (fixed tail of S02 and SF3 messages) | end of the Downloaded and Saved messages |
| "The HPO index could not be loaded. Check the network connection and reload the page." | SI1-M005 | index request fails |
| "The HPO index could not be loaded (HTTP {status})." | SI1-M006 | index request returns an error status |
| "The HPO index could not be read, so the file may be incomplete or damaged. Reload the page." | SI1-M007 without its tail "Detail: {detail}" (UX01 F34 flags the raw browser text) | index file fails to decode |
| Verdict names Ready, Ready with limits, Hold; severity names Blocking, Limiting, Advisory; the request codes such as ASK_F1_GATE | S19 section 5 (the words are plain-language forms of READY, READY_WITH_LIMITS, HOLD) | completeness panel |

Tests pin these: `tests/core/test_web_intake.py::test_fixed_copy_from_the_message_register_is_verbatim` and
`::test_research_use_only_notice_is_the_a9_text_with_the_product_name`, and `tests/js/test_intake_rules_js.py` for the S19 messages.

### C2. New copy in `web/intake.html` (visible text and accessible names, in page order)

Text of elements that contain other elements is not repeated: each line is the text an element holds directly or, for inline markup, its own run. The research-use-only notice, the shared header and the shared footer are excluded (see C1).

```text
title: Case intake | Genoarch
meta#description: Enter the coded details of one case in your browser, see what is still missing before an analysis, and save the case as a file on your device. Research use only.
a: Skip to content
h1#intake-title: Case intake
p: Enter the coded details of one case, see what is still missing before an analysis, and save the case as a file on your device. Everything stays in this browser tab unless you download or save it.
p#data-line: Loading the HPO index…
p: This page needs JavaScript: the form and the completeness check run in your browser. Nothing is sent anywhere.
a: Start
a: 1 Case
a: 2 Phenotypes
a: 3 Variants
a: 4 Earlier tests
a: 5 Earlier variants
a: 6 Family
a: 7 Samples and ancestry
a: 8 Save the case
a: Completeness check
a: Go to the completeness check
h2#error-summary-title: There is a problem
p#error-summary-intro: Fix these, then try again:
button#confirm-yes: Replace
button#confirm-no: Keep what I have
h2#h-start: Start
p: Begin with the empty form, load a case file you saved earlier, or open a synthetic example. Examples hold invented values and are labelled as synthetic.
label: Load a case file (JSON)
p#h-load-file: Only files made by this page, or the two coded objects of the intake contract, are read. Free text is refused. Nothing is uploaded.
p#examples-label: Synthetic examples
p#restore-label: Saved in this browser tab
button#btn-restore: Restore the saved case
button#btn-forget: Forget the saved case
button#btn-clear: Clear the form
h2#h-case: 1. Case
label: Case reference
p#h-f-case-ref: Use a made-up code. Do not use a name, a date of birth, a record number, an email address or a telephone number. Use 8 to 64 letters, digits, hyphens or underscores, with at least two digits.
button#btn-make-ref: Make a random reference
label: Data-use record (step F1) status
p#h-f-f1-gate: This page cannot read the case's data-use record. Choose what the record says. What you choose here is not checked: the analysis reads the record itself.
label: Intake year
p#h-f-intake-year: The year you are entering this case, with four digits. It is filled in from this device's clock; change it if it is wrong.
label: Sex
label: Inheritance pattern
p#h-f-inheritance: The pattern you know or suspect, if any.
h2#h-pheno: 2. Phenotypes
button#btn-retry-index: Try again
p: Phenotypes are entered as terms of the Human Phenotype Ontology (HPO), chosen from the search, so that no free text is needed.
label: Add a phenotype that is present
p#h-f-present: Type a name or an HPO id such as HP:0001250, then choose a suggestion. Up to 60 terms.
summary: Paste HPO ids for present phenotypes
label: HPO ids separated by spaces, commas or new lines
button#present-paste-add: Add the ids as present
h3#h-present-list: Present phenotypes
p#present-empty: No present phenotypes yet.
label: Add a phenotype that was looked for and is absent
p#h-f-absent: Only phenotypes that were checked and not found. Up to 60 terms.
summary: Paste HPO ids for absent phenotypes
button#absent-paste-add: Add the ids as absent
h3#h-absent-list: Absent phenotypes
p#absent-empty: No absent phenotypes yet.
label: Age of onset
p#h-f-onset-hpo: When the first signs began, as an HPO onset class.
label: How the phenotype list was made
label: Year the list was last reviewed
p#h-f-review-year: Four digits. Leave empty if not known.
h2#h-variants: 3. Variants of this case
p: A genome or variant list can point to you or your relatives even without a name; removing identifiers cannot fully prevent that. This case stays on this device unless you choose otherwise.
label: Add a variant (genomic change)
button#btn-add-variant: Add variant
p#h-f-variants: For example chr1:g.100000001A>G: chromosome, position, reference base and new base. Up to 25 variants.
p#variants-empty: No variants yet.
label: Genome build of the variants
p#h-f-assembly: Needed when variants are listed, so that they can be placed on the genome.
h2#h-tests: 4. Earlier genetic tests
label: Were earlier genetic tests done?
p#h-f-prior-tests-status: If tests were done, add one entry for each, even if it found nothing.
button#f-add-test: Add a test
h2#h-prior: 5. Variants reported by earlier tests
label: Did the earlier tests report any variants?
p#h-f-prior-variants-status: Include variants of uncertain significance. Each one belongs to a test from section 4.
button#f-add-prior-variant: Add a reported variant
p#h-add-prior-variant: Add the test that reported the variant first.
h2#h-family: 6. Family
label: Parents available
p#h-f-parents-available: Which parents can be asked or sampled.
label: Affected relatives
legend: Parents related by blood
label: Pedigree
h2#h-samples: 7. Samples and ancestry
p: Which samples exist or can be taken. This tells the analysis which follow-up tests are possible.
legend: DNA from the person
legend: RNA or tissue from the person
legend: DNA from a parent
legend: DNA from an affected relative
legend: A new sample can be taken
label: Ancestry status
p#h-f-ancestry-status: Only whether ancestry was declared. The ancestry itself is not entered here.
h2#h-save: 8. Save the case
legend: Confirm each statement yourself
p#h-attest: You confirm these again every time. They are not saved in the file and nothing fills them in for you.
label: I have not entered a name, date of birth, record number, contact detail or any other information that identifies a person.
label: I am authorised to enter this information, and it contains no protected health information that I may not disclose to a third party.
label: I understand that this is for research use only and that no output may be used to make a decision about any patient.
button#btn-download: Download the case file
button#btn-save: Save in this browser tab
p#save-hint: Complete the steps above first.
p: The file holds only the coded fields on this page, the HPO release used, and a research-use-only statement. Saving in this browser tab keeps the case until you close the tab. A Hold verdict does not stop you saving.
h2#triage-title: Completeness check
p: Shows what is present and what is missing before an analysis, and why each item matters. It updates as you type. Ready means complete, not correct.
nav [aria-label]: On this page
ul#present-results [aria-label]: Suggested phenotypes to add as present
ul#absent-results [aria-label]: Suggested phenotypes to add as absent
ul#variants-list [aria-label]: Variants of this case
```

### C3. New copy in `web/js/intake_rules.js` (labels, hints and messages kept in tables)

The three HOLD messages (`MESSAGES`) are SI1-M095, M096 and M097 word for word and are listed in C1, not here. Everything below is new wording.

**Verdict, status and severity words**

```text
VERDICT_TEXT.READY: Ready
VERDICT_TEXT.READY_WITH_LIMITS: Ready with limits
VERDICT_TEXT.HOLD: Hold
VERDICT_NOTE.READY: Nothing blocking or limiting is missing. Ready means complete, not correct.
VERDICT_NOTE.READY_WITH_LIMITS: Analysis can start, with the limits listed below. Ready means complete, not correct.
VERDICT_NOTE.HOLD: Analysis cannot start yet.
STATUS_TEXT.PRESENT: Present
STATUS_TEXT.MISSING: Missing
STATUS_TEXT.NOT_APPLICABLE: Not applicable
STATUS_TEXT.ATTESTED_UNVERIFIED: Self-reported, not verified
SEVERITY_TEXT.BLOCKING: Blocking
SEVERITY_TEXT.LIMITING: Limiting
SEVERITY_TEXT.ADVISORY: Advisory
FLAG_TEXT.REPORTED_AT_OR_BEFORE_ACMG_2015: Reported in 2015 or earlier
FLAG_TEXT.SINGLE_HET_IN_RECESSIVE_GENE: One heterozygous variant in a recessive gene
FLAG_TEXT.LAB_PHENOTYPE_MISFIT: The laboratory said it does not fit the phenotype
RERUN_TEXT.ELAPSED_OVER_1Y: More than one year since the report
RERUN_TEXT.ELAPSED_POSSIBLY_OVER_1Y: Possibly more than one year since the report
RERUN_TEXT.PHENOTYPE_UPDATED_SINCE_TEST: Phenotype updated since the test
RERUN_TEXT.VARIANTS_REPORTED: Variants were reported
ELAPSED_TEXT.SAME_YEAR: Same year
ELAPSED_TEXT.POSSIBLY_GT_1Y: Possibly over a year
ELAPSED_TEXT.GT_1Y: Over a year
ELAPSED_TEXT.UNKNOWN: Not known
```

**Identifier, gene and variant messages (`MSG`)**

```text
MSG.ref.REQUIRED: Enter a reference for this case, or use the button to make a random one.
MSG.ref.EMAIL_OR_WEB: This looks like an email address or a web address. Use a random reference instead.
MSG.ref.PHONE: This looks like a telephone number or another personal number. Use a random reference instead.
MSG.ref.RECORD_ID: This looks like a record number or a government identifier. Use a random reference instead.
MSG.ref.DATE: This looks like a date, such as a date of birth. Use a random reference instead.
MSG.ref.NAME: This looks like a name. Use a random reference instead.
MSG.ref.CHARS: Use only letters, digits, hyphen and underscore, with no spaces.
MSG.ref.LENGTH: Use 8 to 64 characters.
MSG.ref.DIGITS: Include at least two digits, so that the reference cannot be only a name.
MSG.gene.FORMAT: Use a gene symbol made of letters, digits and hyphens, up to 15 characters, such as AMT.
MSG.gene.NOT_SYMBOL: This is not in the gene list of this index and is not written like a gene symbol. Gene symbols are usually capital letters and digits.
MSG.gene.NOT_IN_INDEX: This is not in the gene list of this index. Check the spelling.
MSG.gene.UNCHECKED: The gene list is not loaded, so the symbol was checked for format only.
MSG.hgvs_g: Use a single genomic change such as chr1:g.100000001A>G (chromosome, position, reference base, new base).
MSG.hgvs_c: Use a coding change with its transcript, such as NM_000481.4:c.1234A>T.
```

**Completeness items (`RULE_TEXT`, label and reason; the form field each one points at is in the source)**

```text
R01: Data-use record (F1) is open | Nothing is analysed until the data-use record is open.
R02: At least one phenotype term or variant | With no phenotype terms and no variants there is nothing to analyse.
R03: Phenotype terms | Without phenotype terms, ranking by phenotype cannot run.
R04: At least 3 phenotype terms | With fewer than 3 terms, ranking by phenotype is weakly constrained.
R05: Age of onset | Without onset, filters and priors that use onset are skipped.
R06: Recent phenotype review | Without a recent review date, re-phenotyping is not suggested.
R07: Whether earlier genetic tests were done | Without this, earlier negative results cannot be read and tests may be repeated.
R08: Report year | Without the year, the time since the test cannot be worked out, so a rerun cannot be suggested.
R09: Genome build | Without the build, the coordinates of reported findings are ambiguous.
R10: Coverage information | Without coverage information, a negative result cannot be read as ruling a gene out.
R11: Raw data held | Without raw data, only a reanalysis of the report is possible.
R12: Variants reported by earlier tests | Without the reported variants, uncertain variants cannot be looked at again.
R13: Origin and zygosity | Without origin and zygosity, the variant cannot be used in inheritance filtering.
R14: Which parents are available | Without this, de novo and segregation checks are skipped.
R15: Family history and relatedness of the parents | Without this, the inheritance prior stays uninformative.
R16: Structured pedigree | Without a structured pedigree, segregation analysis is not available.
R17: Which samples are available | Without this, follow-up assays cannot be judged feasible.
R18: Ancestry status | Without a declared status, the analysis uses its undeclared-ancestry path.
R19: Genome build for the case variants | Without the build, the variants cannot be placed on the genome.
R20: Report or raw data on file | The result is as reported by you and is not verified.
PHENOTYPE_REVIEW_YEAR_UNKNOWN: Year of the last phenotype review | Without a review date, re-phenotyping is not suggested.
PHENOTYPE_REVIEW_OLD: Phenotype list is a year or more old at intake | An old review may miss newer findings, so re-phenotyping is not triggered.
PRIOR_VARIANT_ASSEMBLY_UNKNOWN: Genome build | Without the build, the genomic position of the earlier variant is ambiguous.
```

**Choice labels (`ENUMS`, value = label). The values are the S19 codes; only the labels are new.**

```text
f1_gate: UNKNOWN = Not known; OPEN = Open; CLOSED = Closed
pheno_source: UNKNOWN = Not known; CLINICIAN_CODED = Coded by a clinician; PATIENT_REPORTED = Reported by the patient or family; TEXT_EXTRACTED_REVIEWED = Extracted from text and checked by a person; TEXT_EXTRACTED_UNREVIEWED = Extracted from text, not checked
prior_tests_status: LISTED = Listed below; NONE_DONE = No genetic tests were done; UNKNOWN = Not known
prior_variants_status: LISTED = Listed below; NONE_REPORTED = No variants were reported; UNKNOWN = Not known
method: UNKNOWN = Not known; KARYOTYPE = Karyotype; FISH = FISH (targeted chromosome probe); CMA = Chromosomal microarray (CMA); MLPA_OR_TARGETED_CNV = MLPA or other targeted copy-number test; SANGER_SINGLE_GENE = Sanger sequencing of one gene; TARGETED_PANEL = Gene panel; EXOME = Exome sequencing; GENOME_SHORT_READ = Genome sequencing, short reads; GENOME_LONG_READ = Genome sequencing, long reads; RNA_SEQ = RNA sequencing; MITOCHONDRIAL = Mitochondrial DNA test; REPEAT_EXPANSION = Repeat-expansion test; METHYLATION = Methylation test; BIOCHEMICAL = Biochemical or enzyme test; OTHER = Other test
analysis_scope: UNKNOWN = Not known; EXOME_OR_GENOME_WIDE = All genes read (exome-wide or genome-wide); GENE_PANEL = A gene panel; SINGLE_GENE = One gene; TARGETED_VARIANT = One targeted variant; NOT_APPLICABLE = Not applicable to this test
gene_count: UNKNOWN = Not known; LT_10 = Fewer than 10 genes; 10_TO_99 = 10 to 99 genes; 100_TO_999 = 100 to 999 genes; GE_1000 = 1,000 or more genes; NOT_APPLICABLE = Not applicable
setting: UNKNOWN = Not known; CLINICAL = Clinical laboratory; RESEARCH = Research study; DIRECT_TO_CONSUMER = Direct-to-consumer
result: UNKNOWN = Not known; NEGATIVE = Negative (nothing reported); VUS_ONLY = Only variants of uncertain significance; PARTIAL_FINDING = Partial finding (for example one variant in a recessive gene); INCONCLUSIVE_QC = Inconclusive (quality problem)
genome_build: UNKNOWN = Not known; GRCh37 = GRCh37; GRCh38 = GRCh38; T2T_CHM13 = T2T-CHM13; NOT_APPLICABLE = Not applicable
design: UNKNOWN = Not known; PROBAND_ONLY = Affected person only; TRIO = Trio (affected person and both parents); OTHER_FAMILY = Other family members
reanalysis: UNKNOWN = Not known; NONE_SINCE_REPORT = None since the report; LAB_REANALYSIS = Laboratory reanalysis; RESEARCH_REANALYSIS = Research reanalysis
data_available: REPORT_ON_FILE = Report; VCF = VCF file; GVCF = gVCF file; CRAM_OR_BAM = CRAM or BAM file; FASTQ = FASTQ files; TARGET_BED = Target regions (BED); COVERAGE_TABLE = Coverage table
coverage: UNKNOWN = Not known; PER_GENE_TABLE = Per-gene coverage table; REGION_FILE = Region file; REPORT_STATEMENT = Statement in the report; NONE = None available
reported_class: NOT_PROVIDED = Not provided; PATHOGENIC = Pathogenic; LIKELY_PATHOGENIC = Likely pathogenic; UNCERTAIN_SIGNIFICANCE = Uncertain significance; LIKELY_BENIGN = Likely benign; BENIGN = Benign
zygosity: UNKNOWN = Not known; HET = Heterozygous; HOM = Homozygous; HEMI = Hemizygous
origin: UNKNOWN = Not known; DE_NOVO = De novo (in neither parent); MATERNAL = Inherited from the mother; PATERNAL = Inherited from the father; INHERITED_UNKNOWN_PARENT = Inherited, parent not known; PARENTS_NOT_TESTED = Parents not tested
pv_assembly: UNKNOWN = Not known; GRCh37 = GRCh37; GRCh38 = GRCh38
moi: UNKNOWN = Not known; AD = Autosomal dominant; AR = Autosomal recessive; XLD = X-linked dominant; XLR = X-linked recessive; MT = Mitochondrial
lab_fit: NOT_STATED = Not stated; FIT = Fits; PARTIAL_FIT = Partly fits; MISFIT = Does not fit
parents_available: UNKNOWN = Not known; BOTH = Both parents; MOTHER_ONLY = Mother only; FATHER_ONLY = Father only; NONE = Neither parent
affected_relatives: UNKNOWN = Not known; NONE = None; ONE = One; TWO_OR_MORE = Two or more
tri: YES = Yes; NO = No; UNKNOWN = Not known
pedigree: UNKNOWN = Not known; NONE = No pedigree; DRAWN_ONLY = Drawn only, not structured; STRUCTURED_AVAILABLE = Structured pedigree available
ancestry_status: NOT_DECLARED = Not declared; DECLARED_SELF = Declared by the person or family; DECLARED_FROM_LAB = Declared in a laboratory report; DECLINED = The person declined to say
assembly: None = Not stated; GRCh38 = GRCh38; GRCh37 = GRCh37
inheritance: unknown = Not known; AD = Autosomal dominant; AR = Autosomal recessive; XLD = X-linked dominant; XLR = X-linked recessive; MT = Mitochondrial
sex: unknown = Not known; F = Female; M = Male
```

**Field names used in messages (`FIELD_LABELS`)**

```text
f1_case_ref = Case reference; f1_gate = Data-use record status; intake_year = Intake year; phenotyping = Phenotype source; source = Phenotype source; last_review_year = Year of last phenotype review; prior_tests_status = Earlier tests: status; prior_tests = Earlier tests; prior_variants_status = Earlier variants: status; prior_variants = Earlier variants; ancestry_status = Ancestry status; present_phenotypes = Present phenotypes; absent_phenotypes = Absent phenotypes; variants = Variants of this case; assembly = Genome build; inheritance = Inheritance pattern; sex = Sex; onset_hpo = Age of onset; schema_version = Schema version; family = Family; samples = Samples; method = Method; analysis_scope = What was analysed; gene_count = Number of genes; setting = Setting; report_year = Report year; result = Result; genome_build = Genome build; design = Family design; reanalysis = Reanalysis; data_available = Data held; coverage = Coverage information; test_id = Test; variant_id = Variant id; gene = Gene; hgvs_g = Genomic change; hgvs_c = Coding change; reported_class = Reported class; zygosity = Zygosity; origin = Origin; reported_gene_moi = Inheritance pattern of the gene; lab_phenotype_fit = Laboratory view of the fit; parents_available = Parents available; affected_relatives = Affected relatives; parental_consanguinity = Parents related by blood; pedigree = Pedigree; proband_dna = DNA from the person; proband_rna_or_tissue = RNA or tissue from the person; parent_dna = DNA from a parent; affected_relative_dna = DNA from an affected relative; resampling_possible = A new sample can be taken; file_type = File type; file_version = File version; research_use_only = Research-use-only statement; _label = Label; provenance = File details; tool = Tool name; hpo_ontology_version = HPO release; hpo_annotation_version = HPO annotation release; case_spec = Case specification; case_intake = Case intake record
```

**Examples**

```text
SYNTHETIC_LABEL (also the `_label` of a file made from an example): SYNTHETIC - not real patient data
EXAMPLES.complete.title: Complete example
EXAMPLES.incomplete.title: Incomplete example
EXAMPLES.hold.title: Held example (data-use record not known)
```

### C4. New copy composed in `web/js/intake.js` (strings and sentence fragments, by section of the file)

Sentences that contain a number, an id or a name are built from the fragments listed here; each line shows the pieces in source order, separated by ` | `. The rendered sentences are asserted in `tests/browser/test_intake_browser.py` and shown in the walkthrough of the report. SI1-M110, M017, M005, M006 and M007 are in C1.

```text
[top of the file] This needs your attestation in this session. | Nothing was sent off your device. | The page scripts did not load, so the form is not available. Reload the page.
[state] Case reference | Data-use record status | Intake year | Present phenotypes | Absent phenotypes | Age of onset | Variants of this case | Year of the last phenotype review | Earlier tests | Reported variants | Statements to confirm | Reported variant 
[the HPO index] The HPO index could not be loaded. Check the network connection and reload the page. | The HPO index could not be loaded (HTTP  | The HPO index could not be read, so the file may be incomplete or damaged. Reload the page. | Loading the HPO index… | HPO release  | , annotations  |  phenotype terms. The search runs in your browser. | Genoarch engine  | , HPO  | The HPO index is not loaded, so phenotype terms cannot be searched or checked. |  was replaced by its current id 
[building the static controls] Not known | Kept as loaded (
[term lists (present and absent phenotypes)] This is the top of the phenotype tree and says almost nothing. Add a more specific term. | Not in this HPO release. | Not a phenotype term | Unnamed term | Name not loaded | Note:  | Move to  | Remove:  | Added  |  terms |  to the  |  list. |  was replaced by its current id  | Already listed:  | Already in the  |  list, so not added:  | . Use Move to change a term from one list to the other. | Not phenotype terms:  | Not in this HPO release:  | Not valid HPO ids:  |  not added because the list holds at most  |  terms. |  other  | word was | words were |  ignored: free text is not read. | That looks like JSON, not a list of HPO ids. Use Load a case file to read a file. | Enter at least one HPO id. | That is too long to be a list of HPO ids (over  |  characters). | Nothing was added. | , matched “ |  diseases | No HPO term matches that text. Try another word, a synonym or an HPO id. | No suggestions. |  suggestion |  suggestions | . Use the up and down arrow keys, then Enter to add. | , to the 
[variants of this case] Remove:  | Enter a genomic change first. | That variant is already listed. | At most  |  variants. | Added the variant.  |  listed.
[field builders for the repeated cards] method not known | Data you hold from this test | What was analysed | Number of genes | Report year | Four digits. Leave empty if not known. | Genome build | Who was tested | Reanalysis since the report | Coverage information | Whether per-gene or region coverage is available, so that a negative result can be read. | Remove this test:  | Remove this test |  Reported variants  |  belong to this test. Remove or change them first. | Reported variant  | Reported by test | The earlier test that reported this variant. | Gene symbol | For example AMT. Give at least one of gene, genomic change or coding change. | Genomic change | For example chr1:g.100000001A>G. | Coding change | With its transcript, for example NM_000481.4:c.1234A>T. | Genome build of the genomic change | Class reported by the laboratory | Inheritance pattern of the gene | Laboratory view of the fit with the phenotype | Remove this reported variant:  | Remove this reported variant | Add the test that reported the variant first. | At most  |  reported variants. | Each reported variant belongs to one of the tests above.
[changing the state] . The values are invented. Changing any field removes this label. | Remove the listed tests first, or choose Listed below. | Add the test that reported the variant first. | Remove the listed variants first, or choose Listed below.
[messages next to the fields] Error:  | Note: 
[the completeness panel] Go to the field:  | Go to the field |  Request:  | Not known | Report or raw data held | Earlier tests | Report year | Time since the report | Reasons to look again | Not given | Reported variants | Reported class | Points to look at | Priority to review | Fields to fix: | Checked  |  items:  |  present,  |  blocking,  |  limiting and  |  advisory missing,  |  not applicable. | Missing:  | Present ( | Rule set  | . These are settings, not evidence-based values: at least  |  phenotype terms, a phenotype review within  |  year of intake, and a flag for tests reported in  |  or earlier. The check does not read your data against any patient record. | Completeness check:  |  advisory items missing.
[saving: blockers, error summary, download, session storage] Phenotypes: The HPO index is not loaded, so the terms cannot be checked.  | Wait for it to load. | Use Try again. |  Fields:  | Ready. Download makes the file. Saving keeps the case in this browser tab only. | Not ready yet:  |  problem to fix |  problems to fix | the three statements to confirm | . Select a button to see the list. | Downloaded  | This browser did not allow saving in the tab. Use Download instead.  | Saved in this browser tab. It is removed when you close the tab. 
[replacing the whole form: load, examples, restore, clear] Replace what is in the form? The current entries are lost unless you downloaded or saved them. | This file is too large to be a case file, so it was not loaded. | This file is too large to be a case file. | This file could not be read, so it was not loaded. | This file is not JSON, so it was not loaded. | This file is not text, so it was not loaded. | This file is JSON but not a case file, so it was not loaded. | This file was not loaded. |  Fields:  | Loaded the case file:  |  present and  |  absent phenotypes,  |  variants,  |  earlier tests. The statements in section 8 are not part of a file: confirm them again before you save. | Replace with the file | The saved case could not be read, so it was not restored. | The saved case could not be read. | Restored the case saved in this browser tab. The statements in section 8 are not saved: confirm them again before you save. | Replace with the saved case | The saved case was removed from this browser tab.
[render everything, then wire the events] This browser cannot make a random reference. Type one instead. | A random case reference was entered. | The form is already empty. | The form was cleared. | Clear the form? The current entries are lost unless you downloaded or saved them. | Clear the form | Loaded the synthetic  | . Every value is invented. The statements in section 8 start unconfirmed. | Replace with the example | At most  |  earlier tests. | Added test  | Add the test that reported the variant first. |  reported variants. | Added reported variant  |  is already in the  |  list. | Moved  |  to the  | Removed  |  from the  | Removed the variant. | Reported variants  |  belong to this test. Remove or change them first. | Removed test  | Removed reported variant 
```

### C5. Items in the copy that carry a claim and should be read first

1. The three statements in section 8 (D-SF1-5): "I have not entered a name, date of birth, record number, contact detail or any other information that
   identifies a person." / "I am authorised to enter this information, and it contains no protected health information that I may not disclose to a
   third party." / "I understand that this is for research use only and that no output may be used to make a decision about any patient."
2. The three example labels and the synthetic note ("SYNTHETIC - not real patient data. The values are invented. Changing any field removes this label.").
3. The identifier messages (`MSG.ref.*`): they say "This looks like a name", "... a date", "... a telephone number". The check is a heuristic guard
   against careless entry (shapes of emails, phone and record numbers, dates, a short list of common given names and surnames), not a guarantee; the
   statements in section 8 carry the real protection. No message repeats what was typed.
4. The explanation under the F1 status ("What you choose here is not checked: the analysis reads the record itself.").
5. The rule-set note at the foot of the completeness panel ("These are settings, not evidence-based values ... The check does not read your data against any
   patient record."), which restates S19's own status of the thresholds (`calibration NOT_CALIBRATED_V0`, owner decision D-S19-6).
6. Labels for Sex and Inheritance pattern. The S19 notes I read do not define the meaning of these two fields (they come from the A10 CaseSpec subset), so
   the labels are plain and neutral and need a check by whoever owns A10.
