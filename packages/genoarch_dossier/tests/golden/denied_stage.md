> **RESEARCH USE ONLY — NOT FOR CLINICAL USE**
>
> Genoarch is a research tool for generating hypotheses about biological mechanism in rare and undiagnosed disease. It is intended for use by researchers. It is not intended to diagnose, cure, mitigate, treat or prevent any disease in any individual, and not for use in clinical care or in any time-critical decision.
>
> Genoarch is not a medical device. It has not been reviewed, cleared or approved by the US Food and Drug Administration or any other regulator, and has not been clinically validated.
>
> Outputs are ranked hypotheses generated from public databases and statistical models. They are frequently incomplete and may be wrong. Each is shown with the evidence and sources that produced it so you can review that basis yourself. No output should be used to make a decision about any patient.
>
> Do not enter protected health information, personally identifiable information, or any data you are not authorised to disclose to a third party. See the Data Handling Statement.

# Research findings dossier

Case SYNTH-CASE-001; run SYNTH-RUN-0003; knowledge as of 2026-12-23; assembled 2026-12-23.

> SYNTHETIC EXAMPLE. Every name, identifier, number and date in this document is invented for testing; none is engine output or real data. It describes no real person and no real case.

**Contents and section states**

- Run status: REPORTED
- Abstentions and limits: REPORTED
- Coverage and what was not tested: REPORTED
- Candidate genes and diseases: REPORTED
- Candidate variants: REPORTED
- Investigator review: REPORTED
- Mechanism and functional evidence: REPORTED
- Targets, structure and existing compounds: REPORTED
- Routing and translation: DENIED
- How to read this report: REPORTED
- Data and model versions: REPORTED
- Provenance: REPORTED

## Run status

Section status: REPORTED

Each step has its own status. Abstentions, denials, steps not run and stated limits are listed under Abstentions and limits.

**Status of each step in this run**

| Step | Name | Status | Upstream status |
| --- | --- | --- | --- |
| S01 | Deep phenotyping and candidate ranking | REPORTED | SUCCEEDED |
| S02 | Variant ingestion and QC | REPORTED | SUCCEEDED |
| S03 | Annotation and inheritance filtering | REPORTED | SUCCEEDED |
| S04 | Variant pathogenicity assessment | REPORTED | SUCCEEDED |
| S05 | Phenotype-genotype reconciliation | REPORTED | SUCCEEDED |
| S06 | Mechanism and functional evidence | REPORTED | SUCCEEDED |
| S07 | Multi-omics corroboration | REPORTED | SUCCEEDED |
| S08 | Unsolved-case routing | DENIED | DENIED |
| S09 | Target assessment | REPORTED | SUCCEEDED |
| S10 | Structure and binding site | REPORTED | SUCCEEDED |
| S11 | Compound and repurposing retrieval | REPORTED | SUCCEEDED |
| S12 | Virtual screening and affinity | REPORTED | SUCCEEDED |
| S13 | Perturbation and simulation screens | REPORTED | SUCCEEDED |
| S14 | Safety and liability screen | REPORTED | SUCCEEDED |
| S15 | Translation package | NOT_RUN | BLOCKED |
| S16 | Pedigree construction and segregation | REPORTED | SUCCEEDED |

**Limits of this section**

- This is a research findings report. It is not a clinical or laboratory report and must not be used for any decision about care.

## Abstentions and limits

Section status: REPORTED

**Abstentions, denials, steps not run and stated limits**

