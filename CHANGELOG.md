# Changelog

All notable changes to Genoarch are recorded here. The format follows [Keep a Changelog 1.1.0](https://keepachangelog.com/en/1.1.0/),
and version numbers follow [Semantic Versioning 2.0.0](https://semver.org/spec/v2.0.0.html) as described in
[docs/RELEASING.md](docs/RELEASING.md).

Genoarch is for research use only. A release is a labelled snapshot of the code and data, not a clinical validation, and it says
nothing about what the platform might later do: only part of Step 1 is built (see the status table in [README.md](README.md)).

## [Unreleased]

### Deprecated

- `settings.calibrated` (result file, Python engine result, API `settings` and `GET /health`) is renamed `fitted_values`. Both keys are written, with the
  same value, for one release; then `calibrated` is removed. The strict test shows the confidence runs too high without the case's own paper, so the old name
  claimed more than the evidence keeps (docs/DATA_CARD.md, "Deprecated key").

### Changed

- The structure viewer labels the S10 number "reported probability" and prints "calibrated" only when the loaded file carries a calibration id; otherwise it
  prints "uncalibrated".
- The CellGemma adapter accepts a ChEMBL identifier (drug) or a gene symbol (knockdown, cytokine) and nothing else: no SMILES, no concentration, no
  clinical-treatment kind. It stays inert.
- The table of next terms is named "Terms that would most change the ranking", with one sentence that it is a research hypothesis, not an examination order;
  the scope sentence says the platform will extend to existing-compound and repurposing hypotheses from public data and designs no compounds, discovers no drugs and gives no clinical advice.
- `python -m genoarch_pedigree REQUEST.json --draw` stops with the code `E_ID_SHAPE` (exit 2, no value printed) when a person or parent id looks like a name, a
  date or an identifier, as the summary and `--json` outputs already do; the drawing shows the same safe family id as those outputs. Ids that pass the rule print as before.
- `genoarch_privacy.dump_corpus` refuses a record that `load_corpus` would refuse, before any file is made, and creates a new file readable by its owner only
  (mode 0600); an existing file is overwritten and keeps its mode. The file is still plain text, for local use.

### Fixed

- The Getting started worked example read "could not be computed" on every first visit in a browser that runs the analysis in a
  background worker; it is now computed through the page's backend. A test that runs the page in Chrome (opt-in,
  `tests/browser/test_step1_browser.py`) and a Node test of the worker-shaped state cover it.
- When one data file failed to load, the index download, still running, replaced the failure sentence in the status line with
  its progress sentence.
- Method page: the dated correction notice, why the overlap inflates, that the files behind the strict column are not in this
  repository, and the strict share answered with its interval (0.249, 0.206 to 0.294). The note beside the confidence values and
  the "How to read this" text no longer say calibrated: they say the confidence runs too high without the case's own paper.
- The Legal view says that the terms of the OMIM, Orphanet and DECIPHER sources are not verified for this site; the generated
  Hugging Face Space card no longer carries a licence line over data files.
- The case intake page says that no analysis step reads its saved file yet.

## [0.1.0] - unreleased

Proposed first release. No tag or GitHub release exists yet; the project owner chooses the date and creates the tag (see
docs/RELEASING.md). When the tag is made, replace "unreleased" in the heading above with the date and add the compare links at the
bottom of this file.

### Added

- Step 1 of the roadmap, ranking of candidate diseases and genes from Human Phenotype Ontology (HPO) terms, in two copies of one
  engine: Python (`core/genoarch_core`, numpy only) and JavaScript (`web/js/engine.js`). On the 20 fixed parity patients the two
  produce the same rankings (see "Parity" in the README).
- Model confidence, an open-world (abstain) flag, next-phenotype suggestions and gene-association hypotheses with their evidence.
- A static web app (Analyze, Method, Literature, About, Legal) that runs the analysis in the browser and loads no third-party
  resource; a single-file build; a GitHub Pages workflow; a FastAPI service with OpenAPI documentation; a Docker image; a CI
  workflow.
- A literature library of 619 records (checked 2026-11-30) with a filterable page and `docs/LITERATURE.md`.
- Data, model and evaluation documents: `docs/DATA_CARD.md`, `docs/MODEL_CARD.md`, `docs/EVALUATION.md`, `NOTICE`.
- A roadmap page (`web/roadmap.html`, data in `web/data/roadmap.json`) and a README status table generated from the same data
  (`make roadmap`). The 39 items (6 foundations, 22 steps, 11 layers) are marked built, specified or planned; only Step 1 is
  built, and tests keep the README, the page and the data in agreement and fail if any other item is marked built.
- Release and community files: this change log, `docs/RELEASING.md`, `SECURITY.md` (the private reporting route is a placeholder
  until the owner enables it), `CONTRIBUTING.md`, `CITATION.cff` (author, ORCID iD and DOI are placeholders), issue and pull
  request templates that repeat the research-use-only reminder.
- `docs/ARCHITECTURE-HF.md`, which states what the Hugging Face Space is for: the compute, model and data layer later, not a
  second copy of the website.
- A commit-message check, `scripts/check_commit_message.py`, a sample `commit-msg` hook and `make hooks` to install it. It rejects
  coding-tool session links and ids, co-author or generated-by lines that name an AI coding tool, e-mail addresses, library-proxy
  hosts and tokens, and reports the line and the kind of problem without printing the text. Commits that are already public are
  not rewritten.
- Repository protection already on the public main (2026-12-23): `.github/dependabot.yml` (weekly updates of the GitHub Actions
  with a seven-day cooldown), `.github/workflows/shield.yml` (a reusable scan workflow, pinned by commit, run on push, pull
  request, weekly and by hand), read-only default permissions with separate build and deploy jobs in `pages.yml`, and
  `persist-credentials: false` in the checkouts of `ci.yml` and `pages.yml`.

### Changed

- The README states the whole intended scope and leads with the status table; it no longer reads as a candidate-disease search
  only.
- The Hugging Face workflow (`.github/workflows/hf-space.yml`) can no longer publish the static front-end build. It is manual only
  and stops with an explanation. The Space itself was not changed; rebuilding it needs the owner's action (docs/ARCHITECTURE-HF.md).
- The package, API and Space-template descriptions no longer say "calibrated uncertainty"; they say model confidence, in line with
  the evidence wording below.
- The sitemap lists the roadmap page, and the About page has a Scope section.

### Numbers that moved

- Disease top-1 0.613 and gene top-1 0.658 are labelled as measured with the case's own paper in the index (inflated by
  source-publication overlap). The strict leave-publication-out figures, disease top-1 0.232 (95% CI 0.175-0.284) and gene top-1
  0.305 (0.244-0.360), are shown beside them in the README, the Method page, the Legal page, the Model card and `docs/EVALUATION.md`.
- At the reported temperature the strict posteriors are over-confident (mean top-1 confidence 0.318 against disease top-1 accuracy
  0.232). The strict figures come from an internal analysis that has not been peer reviewed and whose scripts are not in this
  repository.

### Fixed

- The pull request template pointed at a `CONTRIBUTING.md` that did not exist; the file now exists.
- `docs/LITERATURE.md` wrote the parentheses inside two DOIs (records LIB-492 and LIB-199, four links) in web-address form, so real
  DOIs looked mistyped. The generator now writes the address as it is, a TSV that spells the parentheses in that form is read with
  plain ones, and the validator and a test reject the encoded form in any stored DOI. No other character of any DOI changed.

### Known limitations

- Only the ranking part of Step 1 is built. Every other step, foundation and layer is a written specification or a plan.
- The accuracy figures describe solved, published cases (Phenopacket Store 0.1.27), not undiagnosed patients.
- The GitHub Pages workflow deploys on every push to `main` without waiting for the CI workflow.
- The Hugging Face Space holds a static copy of the site from an earlier build and may show older text and figures than this repository.
