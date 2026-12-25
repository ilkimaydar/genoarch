# What is built, package by package

Genoarch is for research use only. It is not a medical device, and it gives no diagnosis. One AI model family (Anthropic Claude) wrote this file, and no person has reviewed it.

**What "built" means here.** A package is built when its code and its tests exist on a local branch that is not published. Its inputs are synthetic. No accuracy claim and no clinical claim follows from a package being built.

This file lists every folder under `packages/` on the integration branch `integration-r15-2026-12-25`. A script builds the table from those folders. A test fails if a folder has no row, so a package cannot be left out unseen. The pages that run in a browser are described in [PREVIEW_PAGES.md](PREVIEW_PAGES.md). What the packages cannot do together is in [LIMITATIONS.md](LIMITATIONS.md).

## What the table shows

The first lines below are counts made by the same script. After them comes one row for each package.
Every number in this section comes from the script. None was typed by hand. The script is `tests/docs_user/doc02_tables.py`, and `python tests/docs_user/doc02_tables.py --write` rebuilds the table.

## The table

<!-- built-run:start -->
- Packages found under `packages/`: 67.
- Packages whose README names at least one DEFAULT_ASSUMED decision: 25; decisions named, summed over packages: 222.
- Packages whose README says synthetic inputs only: 66; not stated: 1.
- Different specification and stage ids named anywhere: 48.
- README uses the label DEFAULT_ASSUMED but lists no decision identifier, so its count is 0: genoarch_annotate_ext, genoarch_reconcile, genoarch_report_ext, genoarch_svcnv_ext.