| Step | Kind | Code | Reason | What would resolve it |
| --- | --- | --- | --- | --- |
| S01 | limit | RELEASES_BEHIND | Ontology releases behind the newest known release: 1. | Not applicable to a stated limit. |
| S06 | abstention | FAMILY_COVERAGE_LOW | Fewer than two independent evidence families have data for GENE_B, so no verdict was issued. Available: expression. | Enable an evidence family whose licence permits this deployment (owner decision). |
| S06 | abstention | IMPLAUSIBLE_WITHHELD | The evidence for GENE_C points against a mechanism (likelihood ratio 0.17, 80% interval 0.05 to 0.55), but only 62 calibration cases exist for this phenotype stratum and an implausible verdict needs 100 to carry an error guarantee. The evidence is shown and not counted. | Add calibration cases for this phenotype stratum until the stage has the number it needs. |
| S07 | limit | LANE_NOT_TESTABLE | The proteomics lane was not testable because no protein data were supplied. | Not applicable to a stated limit. |
| S08 | denial | consent_missing | Export blocked: level-2 content needs a live consent attestation, and none is on record. Add one, or export HPO terms and gene symbols only. | Record a consent attestation in an interactive session, or switch the export scope to level 1. |
| S12 | abstention | COVERAGE_AUDIT_FAILED | Prediction intervals for TGT_SYN_1 were withheld and compounds are shown by rank only. In a test on compounds first reported after 2016, intervals meant to contain 90% of measured values contained 73.88% (65.8 to 82.14). Research use only. | Add measured compounds from recent assays. |
| S12 | abstention | MODEL_NO_GAIN | On compounds from assays or documents it had not seen, the model's top picks were not shown to beat ranking by similarity to known actives (split by document year 2016, top 50 compounds, gain 0.16, interval -0.08 to 0.46). Treat this list as a similarity list. | Add measured compounds from assays the model has not seen. |
| S14 | limit | SOURCE_NOT_ASSESSED | Not assessed: FinnGen R12 PheWeb, gene region. HTTP 503 after 3 attempts. | Not applicable to a stated limit. |
| S15 | not_run | upstream_no_answer | This step did not run because S08, which it depends on, gave no answer. | Resolve the upstream step S08; this step can run once it gives an answer. |

**Limits of this section**

- Abstained means the platform declined to answer at its stated error target. It does not mean that nothing is wrong.

## Coverage and what was not tested

Section status: REPORTED

**Coverage by gene, as the source reported it**

| Gene | Statement | Source | As of |
| --- | --- | --- | --- |
| GENE_C | GENE_C was not assessed (the gene is not in the targeted capture panel); nothing can be said about it. | Coverage report SYNTH-COV-1 | 2026-12-23 |
| GENE_D | No candidate variant passed the platform filters in GENE_D. Coverage was assessed as adequate (Coverage report SYNTH-COV-1). This is not an exclusion of any variant. | Coverage report SYNTH-COV-1 | 2026-12-23 |
| GENE_E | No candidate variant passed the platform filters in GENE_E. Coverage had gaps (the first coding exon has low read depth; Coverage report SYNTH-COV-1), so variants in those regions could not be seen. This is not an exclusion of any variant. | Coverage report SYNTH-COV-1 | 2026-12-23 |

### S02 Variant ingestion and QC

Status: REPORTED (upstream status SUCCEEDED)

The variant file was read and checked against the stated genome build.

**Evidence rows from S02**

| Evidence | Value | Unit | Source | As of | Basis | Note |
| --- | --- | --- | --- | --- | --- | --- |
| Genome build | GRCh38 |  | Variant file QC summary (SYNTHETIC) | 2026-12-23 | reported_by_source |  |
| Records read | 5120 | records | Variant file QC summary (SYNTHETIC) | 2026-12-23 | reported_by_source |  |
| Records passing quality control | 4980 | records | Variant file QC summary (SYNTHETIC) | 2026-12-23 | reported_by_source |  |

**Limits of this section**

- A gene or variant type missing from this report was not found, not covered or not assessed; the coverage table says which. Absence here is not evidence of absence in the person.

## Candidate genes and diseases

Section status: REPORTED

### S01 Deep phenotyping and candidate ranking

Status: REPORTED (upstream status SUCCEEDED)

Phenotype terms were extracted and mapped, and diseases and genes were ranked by phenotype similarity. The ranking is for hypothesis generation only.

**Evidence rows from S01**

| Evidence | Value | Unit | Source | As of | Basis | Note |
| --- | --- | --- | --- | --- | --- | --- |
| Leading disease SYNTH:D1, posterior | 0.41 | probability | Phenotype ranker (SYNTHETIC) | 2026-12-23 | uncalibrated |  |
| Leading gene GENE_A, posterior | 0.47 | probability | Phenotype ranker (SYNTHETIC) | 2026-12-23 | uncalibrated |  |
| Second gene GENE_B, posterior | 0.19 | probability | Phenotype ranker (SYNTHETIC) | 2026-12-23 | uncalibrated |  |
| Candidate diseases kept in the answer set at the stated error budget | 4 | diseases | Phenotype ranker (SYNTHETIC) | 2026-12-23 | calibrated_stratum |  |

**Reasons and limits stated by S01**

