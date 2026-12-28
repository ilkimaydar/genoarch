> **RESEARCH USE ONLY — NOT FOR CLINICAL USE**

# Research dossier dossier:SYNTH-S15-001:run_SYNTH_0015

> **RESEARCH USE ONLY — NOT FOR CLINICAL USE**

| Field | Value |
| --- | --- |
| Case | SYNTH-S15-001 |
| Run | run_SYNTH_0015 |
| Profile | internal |
| Knowledge as of | 2026-12-23 |
| Assembled at | 2026-12-23T12:00:00Z |
| Assembler version | 0.1.0 |
| Jurisdictions | US, EU |
| Content digest | sha256:02c7e8f64ea5910e2637ae37a910914d1a10c8a7800468b0f340ead85f8400f7 |

```text
RESEARCH USE ONLY — NOT FOR CLINICAL USE

Genoarch is a research tool for generating hypotheses about biological mechanism in rare and undiagnosed disease. It is intended for use by researchers. It is not intended to diagnose, cure, mitigate, treat or prevent any disease in any individual, and not for use in clinical care or in any time-critical decision.

Genoarch is not a medical device. It has not been reviewed, cleared or approved by the US Food and Drug Administration or any other regulator, and has not been clinically validated.

Outputs are ranked hypotheses generated from public databases and statistical models. They are frequently incomplete and may be wrong. Each is shown with the evidence and sources that produced it so you can review that basis yourself. No output should be used to make a decision about any patient.

Do not enter protected health information, personally identifiable information, or any data you are not authorised to disclose to a third party. See the Data Handling Statement.
```

- Some rows derive from share-alike material (CC BY-SA 3.0 taint). Redistribution of those rows follows that licence; owner decision D1 is open.
- No diagnosis is asserted by this document.
- No end-to-end error guarantee is claimed. Stage guarantees are listed as reported; they apply to different units of analysis and were not composed by this dossier.
- This dossier is a research document. It makes no clinical recommendation, no claim of efficacy and no determination of eligibility for any trial or programme.
- Prepared by the platform; nothing has been submitted or sent. Any submission is a human action.
- Regulatory rows describe published information routes. They are not legal advice and not a determination that any route applies to this case.
- A missing safety flag does not show that anything is safe. Sources that were not assessed are listed in the abstention ledger.
- Registry records are listed for landscape review only. Whether any person could enrol is decided by the trial sponsor and investigators.

## Abstention ledger

> **RESEARCH USE ONLY — NOT FOR CLINICAL USE**

Everything the stages withheld or could not assess. Nothing is left out.

| Id | Stage | Kind | Code | Subject | Source | Message |
| --- | --- | --- | --- | --- | --- | --- |
| L001 | S03 | abstention | ANCESTRY_UNDERREPRESENTED | case | S03:/abstentions/0 | The patient's ancestry group holds too few reference alleles to certify rarity for one variant, so the population-frequency criterion was withheld for it. |
| L002 | S03 | state_flag | UNRESOLVED_ANCESTRY | GENE_A | S03:/payload/variants/0/freq | Upstream flag UNRESOLVED_ANCESTRY at /payload/variants/0/freq. |
| L003 | S04 | abstention | CALIBRATION_GATE | case | S04:/abstentions/0 | The evidence reaches the Likely pathogenic range (7 points), but automated calls with this profile have not met the validation target. No classification was issued; the evidence is listed for review. |
| L004 | S05 | gate_withheld | below_threshold | case | S05:/payload/gate | Upstream gate withheld at /payload/gate: below_threshold. |
| L005 | S06 | abstention | FAMILY_COVERAGE_LOW | GENE_B | S06:/payload/verdicts/1/abstentions/0 | Fewer than two independent evidence families have data for GENE_B, so no verdict was issued. Available: expression. |
| L006 | S07 | abstention | no_omics_data | case | S07:/abstentions/0 | No RNA, protein or metabolite results were supplied, so the optional corroboration stage did not run. |
| L007 | S09 | state_flag | NOT_ASSESSABLE | GENE_A | S09:/payload/outputs/0/negative_evidence/1 | Upstream flag NOT_ASSESSABLE at /payload/outputs/0/negative_evidence/1. |
| L008 | S09 | state_flag | NOT_ASSESSED_LICENCE | GENE_A | S09:/payload/outputs/0/negative_evidence/2 | Upstream flag NOT_ASSESSED_LICENCE at /payload/outputs/0/negative_evidence/2. |
| L009 | S09 | abstention | MECHANISM_CONFLICT | GENE_B | S09:/payload/outputs/1/abstentions/0 | Direction of effect not established for GENE_B in SYNTH:DIS_2. Public evidence conflicts (LoF, GoF), so this platform will not say whether GENE_B activity should be raised or lowered, and it has skipped compound retrieval that depends on that direction. Direction-independent gene context is shown with sources and dates, and the evidence that would resolve this is listed below. Research use only; not a treatment recommendation. |
| L010 | S10 | gate_withheld | low_structural_confidence | GENE_A | S10:/payload/gate | No structure of sufficient confidence covers the variant position in GENE_A, so no binding-site call was made. |
| L011 | S11 | state_flag | NOT_ASSESSED_ERROR | GENE_A | S11:/payload/outputs/0/negative_evidence/0 | Upstream flag NOT_ASSESSED_ERROR at /payload/outputs/0/negative_evidence/0. |
| L012 | S11 | state_flag | ASOF_APPROXIMATE | GENE_A | S11:/payload/outputs/0/run_flags/asof_exactness | Upstream flag ASOF_APPROXIMATE at /payload/outputs/0/run_flags/asof_exactness. |
| L013 | S12 | abstention | TARGET_DATA_SPARSE | GENE_A | S12:/payload/abstentions/0 | No compound ranking was produced for GENE_A. The pinned ChEMBL release (SYNTH-1) holds 1 compounds with potency values for this target (0 at or above pChEMBL 7.0) from 1 assays and 2 documents. The checks need at least 30 compounds, 3 assays and 3 documents so that the model can be tested on compounds from sources it has not seen. This does not mean that no compound binds GENE_A. Research use only. |
| L014 | S13 | abstention | COVERAGE_CELLTYPE | case | S13:/payload/abstention | Exploratory screen not run: SYNTH cell type 1 has 310 cells from 2 donors in Census SYNTH-2025, below the 500 cells and 3 donors required. No estimate is given; this is not evidence of no effect. |
| L015 | S14 | state_flag | NOT_ASSESSED_ERROR | GENE_A | S14:/payload/outputs/0/coverage/2 | Upstream flag NOT_ASSESSED_ERROR at /payload/outputs/0/coverage/2. |
| L016 | S14 | state_flag | NOT_ASSESSED_LICENCE | GENE_A | S14:/payload/outputs/0/coverage/3 | Upstream flag NOT_ASSESSED_LICENCE at /payload/outputs/0/coverage/3. |
| L017 | S14 | state_flag | NOT_ASSESSABLE | GENE_B | S14:/payload/outputs/1/coverage/1 | Upstream flag NOT_ASSESSABLE at /payload/outputs/1/coverage/1. |
| L018 | S14 | state_flag | NOT_ASSESSABLE | SYNTH compound 1 | S14:/payload/outputs/2/coverage/1 | Upstream flag NOT_ASSESSABLE at /payload/outputs/2/coverage/1. |

