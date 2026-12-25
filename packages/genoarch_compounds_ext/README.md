# genoarch_compounds_ext

Compound retrieval and review leftovers on top of `genoarch_compounds` (IMP44): the 12b profile reader and assembly, the 14a and 12a exposure views, the admission gate, an
output-class guard with known-bad fixtures, the licence ledger, the identifier spine, the audit harnesses and a sidecar export. Version 0.1.0, status draft, offline, Python 3.10 or newer.
Specs are named by file name only: `S11 - Compound and repurposing retrieval.md` (S11) and `SB10 - Compound review sub-steps.md` (SB10), with the example folders `S11_examples` and `SB10_examples`.

## Scope (research use only)

This package retrieves and displays published records and public label text with their sources and their gaps. It gives no dose and no schedule. It does not rank anything.
It does not say that any compound is suitable for any person, and it makes no clinical claim of any kind. It runs no prediction model: the predicted rung reads a supplied table,
and only for the audited `bbb` endpoint, and only while the prediction lane (decision SB10-D5) is turned on by a caller. Every outward step stays a draft: nothing is sent anywhere,
no service is called, and every input is a file or an object that a caller passes in. A blank is never a finding: a missing value is a typed state with a fixed sentence.

## Run

From the repository root (the package is not installed; the module run needs the sibling packages it composes on `PYTHONPATH`, which `conftest.py` and the example script set for themselves):

```
python -m pytest -q -p no:cacheprovider packages/genoarch_compounds_ext
python packages/genoarch_compounds_ext/examples/build_goldens.py --check
PYTHONPATH=packages/genoarch_compounds_ext:packages/genoarch_compounds:packages/genoarch_schema:packages/genoarch_resources:packages/genoarch_prov:packages/genoarch_connectors:packages/genoarch_gov python -m genoarch_compounds_ext settings
```

The package tests put the sibling packages on the path through `conftest.py`; nothing needs installing. All fixtures are SYNTHETIC copies of the SB10 example files (each carries the
top-level `synthetic_notice`); the originals stay in the spec folder.
`tests/test_properties.py` (order independence of the builders, invisible characters in guard probes) needs `hypothesis` and is skipped by `conftest.py` when it is missing. The task table
with the evidence per task and the proposed edits to shared files are in `docs/impl/IMP69/TASKS.md` and `docs/impl/IMP69/PATCH_NOTES.md` of the repository.

## Worked example

`examples/profile_input.json` (12b) and `examples/exposure_input.json` (14a and 12a) are invented inputs: targets, documents, labels and audit numbers do not describe anything real.
`examples/build_goldens.py` builds six outputs and one lay view into `examples/golden/`, and a test compares them byte for byte.

1. 12b with every decision at its default: `golden/12b_default.json`. The share-alike panel (decisions S11-D1 and OD-017) is off, so the output is the single abstention
   `NOT_ASSESSED_LICENCE` and holds no ChEMBL-derived field.
2. 12b with the panel on: `golden/12b_panel_on.json`. SYN-CPD-0001 has Ki from three documents on the index target; one target is `MEASURED` with a paired gap of 1.3, one is
   `TESTED_WEAKER_THAN` (two `>` rows, no median), one is `VARIANT_ONLY`; eight rows are counted out by kind. SYN-CPD-0003 has only index-target rows and gets `NO_MEASURED_PROFILE`.
3. 12b as of 2016-12-31: `golden/12b_panel_on_asof_2016.json`; rows from documents after the cut year are counted as `after_cutoff` (the approximate as-of rule, SB10 section 6).
4. 14a: `golden/14a_panel_on.json` (panel and prediction lane on) and `golden/14a_default.json`. Per compound the highest rung that answers becomes the basis (label, measured,
   predicted, calculated), and four coverage rows say what each source gave. `golden/14a_panel_on_lay_view.txt` is the plain-text join of the fixed sentences.