| Kind | Code | Reason | What would resolve it |
| --- | --- | --- | --- |
| limit | RELEASES_BEHIND | Ontology releases behind the newest known release: 1. | Not applicable to a stated limit. |

### S05 Phenotype-genotype reconciliation

Status: REPORTED (upstream status SUCCEEDED)

The reconciliation stage answered at its stated error budget: leading hypothesis GENE_A with SYNTH:D1. This is a hypothesis for investigator review.

**Evidence rows from S05**

| Evidence | Value | Unit | Source | As of | Basis | Note |
| --- | --- | --- | --- | --- | --- | --- |
| Leading hypothesis GENE_A with SYNTH:D1, model-estimated probability | 0.871 | probability | Reconciliation stage (SYNTHETIC) | 2026-12-23 | uncalibrated |  |
| Probability needed to answer | 0.78 | probability | Reconciliation stage (SYNTHETIC) | 2026-12-23 | calibrated_marginal |  |
| Target error budget | 0.1 | fraction | Reconciliation stage (SYNTHETIC) | 2026-12-23 | calibrated_marginal |  |

**Limits of this section**

- Listed genes and diseases are hypotheses shown with the evidence behind them. A list is not a diagnosis, and a gene or disease that is missing from it was not shown to be unrelated to the person.
- The order depends on the phenotype terms supplied; a missing term can change it.

## Candidate variants

Section status: REPORTED

### S03 Annotation and inheritance filtering

Status: REPORTED (upstream status SUCCEEDED)

Variants were annotated and filtered by population frequency and inheritance pattern.

**Evidence rows from S03**

| Evidence | Value | Unit | Source | As of | Basis | Note |
| --- | --- | --- | --- | --- | --- | --- |
| Variants kept after the filters | 3 | variants | Filter summary (SYNTHETIC) | 2026-12-23 | reported_by_source |  |
| Population allele frequency of 1-1000100-G-A in GENE_A | 0.00001 | fraction | Population frequency table (SYNTHETIC) \[pin pin-freq\] | 2026-12-23 | reported_by_source |  |

### S04 Variant pathogenicity assessment

Status: REPORTED (upstream status SUCCEEDED)

Points were assigned to each kept variant by the points scheme of the stage.

**Evidence rows from S04**

| Evidence | Value | Unit | Source | As of | Basis | Note |
| --- | --- | --- | --- | --- | --- | --- |
| Points for 1-1000100-G-A in GENE_A | 6 | points | Points scheme (SYNTHETIC) | 2026-12-23 | reported_by_source | Points are shown as the stage reported them; this document does not recompute them. |
| Points for 7-2000300-T-C in GENE_B | 2 | points | Points scheme (SYNTHETIC) | 2026-12-23 | reported_by_source |  |

### S16 Pedigree construction and segregation

Status: REPORTED (upstream status SUCCEEDED)

The supplied pedigree was checked for segregation of the kept variants.

**Evidence rows from S16**

| Evidence | Value | Unit | Source | As of | Basis | Note |
| --- | --- | --- | --- | --- | --- | --- |
| Segregation Bayes factor for 1-1000100-G-A | 1.8 | Bayes factor | Pedigree stage (SYNTHETIC) | 2026-12-23 | derived |  |

**Limits of this section**

- A listed candidate is a hypothesis shown with its evidence. Its points tier is computed by the platform; it becomes a classification only if a named investigator records one.

## Investigator review

Section status: REPORTED

**Research decisions recorded by named investigators**

| Variant | State | Decision | Reason code | Reviewer | Decided on |
| --- | --- | --- | --- | --- | --- |
| 1-1000100-G-A | live | candidate | evidence_reviewed | REVIEWER_A (SYNTHETIC) | 2026-12-23 |

**Limits of this section**

- Investigator review is a research decision recorded by the named person. It is not a clinical sign-out, laboratory classification or signature on a clinical document.

## Mechanism and functional evidence

Section status: REPORTED

### S06 Mechanism and functional evidence

Status: REPORTED (upstream status SUCCEEDED)

Mechanism evidence was assessed gene by gene. GENE_A is plausible; the evidence for GENE_B and GENE_C does not carry a verdict.

**Evidence rows from S06**

| Evidence | Value | Unit | Source | As of | Basis | Note |
| --- | --- | --- | --- | --- | --- | --- |
| GENE_A mechanism evidence, log likelihood ratio | 3.1 | log likelihood ratio | Mechanism stage (SYNTHETIC) | 2026-12-23 | uncalibrated |  |