## Coverage

> **RESEARCH USE ONLY — NOT FOR CLINICAL USE**

| Subject | S01 | S02 | S03 | S04 | S05 | S06 | S07 | S08 | S09 | S10 | S11 | S12 | S13 | S14 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| case | answered | answered | answered_with_flags | answered_with_flags | abstained | not_applicable | skipped | answered | not_applicable | not_applicable | not_applicable | not_applicable | not_applicable | not_applicable |
| GENE_A | not_applicable | not_applicable | not_applicable | not_applicable | not_applicable | answered | not_applicable | not_applicable | answered_with_flags | abstained | answered_with_flags | abstained | abstained | answered_with_flags |
| GENE_B | not_applicable | not_applicable | not_applicable | not_applicable | not_applicable | abstained | not_applicable | not_applicable | abstained | not_run | not_run | not_run | not_run | answered_with_flags |
| GENE_C | not_applicable | not_applicable | not_applicable | not_applicable | not_applicable | not_run | not_applicable | not_applicable | not_run | not_run | not_run | not_run | not_run | not_run |

## Case summary

> **RESEARCH USE ONLY — NOT FOR CLINICAL USE**

Present terms (4 terms (reported_by_source; prov_event:1001)): HP:0001290 Generalized hypotonia, HP:0001263 Global developmental delay, HP:0001250 Seizure, HP:0000252 Microcephaly

Absent terms (1 terms (reported_by_source; prov_event:1001)): HP:0000365 Hearing impairment

Quality tier: B

| Variant | Gene | Frequency state | Points | Call status | Tier |
| --- | --- | --- | --- | --- | --- |
| 12-100000100-G-A | GENE_B | RARE_RESOLVED | 3 points (reported_by_source; prov_event:1051) | issued | VUS |
| 7-100000100-C-T | GENE_A | UNRESOLVED_ANCESTRY | 7 points (reported_by_source; prov_event:1051) | withheld | - |

## Hypotheses

> **RESEARCH USE ONLY — NOT FOR CLINICAL USE**

| Rank | Disease | Gene | Variants | Posterior | Gate | Reason | Carried forward |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | SYNTH:DIS_1 | GENE_A | 7-100000100-C-T | 0.384 probability (reported_by_source; prov_event:1042, prov_event:1043) | withheld | below_threshold | yes |
| 2 | SYNTH:DIS_2 | GENE_B | 12-100000100-G-A | 0.285 probability (reported_by_source; prov_event:1042, prov_event:1044) | withheld | below_threshold | yes |
| 3 | SYNTH:DIS_3 | GENE_C | 3-300000300-T-C, 3-300000900-G-A | 0.12 probability (reported_by_source; prov_event:1042, prov_event:1045) | withheld | below_threshold | no |

## Cascade and risk ledger

> **RESEARCH USE ONLY — NOT FOR CLINICAL USE**

Gate answered: no. Confidence 0.384 probability (calibrated_marginal; ledger:S05); threshold 0.78 probability (reported_by_source; ledger:S05); target risk 0.1 error_rate (reported_by_source; ledger:S05); no-answer mass 0.211 probability (reported_by_source; prov_event:1042). End-to-end guarantee: none_claimed.

| Stage | Guarantee | Stratum | Calibration size | Error budget | Calibration as of |
| --- | --- | --- | --- | --- | --- |
| S01 | stratum | text\|n4-6\|mid | 120 reference_cases (reported_by_source; ledger:S01) | 0.1 error_budget (reported_by_source; ledger:S01) | - |
| S02 | stratum | B\|WES\|EUR\|GATK-HC | 412 reference_cases (reported_by_source; ledger:S02) | 0.05 error_budget (reported_by_source; ledger:S02) | - |
| S03 | none | - | 42 reference_cases (reported_by_source; ledger:S03) | 0.0 error_budget (reported_by_source; ledger:S03) | - |
| S04 | none | - | - | - | - |
| S05 | marginal | SYNTH-stratum | 500 reference_cases (reported_by_source; ledger:S05) | 0.0 error_budget (reported_by_source; ledger:S05) | 2026-06-30 |
| S06 | none | nervous_system | 62 reference_cases (reported_by_source; ledger:S06) | 0.0 error_budget (reported_by_source; ledger:S06) | - |
| S07 | none | - | - | - | - |
| S08 | none | - | - | - | - |
| S09 | curated_assertion | - | - | - | - |
| S10 | none | - | - | - | - |
| S11 | none | - | 62 reference_cases (reported_by_source; ledger:S11) | - | - |
| S12 | none | - | - | - | - |
| S13 | none | - | - | - | - |
| S14 | none | - | - | - | - |

## Evidence

> **RESEARCH USE ONLY — NOT FOR CLINICAL USE**

| Id | Stage | Subject | Claim | Value | Licence | Pin | Date |
| --- | --- | --- | --- | --- | --- | --- | --- |
| E001 | S06 | GENE_A | expression evidence: median_tpm_UBERON:0000955 | not stored (class D) | D | 72 | unknown |
| E002 | S06 | GENE_A | organism evidence: phenotype_overlap | 0.62 as_reported (reported_by_source; prov_event:1071) | A | 71 | 2026-12-23 |
| E003 | S09 | GENE_A | mechanism asserted GoF (curated; used) | not stored (class D) | A | 71 | 2026-12-23 |
| E004 | S09 | GENE_A | mechanism asserted LoF (assumed; kept for audit, not used) | not stored (class D) | A | 71 | 2026-12-23 |