5. 12a: `golden/12a_panel_on.json`: the calculated block, and a predicted class only inside an audited served band; otherwise a typed abstention.

## Pool tasks

| Task | Status here | What exists | What does not |
|---|---|---|---|
| S11 B1 | PARTIAL (was PARTIAL in R12) | `registry.a10_stage_entries`: proposed A10 rows for stage 11 without `ctgov` and for the three SB10 stages | the shared A10 registry file is not edited (PATCH_NOTES) |
| S11 B6 | PARTIAL (was NOT BUILT in R12) | `spine`: parent and salt normaliser, identifier spine, S14 compound reference adapter, crosswalk from a fixture | live ChEMBL and UniChem reads (terms UNVERIFIED) |
| S11 B8 | BUILT_IN_R12 (dropped) | none added | no change |
| S11 B13 | PARTIAL (was PARTIAL in R12) | `licence`: ledger read from the register, lane states, typed negatives, denial record | no change to `run_s11` of `genoarch_compounds` |
| SB10-01 | PARTIAL | `contract`, `registry`, `vocab`: closed models for 12b, 14a and 12a, fixed strings with digests | JSON Schema export; shared A10 rows are proposals |
| SB10-02 | BUILT | `admission`: run-state binding, structure keys, deny list, hazard rule, purpose, cap | refusal accounting and quotas (SB10-03, not in the pool) |
| SB10-04 | PARTIAL | `guard`, `gates`: stand-in guard, 37 known-bad fixtures, probes, gate rows G01 to G14 | the shared lint module; release candidate rows stay NOT_RUN |
| SB10-08 | PARTIAL | `audits.audit_extraction` and fixtures for leaks, injection and seed recall | a real 200-record gold set and a named second labeller |
| SB10-10 | PARTIAL | `profile`: reader over supplied activity, target and document rows | live dump or REST reads |
| SB10-11 | BUILT | `profile.build_profile`: 12b assembly, matches the three reference outputs | none |
| SB10-13 | PARTIAL | `panel`: panel rows from a supplied list, BindingDB and Pharos link-out rows without any URL | a reviewed panel list (decisions SB10-D6, OD-056) |
| SB10-14 | PARTIAL | `exposure`: label rung over supplied label records | live label reads; platform key (OD-016) |
| SB10-15 | PARTIAL | `audits.audit_label_lexicon` on a synthetic set; not wired into 14a | a labelled set of 100 real labels with a second labeller |
| SB10-16 | PARTIAL | `exposure`: measured and calculated rungs over supplied rows | live assay reads |
| SB10-19 | PARTIAL | `exposure.build_14a`, `build_12a`, `lay_view_14a`: matches 12 reference outputs and the lay digest | S15 hand-off |
| SB10-20 | PARTIAL | `sidecar` export, `gates` runner, tests over the example fixtures | neighbour edits (PATCH_NOTES only), S15 slot, DG16 pages |

## Public API

| Name | Purpose |
|---|---|
| `profile.build_profile(inp, working_set, settings=, as_of=, retrieved=, mad_min_documents=, panel=)` | the 12b output as a validated dictionary |
| `profile.validate_input`, `profile.ProfileInput` | the integration shim for activity, target and document tables |
| `exposure.build_14a(inp, working_set, pins=, asof=, settings=)`, `exposure.build_12a(...)` | the 14a and 12a outputs; a compound of the working set that the input does not hold gets four NOT_ASSESSABLE rows with the reason `compound_not_in_input` in 14a, and `ExposureError` with the code `COMPOUND_NOT_IN_INPUT` in 12a (the id is not repeated) |
| `exposure.ExposureInput`, `exposure.lay_view_14a`, `exposure.lay_digest` | the exposure input shim and the plain-text view |
| `admission.admit`, `admission.run_case`, `admission.AdmissionConfig` | the gate of SB10-02 |
| `guard.validate_output`, `guard.run_known_bad`, `guard.lint_hits` | the stand-in output-class guard |
| `gates.run_gates`, `gates.release_decision` | gate rows G01 to G14 |
| `licence.licence_ledger`, `licence.typed_negatives`, `licence.licence_denial` | S11 B13 |
| `spine.build_spine`, `spine.to_s14_compound` | S11 B6 |
| `panel.apply_panel`, `panel.link_out_rows` | SB10-13 |
| `audits.audit_extraction`, `audits.audit_label_lexicon`, `audits.seed_recall` | SB10-08 and SB10-15 |
| `sidecar.sidecar_table`, `sidecar.to_tsv` | SB10-20 export |
| `events.stage_events` | provenance events through `genoarch_prov` |
| `registry.TEMPLATES`, `registry.registry_digest`, `registry.a10_stage_entries` | fixed strings and proposed A10 rows |
| `defaults.Settings`, `defaults.DEFAULTS`, `defaults.describe` | the owner and licence decisions |