**Reasons and limits stated by S06**

| Kind | Code | Reason | What would resolve it |
| --- | --- | --- | --- |
| abstention | FAMILY_COVERAGE_LOW | Fewer than two independent evidence families have data for GENE_B, so no verdict was issued. Available: expression. | Enable an evidence family whose licence permits this deployment (owner decision). |
| abstention | IMPLAUSIBLE_WITHHELD | The evidence for GENE_C points against a mechanism (likelihood ratio 0.17, 80% interval 0.05 to 0.55), but only 62 calibration cases exist for this phenotype stratum and an implausible verdict needs 100 to carry an error guarantee. The evidence is shown and not counted. | Add calibration cases for this phenotype stratum until the stage has the number it needs. |

### S07 Multi-omics corroboration

Status: REPORTED (upstream status SUCCEEDED)

The transcriptome lane was tested for GENE_A and was uninformative.

**Evidence rows from S07**

| Evidence | Value | Unit | Source | As of | Basis | Note |
| --- | --- | --- | --- | --- | --- | --- |
| Expression z-score of GENE_A in the supplied RNA-seq | -0.4 | z-score | RNA-seq summary (SYNTHETIC) | 2026-12-23 | uncalibrated |  |

**Reasons and limits stated by S07**

| Kind | Code | Reason | What would resolve it |
| --- | --- | --- | --- |
| limit | LANE_NOT_TESTABLE | The proteomics lane was not testable because no protein data were supplied. | Not applicable to a stated limit. |

**Limits of this section**

- Mechanism and functional evidence is hypothesis-generating. Evidence that favours a mechanism does not prove it, and evidence that does not favour a mechanism does not rule it out.

## Targets, structure and existing compounds

Section status: REPORTED

### S09 Target assessment

Status: REPORTED (upstream status SUCCEEDED)

Public curation was read for the direction of effect of GENE_A.

**Evidence rows from S09**

| Evidence | Value | Unit | Source | As of | Basis | Note |
| --- | --- | --- | --- | --- | --- | --- |
| Mechanism set for GENE_A from curated sources | GoF |  | Open Targets evidence rows (SYNTHETIC pin) \[pin pin-ot\] | 2026-12-23 | reported_by_source |  |
| Evidence tier | 2 | tier | Target assessment stage (SYNTHETIC) | 2026-12-23 | reported_by_source | A tier is a category of evidence, not a suggestion. |

### S10 Structure and binding site

Status: REPORTED (upstream status SUCCEEDED)

An experimental structure with a defined binding site exists for the protein of GENE_A.

**Evidence rows from S10**

| Evidence | Value | Unit | Source | As of | Basis | Note |
| --- | --- | --- | --- | --- | --- | --- |
| Structure source | experimental structure |  | Structure repository (SYNTHETIC pin) \[pin pin-struct\] | 2026-12-23 | reported_by_source |  |
| Resolution | 2.1 | angstrom | Structure repository (SYNTHETIC pin) \[pin pin-struct\] | 2026-12-23 | reported_by_source |  |

### S11 Compound and repurposing retrieval

Status: REPORTED (upstream status SUCCEEDED)

Existing compounds with measured activity against the target were retrieved for planning. This is retrieval only.

**Evidence rows from S11**

| Evidence | Value | Unit | Source | As of | Basis | Note |
| --- | --- | --- | --- | --- | --- | --- |
| CMPD_SYN_1, measured IC50 against TGT_SYN_1 | 120 | nM | Compound activity database (SYNTHETIC pin) \[pin pin-compounds\] | 2026-12-23 | reported_by_source | Reported by the source; not a statement about use in any person. |
| CMPD_SYN_2, measured IC50 against TGT_SYN_1 | 450 | nM | Compound activity database (SYNTHETIC pin) \[pin pin-compounds\] | 2026-12-23 | reported_by_source |  |

### S12 Virtual screening and affinity

Status: REPORTED (upstream status SUCCEEDED)

Compounds were ordered by predicted affinity. The order is by rank only.

**Evidence rows from S12**

| Evidence | Value | Unit | Source | As of | Basis | Note |
| --- | --- | --- | --- | --- | --- | --- |
| CMPD_SYN_1, predicted affinity rank | 1 | rank | Affinity model (SYNTHETIC) | 2026-12-23 | uncalibrated |  |