## Targets

> **RESEARCH USE ONLY — NOT FOR CLINICAL USE**

| Gene | Disease | Decision | Direction | Mechanism | Supported | Blocked | Conditional |
| --- | --- | --- | --- | --- | --- | --- | --- |
| GENE_A | SYNTH:DIS_1 | proceed_with_flags | decrease | GoF | allele_selective_reduction | augment_or_replace, potentiate_correct_readthrough | substrate_or_pathway_offset |
| GENE_B | SYNTH:DIS_2 | abstain | undetermined | LoF, GoF | - | - | - |

## Retrieval

> **RESEARCH USE ONLY — NOT FOR CLINICAL USE**

| Gene | Entity | Relation | Tier | Evidence level | Direction match | Source | Limitations |
| --- | --- | --- | --- | --- | --- | --- | --- |
| GENE_A | SYNTH:CMPD_1 | inhibitor | T2 | measured_activity | compatible | synthetic_activity_db | Retrieved from public activity records. This is not evidence of benefit to any person., The tier is a category of evidence strength, not a score or a probability. |
| GENE_A | SYNTH:CMPD_3 | annotation_only | - | annotation_only | - | mechanism annotation | Annotation only; no measured potency was found., Listed without ranking. It is not a suggestion., Mechanism annotation only. |

## Trial landscape

> **RESEARCH USE ONLY — NOT FOR CLINICAL USE**

Registry clinicaltrials.gov, mode snapshot, status queried, exactness current. Total 5 studies (reported_by_source; pin:90); returned 5 studies (reported_by_source; pin:90); excluded by as-of 0 studies (derived; pin:90).

| Id | Title (quoted) | Status | Phase | Mechanism relation | First posted |
| --- | --- | --- | --- | --- | --- |
| SYNTH-NCT00000001 | "Synthetic phase 1/2 study of an oligonucleotide class (invented)" | ACTIVE_NOT_RECRUITING | PHASE1, PHASE2 | consistent_with_s09_set | 2024-05-10 |
| SYNTH-NCT00000002 | "Synthetic phase 3 study of a second class (invented)" | RECRUITING | PHASE3 | inconsistent_with_s09_set | 2025-08-20 |
| SYNTH-NCT00000003 | "Synthetic natural-history study (invented)" | RECRUITING | - | not_comparable | 2023-02-02 |
| SYNTH-NCT00000004 | "Synthetic phase 2 study in a related condition (invented)" | NOT_YET_RECRUITING | PHASE2 | not_stated | 2026-12-01 |
| SYNTH-NCT00000005 | "Synthetic early phase study with no registered outcome measures (invented)" | COMPLETED | PHASE1 | not_stated | 2022-03-15 |

## Orphan designations

> **RESEARCH USE ONLY — NOT FOR CLINICAL USE**

Status: not_queried.

## Matchmaking

> **RESEARCH USE ONLY — NOT FOR CLINICAL USE**

| Kind | Artefact | Status | Requires |
| --- | --- | --- | --- |
| genematcher | artefact:SYN-S15-gm-1 | prepared_not_sent | human_submission, consent_attestation_if_level2 |
| mme | artefact:SYN-S15-mme-1 | prepared_not_sent | human_submission, consent_attestation_if_level2 |
| phenopacket | artefact:SYN-S15-pp-1 | prepared_not_sent | human_submission, consent_attestation_if_level2 |
| registry_catalogue_lookup | - | not_prepared | human_submission |

## Regulatory map

> **RESEARCH USE ONLY — NOT FOR CLINICAL USE**

Table version reg-2026-12-23.1. Information only; each row is a reading of a public page on the date shown.

| Id | Jurisdiction | Instrument | Status | Read on | Recorded | Age (days) | Checked | Signed off | Sources |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| EU-COMPASSIONATE-USE | EU | Compassionate use (Article 83, Regulation (EC) No 726/2004) | in_force | 2026-12-23 | 2026-12-23 | 0 | yes | no | https://www.ema.europa.eu/en/human-regulatory-overview/research-development/compassionate-use |
| EU-CTIS | EU | Clinical Trials Information System and public portal (Regulation (EU) No 536/2014) | in_force | 2026-12-23 | 2026-12-23 | 0 | yes | no | https://www.ema.europa.eu/en/human-regulatory-overview/research-development/clinical-trials-human-medicines/clinical-trials-information-system |
| EU-ORPHAN-DESIGNATION | EU | Orphan designation (EMA committee COMP, European Commission decision) | in_force | 2026-12-23 | 2026-12-23 | 0 | yes | no | https://www.ema.europa.eu/en/human-regulatory-overview/orphan-designation-overview |
| EU-PHARMA-PACKAGE-PENDING | EU | EU pharmaceutical legislation reform (new Regulation and Directive) | pending | 2026-12-23 | 2026-12-23 | 0 | no | no | https://www.consilium.europa.eu/en/policies/pharma-pack/, https://cms.law/en/aut/legal-updates/eu-pharmaceutical-package-adopted-what-the-final-texts-mean-for-companies |
| INT-OTHER-JURISDICTIONS | INT | Other jurisdictions (for example Japan, United Kingdom, Canada, Australia) | not_mapped | 2026-12-23 | 2026-12-23 | 0 | no | no | - |
| INT-WHO-ICTRP | INT | WHO International Clinical Trials Registry Platform | in_force | 2026-12-23 | 2026-12-23 | 0 | yes | no | https://www.who.int/tools/clinical-trials-registry-platform |
| US-EXPANDED-ACCESS | US | Expanded access (individual patient, emergency, intermediate-size population, treatment IND) | in_force | 2026-12-23 | 2026-12-23 | 0 | yes | no | https://www.fda.gov/news-events/expanded-access/expanded-access-how-submit-request-forms, https://www.law.cornell.edu/cfr/text/21/312.305 |
| US-GENOME-EDITING-BLA-DRAFT | US | Individualized human genome editing products, draft guidance on BLA submission and postapproval management | draft | 2026-12-23 | 2026-12-23 | 0 | no | no | https://www.federalregister.gov/documents/2026/10/28/2026-21954/individualized-human-genome-editing-products-considerations-for-bla-submission-and-postapproval |
| US-INDIVIDUALIZED-ASO-DRAFT | US | IND submissions for individualized antisense oligonucleotide drug products, draft guidance (CDER) | draft | 2026-12-23 | 2026-12-23 | 0 | yes | no | https://www.fda.gov/regulatory-information/search-fda-guidance-documents/investigational-new-drug-application-submissions-individualized-antisense-oligonucleotide-drug-0 |
| US-ORPHAN-DESIGNATION | US | Orphan drug designation (FDA, Office of Orphan Products Development) | in_force | 2026-12-23 | 2026-12-23 | 0 | yes | no | https://www.fda.gov/industry/medical-products-rare-diseases-and-conditions/designating-orphan-product-drugs-and-biological-products, https://www.law.cornell.edu/uscode/text/21/360bb |
| US-PLAUSIBLE-MECHANISM-DRAFT | US | Plausible mechanism framework, draft guidance (CBER and CDER) | draft | 2026-12-23 | 2026-12-23 | 0 | yes | no | https://www.federalregister.gov/documents/2026/02/25/2026-03713/considerations-for-the-use-of-the-plausible-mechanism-framework-to-develop-individualized-therapies |
| US-RDEP | US | Rare Disease Evidence Principles (CDER and CBER) | in_force | 2026-12-23 | 2026-12-23 | 0 | yes | no | https://www.fda.gov/industry/fda-rare-disease-innovation-hub/cdercber-rare-disease-evidence-principles-rdep |
| US-RIGHT-TO-TRY | US | Federal Right to Try pathway | in_force | 2026-12-23 | 2026-12-23 | 0 | yes | no | https://www.fda.gov/patients/learn-about-expanded-access-and-other-treatment-options/right-try |
| US-RPD-DESIGNATION-VOUCHER | US | Rare pediatric disease designation and priority review voucher program (FDA) | sunsetting | 2026-12-23 | 2026-12-23 | 0 | yes | no | https://www.fda.gov/industry/medical-products-rare-diseases-and-conditions/rare-pediatric-disease-designation-and-priority-review-voucher-programs |