## Owner and licence decisions built under the default (DEFAULT_ASSUMED)

Each row below is built under the spec's recommended default and every output that relied on one carries the label with its decision id (field `default_assumed`). The value sits in
`defaults.Settings`; a test per decision shows that another value changes the output or is refused with `DecisionNotBuilt`. Nothing here decides anything for the owner.

| Decision | Question | Default built here | Spec source | Flag | Label |
|---|---|---|---|---|---|
| S11-D1 | share-alike panel (ChEMBL-derived rows) on or off by default | off: lane reads OFF_LICENCE and the empty result is NOT_ASSESSED_LICENCE | S11 sections 2, 3 and 12; SB10 section 4 (OD-017 in SB10 is the same question) | OWNER+LICENCE | DEFAULT_ASSUMED |
| OD-017 | ChEMBL-derived rows appear only in S11's share-alike panel | panel off; 12b returns NOT_ASSESSED_LICENCE | SB10 sections 4, 5 and 10 (SB10-D7) | OWNER+LICENCE | DEFAULT_ASSUMED |
| OD-023 | hazard rule: held-back compounds are counted, never named | withhold: S11's held-back ids are counted and dropped from the working set | SB10 sections 4 and 8.2 (G03); S11 section 12 calls the same rule O2 | OWNER | DEFAULT_ASSUMED |
| OD-016 | platform key for the label service (request limits) | no key: the label rung reads supplied label records only; UNVERIFIED (no spec default) | SB10 sections 3, 7 and 10 (SB10-14) | OWNER | DEFAULT_ASSUMED |
| OD-056 | sign-off of the safety panel and of the label lexicon audit | unsigned: panel rows and the lexicon audit are labelled unreviewed | SB10 sections 4 and 10 (SB10-13, SB10-15) | OWNER | DEFAULT_ASSUMED |
| SB10-D1 | one engine for 12a and 14a | (a) one engine, two views, 12a after 14a | SB10 section 10 Owner decisions | OWNER | DEFAULT_ASSUMED |
| SB10-D2 | second labeller for the gold sets | (a) a person is named before SB10-08; none is named here, so every accuracy gate is labelled unreviewed | SB10 section 10 Owner decisions | OWNER | DEFAULT_ASSUMED |
| SB10-D3 | language-model extraction | (a) none in v1 | SB10 section 10 Owner decisions | OWNER | DEFAULT_ASSUMED |
| SB10-D4 | toxicity in 12a | (a) none; columns dropped in memory | SB10 section 10 Owner decisions | OWNER | DEFAULT_ASSUMED |
| SB10-D5 | prediction lane | (a) ship off; the owner enables it after reading the audit | SB10 section 10 Owner decisions | OWNER | DEFAULT_ASSUMED |
| SB10-D6 | safety panel for 12b | (b) none at R1; (a) a curated, versioned, reviewed list at R2 with OD-056 sign-off | SB10 section 10 Owner decisions | OWNER+LICENCE | DEFAULT_ASSUMED |
| SB10-D7 | 12b parent and release | (a) R1 as a ChEMBL-only slice behind the share-alike panel | SB10 section 10 Owner decisions | OWNER | DEFAULT_ASSUMED |
| SB10-D8 | stages and credits | (a) fold the three stage names and prices into one A10 amendment (OD-044) | SB10 section 10 Owner decisions | OWNER | DEFAULT_ASSUMED |
| SB10-D9 | wording review | (a) counsel and a patient-advocate reader review the 11e and 14a strings before R2 | SB10 section 10 Owner decisions | OWNER | DEFAULT_ASSUMED |
| SB10-D10 | 11e export | (a) a sidecar table | SB10 section 10 Owner decisions | OWNER | DEFAULT_ASSUMED |
| SB10-D11 | DrugCentral ids | (a) not accepted in v1 | SB10 section 10 Owner decisions | OWNER+LICENCE | DEFAULT_ASSUMED |