**Reasons and limits stated by S12**

| Kind | Code | Reason | What would resolve it |
| --- | --- | --- | --- |
| abstention | COVERAGE_AUDIT_FAILED | Prediction intervals for TGT_SYN_1 were withheld and compounds are shown by rank only. In a test on compounds first reported after 2016, intervals meant to contain 90% of measured values contained 73.88% (65.8 to 82.14). Research use only. | Add measured compounds from recent assays. |
| abstention | MODEL_NO_GAIN | On compounds from assays or documents it had not seen, the model's top picks were not shown to beat ranking by similarity to known actives (split by document year 2016, top 50 compounds, gain 0.16, interval -0.08 to 0.46). Treat this list as a similarity list. | Add measured compounds from assays the model has not seen. |

### S13 Perturbation and simulation screens

Status: REPORTED (upstream status SUCCEEDED)

An exploratory perturbation screen was run in the stated cell type. The label is EXPLORATORY.

**Evidence rows from S13**

| Evidence | Value | Unit | Source | As of | Basis | Note |
| --- | --- | --- | --- | --- | --- | --- |
| Perturbation p1, readout shift score | 0.42 | score | Perturbation reference screen (SYNTHETIC) | 2026-12-23 | uncalibrated |  |

### S14 Safety and liability screen

Status: REPORTED (upstream status SUCCEEDED)

Public sources were read for reasons to look closer at the target. One source could not be read; its limit is listed below.

**Evidence rows from S14**

| Evidence | Value | Unit | Source | As of | Basis | Note |
| --- | --- | --- | --- | --- | --- | --- |
| Open Targets target query, rows read | 41 | rows | Open Targets target query (SYNTHETIC pin) \[pin pin-ot\] | 2026-12-23 | reported_by_source |  |
| ClinGen dosage sensitivity, rows read | 1 | rows | ClinGen dosage sensitivity (SYNTHETIC pin) \[pin pin-clingen\] | 2026-12-23 | reported_by_source |  |
| GWAS Catalog gene-mapped associations, rows read | 12 | rows | GWAS Catalog (SYNTHETIC pin) \[pin pin-gwas\] | 2026-12-23 | reported_by_source |  |

**Reasons and limits stated by S14**

| Kind | Code | Reason | What would resolve it |
| --- | --- | --- | --- |
| limit | SOURCE_NOT_ASSESSED | Not assessed: FinnGen R12 PheWeb, gene region. HTTP 503 after 3 attempts. | Not applicable to a stated limit. |

**Limits of this section**

- Targets, structures and existing compounds are listed from public sources for retrieval and planning only. This report does not create or modify any compound, and it is not guidance for any person.
- A flag is a reason to look closer, not a prediction of harm to anyone.
- Finding no flag means nothing was found in the sources assessed; it does not show safety.

## Routing and translation

Section status: DENIED

At least one step in this section was denied, so the section is incomplete.

### S08 Unsolved-case routing

Status: DENIED (upstream status DENIED)

This step was refused because a required permission or consent was not in place. A refusal is not a finding.

**Reasons and limits stated by S08**

| Kind | Code | Reason | What would resolve it |
| --- | --- | --- | --- |
| denial | consent_missing | Export blocked: level-2 content needs a live consent attestation, and none is on record. Add one, or export HPO terms and gene symbols only. | Record a consent attestation in an interactive session, or switch the export scope to level 1. |

### S15 Translation package

Status: NOT_RUN (upstream status BLOCKED)

This step did not run because an upstream step gave no answer. Nothing is shown for it, and its absence is not a finding.

**Reasons and limits stated by S15**

| Kind | Code | Reason | What would resolve it |
| --- | --- | --- | --- |
| not_run | upstream_no_answer | This step did not run because S08, which it depends on, gave no answer. | Resolve the upstream step S08; this step can run once it gives an answer. |

**Limits of this section**

- Prepared by the platform; nothing has been deposited, submitted or sent. Any deposit or submission is a human action.

## How to read this report

Section status: REPORTED