## Outcome-measure precedent (15b)

> **RESEARCH USE ONLY — NOT FOR CLINICAL USE**

Status SUCCEEDED. Profile internal. Knowledge as of 2026-12-23. Pins: 90. Guarantee: none.

- UNVERIFIED:15b:api_outcome_field_names
- UNVERIFIED:15b:comet_terms_not_read
- UNVERIFIED:15b:fda_best_list_not_read
- UNVERIFIED:15b:classification_not_applied
- UNVERIFIED:15b:precedent_urls_not_opened
- Outcome measures are listed as study sponsors registered them. A listed measure is a record of precedent. It is not a recommendation, and it does not show that any regulator accepts it.
- Outbound query to clinicaltrials.gov with keys disease_term, gene_symbol (digest sha256:7e8011728c19da9aacc852caa4e0faf239e87051dd99b6b06ce6052efe83fd05)

Trials searched 5 trials (derived; pin:90); with outcomes 4 trials (derived; pin:90); without 1 trials (derived; pin:90); excluded by as-of 0 trials (derived; pin:90); as-of exactness current.

| Registry id | Role | Measure (quoted) | Time frame (quoted) | Classified by |
| --- | --- | --- | --- | --- |
| SYNTH-NCT00000001 | primary | "Change from baseline in SYNTH motor score at Week 24" | "Baseline to Week 24" | none |
| SYNTH-NCT00000001 | secondary | "Number of participants with dose-limiting toxicities" | "Up to Week 12" | none |
| SYNTH-NCT00000001 | secondary | "Plasma level of SYNTH protein" | "Week 12" | none |
| SYNTH-NCT00000002 | primary | "change from baseline in SYNTH motor score at week 24." | "Baseline to week 24" | none |
| SYNTH-NCT00000002 | secondary | "Responder rate (efficacy) on the SYNTH global impression scale" | "Week 24" | none |
| SYNTH-NCT00000002 | other | "Caregiver-reported sleep quality" | "Week 24" | none |
| SYNTH-NCT00000003 | primary | "Annualized change in SYNTH motor score" | "36 months" | none |
| SYNTH-NCT00000003 | secondary | "Plasma level of SYNTH protein" | "Annually" | none |
| SYNTH-NCT00000004 | primary | "Seizure frequency per month" | "Week 12" | none |

| Group | Label (quoted) | Trials (lower bound) | Registry ids |
| --- | --- | --- | --- |
| grp:3325463d574f5514 | "Annualized change in SYNTH motor score" | 1 trials (derived; pin:90) | SYNTH-NCT00000003 |
| grp:ff70798d2771fdf2 | "Caregiver-reported sleep quality" | 1 trials (derived; pin:90) | SYNTH-NCT00000002 |
| grp:31274a80a2ff74ef | "Change from baseline in SYNTH motor score at Week 24" | 2 trials (derived; pin:90) | SYNTH-NCT00000001, SYNTH-NCT00000002 |
| grp:afe0c7bb0e9f7e36 | "Number of participants with dose-limiting toxicities" | 1 trials (derived; pin:90) | SYNTH-NCT00000001 |
| grp:b021dfe8c4a69db1 | "Plasma level of SYNTH protein" | 2 trials (derived; pin:90) | SYNTH-NCT00000001, SYNTH-NCT00000003 |
| grp:6cb054a8989d577c | "Responder rate (efficacy) on the SYNTH global impression scale" | 1 trials (derived; pin:90) | SYNTH-NCT00000002 |
| grp:c210f0fd4938001d | "Seizure frequency per month" | 1 trials (derived; pin:90) | SYNTH-NCT00000004 |

| Link | Page | Read on | State |
| --- | --- | --- | --- |
| fda_surrogate_endpoint_resources | https://www.fda.gov/drugs/development-resources/surrogate-endpoint-resources-drug-and-biologic-development | - | link_out |
| fda_best_glossary | not stored | - | link_out |
| fda_biomarker_qualification | not stored | - | link_out |
| fda_rdea_pilot | https://www.fda.gov/drugs/development-resources/rare-disease-endpoint-advancement-pilot-program | - | link_out |
| fda_pfdd_coa_guidance | https://www.fda.gov/regulatory-information/search-fda-guidance-documents/patient-focused-drug-development-selecting-developing-or-modifying-fit-purpose-clinical-outcome | - | link_out |
| comet_database | not stored | - | link_out |

