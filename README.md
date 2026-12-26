# Genoarch

**Website: [ilkimaydar.github.io/genoarch](https://ilkimaydar.github.io/genoarch/)** · [Roadmap](https://ilkimaydar.github.io/genoarch/roadmap.html) · [Data card](docs/DATA_CARD.md) · [Model card](docs/MODEL_CARD.md) · [Literature](docs/LITERATURE.md) · [Changelog](CHANGELOG.md)

Genoarch is a research-use-only platform that walks a case from a clinical description to a provenance-stamped research dossier.
When finished it is meant to cover the whole computational workflow for undiagnosed and rare disease on the diagnosis side, and to
extend to existing-compound and repurposing hypotheses from public data: retrieving, triaging and planning. It designs no
compounds, discovers no drugs and gives no clinical advice.

**Only part of the first step exists today.** Step 1 ranks candidate diseases and genes from a patient's Human Phenotype Ontology
(HPO) terms, in your browser, with a model confidence, an abstain flag, the terms that would most change the ranking (a research
hypothesis) and gene hypotheses. Everything
else in this README is a written specification or a plan. The repository also holds tested library code for some of those items
(listed under "How the code is organized today"); the website and the API do not use it, and it has not been run on real cases.
The status table below says which is which, item by item.

**Research use only. Genoarch is not a medical device and must not be used for diagnosis, treatment or any clinical decision.**

## Status: what is built, specified and planned

<!-- roadmap:start (generated from web/data/roadmap.json by scripts/build_roadmap_md.py; edit the data file, not this block) -->

Status as of 2026-12-23. 39 items: 1 built, 3 preview built, 28 specified, 7 planned.

Only part of Step 1 exists today in the released site. Three more items have a preview built and tested on a local branch of the repository, which is not deployed; everything else on this page is a written specification or a plan, with no code to run. Release targets are planning labels, not dates or promises.

### Foundations (F1 to F6)

| ID | Name | Status | Release target | Specification | Note |
| --- | --- | --- | --- | --- | --- |
| F1 | Case intake, consent and use limits | Preview built (intake page) | Gate for R1 | SF1 (16 tasks) | A case intake page is built and tested on a local branch with synthetic data; it is not deployed, and no analysis step reads its saved file yet. The rest of the specification is not built. |
| F2 | Data governance and access control | Specified | Gate for R1 | SF2 (18 tasks) | The spec also covers layer L7. |
| F3 | De-identification and privacy risk | Specified | Gate for R1 | SF3 (15 tasks) |  |
| F4 | Standards and interoperability | Specified | Gate for R1 | SF4 (19 tasks) | The spec also covers layer L9 (8 of its 19 tasks). |
| F5 | Reference data and genome-build versioning | Specified | Gate for R1 | SF5 (18 tasks) | The spec also covers the registry rules of layer L2. |
| F6 | Workflow orchestration and reproducibility | Specified | Gate for R1 | SF6 (16 tasks) | The spec also covers layer L5. |

### Steps (1 to 22)

| ID | Name | Phase | Status | Release target | Specification | Note |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | Deep phenotyping and candidate prioritization | Phase A: diagnosis | Built (ranking only) | R1 | S01 (18 tasks) | HPO terms to ranked candidate diseases and genes, with a model confidence, an open-world flag, the terms that would most change the ranking (a research hypothesis) and gene hypotheses, runs in the browser today. Of the four sub-steps in the register only candidate ranking (1c) is built; 1a (clinical text to HPO terms), 1b (phenotype normalisation) and 1d (specificity gate) are specified, not built. |
| 2 | Variant ingestion and quality control | Phase A: diagnosis | Specified | R1 | S02 (17 tasks) |  |
| 3 | Annotation and inheritance filtering | Phase A: diagnosis | Specified | R1 | S03 (18 tasks) |  |
| 4 | Variant pathogenicity assessment | Phase A: diagnosis | Specified | R1 | S04 (15 tasks) |  |
| 5 | Phenotype-genotype reconciliation | Phase A: diagnosis | Specified | R1 | S05 (13 tasks) |  |
| 6 | Mechanism and functional evidence | Phase A: diagnosis | Specified | R1 | S06 (13 tasks) |  |
| 7 | Multi-omics corroboration | Phase A: diagnosis | Specified | R2 | S07 (17 tasks) |  |
| 8 | Unsolved-case routing | Phase A: diagnosis | Specified | R1 | S08 (14 tasks) |  |
| 9 | Target assessment | Phase B: existing-compound and repurposing hypotheses (planning from public data) | Specified | R1 | S09 (14 tasks) |  |
| 10 | Structure and binding site | Phase B: existing-compound and repurposing hypotheses (planning from public data) | Preview built (structure viewer) | R2 | S10 (16 tasks) | A structure viewer page is built and tested on a local branch with fixture data; it is not deployed. The rest of the specification is not built. |
| 11 | Compound and repurposing retrieval | Phase B: existing-compound and repurposing hypotheses (planning from public data) | Specified | R1 | S11 (15 tasks) |  |
| 12 | Virtual screening and affinity estimation | Phase B: existing-compound and repurposing hypotheses (planning from public data) | Specified | R2 | S12 (11 tasks) |  |
| 13 | Perturbation and simulation screens | Phase B: existing-compound and repurposing hypotheses (planning from public data) | Specified | R2 | S13 (16 tasks) |  |
| 14 | Safety and liability screen | Phase B: existing-compound and repurposing hypotheses (planning from public data) | Specified | R1 | S14 (17 tasks) |  |
| 15 | Translation package | Phase B: existing-compound and repurposing hypotheses (planning from public data) | Specified | R1 | S15 (19 tasks) |  |
| 16 | Pedigree construction and segregation analysis | Phase A: diagnosis | Specified | R1 | S16 (17 tasks) |  |
| 17 | Research findings report | Phase A: diagnosis | Specified | R1 | S17 (15 tasks) |  |
| 18 | Genetic-medicine feasibility screen | Phase B: existing-compound and repurposing hypotheses (planning from public data) | Specified | R2 | S18 (14 tasks) |  |
| 19 | Case intake and completeness triage | Phase A: diagnosis | Preview built (intake page triage) | R2 | S19 (17 tasks) | The 17 tasks include one optional task. The completeness triage on the intake page is built and tested on a local branch and is not deployed; the rest of the specification is not built. |
| 20 | Structural variant and copy-number analysis | Phase A: diagnosis | Specified | R2 | S20 (16 tasks) |  |
| 21 | Indication and unmet-need landscape | Phase B: existing-compound and repurposing hypotheses (planning from public data) | Specified | R2 | S21 (14 tasks) |  |
| 22 | Small-population trial-design options | Phase B: existing-compound and repurposing hypotheses (planning from public data) | Specified | Later | S22 (15 tasks) |  |

### Layers (L1 to L11)

| ID | Name | Status | Release target | Specification | Note |
| --- | --- | --- | --- | --- | --- |
| L1 | Confidence calibrated under strict evaluation, and composed abstention (target) | Planned | Not set | none | Roadmap layer with no layer spec of its own. The name states a goal: with the case's own paper withheld (strict leave-publication-out), Step 1's confidence is over-confident (mean top-1 confidence 0.318 against disease top-1 accuracy 0.232; see Evidence and limits in the README). |
| L2 | Dated knowledge and provenance | Planned | Not set | inside SF5 | Only the registry rules are written, inside the F5 spec; no layer spec of its own. |
| L3 | Evidence graph | Planned | Not set | none | Roadmap layer with no layer spec of its own. |
| L4 | Next-evidence recommendation | Planned | Not set | none | Roadmap layer with no layer spec of its own. |
| L5 | Execution, compute brokering and cost control | Planned | Not set | inside SF6 | Written inside the F6 spec; no layer spec of its own. |
| L6 | Identity, accounts and usage metering | Specified | Gate for R1 | SL06 (18 tasks) |  |
| L7 | Audit, security, observability and data lifecycle | Planned | Not set | inside SF2 | Written inside the F2 spec; no layer spec of its own. |
| L8 | Collaboration, sharing and review | Specified | R2 | SL08 (19 tasks) |  |
| L9 | Interoperability and standards | Planned | R2 | inside SF4 | Written inside the F4 spec (8 of its 19 tasks); no layer spec of its own. |
| L10 | Quality assurance and release management | Specified | Gate for R1 | SL10 (15 tasks) |  |
| L11 | Documentation, training cases and accessibility | Specified | R1 | SL11 (18 tasks) |  |

### What the labels mean

* **Built**: Working code is in this repository and runs in the released web app. Only the ranking part of Step 1 is built.
* **Preview built**: Part of this item is built and tested on a local branch of the repository, with synthetic or recorded public data. It is not deployed to the public site and is not part of a release; the written specification still covers the whole item.
* **Specified**: A written specification exists in the project's planning files; the specifications are drafts. There is no code to run.
* **Planned**: On the roadmap with no specification of its own yet. There is no code to run.
* **Gate for R1**: Must be complete before release milestone R1 can be declared.
* **R1**: Targeted for release milestone R1.
* **R2**: Targeted for release milestone R2, after R1.
* **Later**: No release milestone yet.
* **Not set**: The register records no release target for this item itself.

The register also lists sub-steps (for example 1a to 1d under Step 1). One is built: candidate ranking (1c). The others are specified or proposed in the planning files, and their status is not repeated here.

Source: the project's tracker register and specification files, read on 2026-12-23. The specification documents are kept in the project's planning folder and are not part of this repository yet. Task counts are the tasks listed in each specification.

<!-- roadmap:end -->

The same table, with filters by phase and status, is on the [Roadmap page](https://ilkimaydar.github.io/genoarch/roadmap.html)
(`web/roadmap.html`). Both come from `web/data/roadmap.json`; to change a status, edit that file and run `make roadmap`.

## What Genoarch is meant to cover

* **Diagnosis side (Phase A).** From a clinical description to a ranked, evidence-linked answer or to an unsolved-case package:
  phenotype ranking (Step 1), variant ingestion and quality control, annotation and inheritance filtering, pathogenicity,
  phenotype-genotype reconciliation, mechanism and functional evidence, multi-omics, structural variants, pedigrees and
  segregation, unsolved-case routing, case intake triage and a research findings report (Steps 1 to 8, 16, 17, 19 and 20).
* **Existing-compound and repurposing side (Phase B).** From a candidate gene and mechanism to a planning package built from public data:
  target assessment, structure and binding site, compound and repurposing retrieval, virtual screening and affinity estimates,
  perturbation screens, safety and liability screens, a genetic-medicine feasibility screen, the indication and unmet-need
  landscape, options for small-population trial design and a translation package (Steps 9 to 15, 18, 21 and 22). These steps
  retrieve, triage and organize public data into plans. They do not discover drugs, and none of their output is a treatment
  recommendation or clinical advice.
* **Foundations and layers.** Case intake and consent, data governance, de-identification, standards, reference-data versioning and
  workflow reproducibility (F1 to F6), and cross-cutting layers for confidence, provenance, execution, identity, audit,
  collaboration, interoperability, quality assurance and documentation (L1 to L11). They exist so that every result can carry
  the data versions, sources and settings that produced it: the provenance stamp.

## Use Step 1 today

1. Open the [website](https://ilkimaydar.github.io/genoarch/). The analysis page is the home page.
2. Type a phenotype in the search box (a label, a synonym or an id such as `HP:0001166`) and pick a term. Mark each term Present or
   Absent, or start from one of the example cases.
3. Read the results: ranked genes and diseases with a model confidence; the uncertainty summary (top-1 probability, margin, entropy
   and the open-world flag, which says when the phenotypes match known diseases no better than random phenotype sets do);
   the terms that would most change the ranking (a research hypothesis, not an examination order); gene hypotheses; and the evidence behind each disease.
4. Copy the results as JSON if you want to keep them. The settings (disease sources, similarity mode, permutation test size) start
   at the fitted values.

Treat a ranking as a research lead, not a diagnosis. The figures under Evidence and limits describe how often the true disease was
ranked first on solved, published cases, and they are lower when the case's own paper is withheld. The same engine is also
available as a single-file build (`make static`, then open `dist/genoarch.html`) and as an API (`make serve`).

## Where it runs

* **Front end:** the website on GitHub Pages, deployed from `main` by `.github/workflows/pages.yml` on every push. It includes the
  roadmap page. No custom domain is set.
* **Hugging Face:** the Space [ilkimaydar/genoarch](https://huggingface.co/spaces/ilkimaydar/genoarch) holds a static copy of
  the website from an earlier build, so it may show older text and figures than this site. It is not the front end, and this repository
  no longer publishes to it: `.github/workflows/hf-space.yml` is manual only and stops with an explanation. Hugging Face is to
  become the compute, model and data layer ([docs/ARCHITECTURE-HF.md](docs/ARCHITECTURE-HF.md)). Rebuilding the Space needs the
  owner's action on Hugging Face.
* **Offline:** `dist/genoarch.html` from `make static` runs from a file with no network (checked in Chrome 159 only, with every network request refused: `tests/browser/test_offline_single_file.py`).

## What Step 1 does

| Output | How |
| --- | --- |
| Ranked diseases | Resnik best-match average (BMA) between patient terms and HPO disease annotations; asymmetric, symmetric and a blended mode |
| Ranked genes | Gene probability = sum of linked disease probabilities, split across a disease's genes |
| Model confidence | Softmax over diseases with a temperature fitted on a disease-disjoint calibration slice of Phenopacket Store; over-confident when the case's own paper is withheld from the evidence (see Evidence and limits) |
| Uncertainty | Top-1 probability, top-1 margin, entropy (bits, normalised), probability on diseases without a linked gene |
| Open-world flag | Permutation null (IC-matched random phenotype sets), max-T statistic; abstain when p > 0.05 |
| Terms that would most change the ranking | Expected information gain over the current disease posterior |
| Gene hypotheses | Genes outside the top diseases that share specific (high-IC) phenotypes with the patient, with the evidence terms |
| Evidence | Per disease: patient term, closest annotation, most informative shared ancestor, IC, annotated frequency |

The same engine exists twice: `core/genoarch_core/engine.py` (Python, numpy only) and `web/js/engine.js`
(browser). They produce the same ranking for the same input; see Parity below.

## Evidence and limits

These figures describe Step 1 only. No other step has been built, run or evaluated.

### Evaluation (test slice)

**Correction (December 2026): the headline figures were measured with the case's own paper in the index (inflated by source-publication overlap).**
For 5,346 of the 6,726 test cases (79.5%) the case's own source paper is cited by the annotation rows of the case's own
disease, and the disease-disjoint split does not remove those rows from the index. With that paper withheld from the
evidence (strict leave-publication-out), disease top-1 is 0.232 (95% CI 0.175-0.284) and gene top-1 is 0.305
(0.244-0.360); for papers published in 2020 or later they are 0.14 (0.08-0.21) and 0.18 (0.12-0.25). Method, all tables and
what was not tested: [docs/EVALUATION.md](docs/EVALUATION.md). Use the right-hand column of the table below when quoting
accuracy.

Disease-disjoint split of Phenopacket Store 0.1.27: calibration slice 3,619 cases; test slice 6,726 cases from
537 diseases. Default configuration (blended mode, OMIM + Orphanet + DECIPHER). Intervals are 95% cluster-bootstrap
intervals over the 537 test diseases; the open-world rows use Wilson intervals:

| Metric | Case's own paper in the index (reported; inflated by source-publication overlap) | Case's own paper withheld (strict leave-publication-out) |
| --- | --- | --- |
| Gene top-1 | 0.658 (0.609-0.707) | 0.305 (0.244-0.360) |
| Gene top-3 | 0.737 (0.688-0.785) | 0.392 (0.326-0.453) |
| Gene top-10 | 0.818 (0.775-0.859) | 0.489 (0.424-0.549) |
| Disease top-1 | 0.613 (0.557-0.667) | 0.232 (0.175-0.284) |
| Disease top-10 | 0.764 (0.709-0.815) | 0.393 (0.324-0.453) |
| Expected calibration error (15 bins) at the reported temperature 0.1736 | 0.119 (0.087-0.152) | 0.090 (0.065-0.126) |
| Expected calibration error before temperature scaling | not measured in E0b | not measured |
| Open-world test: abstain rate on 200 test cases | 0.245 (0.191-0.309) | 0.300 (0.241-0.367) |
| Open-world test: abstain rate on random phenotype sets (200 cases) | 0.960 | not measured |

At the reported temperature the strict posteriors are over-confident (mean top-1 confidence 0.318 against disease top-1
accuracy 0.232), while the full-index posteriors are under-confident (0.501 against 0.613). Refitting the temperature on
the calibration slice under the same removal gives 0.2478; this site still uses 0.1736. The open-world test asks whether a
phenotype set resembles any disease more than random sets do, not whether the right disease is present, so it does not
register the loss; in the second column, 43 of the 200 cases have their disease removed from the index.

The point values of the first column come from the logged run `run_20261118T224839Z`; its summary is committed as
[docs/evaluation/summary.json](docs/evaluation/summary.json) and [docs/evaluation/README.md](docs/evaluation/README.md)
lists which logs are and are not in the repository. All intervals and the second column come from experiment E0b, an
internal re-evaluation (23 December 2026) that has not been peer reviewed and whose scripts and per-case results are not in this repository
([docs/EVALUATION.md](docs/EVALUATION.md) lists its sources). The strict figures can still be optimistic for cases not yet
published. The evaluation uses solved phenopacket cases
(Phenopacket Store 0.1.27) as a retrospective proxy for undiagnosed cases; no open cohort of truly undiagnosed patients is
available to us, so none of the figures above is a measurement on undiagnosed patients: they describe solved, published
cases. Expect lower accuracy on undiagnosed cohorts.

### Limits

* Phenotype-only ranking; no variant, inheritance or segregation input in this version.
* Accuracy and calibration are bounded by HPO annotation coverage and by how cases were phenotyped.
* The reported accuracy was measured with the case's own source paper in the index (inflated by source-publication
  overlap): under two-fifths of the reported disease top-1 and under half of the reported gene top-1 remain when that paper
  is withheld (see Evaluation above).
* Absent phenotypes are accepted and used for suggestions, but their ranking weight was fitted to 0 on the
  calibration slice (penalising them lowered accuracy there); users can override it.
* The open-world test rarely detects a missing disease when similar diseases exist (abstain 0.285 after removing
  all diseases of the causal gene vs 0.245 with them, both with the case's own paper in the index; with the paper
  withheld the rate is 0.300, and the gene-removed rate was not repeated).
* OMIM and Orphanet entries for the same condition are not merged.

## Research use only and data handling

Genoarch is for research use only. It is not a medical device, it gives no clinical advice, and its output must not be used to
make or confirm a diagnosis or to choose a treatment.

* In the website the analysis runs entirely in your browser. The terms you choose are not sent anywhere, and the page makes no
  requests to other hosts: it loads no third-party fonts, scripts, images or analytics, and a test
  (`tests/core/test_web_static.py`) fails if that changes. Links to other sites are ordinary links that you click.
* The one exception is the optional server mode, which appears only when the page is served by the Genoarch API. The terms are
  then sent to that API for the request and are not stored by the application.
* The analysis takes HPO terms, not free text, names, dates or other identifiers. Do not put patient data or identifiers into the
  tool, an issue or a pull request.
* Steps that will handle uploaded case data (variants, pedigrees, clinical text) are specified, not built. Case intake and consent,
  data governance and de-identification (F1 to F3) are Gate for R1 rows in the plan: they have to be complete before the first
  release milestone.

## Architecture

### Planned layers (a plan; only the front end exists)

| Layer | Role | Where | State |
| --- | --- | --- | --- |
| Front end | Static site; the ranking engine runs in the browser | GitHub Pages | Exists, for Step 1 only |
| Compute, model and data | Text-to-HPO normalization, embeddings, batch jobs (index build, evaluation), versioned datasets and models | Hugging Face | Not built; see [docs/ARCHITECTURE-HF.md](docs/ARCHITECTURE-HF.md) |
| Identity and database | Sign-in, case storage, audit, usage metering | A Supabase-style service (the plan names Supabase; no provider is final) | Not built |
| Authenticated front end | A signed-in or paid product cannot use GitHub Pages (its terms, as read on 2026-10-27) | Not chosen | Not built |

The layers meet at typed interfaces: versioned JSON schemas and an OpenAPI contract (the FastAPI service in this repository already
publishes one at `/docs`). The front end depends on the contract, not on the host, so a layer can be moved by changing
configuration. The pages use relative links and no custom domain is set, so moving the site later is a small change;
[docs/RELEASING.md](docs/RELEASING.md) lists every place that holds the address.

### How the code is organized today

```
HPO release files ──> scripts/build_index.py ──> web/data/index.json.gz (1.45 MB gzip)
                                                     │
Phenopacket Store ──> scripts/calibrate_evaluate.py ─┼─> web/data/calibration.json (beta, w, T)
                                                     │
                 core/genoarch_core (Python) <───────┼───────> web/js/engine.js (browser)
                          │                                         │
                 api/genoarch_api (FastAPI)                 web/ (static app, works with no backend)
```

Tested library code, not used by the website or the API. The folders under `packages/` and the page `web/intake.html` hold code with
tests, written against the specification notes. None of it is connected to the Step 1 page, the engine or the API, none of it has been
run on real cases (fixtures are SYNTHETIC or recorded public responses), and none of it changes a status in the table above. Each
package runs its own tests in its own pytest session (`make test`). The integration report is
[docs/impl/INT01/INTEGRATION_REPORT.md](docs/impl/INT01/INTEGRATION_REPORT.md).

| Folder | What the code does |
| --- | --- |
| `packages/genoarch_schema` | typed case, completeness-triage, stage-result and abstention records as pydantic models, JSON Schema files, canonical JSON and hashing, a Phenopacket converter for the Step 1 subset |
| `packages/genoarch_phenotyping` | Step 1, deterministic parts: a lexical text-to-HPO proposer, id normalisation, and a specificity gate that proceeds or abstains |
| `packages/genoarch_phenotyping_ext` | Step 1 leftovers around that package: the provenance stamp, typed-term input and its confidence tables, seeded marginalisation over uncertain terms, the selection export for the risk ledger and next-evidence lists, an as-of evaluation harness and an abstention-by-depth report (research use only) |
| `packages/genoarch_dag` | stage registry, planner and in-process runner with the stage state machine, and replay of a run record |
| `packages/genoarch_prov` | append-only hash-chained provenance log and a run-crate exporter with its validator |
| `packages/genoarch_resources` | resource register read from the licence registers, licence classes (unknown fails closed), version pins and a verifying cache; generates `docs/LICENCE_REGISTER.md` |
| `packages/genoarch_connectors` | adapters for public research APIs behind an injected transport; tests replay stored fixtures, and live access refuses to send unless an environment variable allows it |
| `packages/genoarch_dossier` | research findings dossier in canonical JSON, Markdown and HTML, with checks for personal data, wording and numbers |
| `packages/genoarch_dossier_core_ext` | Leftover tasks of Step 15, written under the specification's defaults and labelled DEFAULT_ASSUMED: stage adapters, UNVERIFIED flag grammar and register, ClinicalTrials.gov client behind an injected transport (replay only), orphan-register fixture reader, expert-centre options, matchmaking panel, review state of the 14 question templates, redaction profiles; imports `genoarch_connectors`, `genoarch_routing` and `genoarch_translation` |
| `packages/genoarch_evidence` | Step 4 (S04) as a research triage: evidence-item models, the computational-evidence combiners with the threshold bands of BG25 Table 1 (from the specification's reference file, not re-read in the paper), a rule engine with abstention codes and reasons, a screen for person-entered evidence, and calibration machinery that issues no firm tier until a calibration set exists; scores are supplied and no predictor is run |
| `packages/genoarch_annotate_ext` | Step 3 leftovers (annotation) built on `genoarch_annotate` by import, under recommended defaults that its README labels DEFAULT_ASSUMED; SYNTHETIC replay only |
| `packages/genoarch_privacy_ext` | SF3 leftovers beside `genoarch_privacy`: the generalisation ladder, the egress choke point, a canary audit, a recall harness and an acceptance report; imports `genoarch_privacy`, `genoarch_gov`, `genoarch_prov` and `genoarch_variants` |
| `packages/genoarch_review` | Layer L8 (SL08), collaboration and review, offline: records for a dossier version, notes, decisions, a second read, a read-only share record, exports and the record of an outward step; it sends nothing |
| `packages/genoarch_landscape` | Step 21 (S21), indication and unmet-need landscape: labels how well a candidate rare disease is documented and how many reported observations a gene-disease target has; all its examples are synthetic and it gives no recommendation about care; imports `genoarch_connectors`, `genoarch_dag`, `genoarch_prov` and `genoarch_schema` |
| `packages/genoarch_landscape_ext` | Step 21 leftovers built on `genoarch_landscape` by import: ingest of Orphadata releases and of an FDA designation export, treatable-seed checks, a hard stop with an acknowledgement, a gene-level ClinVar list through `genoarch_connectors`, edges from S05 and S09, and a query audit with a stricter wording lint; imports `genoarch_connectors` and `genoarch_landscape`; its examples are synthetic |
| `web/intake.html` | browser case intake page that computes a completeness triage and writes a case file; not linked from the navigation, and its file is not yet accepted by `genoarch_schema` as it is |

The table above names a first set of packages only. Every other folder under `packages/` has its own README, and [docs/user/WHAT_IS_BUILT.md](docs/user/WHAT_IS_BUILT.md) lists every folder under `packages/`, built by a script; a test fails for a folder that has no row there.

The guard tests in `tests/guards/` (secrets, workflows, lock files, identifiers, no network) and the drafts in `infra/drafts/` (inert until
the owner activates them) are listed in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

Details: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). Deployment, including Cloudflare in front of genoarch.ai:
[docs/DEPLOY.md](docs/DEPLOY.md). Data: [docs/DATA_CARD.md](docs/DATA_CARD.md). Model and evaluation:
[docs/MODEL_CARD.md](docs/MODEL_CARD.md). Literature: [docs/LITERATURE.md](docs/LITERATURE.md). Interface rules: [docs/DESIGN.md](docs/DESIGN.md). Model and service matrix: [docs/impl/MODEL01/model_matrix.md](docs/impl/MODEL01/model_matrix.md).

## Accounts, subscriptions and payments

A simulation of accounts, subscription tiers and payments is being prepared so that the product flow can be designed and tested.
It is a simulation: no real payments are taken. The website has no accounts and asks for no sign-in or payment. Real identity,
accounts and usage metering (layer L6) are specified, not built, and are a Gate for R1 row. The simulation's documentation will be
linked here once it is part of this repository.

## Quickstart

Open the single-file build: `make static`, then open `dist/genoarch.html` in a browser. Nothing is uploaded; the
analysis runs in the page.

Python and API:

```sh
make install          # pip install -e ".[api,dev]"
make test             # pytest: core, API, JS parity on the mini fixture
make serve            # API + web app at http://127.0.0.1:8000 (OpenAPI docs at /docs)
```

```python
import json, sys
sys.path.insert(0, "core")
from genoarch_core.engine import Engine
from genoarch_core.index_io import read_index

engine = Engine(read_index("web/data/index.json.gz"), json.load(open("web/data/calibration.json")))
result = engine.analyze(["HP:0001166", "HP:0001083", "HP:0002616"], absent=[])
print(result["genes"][0]["symbol"], result["uncertainty"]["open_world"]["abstain"])
```

Docker (one image: FastAPI serving the API and `web/`):

```sh
docker compose up --build   # http://127.0.0.1:8000
```

Rebuild data, index and calibration from the public releases, and the README status tables:

```sh
make data       # HPO v2026-09-01 and Phenopacket Store 0.1.27 from GitHub releases, sha256-verified
make index      # web/data/index.json.gz
make calibrate  # web/data/calibration.json + evaluation logs
make parity     # JS vs Python on the 20 fixed patients
make static     # dist/site, dist/hf-space (legacy), dist/genoarch.html
make roadmap    # README status tables from web/data/roadmap.json
```

## Literature

The website has a Literature page (route `#literature`) with published work on phenotype-driven diagnosis of undiagnosed
disease. The same records are listed by topic in [docs/LITERATURE.md](docs/LITERATURE.md); both are generated from
`web/data/literature.json`. Inclusion is not endorsement. To rebuild from a record file in the schema of
`scripts/validate_literature.py`:

```sh
python scripts/validate_literature.py records.tsv
python scripts/build_literature_json.py records.tsv --second-pass   # web/data/literature.json; omit the flag without a second pass
python scripts/build_literature_md.py                               # docs/LITERATURE.md
```

## API

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/health` | status, data versions, defaults |
| GET | `/hpo/search?q=` | term search by label, synonym or id |
| POST | `/rank` | diseases, genes, uncertainty, open-world test, evidence |
| POST | `/next-phenotypes` | next-best phenotypes by expected information gain |
| POST | `/hypotheses` | gene-association hypotheses |
| POST | `/analyze` | all of the above in one call |
| GET | `/method` | method card |

## Data versions

* HPO ontology release 2026-09-01 and annotation release 2026-09-02 (hpo.jax.org; files from the
  `obophenotype/human-phenotype-ontology` GitHub release `v2026-09-01`, sha256 in docs/DATA_CARD.md)
* Index content: 19,178 phenotype terms (Phenotypic abnormality subtree), 12,865 diseases (8,463 OMIM,
  4,355 Orphanet, 47 DECIPHER), 5,268 genes, 264,562 disease-phenotype annotations
* Phenopacket Store 0.1.27 (10,377 phenopackets) for calibration and evaluation only; no case data is in the index

## Parity (Python vs JavaScript)

On 20 fixed patients (16 Phenopacket Store test cases and 4 edge cases), all 20 full analysis outputs match:
10,575 of 10,852 floating-point values are bit-identical, the largest difference is 8.9e-16 (posterior
exponentials), and every ranking-defining value (scores, null statistics) is bit-identical. The parity report is
not committed; see [docs/evaluation/README.md](docs/evaluation/README.md), and `make calibrate parity` writes a new
one to `dist/eval/parity/parity_report.json`.

## AI-use disclosure

The code, documentation and evaluation scripts were written with assistance from an AI model (Anthropic Claude)
under the direction of the project owner. Every reported number comes from a logged run.

## Licence and third-party terms

Code: MIT ([LICENSE](LICENSE)). The MIT licence covers the code only. Third-party components, data sources and their terms are
listed in [NOTICE](NOTICE). The project also keeps a licence register of the data sources, models and services it plans to use,
with what each licence allows; the register is a planning document and is not part of this repository yet.

Data: this product uses the Human Phenotype Ontology (hpo.jax.org). The index in `web/data/` is derived from the HPO files, not a
copy of them; the processing steps are listed in docs/DATA_CARD.md. The HPO versions are displayed; cite the HPO as the HPO project
asks. OMIM and Orphanet content reaches Genoarch through the HPO annotation files; check their own terms before any commercial use
(not verified here). The released code uses only the HPO files and, for evaluation, the Phenopacket Store. The sources planned for
later steps have their own terms and are to be checked against the licence register before use. Typefaces: IBM Plex Sans and IBM
Plex Mono, SIL Open Font License 1.1 (`web/fonts/OFL.txt`), served from this repository; the page loads no third-party resources.

## How to cite

[CITATION.cff](CITATION.cff) holds the citation metadata (GitHub offers a "Cite this repository" option from it). The author list,
ORCID iD and DOI in it are placeholders that the project owner has to complete; no DOI has been issued and no release has been
tagged. Until then, cite the repository address, the commit you used and the access date. Cite the Human Phenotype Ontology and
the Phenopacket Store as those projects ask (see [NOTICE](NOTICE)).

## Contributing and security

See [CONTRIBUTING.md](CONTRIBUTING.md): open an issue first for anything larger than a fix, use synthetic data only, and run
`make check`. Issue forms and the pull request template repeat the research-use-only reminder. Security problems follow
[SECURITY.md](SECURITY.md), not a public issue.

## Roadmap and releases

R1 and R2 in the status table are release milestones in the plan, not dates. The first proposed release is 0.1.0; no tag or GitHub
Release exists yet. The change history is [CHANGELOG.md](CHANGELOG.md), and how a release is checked, tagged and deployed is in
[docs/RELEASING.md](docs/RELEASING.md).