- This is a research findings report. It is not a clinical or laboratory report and must not be used for any decision about care.
- A gene or variant type missing from this report was not found, not covered or not assessed; the coverage table says which. Absence here is not evidence of absence in the person.
- A listed candidate is a hypothesis shown with its evidence. Its points tier is computed by the platform; it becomes a classification only if a named investigator records one.
- Abstained means the platform declined to answer at its stated error target. It does not mean that nothing is wrong.
- Investigator review is a research decision recorded by the named person. It is not a clinical sign-out, laboratory classification or signature on a clinical document.
- Secondary findings were not sought and no pharmacogenomic result is produced. This report says nothing about either.
- REPORTED means the step finished and its results are shown with their evidence and limits.
- ABSTAINED means the step declined to answer at its stated error target. The reason and what would resolve it are listed under Abstentions and limits.
- NOT_RUN means the step did not finish in this run. Nothing is shown for it, and its absence is not a finding.
- DENIED means the step was refused because a required permission or consent was not in place. Nothing is shown for it, and the refusal is not a finding.

**Limits of this section**

- No diagnosis is asserted by this document.
- No end-to-end error guarantee is claimed. Stage guarantees are listed as reported and were not composed.

## Data and model versions

Section status: REPORTED

**Models and guarantees as each step reported them**

| Step | Name | Model version | Guarantee |
| --- | --- | --- | --- |
| S01 | Deep phenotyping and candidate ranking | engine 0.1.0; lexical_matcher ILLUSTRATIVE-REVISION | stratum |
| S02 | Variant ingestion and QC | ingest 0.1.0 (SYNTHETIC) | none |
| S03 | Annotation and inheritance filtering | annotate 0.1.0 (SYNTHETIC) | none |
| S04 | Variant pathogenicity assessment | points scheme 0.1.0 (SYNTHETIC) | none |
| S05 | Phenotype-genotype reconciliation | reconciliation 0.1.0 (SYNTHETIC) | gate |
| S06 | Mechanism and functional evidence | mechanism 0.1.0 (SYNTHETIC) | none |
| S07 | Multi-omics corroboration | omics corroboration 0.1.0 (SYNTHETIC) | none |
| S08 | Unsolved-case routing | routing 0.1.0 (SYNTHETIC) | none |
| S09 | Target assessment | target assessment 0.1.0 (SYNTHETIC) | none |
| S10 | Structure and binding site | structure lookup 0.1.0 (SYNTHETIC) | none |
| S11 | Compound and repurposing retrieval | compound retrieval 0.1.0 (SYNTHETIC) | none |
| S12 | Virtual screening and affinity | affinity model 0.1.0 (SYNTHETIC) | none |
| S13 | Perturbation and simulation screens | perturbation screen 0.1.0 (SYNTHETIC) | none |
| S14 | Safety and liability screen | safety screen 0.1.0 (SYNTHETIC) | none |
| S16 | Pedigree construction and segregation | pedigree 0.1.0 (SYNTHETIC) | none |

**Resource versions read for this run**

| Resource | Version | Version kind | Published or observed | Retrieved | Licence class | Attribution | Pin |
| --- | --- | --- | --- | --- | --- | --- | --- |
| ClinGen dosage sensitivity (SYNTHETIC pin) | 2026-12-23 | observed_date | 2026-12-23 | 2026-12-23 | A | SYNTHETIC attribution for ClinGen dosage sensitivity (SYNTHETIC pin); a real run copies the registry's attribution text here without change. | pin-clingen |
| Compound activity database (SYNTHETIC pin) | synthetic-2026-12 | declared | 2026-12-01 | 2026-12-23 | B | SYNTHETIC attribution for Compound activity database (SYNTHETIC pin); a real run copies the registry's attribution text here without change. | pin-compounds |
| Population frequency table (SYNTHETIC) | synthetic-2026-12 | declared | 2026-12-01 | 2026-12-23 | B | SYNTHETIC attribution for Population frequency table (SYNTHETIC); a real run copies the registry's attribution text here without change. | pin-freq |
| GTEx (licence class D: id only, never cited by a row) | gtex_v8 | declared | 2026-06-01 | 2026-12-23 | D | SYNTHETIC attribution for GTEx (licence class D: id only, never cited by a row); a real run copies the registry's attribution text here without change. | pin-gtex |
| GWAS Catalog (SYNTHETIC pin) | 2026-12-23 | observed_date | 2026-12-23 | 2026-12-23 | A | SYNTHETIC attribution for GWAS Catalog (SYNTHETIC pin); a real run copies the registry's attribution text here without change. | pin-gwas |
| Human Phenotype Ontology | v2026-09-01 | declared | 2026-09-01 | 2026-12-23 | A | SYNTHETIC attribution for Human Phenotype Ontology; a real run copies the registry's attribution text here without change. | pin-hpo |
| HPO annotations | 2026-09-02 | observed_date | 2026-09-02 | 2026-12-23 | A | SYNTHETIC attribution for HPO annotations; a real run copies the registry's attribution text here without change. | pin-hpoa |
| Open Targets Platform (SYNTHETIC pin) | 26.09 | declared | 2026-09-24 | 2026-12-23 | A | SYNTHETIC attribution for Open Targets Platform (SYNTHETIC pin); a real run copies the registry's attribution text here without change. | pin-ot |
| Structure repository (SYNTHETIC pin) | synthetic-2026-12 | declared | 2026-12-01 | 2026-12-23 | A | SYNTHETIC attribution for Structure repository (SYNTHETIC pin); a real run copies the registry's attribution text here without change. | pin-struct |