## Registries and natural history (15c)

> **RESEARCH USE ONLY — NOT FOR CLINICAL USE**

Status SUCCEEDED. Profile internal. Knowledge as of 2026-12-23. Pins: 90, 91, 92. Guarantee: none.

- UNVERIFIED:15c:orphadata_expert_centre_product
- UNVERIFIED:15c:ctgov_study_page_url_pattern
- UNVERIFIED:15c:rdca_dap_raadar_ejprd_terms_not_read
- Registries and natural-history studies are listed as links. A listing does not show that data are available, that access terms allow a given use, or that the list is complete. Ask the registry.
- Outbound query to clinicaltrials.gov with keys disease_term, gene_symbol (digest sha256:7e8011728c19da9aacc852caa4e0faf239e87051dd99b6b06ce6052efe83fd05)

Candidates 4 registries_and_studies (derived; pin:90); excluded by as-of 0 registries_and_studies (derived; pin:90); as-of exactness current.

| Kind | Name (quoted) | Disease match | State | Access | Fields unknown |
| --- | --- | --- | --- | --- | --- |
| unclassified | "Synthetic natural-history study (invented)" | exact | recruiting | unknown | access_terms |
| expert_centre_network | "SYNTH Centre for Rare Disease (invented)" | exact | unknown | unknown | state, enrollment, link, access_terms |
| patient_registry | "SYNTH syndrome 1 patient registry (invented)" | exact | active | on_request | enrollment |
| data_platform | "Rare neurodevelopmental disorders data platform (invented)" | broader | unknown | unknown | state, enrollment, access_terms |

## Programme criteria (15d)

> **RESEARCH USE ONLY — NOT FOR CLINICAL USE**

Status SUCCEEDED. Profile internal. Knowledge as of 2026-12-23. Pins: 93, 77. Guarantee: none.

- Abstained (S15D-CANNOT_COMPARE): The published population threshold for Orphan drug designation (FDA, Office of Orphan Products Development) cannot be compared with this disease: no population figure. This does not show that the threshold is met or not met. Research use only.
- Abstained (S15D-CANNOT_COMPARE): The published population threshold for Rare Disease Evidence Principles (CDER and CBER) cannot be compared with this disease: no population figure. This does not show that the threshold is met or not met. Research use only.
- UNVERIFIED:15d:criteria_not_reviewed
- UNVERIFIED:15d:regulatory_rows_not_signed_off
- UNVERIFIED:15d:rare_pediatric_definition_not_read
- UNVERIFIED:15d:us_population_figure_not_pinned
- This compares disease-level figures with published criteria only. It is not a finding that any programme applies. The programme decides.

Prevalence band: 0.5 per_100k (reported_by_source; pin:77) to 3.0 per_100k (reported_by_source; pin:77).

### US-ORPHAN-DESIGNATION

Orphan drug designation (FDA, Office of Orphan Products Development) (in_force). cannot_assess

Read on 2026-12-23, recorded 2026-12-23, table reg-2026-12-23.1, checked yes, signed off no, stale no. Sources: https://www.fda.gov/industry/medical-products-rare-diseases-and-conditions/designating-orphan-product-drugs-and-biological-products, https://www.law.cornell.edu/uscode/text/21/360bb

| Criterion | Kind | Result | Reason |
| --- | --- | --- | --- |
| US-ORPHAN-DESIGNATION.C1 | population_threshold | cannot_assess | no_population_figure |
| US-ORPHAN-DESIGNATION.C2 | other | cannot_assess | not_machine_comparable |
| US-ORPHAN-DESIGNATION.C3 | procedural | cannot_assess | not_machine_comparable |

### US-RPD-DESIGNATION-VOUCHER

Rare pediatric disease designation and priority review voucher program (FDA) (sunsetting). cannot_assess

Read on 2026-12-23, recorded 2026-12-23, table reg-2026-12-23.1, checked yes, signed off no, stale no. Sources: https://www.fda.gov/industry/medical-products-rare-diseases-and-conditions/rare-pediatric-disease-designation-and-priority-review-voucher-programs

| Criterion | Kind | Result | Reason |
| --- | --- | --- | --- |
| US-RPD-DESIGNATION-VOUCHER.C1 | other | cannot_assess | not_machine_comparable |

### US-RDEP

Rare Disease Evidence Principles (CDER and CBER) (in_force). cannot_assess

Read on 2026-12-23, recorded 2026-12-23, table reg-2026-12-23.1, checked yes, signed off no, stale no. Sources: https://www.fda.gov/industry/fda-rare-disease-innovation-hub/cdercber-rare-disease-evidence-principles-rdep

| Criterion | Kind | Result | Reason |
| --- | --- | --- | --- |
| US-RDEP.C1 | population_threshold | cannot_assess | no_population_figure |
| US-RDEP.C2 | other | cannot_assess | not_machine_comparable |
| US-RDEP.C3 | disease_severity | cannot_assess | not_machine_comparable |
| US-RDEP.C4 | other | cannot_assess | not_machine_comparable |

### US-INDIVIDUALIZED-ASO-DRAFT

IND submissions for individualized antisense oligonucleotide drug products, draft guidance (CDER) (draft). cannot_assess

Read on 2026-12-23, recorded 2026-12-23, table reg-2026-12-23.1, checked yes, signed off no, stale no. Sources: https://www.fda.gov/regulatory-information/search-fda-guidance-documents/investigational-new-drug-application-submissions-individualized-antisense-oligonucleotide-drug-0

| Criterion | Kind | Result | Reason |
| --- | --- | --- | --- |
| US-INDIVIDUALIZED-ASO-DRAFT.C1 | other | cannot_assess | not_machine_comparable |

### EU-ORPHAN-DESIGNATION

Orphan designation (EMA committee COMP, European Commission decision) (in_force). partly_met

Read on 2026-12-23, recorded 2026-12-23, table reg-2026-12-23.1, checked yes, signed off no, stale no. Sources: https://www.ema.europa.eu/en/human-regulatory-overview/orphan-designation-overview