| Package | Specification and stage ids it names | What its README says it is | DEFAULT_ASSUMED decisions named | README says synthetic inputs only |
| --- | --- | --- | --- | --- |
| `genoarch_annotate` | S02, S03, S04, S17, SB2, SL08 | Step 3 of the platform pipeline, built offline and deterministic: annotation and inheritance filtering (S03), HGVS validation with a local allele register (sub-step 3b) and virtual gene-panel tiering (sub-step 3c). | 0 | yes |
| `genoarch_annotate_ext` | S01, S02, S03, SB2, SF3, SL08 | Annotation leftovers of Step 3 (S03 and sub-steps 3b and 3c), built on genoarch_annotate by import. | 0 | yes |
| `genoarch_casebook` | S01, S15, S17, SI1, SL11, SX2, SX3 | Built from the offline, deterministic part of specification SX3 (SX3 - Case lookup, limits view and hypothesis ledger 5c 17f 8i, sections 2 and 10). | 0 | yes |
| `genoarch_collab_training_ext` | SL08, SL11 | Leftovers of two layers of the Undiagnosed Disease Platform: collaboration and review (SL08) and documentation, training cases and accessibility (SL11). | 8 | yes |
| `genoarch_compounds` | S07, S09, S11, S12, S15, SB3, SB10 | Step 11 compound and repurposing retrieval (S11) and the 11e treatment-response report reading list (SB10), for the Undiagnosed Disease Platform. | 0 | yes |
| `genoarch_compounds_ext` | S11, S14, S15, SB10, SF6 | Compound retrieval and review leftovers on top of genoarch_compounds (IMP44): the 12b profile reader and assembly, the 14a and 12a exposure views, the admission gate, an output-class guard with known-bad fixtures, the licence ledger, the identifier spine, the audit harnesses and a sidecar export. | 18 | yes |
| `genoarch_connectors` | SF2, SF3 | Adapters for public research APIs, written so that nothing in the platform needs the network to be tested. | 0 | not stated |
| `genoarch_curation` | S02, S03, S04, S05, S06, S09, S16, S17, S20, SB3, SB4, SF2, SL08 | SB4 sub-steps 4b, 4e, 4f and 4g of the Genoarch platform (specification: "SB4 - Pathogenicity sub-steps 4b 4e 4f 4g"; "S04 - Variant pathogenicity assessment" is background only and is built elsewhere). | 0 | yes |
| `genoarch_dag` | SF5, SF6, SL06 | Stage registry, planner and in-process runner for the Undiagnosed Disease Platform. | 0 | yes |
| `genoarch_dossier` | S01, S02, S03, S04, S05, S06, S07, S08, S09, S14, S15, S16, S17, SF3, SI1 | Research findings dossier generator for the Genoarch platform (the Step 17 renderer). | 0 | yes |
| `genoarch_dossier_blocks_ext` | SB12 | This package holds the leftover tasks of the translation sub-block (SB12, blocks 15b to 15g). | 7 | yes |
| `genoarch_dossier_core_ext` | S01, S05, S08, S11, S12, S13, S15 | Leftover tasks of Step 15 (translation package) that the first build wave left out because the specification flags them OWNER or LICENCE: S15 tasks 2, 4, 8, 10, 12, 13 and 14 (specification: S15 - Translation package.md). | 5 | yes |
| `genoarch_entry` | S01, S04, S06, S09, S11, S14, S15, SF2, SX1 | The SX1 additions F1b (question-first entry: a question made of public gene and disease identifiers, with no patient case) and F1c (consent lifecycle events and their propagation to every artefact of a case), built offline and deterministic from the specification SX1 - Foundation and reporting additions F1b F1c F6a F2b 17e (sections 2 and 10). | 0 | yes |
| `genoarch_entry_ext` | S01, S05, S09, S11, SF2, SL06, SX1, SX2 | Leftovers of two R12 specifications, built under the specification's recommended defaults: SX1 (question entry, consent events, run policy, output guard, method cards) and SX2 (cohort runs, run seal and replay, local profile, usage rollup). | 11 | yes |
| `genoarch_evidence` | S03, S04, S05, SB3, SB4 | Every sentence the package can emit is checked against a word list at build time and again in the test run (tests/test_wording.py). | 0 | yes |
| `genoarch_evidence_ext` | S04, S06, SB4, SL08 | Leftovers of stage S04 (variant assessment) and sub-steps 4b, 4e, 4f and 4g (SB4) that the first build did not cover. | 15 | yes |
| `genoarch_feasibility` | S09, S15, S17, S18, S21, SB13, SF2, SF5, SI1 | Step 18 (S18) of the platform: a feasibility note for gene-directed approaches. | 0 | yes |
| `genoarch_gov` | SF1 | The case-governance gate library of Step 0: SF1 section 10 tasks 3 (library), 7 (DUO gate table), 8 (operator profile and signing) and 15 (acceptance harness), the pure part of task 2 (the hash-chain log) and the CI-grep half of task 4 (the egress-call guard). | 0 | yes |
| `genoarch_governance_ext` | S01, S02, S04, S06, S08, S13, S15, SF1, SF2 | It sits on genoarch_gov (the gate and the append-only log, IMP14) and genoarch_schema (the record and attestation models) and adds what they leave out: store classes C0 to C5, retention timers and purge receipts, the attestation and withdrawal flows, the audit-wrapper rules, the access matrix, the red-team set and the acceptance harness. | 7 | yes |
| `genoarch_handoff_chain` | S01, S02, S03, S04, S05, S06, S16, S19, S20 | Hand-off adapters between the stage packages of the chain intake, phenotype, variants, pedigree, annotation, structural variants, evidence and reconciliation (S19, S01, S02, S16, S03, S20, S04, S05). | 4 | yes |
| `genoarch_handoff_report` | S01, S04, S05, S06, S07, S08, S17, SL08, SL11, SX1, SX3 | Hand-off adapters between pipeline stages of the Genoarch research platform: S05 to S08, S06 to S07, S07 and S08 to the report (S17), the records of SX1 and SX3, and the review (SL08) and training (SL11) hand-offs. | 17 | yes |
| `genoarch_handoff_target` | S05, S06, S09, S10, S11, S12, S13, S14, S15, S17, S18, S21 | This package converts what one platform stage hands to the next, for the hand-offs that the interface review (IFC03) found without an adapter: S05 to S09, S09 to S10, S09 to S11, S11 to S14, S09 to S14, S09 to S18, S14 to S15, S09 and S11 to S15, S15 to S17, S18 and S21 into S15, and the two stages that have no package (S12 and S13). | 3 | yes |
| `genoarch_intake` | S01, S03, S04, S19 | The S19 intake and completeness engine beyond IMP01 (task IMP17): a YAML rule table with a safe rule engine, the intake ledger and restart plan, the prior-variant order and the c. to g. hand-off contract, an age-to-onset-class helper, a bridge from the browser page's case file, and a synthetic case generator with golden files. | 0 | yes |
| `genoarch_intake_ext` | S01, S02, S03, S04, S05, S08, S19, SB1, SB7 | The leftovers of the S19 case intake step (R13-05, IMP54): a mapper for the c.-to-g. hand-off contract, a gene-symbol guard, the UDPINT code system, the consumer adapters for S01, S02 and 2b, S03, S04 and S08, the L4 adapter, and a CI job plan for the Phenopacket validator. | 4 | yes |
| `genoarch_interop` | S01, S02, S03, S04, S05, S06, S07, S08, S09, S10, S11, S12, S13, S14, SF4 | The interchange layer of SF4's R1 slice (work package IMP16). | 0 | yes |
| `genoarch_interop_ext` | S01, S08, SF4 | Work package IMP57: the leftovers of the SF4 standards and interoperability spec that genoarch_interop (IMP16) does not cover. | 5 | yes |
| `genoarch_landscape` | S01, S05, S08, S09, S15, S16, S21 | It labels how well a candidate rare disease is documented and how many reported observations a gene-disease target has. | 0 | yes |
| `genoarch_landscape_ext` | S05, S08, S09, S15, S21 | It adds what the R12 package left open: ingest of Orphadata releases and of an FDA designation export, treatable-seed checks, a hard stop with acknowledgement, a gene-level ClinVar list through genoarch_connectors, edges from S05 and S09, and a query audit with a stricter wording lint. | 16 | yes |
| `genoarch_mechanism` | S01, S03, S04, S05, S06, S09, SB4, SB5 | Specification: plan/stages/S06 - Mechanism and functional evidence.md (sections 2, 4, 5, 6 and 10). | 0 | yes |
| `genoarch_mechanism_ext` | S01, S03, S06, S07 | This package finishes the leftovers of two stages that R12 left open: the mechanism and functional evidence stage (S06) and the multi-omics corroboration stage (S07). | 19 | yes |
| `genoarch_mito_validity` | S04, S05, S20, SB3, SF1, SF3, SF5 | SB3-16 is covered by running the copied reference script of the SB3 examples as a test (99 checks). | 0 | yes |
| `genoarch_mito_validity_ext` | S04, S05, S08, S20, SB3 | It computes no points, uses no language model and makes no decision about any person; every outward step is a draft. | 10 | yes |
| `genoarch_models` | S12, S13, SL06 | The model and service adapter layer of Genoarch (research use only). | 0 | yes |
| `genoarch_omics` | S05, S07, SB6 | Step 7 "multi-omics corroboration" (S07) with its sub-steps 7d (methylation episignatures) and 7e (long-read evidence) of SB6. | 0 | yes |
| `genoarch_pedigree` | S01, S02, S03, S04, S05, S16, SI1 | Step 16 (S16) of the Genoarch platform: pedigree construction and segregation, as a pure-Python library and a small command line. | 0 | yes |
| `genoarch_phenotyping` | S01 | Without a calibration file Gate abstains with GATE_NOT_CALIBRATED and says so. | 0 | yes |
| `genoarch_phenotyping_ext` | S01, S02, S05, SF4 | Step 1 leftovers on top of genoarch_phenotyping (IMP53, specification S01, tasks S01-03, S01-05, S01-12, S01-14, S01-15 and S01-17). | 1 | yes |
| `genoarch_privacy` | S02, SF3 | This is the reference implementation of SF3 (De-identification and privacy risk) in Python, for research use only. | 0 | yes |
| `genoarch_privacy_ext` | S02, S08, SF3 | The SF3 leftovers beside genoarch_privacy (round 13, output IMP56). | 3 | yes |
| `genoarch_prov` | SF4, SF5, SF6 | Append-only, hash-chained provenance log and a Provenance Run Crate exporter with its own validator, for the Undiagnosed Disease Platform. | 0 | yes |
| `genoarch_qa` | S01, S03, S04, S08, S09, S13, S14, S15, S16, S22, SL10, SX1 | The release-1 slice of the quality gate described in spec SL10 (Genoarch Undiagnosed Disease Platform). | 0 | yes |
| `genoarch_reconcile` | S01, S03, S04, S05, S19, SB5 | Step 5 of the platform: phenotype-genotype reconciliation (S05) and its three sub-steps, 5a reverse phenotyping, 5b next-best-test selection and 6a functional assay intake (SB5). | 0 | yes |
| `genoarch_reconcile_ext` | S01, S04, S05, S07, S08, S19, SB5 | This package extends genoarch_reconcile (the Step 5 reconcile stage and the sub-steps 5a, 5b and 6a built in R12) with the leftover tasks of two specs, built by import, never by copy: S05 tasks T1, T2, T8, T10, and SB5 tasks 01, 07, 08, 10, 12, 13, 15. | 8 | yes |
| `genoarch_refdata_runtime_ext` | S03, S11, S14, SF5, SF6, SL06 | It adds the SF5 (reference data and genome-build versioning) and SF6 (workflow orchestration) pieces that genoarch_resources, genoarch_dag and genoarch_prov did not have, and it composes those packages by import (nothing is copied). | 9 | yes |
| `genoarch_release_gate` | S08, S09, S10, S12, S16, S22, SL10 | The leftovers of spec SL10 (quality assurance and release management) that genoarch_qa does not hold: the two-approver rule for changing a golden value, the coverage report for R1 rows without a test, the T3 replay wiring with the R0 integrity check, the own-source overlap library with the leakage record builder, the full release-note generator, a model and index registry, and the Phase B target registry with its event corpus. | 4 | yes |
| `genoarch_replay` | S11, S12, S13, SB13, SF2, SL06, SL08, SX2 | Cohort batch runs (F6b), third-party run verification, replay and diff (F6c) and group usage rollup (F2a): the offline, deterministic part of the SX2 specification (SX2 - Run, usage and local-profile additions F6b F6c F6d F2a, tasks SX2-01 to SX2-12 and SX2-19 to SX2-21). | 0 | yes |
| `genoarch_report` | S01, S04, S05, S06, S07, S08, S15, S17, SX1 | The research findings report (stage S17) and the method and validation cards (SX1 task 17e) of the Undiagnosed Disease Platform, as a small offline Python package. | 0 | yes |
| `genoarch_report_ext` | S03, S04, S05, S08, S09, S16, S17 | Report and pedigree leftovers of the R12 wave (tasks of S16 and S17 that the Task selection rule excluded). | 0 | yes |
| `genoarch_resources` | SF5 | Resource register, licence conflicts, version pins and a content-addressed cache for the Genoarch platform. | 0 | yes |
| `genoarch_review` | S04, S05, S08, S15, SF3, SL06, SL08 | Layer L8, collaboration and review (spec: SL08 Collaboration and review). | 0 | yes |
| `genoarch_routing` | S01, S03, S04, S05, S06, S08, S16, S17, S19, SB7, SF3, SL08 | Step 8 unsolved-case routing (S08) with the sub-steps 8d to 8h (SB7), as a library of pure functions. | 0 | yes |
| `genoarch_routing_ext` | S03, S08, S16, S17, SB7, SL08 | The package extends genoarch_routing (Step 8, specifications S08 and SB7) with the tasks that the first build left out because they wait for an owner decision or a licence reading. | 10 | yes |
| `genoarch_runpolicy` | S01, S05, S09, SF2, SF4, SF5, SL06, SX1, SX2 | Specifications: SX1 sections 2, 4, 5 and 8 (F6a, F2b) and SX2 sections 2, 4 and 5 (F6d). | 0 | yes |
| `genoarch_safety` | S09, S11, S14, S15 | Step 14 of the Genoarch pipeline: the safety and liability screen (research use only). | 0 | yes |
| `genoarch_safety_ext` | S09, S11, S14 | Step 14 leftovers (task pool R13-21, output IMP70). | 7 | yes |
| `genoarch_schema` | S01, S02, S03, S04, S05, S08, S09, S19, SF1, SF3, SF4, SF5, SF6 | Shared typed contracts for the Genoarch platform, as pydantic v2 models: the pseudonymous case (CaseSpec v2, CaseIntake), the case governance record, the S19 completeness triage, the stage result and abstention envelopes, the SF6 run records, canonical JSON with hashing, a Phenopacket v2 converter for the Step 1 subset, and one JSON Schema file per model. | 0 | yes |
| `genoarch_structure` | S10, S11, S12, SF5, SF6 | Step 10 of the platform (structure and binding site), offline logic on supplied evidence. | 0 | yes |
| `genoarch_svcnv` | S01, S02, S03, S04, S06, S20 | Step 20 of the platform (structural variant and copy-number analysis), offline and deterministic. | 0 | yes |
| `genoarch_svcnv_ext` | S02, S03, S04, S05, S06, S20, SI1, SX3 | Leftovers of two specifications, built offline and deterministically under the specs' recommended defaults: S20 (structural variants, copy number, repeats) and SX3 (case lookup, limits view, hypothesis ledger). | 0 | yes |
| `genoarch_target` | S03, S06, S09, S10, S11, S12, S14, S21, SB3, SB9, SF5, SL08 | Step 9 of the Genoarch platform: target assessment (S09) with the sub-steps 9a to 9d (SB9). | 0 | yes |
| `genoarch_target_ext` | S09, S10, S14, S21, SB9 | This package produces research triage output for hypotheses about targets and structures: no diagnosis, no treatment advice, no dose, no cure claim and no ready-for-care result. | 6 | yes |
| `genoarch_target_sub_ext` | S09, SB3, SB9, SF5, SL08 | The leftovers of the Step 9 sub-steps (spec "SB9 - Target assessment sub-steps 9a-9d"): the tasks that genoarch_target (IMP39) did not build because the spec flags them OWNER (a decision that only a person can make) or LICENCE (a terms reading that is still open). | 12 | yes |
| `genoarch_training` | S01, S02, S05, S08, S15, S99, SL10, SL11 | Layer L11 of the Undiagnosed Disease Platform (spec SL11, "Documentation, training cases and accessibility"). | 0 | yes |
| `genoarch_translation` | S01, S14, S15, SB12, SL08 | Step 15 of the platform: the translation package. | 0 | yes |
| `genoarch_translation_ext` | S04, S06, S09, S15, S21, SB12, SB13 | This package builds documents and routes for a person to read. | 0 | yes |
| `genoarch_variants` | S02, S03, S17, SB1 | Step 2 of the platform: variant ingestion and QC (spec S02) with its sub-steps 2a to 2c (spec SB1), as an offline, deterministic Python package. | 0 | yes |
| `genoarch_variants_ext` | S02, S05, S17, S19, SB1, SB5 | The ingestion leftovers of Step 2 (variant ingestion and QC), built on genoarch_variants by import: nothing from that package or the other siblings is copied. | 13 | yes |
<!-- built-run:end -->