**Limits of this section**

- A version label says which release of a resource or model was read. It does not say that the release was complete, current or free of errors.

## Provenance

Section status: REPORTED

**Identity of the run and of this document**

| Item | Value |
| --- | --- |
| Case id | SYNTH-CASE-001 |
| Run id | SYNTH-RUN-0003 |
| Knowledge as of | 2026-12-23 |
| Assembled at | 2026-12-23 |
| Input hash (sha256) | e7a6051bd3edbbcf6c38cfd29d1757247b34a4d0604edf232acbf8849d800300 |
| Content hash (sha256) | ae5e8a6fa0b4e2ac69f40a4eb4c941ced062b4ee6257019e4013646df2801a14 |
| Generator | genoarch_dossier 0.1.0 |
| Schema | genoarch.dossier/1 |

**Inputs this document was built from**

- S01_examples/S01_worked_example.synthetic.json
- S02_examples/S02_worked_example.synthetic.json
- S03_examples/synthetic_trio_output.json
- S04_examples/example_output.json
- S05_examples/example_answered.output.json
- S06_examples/S06_worked_example.synthetic.json
- S07_examples (skeleton outputs)
- S08_examples/example_denied.output.json
- S09_examples/S09_worked_example.synthetic.json
- S10_examples/example_answered.synthetic.json
- S11_examples/s11_fixture.synthetic.json
- S12_examples/S12_worked_example.synthetic.json
- S13_examples/S13_worked_example.synthetic.json
- S14_examples/S14_worked_example.synthetic.json
- S15_examples/S15_dossier.synthetic.json
- S16_examples/example_input.json
- S17_examples/s17_input.synthetic.json

**Limits of this section**

- Provenance identifies the inputs and software that produced this document. It does not vouch for the accuracy of the sources.

---

> **RESEARCH USE ONLY — NOT FOR CLINICAL USE**
>
> Genoarch is a research tool for generating hypotheses about biological mechanism in rare and undiagnosed disease. It is intended for use by researchers. It is not intended to diagnose, cure, mitigate, treat or prevent any disease in any individual, and not for use in clinical care or in any time-critical decision.
>
> Genoarch is not a medical device. It has not been reviewed, cleared or approved by the US Food and Drug Administration or any other regulator, and has not been clinically validated.
>
> Outputs are ranked hypotheses generated from public databases and statistical models. They are frequently incomplete and may be wrong. Each is shown with the evidence and sources that produced it so you can review that basis yourself. No output should be used to make a decision about any patient.
>
> Do not enter protected health information, personally identifiable information, or any data you are not authorised to disclose to a third party. See the Data Handling Statement.

AI-use disclosure: this document was assembled by deterministic software that uses no language model. Text from the pipeline steps is passed through as the steps wrote it. Models used by the steps are listed under Data and model versions. A manuscript that uses this document needs its own AI-use declaration by its authors.

This document has not been de-identified. A list of genes or variants can point to a person or to that person's relatives, so share it only with people who are entitled to see the case.

**Provenance footer**

- Case id: SYNTH-CASE-001
- Run id: SYNTH-RUN-0003
- Knowledge as of: 2026-12-23
- Assembled at: 2026-12-23
- Input hash (sha256): e7a6051bd3edbbcf6c38cfd29d1757247b34a4d0604edf232acbf8849d800300
- Content hash (sha256): ae5e8a6fa0b4e2ac69f40a4eb4c941ced062b4ee6257019e4013646df2801a14
- Generator: genoarch_dossier 0.1.0
- Schema: genoarch.dossier/1