| Criterion | Kind | Result | Reason |
| --- | --- | --- | --- |
| EU-ORPHAN-DESIGNATION.C1 | population_threshold | met | - |
| EU-ORPHAN-DESIGNATION.C2 | disease_severity | cannot_assess | not_machine_comparable |
| EU-ORPHAN-DESIGNATION.C3 | other | cannot_assess | not_machine_comparable |

## Patent families (15e)

> **RESEARCH USE ONLY — NOT FOR CLINICAL USE**

Status ABSTAINED. Profile internal. Knowledge as of 2026-12-23. Pins: -. Guarantee: none.

- Abstained (S15E-SOURCE_NOT_ENABLED): Patent search is not enabled in this release because the terms of the sources have not been read. This is not legal advice. Ask patent counsel. Research use only.
- UNVERIFIED:15e:all_patent_source_terms_unread
- UNVERIFIED:15e:uspto_patentsview_state
- Patent documents are listed from public sources. This is not legal advice and not a freedom-to-operate opinion. Ask patent counsel.

_none_

| Candidate source | Terms |
| --- | --- |
| lens | not_read |
| epo_ops | not_read |
| google_patents | not_read |
| uspto_open_data_portal | not_read |
| fda_orange_book_patent_file | not_read |

## Funding opportunities (15f)

> **RESEARCH USE ONLY — NOT FOR CLINICAL USE**

Status SUCCEEDED. Profile internal. Knowledge as of 2026-12-23. Pins: 95. Guarantee: none.

- UNVERIFIED:15f:nih_reporter_fields_and_terms
- UNVERIFIED:15f:grants_gov_terms_not_read
- UNVERIFIED:15f:superseded_rule_from_one_observed_pair
- This product uses the Grants.gov API but is not endorsed or certified by the U.S. Department of Health and Human Services.
- Funding opportunities change. Check the funder's page for the current notice before acting.
- Outbound query to api.grants.gov with keys keyword, status_filter (digest sha256:eb0be6ed04efec7c3ae5acc4ac2bdfaf6f898bee606460e1cc63f697434162e5)

Returned 5 records (derived; pin:95); dropped as unrelated 1 records (derived; pin:95).

| Number | Title (quoted) | Status | Flags | Close date |
| --- | --- | --- | --- | --- |
| FOR-XX-25-001 | "Natural history studies addressing unmet needs in rare diseases (invented)" | forecasted | forecast_not_open, stale_forecast, superseded_forecast | - |
| FOR-XX-26-009 | "SYNTH syndrome 1 consortium for natural history (invented)" | forecasted | forecast_not_open | - |
| PAR-XX-24-251 | "Research on rare diseases & conditions (invented)" | posted | - | 2028-05-12 |
| RFA-XX-25-001 | "Reissue of RFA-XX-22-001 - Natural history studies addressing unmet needs in rare diseases (invented)" | posted | - | 2028-02-08 |

## Functional-validation plan card (15g)

> **RESEARCH USE ONLY — NOT FOR CLINICAL USE**

Status SUCCEEDED. Profile internal. Knowledge as of 2026-12-23. Pins: 94, 96. Guarantee: none.

- UNVERIFIED:15g:alliance_terms_not_read
- UNVERIFIED:15g:assay_table_not_reviewed
- UNVERIFIED:15g:arrive_scope_for_invertebrates
- Plan, not protocol. This card lists kinds of assays and public resources to discuss with a lab partner. It gives no procedures, quantities or conditions.
- Outbound query to alliancegenome.org with keys gene_symbol (digest sha256:e5b9d29a832703d4615b411dcd7c42cc630e511e4edb2ce72e5af670a3fe43a4)

| Model class | Organism | Resources | Existing alleles | Limits |
| --- | --- | --- | --- | --- |
| mouse | mouse | MGI:SYNTH:MGI_0001 | 3 alleles (reported_by_source; pin:94) | - |
| zebrafish | zebrafish | ZFIN:SYNTH:ZFIN_0001 | 1 alleles (reported_by_source; pin:94) | many_to_many_orthology |

| Assay class | Mechanism | Model classes | Table row |
| --- | --- | --- | --- |
| protein_function_readout | GoF | engineered_cell_line, ipsc_derived_cell, patient_derived_cell_line | A4 |
| pathway_reporter_readout | GoF | engineered_cell_line, ipsc_derived_cell | A5 |
| allele_specific_expression_readout | GoF | patient_derived_cell_line, ipsc_derived_cell | A6 |
| organismal_phenotype_readout | GoF | mouse, zebrafish, fly, worm, rat | A7 |
| expression_level_readout | any | patient_derived_cell_line, ipsc_derived_cell, engineered_cell_line | A10 |

Reporting links: BRNICH_2019, ARRIVE_2_0

## Unverified register

> **RESEARCH USE ONLY — NOT FOR CLINICAL USE**

