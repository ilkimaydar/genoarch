# Genoarch architecture

## Modules

| Path | Role |
| --- | --- |
| `core/genoarch_core/ontology.py` | HPO loader (`hp.json` OBO Graphs or `hp.obo`), alternative / obsolete id map |
| `core/genoarch_core/annotations.py` | Parsers for `phenotype.hpoa`, `genes_to_disease.txt`, `genes_to_phenotype.txt`; frequency parsing and pooling |
| `core/genoarch_core/knowledge.py` | Integer-indexed knowledge base: ancestors, propagated annotations, postings, IC, gene links |
| `core/genoarch_core/index_io.py` | Compact browser index (gzip JSON) writer / reader |
| `core/genoarch_core/engine.py` | Ranking, posterior, uncertainty, open-world test, next phenotypes, hypotheses, search |
| `core/genoarch_core/prng.py` | FNV-1a and mulberry32, bit-identical with the JavaScript port |
| `core/genoarch_core/method_card.py` | Method card served by `GET /method` and rendered on the Method page |
| `core/genoarch_core/phenopackets.py` | Phenopacket v2 reader for evaluation |
| `api/genoarch_api/` | FastAPI app and Pydantic models; mounts `web/` at `/` |
| `web/js/engine.js` | JavaScript port of `engine.py` (browser and Node) |
| `web/js/app.js`, `web/index.html`, `web/css/app.css` | Static web app (Analyze, Method, Literature, About, Legal); interface rules in `docs/DESIGN.md` |
| `web/intake.html`, `web/js/intake.js`, `web/css/intake.css` | Case intake page (S19 front end): coded form, completeness check, case file download and load; the script only wires the DOM. Not linked from the navigation yet (owner decision, see docs/impl/INT01/INTEGRATION_REPORT.md) |
| `web/js/intake_rules.js` | Pure rules of the intake page: S19 schema check and completeness triage, identifier check, form validation, case file read and write (UMD, tested under Node against the S19 reference) |
| `web/data/case_intake.schema.json` | JSON Schema (Draft 2020-12) of the case file the intake page writes; kept in step by hand with `intake_rules.js` and `packages/genoarch_schema`, which does not yet accept the file as it is (see docs/impl/INT01/INTEGRATION_REPORT.md) |
| `web/js/literature.js` | Pure helpers of the Literature page: link builder, filter, stable sort, CSV and RIS text (no DOM, tested under Node) |
| `web/data/literature.json` | Literature records and counts, built by `scripts/build_literature_json.py`; `docs/LITERATURE.md` is generated from it |
| `web/roadmap.html`, `web/js/roadmap.js`, `web/data/roadmap.json` | Roadmap page (a page of its own, linked from the navigation): the status of every foundation, step and layer, filtered by phase and status. `scripts/build_roadmap_md.py` writes the README status tables from the same data file (`make roadmap`) |
| `web/fonts/` | IBM Plex Sans and Mono (latin woff2) and their SIL Open Font License text, served from the same origin |
| `scripts/` | Index build, calibration and evaluation, parity check, static build, data download, literature validation and builders, README status tables |
| `packages/genoarch_schema/` | Shared typed contracts: CaseSpec v2, CaseIntake and S19 triage, governance record, stage and run records, canonical JSON, Phenopacket subset, JSON Schemas; third-party imports are pydantic and pydantic_core (the second comes with pydantic) (IMP01) |
| `packages/genoarch_phenotyping/` | Step 1 deterministic parts: 1a lexical text-to-HPO proposer, 1b normalisation, 1d specificity gate, with typed outputs and JSON Schemas; reads `core/` and `genoarch_schema` (IMP05) |
| `packages/genoarch_phenotyping_ext/` | Step 1 leftovers (S01-03, 05, 12, 14, 15, 17): provenance stamp, typed-term input, seeded marginalisation (`s1c`), L1 ledger row and L4 next-evidence export, as-of evaluation harness, abstention by depth; composes `genoarch_phenotyping`, `genoarch_prov`, `genoarch_dag`, `genoarch_resources` and `genoarch_reconcile` by import |
| `packages/genoarch_dag/`, `packages/genoarch_prov/` | Stage registry, planner, in-process runner, credit ledger, gate contract and replay; hash-chained provenance log and run crate; standard library only (IMP02) |
| `packages/genoarch_resources/` | Resource register (L02A, L02B and dataset-register TSV files), licence classes and conflict rules, version pins, content-addressed cache client with an injected fetcher, generator and guard for `docs/LICENCE_REGISTER.md`; no network unless `GENOARCH_ALLOW_NETWORK=1` (IMP03) |
| `packages/genoarch_connectors/` | Source adapters (Europe PMC, NCBI, Ensembl, UniProt, Open Targets, ChEMBL, Monarch, AlphaFold Server preparer) behind an injected transport; replay of recorded or synthetic fixtures in tests; the live transport refuses without `GENOARCH_ALLOW_NETWORK=1` (IMP04) |
| `packages/genoarch_dossier/` | Research findings dossier generator (S17 renderer): JSON, Markdown and self-contained HTML from stage results, with PII, wording and numbers guards; standard library only (IMP07) |
| `packages/genoarch_evidence/` | Step 4 research triage (S04): evidence-item models, points arithmetic, PP3/BP4 threshold bands of BG25 Table 1 (from the specification's reference file, not re-read in the paper), licence gate, rule engine with abstention, person-entered evidence screen, calibration machinery that issues no firm tier without a calibration set; imports `genoarch_schema` and `genoarch_interop`; pydantic is the only third-party import (IMP25) |
| `packages/genoarch_annotate_ext/` | Step 3 leftovers (annotation, HGVS validation, gene-panel tiering), built on `genoarch_annotate` by import; also imports `genoarch_connectors`, `genoarch_gov` and `genoarch_interop`; research use only (IMP61) |
| `packages/genoarch_dossier_blocks_ext/` | Leftover tasks of the translation sub-block (SB12, blocks 15b to 15g): imports `genoarch_translation` and `genoarch_connectors`, declares `genoarch_schema` and `genoarch_prov`; no other package imports it (IMP72) |
| `packages/genoarch_dossier_core_ext/` | Leftover tasks of Step 15, written under the specification's defaults and labelled DEFAULT_ASSUMED: stage adapters, UNVERIFIED flag grammar and register, ClinicalTrials.gov client behind an injected transport (replay only), orphan-register fixture reader, expert-centre options, matchmaking panel, review state of the 14 question templates, redaction profiles; imports `genoarch_connectors`, `genoarch_routing` and `genoarch_translation`; pydantic is the only third-party import (IMP71) |
| `packages/genoarch_gov/` | Case-governance gate library (gov.check, DUO gate table, signed operator profile, append-only governance log, egress-call guard); imports `genoarch_schema`, third-party imports are pydantic and jsonschema; no network module and no database module is imported (IMP14) |
| `packages/genoarch_governance_ext/` | Offline governance and access policy (store classes, retention timers and purge, attestation and withdrawal, audit wrapper rules, access matrix, red-team set, acceptance harness); imports `genoarch_gov`, `genoarch_schema` and `genoarch_resources` (IMP55) |
| `packages/genoarch_interop/` | Interchange layer (variant keys, HGVS gate, abstention converter, Phenopacket import and level-1 export, VCF, gVCF and PED intake); imports `genoarch_schema`; pydantic is the only third-party import (IMP16) |
| `packages/genoarch_interop_ext/` | SF4 leftovers: v1 to v2 CaseSpec upgrade, pinned crosswalk, OpenAPI 3.1 document with problem, idempotency and credential rules and a breaking-change gate, webhook signing, RO-Crate export target, MME and tabular serialisers, notebook export; drafts only, nothing is sent; imports `genoarch_interop`, `genoarch_prov`, `genoarch_resources`, `genoarch_routing` and `genoarch_schema` (IMP57) |
| `packages/genoarch_models/` | Capability registry of models and services, the licence and operator gate (`can_call`), key handling and offline adapter contracts; it never makes a live call; `python -m genoarch_models matrix` generates the model matrix (`docs/impl/MODEL01/model_matrix.md`) (MODEL01) |
| `packages/genoarch_omics/` | Step 7 multi-omics corroboration (S07 with 7d episignatures and 7e long-read evidence): likelihood ratios, a power rule, abstention with reasons; imports `genoarch_interop`, `genoarch_prov`, `genoarch_resources` and `genoarch_schema`; third-party imports are pydantic and numpy (IMP37) |
| `packages/genoarch_privacy/` | Privacy checks before any payload leaves the browser (identifier detection and replacement, structured-field policy, re-identification score against a reference set, abstention); a Python reference for the browser Worker; imports `genoarch_schema`; pydantic is the only third-party import (IMP15) |
| `packages/genoarch_privacy_ext/` | SF3 leftovers: ladder, egress choke point, canary audit, recall harness, acceptance report; imports `genoarch_privacy`, `genoarch_gov`, `genoarch_prov` and `genoarch_variants` (IMP56) |
| `packages/genoarch_qa/` | Release-1 slice of the SL10 quality gate (criterion registry for S01 to S15, verdict engine, golden comparison, leakage record, wording checks, T1 runner over the spec examples, numbers-moved generator); imports `genoarch_schema`; third-party imports are pydantic and pydantic_core (the second comes with pydantic) (IMP18) |
| `packages/genoarch_refdata_runtime_ext/` | SF5 and SF6 leftovers; research use only; imports `genoarch_dag`, `genoarch_interop`, `genoarch_resources` and `genoarch_schema`; no network module is imported (IMP58) |
| `packages/genoarch_review/` | Layer L8 (SL08), collaboration and review, offline: records for a dossier version, notes, decisions, a second read, a read-only share record, exports and the record of an outward step; it sends nothing; imports `genoarch_gov`, `genoarch_interop`, `genoarch_privacy`, `genoarch_prov` and `genoarch_schema` (IMP48) |
| `packages/genoarch_routing_ext/` | Step 8 leftovers (S08 and SB7): the owner-decision tasks, under DEFAULT_ASSUMED settings; imports `genoarch_routing`, `genoarch_gov`, `genoarch_interop`, `genoarch_pedigree`, `genoarch_privacy`, `genoarch_report` and `genoarch_schema` (IMP66) |
| `packages/genoarch_runpolicy/` | Run policy (F6a: hash, error-budget floor, dispatch checks, run header, settings counter), shared output-class guard with refusal accounting (F2b), local and institution-run profile with derived-only export (F6d); reads `genoarch_schema`, `genoarch_resources`, `genoarch_interop` and `genoarch_prov`, and `genoarch_dag` in an opt-in adapter (IMP32) |
| `packages/genoarch_safety/` | Step 14 safety and liability screen: turns published-source records into liability flags for a target and for compounds, each with its source, evidence level, direction of modulation and as-of date, and a typed list of what could not be checked; it returns flags and no verdict, and absence of a record is never reported as safety; sources are read through the `genoarch_connectors` transport (replay in tests) (IMP45) |
| `packages/genoarch_variants_ext/` | Step 2 ingestion leftovers (SB1-01, 06, 09, 10, 11 and 15; S02 T-04, 07, 13 and 15) built on `genoarch_variants` by import, synthetic inputs only; imports `genoarch_report`, `genoarch_resources`, `genoarch_schema` and `genoarch_variants`; pydantic is the only third-party import; its one import of a network-related module (`socket`, inside a function in `companion.py`) only lists interface names (IMP60) |
| `tests/guards/`, `infra/drafts/` | Guard tests (secret scan, workflows, lock files, identifiers, no network) and inert workflow drafts with `infra/drafts/ACTIVATION.md`; nothing in `infra/drafts/` runs (IMP09) |
| `requirements.lock`, `requirements-dev.lock` | Hash-pinned installs for Python 3.12 on Linux (`make install-locked`); regenerate when a requirements file changes |

The table names a first set of packages only. Every other folder under `packages/` has its own README, and `docs/user/WHAT_IS_BUILT.md` lists every folder under `packages/`, built by a script; a test fails for a folder that has no row there.

## Data flow

```
data/hpo/*.{json,hpoa,txt}
   │  KnowledgeBase.from_hpo_files: Phenotypic abnormality subtree, frequency pooling,
   │  zero-frequency rows dropped, NOT rows excluded, IC = ln(N / n_t) on a 1e-6 grid
   ▼
web/data/index.json.gz  ── read_index ──> KnowledgeBase ──> Engine (Python, API)
   │                                                        
   └── decodeIndexBytes ──> buildKB ──> Engine (JavaScript, browser)

Phenopacket Store ──> calibrate_evaluate.py ──> web/data/calibration.json
                                          └──> exp/platform_eval/run_*/ (raw logs)
```

## Index format (`genoarch-index` v1)

Gzip-compressed JSON (1,453,542 bytes for HPO 2026-09-01; 5,916,188 bytes uncompressed). Terms, diseases and
genes are referenced by position; sorted integer lists are delta-encoded. IC is stored as integers x 1e6 and
frequencies as integers x 1e4 (-1 = unknown), so both engines decode identical float64 values. The stored
ancestor closure is checked against the `is_a` closure on load. Gene phenotype profiles are not stored; they are
the union of the propagated annotations of each gene's diseases.

## Scoring pipeline (per query)

1. Resolve ids (alternative and obsolete ids map to current terms), drop absent terms implied by present
   terms, fold present ancestors into their most specific present descendant.
2. For each present term p, a best-match vector over diseases: scatter IC(a) over the postings of the
   ancestors a of p in increasing IC order (the last write is the maximum).
3. S_PD = sequential sum of best-match vectors / |P|; S_DP from the max IC of shared ancestors of each
   disease annotation; blended score (1 - w) S_PD + w S_DP; optional absent penalty.
4. Posterior = softmax(score / T) over the selected universe; gene posterior by splitting disease mass
   equally over linked genes.
5. Open-world test: R seeded null patients, per-disease standardisation with a pooled variance floor,
   leave-one-out for null patients, max-T p-value.
6. Next phenotypes: Bernoulli information gain over the top 50 diseases for curated annotation terms.
7. Hypotheses: per-gene best matches (max over the gene's diseases), genes outside the top 10 diseases with
   at least two matches of IC >= 3.

## Python / JavaScript parity

Every reduction that feeds a ranking runs in the same order in both languages (sequential sums, the same
max scans, the same tie-breaks by position). Sorting keys for posteriors and information gain are quantised
(1e-12, 1e-9) to make near-ties deterministic across `exp` implementations. The PRNG for the null model is
32-bit FNV-1a + mulberry32 in both languages, seeded from a text that holds the similarity mode, the disease sources, the
weights and the present terms only (absent terms are not part of it; see docs/MODEL_CARD.md). `scripts/parity_check.py`
runs both engines and compares full outputs; `tests/js/test_js_parity.py` repeats the check on the mini fixture
in CI.

## Web app

Static HTML, CSS and JavaScript with hash routes (`#analyze`, `#method`, `#literature`, `#about`, `#legal`); the analysis
workspace is the home page, so `#home` and unknown hashes open Analyze. The page loads no third-party resources:
the typefaces come from `web/fonts/` (embedded as data URIs in the single-file build). On load it reads the
index embedded in the page (single-file build) or `data/index.json.gz`, the calibration and the method card. The Literature route reads
`data/literature.json` (or its embedded copy) the first time it is opened and shows "No records are loaded." when the file is missing or empty.
When served by the FastAPI app it offers an optional server mode (`POST /analyze`); otherwise all computation
stays in the browser. Interface rules: `docs/DESIGN.md`.

The Roadmap page, `roadmap.html`, is not a route of this single-page app: the navigation link has no `data-route`, the page loads
`data/roadmap.json` with one same-origin request, and its links back to the app are `index.html#<route>`. The single-file build
has no neighbouring `roadmap.html`, so `scripts/build_static.py` points the Roadmap links of that file at the public site
(`SITE_URL`).

## Planned layers

Only the browser front end and the Python and API copies of the engine exist. The plan adds a compute, model and data layer on
Hugging Face (`docs/ARCHITECTURE-HF.md`) and an identity and database layer behind typed interfaces. Their status is in the README
status table; none of them is built.