## How each column was made

- **Package.** The name of the folder under `packages/`. There is one row for each folder.
- **Specification and stage ids it names.** Every id of the form S01 to S22 that the package README names, plus the related series that start with SB, SX, SL, SF or SI. "None named" means the README names none. It does not mean the package belongs to no step.
- **What its README says it is.** One sentence taken from the README by the script. The script reads the first three paragraphs and takes the first sentence that names a stage or says what kind of package it is. It skips lines about research use, version numbers and the like.
- **DEFAULT_ASSUMED decisions named.** The number of different decision identifiers on README lines that carry the label DEFAULT_ASSUMED, or inside a section whose heading carries it. The label means an owner choice that nobody has confirmed. See [GLOSSARY.md](GLOSSARY.md).
- **README says synthetic inputs only.** "Yes" when one README sentence says that every, all or only the inputs are synthetic or invented. "Not stated" means the script found no such sentence. It does not mean that real data are used.

## What a cell in the table does not tell you

- **A weak sentence.** A few sentences describe one detail of a package and not the whole package. The README is the authority, and the table only points to it.
- **A count of zero.** A zero in the decisions column means that the README lists no decision identifier. The summary above names the packages whose README uses the label with no identifier. For those, zero is a count of identifiers and not a statement that no choice is open.
- **The count is not a review.** A script counted identifiers. No person checked whether each one is still open.
- **A stage id is not a finished step.** A package that names S05 may hold only part of that step, an adapter, or a check. The roadmap in [LIMITATIONS.md](LIMITATIONS.md) still lists the later steps as specified or planned.
- **A row is not a connection.** Two packages that each have a row are not shown to work together. Five direct hand-offs between steps are refused, as [LIMITATIONS.md](LIMITATIONS.md) explains.

## Where the table stops

- The table does not count the Step 1 page. That page is built and runs in the browser, and [GETTING_STARTED.md](GETTING_STARTED.md) describes it.
- The roadmap file `web/data/roadmap.json` counts 39 items as of 2026-12-23. This table counts packages, which are a different unit. The roadmap file was not changed to match the packages added since, so the two do not agree. Treat the roadmap as the older record.
- The README of the hand-off package says that steps 12 and 13 have no package. A stub status stands in for them, ABSTAINED by default, and the specification text says SKIPPED. [LIMITATIONS.md](LIMITATIONS.md) names the file.
- As [LIMITATIONS.md](LIMITATIONS.md) says, the packages have been run on synthetic inputs and stored public responses only. No person has reproduced any result from a package.
- Whether any page or package is on the public site now is UNVERIFIED. The state of record last read on 2026-12-24 says the public Analyze page was older than this branch.