| Id | Pointer | Stage | Reason |
| --- | --- | --- | --- |
| U001 | pin:60/date_quality | S15 | release date not established (observed) |
| U002 | pin:71/date_quality | S15 | release date not established (observed) |
| U003 | pin:72/date_quality | S15 | release date not established (unknown) |
| U004 | pin:72/licence_verified | S15 | licence not verified |
| U005 | pin:77/verified | S15 | pin not verified |
| U006 | pin:77/licence_verified | S15 | licence not verified |
| U007 | pin:90/date_quality | S15 | release date not established (observed) |
| U008 | pin:90/verified | S15 | pin not verified |
| U009 | pin:90/licence_verified | S15 | licence not verified |
| U010 | pin:91/verified | S15 | pin not verified |
| U011 | pin:91/licence_verified | S15 | licence not verified |
| U012 | pin:92/date_quality | S15 | release date not established (observed) |
| U013 | pin:92/verified | S15 | pin not verified |
| U014 | pin:92/licence_verified | S15 | licence not verified |
| U015 | pin:93/verified | S15 | pin not verified |
| U016 | pin:93/licence_verified | S15 | licence not verified |
| U017 | pin:94/verified | S15 | pin not verified |
| U018 | pin:94/licence_verified | S15 | licence not verified |
| U019 | pin:95/date_quality | S15 | release date not established (observed) |
| U020 | pin:95/verified | S15 | pin not verified |
| U021 | pin:95/licence_verified | S15 | licence not verified |
| U022 | pin:96/verified | S15 | pin not verified |
| U023 | pin:96/licence_verified | S15 | licence not verified |
| U024 | pin:97/date_quality | S15 | release date not established (observed) |
| U025 | pin:97/verified | S15 | pin not verified |
| U026 | pin:97/licence_verified | S15 | licence not verified |
| U027 | S15b:/unverified/0 | S15b | UNVERIFIED:15b:api_outcome_field_names |
| U028 | S15b:/unverified/1 | S15b | UNVERIFIED:15b:comet_terms_not_read |
| U029 | S15b:/unverified/2 | S15b | UNVERIFIED:15b:fda_best_list_not_read |
| U030 | S15b:/unverified/3 | S15b | UNVERIFIED:15b:classification_not_applied |
| U031 | S15b:/unverified/4 | S15b | UNVERIFIED:15b:precedent_urls_not_opened |
| U032 | S15c:/unverified/0 | S15c | UNVERIFIED:15c:orphadata_expert_centre_product |
| U033 | S15c:/unverified/1 | S15c | UNVERIFIED:15c:ctgov_study_page_url_pattern |
| U034 | S15c:/unverified/2 | S15c | UNVERIFIED:15c:rdca_dap_raadar_ejprd_terms_not_read |
| U035 | S15d:/unverified/0 | S15d | UNVERIFIED:15d:criteria_not_reviewed |
| U036 | S15d:/unverified/1 | S15d | UNVERIFIED:15d:regulatory_rows_not_signed_off |
| U037 | S15d:/unverified/2 | S15d | UNVERIFIED:15d:rare_pediatric_definition_not_read |
| U038 | S15d:/unverified/3 | S15d | UNVERIFIED:15d:us_population_figure_not_pinned |
| U039 | S15e:/unverified/0 | S15e | UNVERIFIED:15e:all_patent_source_terms_unread |
| U040 | S15e:/unverified/1 | S15e | UNVERIFIED:15e:uspto_patentsview_state |
| U041 | S15f:/unverified/0 | S15f | UNVERIFIED:15f:nih_reporter_fields_and_terms |
| U042 | S15f:/unverified/1 | S15f | UNVERIFIED:15f:grants_gov_terms_not_read |
| U043 | S15f:/unverified/2 | S15f | UNVERIFIED:15f:superseded_rule_from_one_observed_pair |
| U044 | S15g:/unverified/0 | S15g | UNVERIFIED:15g:alliance_terms_not_read |
| U045 | S15g:/unverified/1 | S15g | UNVERIFIED:15g:assay_table_not_reviewed |
| U046 | S15g:/unverified/2 | S15g | UNVERIFIED:15g:arrive_scope_for_invertebrates |
| U047 | reg:EU-COMPASSIONATE-USE/signed_off | S15 | regulatory row has no reviewer sign-off |
| U048 | reg:EU-CTIS/signed_off | S15 | regulatory row has no reviewer sign-off |
| U049 | reg:EU-ORPHAN-DESIGNATION/signed_off | S15 | regulatory row has no reviewer sign-off |
| U050 | reg:EU-PHARMA-PACKAGE-PENDING/verified | S15 | regulatory row not checked against a primary source |
| U051 | reg:EU-PHARMA-PACKAGE-PENDING/signed_off | S15 | regulatory row has no reviewer sign-off |
| U052 | reg:INT-OTHER-JURISDICTIONS/verified | S15 | regulatory row not checked against a primary source |
| U053 | reg:INT-OTHER-JURISDICTIONS/signed_off | S15 | regulatory row has no reviewer sign-off |
| U054 | reg:INT-WHO-ICTRP/signed_off | S15 | regulatory row has no reviewer sign-off |
| U055 | reg:US-EXPANDED-ACCESS/signed_off | S15 | regulatory row has no reviewer sign-off |
| U056 | reg:US-GENOME-EDITING-BLA-DRAFT/verified | S15 | regulatory row not checked against a primary source |
| U057 | reg:US-GENOME-EDITING-BLA-DRAFT/signed_off | S15 | regulatory row has no reviewer sign-off |
| U058 | reg:US-INDIVIDUALIZED-ASO-DRAFT/signed_off | S15 | regulatory row has no reviewer sign-off |
| U059 | reg:US-ORPHAN-DESIGNATION/signed_off | S15 | regulatory row has no reviewer sign-off |
| U060 | reg:US-PLAUSIBLE-MECHANISM-DRAFT/signed_off | S15 | regulatory row has no reviewer sign-off |
| U061 | reg:US-RDEP/signed_off | S15 | regulatory row has no reviewer sign-off |
| U062 | reg:US-RIGHT-TO-TRY/signed_off | S15 | regulatory row has no reviewer sign-off |
| U063 | reg:US-RPD-DESIGNATION-VOUCHER/signed_off | S15 | regulatory row has no reviewer sign-off |

## Sources

> **RESEARCH USE ONLY — NOT FOR CLINICAL USE**

- hpo v2026-09-01 (pin 41, licence class B, published 2026-09-01, retrieved 2026-12-23T08:00:00Z).
- clinvar 2026-12-03 (pin 52, licence class A, published 2026-12-03, retrieved 2026-12-23T08:02:00Z).
- open_targets 26.09 (pin 71, licence class A, published date not established, retrieved 2026-12-23T08:10:00Z).
- gtex v10 (pin 72, licence class D, published date not established, retrieved 2026-12-23T08:11:00Z).
- indication_landscape ILLUSTRATIVE-2 (pin 77, licence class B, published 2026-11-01, retrieved 2026-12-23T09:00:00Z).
- synthetic_activity_db ILLUSTRATIVE-1 (pin 80, licence class C, published 2026-11-15, retrieved 2026-12-23T08:12:00Z).
- clinicaltrials.gov api-v2 query snapshot (pin 90, licence class A, published date not established, retrieved 2026-12-23T11:58:00Z).
- orphadata_index ILLUSTRATIVE-3 (pin 91, licence class B, published 2026-10-15, retrieved 2026-12-23T09:00:00Z).
- curated_registry_file ILLUSTRATIVE-4 (pin 92, licence class A, published date not established, retrieved 2026-12-23T09:00:00Z).
- regulatory_table reg-2026-12-23.1 (pin 93, licence class A, published 2026-12-23, retrieved 2026-12-23T09:00:00Z).
- alliance_models ILLUSTRATIVE-5 (pin 94, licence class A, published 2026-11-20, retrieved 2026-12-23T09:00:00Z).
- grants_response ILLUSTRATIVE-6 (pin 95, licence class A, published date not established, retrieved 2026-12-23T09:00:00Z).
- assay_table draft-1 (pin 96, licence class A, published 2026-12-01, retrieved 2026-12-23T09:00:00Z).
- Regulatory table reg-2026-12-23.1: 14 rows, each with its read-on and recorded-at dates.
- Registry text is shown as quoted; 0 quoted text(s) were cut at the length limit. Rows are grouped; counts are lower bounds.