Licence-flagged sources (BindingDB, Pharos, PubChem, DrugCentral) stay UNVERIFIED: the ledger reads their class from the register and nothing is fetched. A sentence marked PROPOSED in
`registry.py` is wording written for this build and awaits the review of SB10-D9.

## Integration shims

Models named after the stage that has no package yet, tolerant of fields they do not read: `profile.ProfileInput` (ChEMBL activity, target and document tables), `exposure.ExposureInput`
(label, assay, calculated and prediction tables), `admission.RunState` (the Step 9 and Step 11 run-state records), `spine.MoleculeRecord` and `spine.CrosswalkRow`. Field names follow the
SB10 example inputs and are UNVERIFIED against the live tables.

## Spec conflicts

| Where | Wording A | Wording B | Used here |
|---|---|---|---|
| SB10 section 4 and the reference outputs of `SB10_examples` | MAD is null below two documents | the reference prints null below three | three, the less assertive value; `vocab.MAD_MIN_DOCUMENTS_SPEC_TEXT` keeps the other and a parameter selects it |
| A10 stage table row 11 and IMP44 events | stage name `repurposing_hypotheses` | `compound_retrieval` | A10's name in the proposed rows |
| S11 section 12 and SB10 section 10 | hazard rule O2 | hazard rule OD-023 | one setting, both ids named |
| S11 D1 and SB10 OD-017 | share-alike question D1 | the same question OD-017 | one setting, both ids named |
| S11 and SB10 section 5 | abstention `{reason, detail_code, message, resolves_with[]}` | `{code, scope, message, resolves_with[{action}]}` | each view follows its own parent |
| SB10 section 5 and SF6 section 4.1 | `licence_forbids` in the A10-reason column | it is a `Denial` code (VER16-07) | the Denial record is built; the column word stays data |
| S11 section 3 and the seed register | Drugs@FDA class A, DrugCentral class D, PubChem class A | register: B, C and U | the register wins (TH09); U fails closed |
| SB10 section 2 and the R13 brief | closed schema without `default_assumed` | every output labels assumed defaults | optional field `default_assumed` added to the models |
| SB10 section 6 and the reference engine | filtered by `document_year` | cut rule not stated | documents after the as-of year are excluded (reference rule) |

## UNVERIFIED

Field names of the live tables; the ChEMBL `type` strings; the role word `repurposing` in the S14 reference; the verdict word mapping read from TH15; the label lexicon as text mining
(measured only on a synthetic set); UniChem terms; the PROPOSED sentences; the proposed event detail keys; the `safety_panel_row` flag; the code names `BAD_STAGE`, `UPSTREAM_MISSING`,
`DRUGCENTRAL_ID_NOT_ACCEPTED`, `EXPORT_FORM_NOT_BUILT`.

## What it does not do

No live request of any kind. No dose, schedule or route. No score, no ranking, no composite. No toxicity endpoint: the worker-side allow list admits one column and the others are dropped
in memory. No structure input of any kind. No prediction model. No second labeller, so every accuracy gate here is a mechanics check labelled UNREVIEWED. No push, no tracker or Drive write.