## Provenance

> **RESEARCH USE ONLY — NOT FOR CLINICAL USE**

| Stage | Input digest | Status |
| --- | --- | --- |
| S01 | sha256:2a95a4ad3deb9324c495dbe7e5ff51f9952cdd3186bddab480e1e7aa990005af | SUCCEEDED |
| S02 | sha256:34fe6c70d488852026c31ce8ffc7f1eb43afebbc8482c36c0a55bbfd5a2526fb | SUCCEEDED |
| S03 | sha256:bfec480bea278f103c815bcd26ad4d5950f1aaca6dedd612b84c97bb15b78e32 | SUCCEEDED |
| S04 | sha256:75bbb2ed7341259e074179fa8b0e724cf3dcaa23911adcb9f0005c2732d81529 | SUCCEEDED |
| S05 | sha256:9acfda825f95f4fb4aa1b7e69a9c6ff58d13e1e58a941d5e4117e48a7116c873 | ABSTAINED |
| S06 | sha256:b4f79fd921bf5861da94fda677d9e8638d4b897eeab672779a08d32489dcd547 | SUCCEEDED |
| S07 | sha256:49927f6b8709392aaa813465b925519ef04eb35f1c5ce4db41369ac92ea1f4a9 | SKIPPED |
| S08 | sha256:204a64db7c0c03390f301a24e73b41956f9941db4cd7a6dd25f2c3ab4da6b3e6 | SUCCEEDED |
| S09 | sha256:6d8c17369eef427933858bf989872a177d5c44df9ec3450930c8d417c6ba5123 | SUCCEEDED |
| S10 | sha256:f5f7c169800a249000427d12816f6839cf515f64d3cfdcc948b8439a1088bb33 | ABSTAINED |
| S11 | sha256:15e395f6e9600313f33fec6a1ec8155194737782afa8745cd2a0b825e3f92763 | SUCCEEDED |
| S12 | sha256:29d59edecc2568a78ca844e57b1d0944f75b82de36f04d15b489f2bdab5abd16 | ABSTAINED |
| S13 | sha256:0fe7442628e900507e7514e4ea2ffc1e295cba50d12c22d3d36cbc4003fe20f8 | ABSTAINED |
| S14 | sha256:0c78285bbdbfee3cc8ebb5a0c4409c529c1197d505d749081d7aa7bd43f69b3a | SUCCEEDED |

## Questions for partners

> **RESEARCH USE ONLY — NOT FOR CLINICAL USE**

| Id | Partner | Template | Question | Derived from |
| --- | --- | --- | --- | --- |
| Q01 | clinical_geneticist | Q-CLN-01 | The platform withheld a ranked answer for this case. From the clinical picture, which listed hypothesis would you rank first, and which single finding in the person would most change that ranking? | L004 |
| Q02 | clinical_geneticist | Q-CLN-02 | Are parental genotypes available or obtainable for GENE_A, and would segregation change how you weigh the candidate variant? | L004 |
| Q03 | clinical_geneticist | Q-CLN-03 | Frequency filtering could not be certified for this ancestry group. Do you hold ancestry-matched frequency data, or a local cohort that could be queried, for the affected variants? | L001 |
| Q04 | clinical_geneticist | Q-CLN-04 | No RNA, protein or metabolite results were supplied. Is a sample from a clinically accessible tissue available, and would a result change how you weigh GENE_A? | L006 |
| Q05 | functional_wet_lab | Q-LAB-01 | Public evidence does not establish whether GENE_B activity is raised or lowered in this condition. Which functional readout, in which cell or tissue context, would your group accept as decisive between loss and gain of function, and what would it take in time? | L009 |
| Q06 | functional_wet_lab | Q-LAB-02 | Too few independent evidence families cover GENE_B. Do you hold, or can you reach, expression or model data from a relevant tissue for it? | L005 |
| Q07 | functional_wet_lab | Q-LAB-03 | No structure of sufficient confidence covers the variant position in GENE_A. Is a structure, or biochemical characterisation of that region, planned or available in your group or network? | L010 |
| Q08 | functional_wet_lab | Q-LAB-04 | Public measured data were too sparse for the platform to rank compounds or to estimate a perturbation response for GENE_A. Do you hold, or can you reach, measured activity data or reference-cell data for GENE_A, and under what terms could they be shared with the platform? | L013 |
| Q09 | biobank_or_registry | Q-REG-01 | Does your registry or biobank hold natural-history or genotype data for conditions linked to GENE_A, and under what access and consent terms could a consented, de-identified query be made? | case |
| Q10 | trial_methodologist | Q-TRI-01 | Registry record SYNTH-NCT00000002 states a mechanism class that differs from the platform's set for GENE_A. Does that difference change how your team reads the record? | SYNTH-NCT00000002 |
| Q11 | trial_methodologist | Q-TRI-02 | The retrieval findings are annotation-level only. What level of evidence would your team require before treating any entry as more than a hypothesis? | retrieval:SYNTH:CMPD_3 |
| Q12 | regulatory_affairs | Q-RGA-01 | Which of the listed routes in US and EU does your institution treat as relevant at this stage of knowledge, and which stated conditions are unmet for this case? | regulatory_map |
| Q13 | regulatory_affairs | Q-RGA-02 | Orphan and rare pediatric designations were not queried in this run. Do you hold current designation status, with jurisdiction and date, for products acting on GENE_A? | orphan_designations |

> **RESEARCH USE ONLY — NOT FOR CLINICAL USE**
