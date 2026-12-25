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

Case SYNTH-CASE-001; run SYNTH-RUN-0002; knowledge as of 2026-12-23; assembled 2026-12-23.

> SYNTHETIC EXAMPLE. Every name, identifier, number and date in this document is invented for testing; none is engine output or real data. It describes no real person and no real case.

**Contents and section states**

- Run status: REPORTED
- Abstentions and limits: REPORTED
- Coverage and what was not tested: REPORTED
- Candidate genes and diseases: ABSTAINED
- Candidate variants: REPORTED
- Investigator review: NOT_RUN
- Mechanism and functional evidence: NOT_RUN
- Targets, structure and existing compounds: NOT_RUN
- Routing and translation: NOT_RUN
- How to read this report: REPORTED
- Data and model versions: REPORTED
- Provenance: REPORTED

## Run status

Section status: REPORTED

Each step has its own status. Abstentions, denials, steps not run and stated limits are listed under Abstentions and limits.

**Status of each step in this run**

| Step | Name | Status | Upstream status |
| --- | --- | --- | --- |
| S01 | Deep phenotyping and candidate ranking | ABSTAINED | ABSTAINED |
| S02 | Variant ingestion and QC | REPORTED | SUCCEEDED |
| S03 | Annotation and inheritance filtering | REPORTED | SUCCEEDED |
| S04 | Variant pathogenicity assessment | REPORTED | SUCCEEDED |
| S05 | Phenotype-genotype reconciliation | NOT_RUN | BLOCKED |
| S06 | Mechanism and functional evidence | NOT_RUN | BLOCKED |
| S07 | Multi-omics corroboration | NOT_RUN | SKIPPED |
| S08 | Unsolved-case routing | NOT_RUN | BLOCKED |
| S09 | Target assessment | NOT_RUN | BLOCKED |
| S10 | Structure and binding site | NOT_RUN | BLOCKED |
| S11 | Compound and repurposing retrieval | NOT_RUN | BLOCKED |
| S12 | Virtual screening and affinity | NOT_RUN | BLOCKED |
| S13 | Perturbation and simulation screens | NOT_RUN | BLOCKED |
| S14 | Safety and liability screen | NOT_RUN | BLOCKED |
| S15 | Translation package | NOT_RUN | BLOCKED |
| S16 | Pedigree construction and segregation | REPORTED | SUCCEEDED |

**Limits of this section**

- This is a research findings report. It is not a clinical or laboratory report and must not be used for any decision about care.

## Abstentions and limits

Section status: REPORTED

**Abstentions, denials, steps not run and stated limits**

| Step | Kind | Code | Reason | What would resolve it |
| --- | --- | --- | --- | --- |
| S01 | abstention | SET_TOO_LARGE | These phenotypes do not separate the candidate diseases at your error budget (37 diseases remain plausible). Examining Seizure, Microcephaly or Hypotonia would narrow them most. | Examine Seizure, Microcephaly or Hypotonia, which would narrow the candidates most. |
| S05 | not_run | upstream_no_answer | This step did not run because S01, which it depends on, gave no answer. | Resolve the upstream step S01; this step can run once it gives an answer. |
| S06 | not_run | upstream_no_answer | This step did not run because S05, which it depends on, gave no answer. | Resolve the upstream step S05; this step can run once it gives an answer. |
| S07 | not_run | no_omics_supplied | This step was skipped because no omics data were supplied. | The step stated no action that would resolve this. |
| S08 | not_run | upstream_no_answer | This step did not run because S05, which it depends on, gave no answer. | Resolve the upstream step S05; this step can run once it gives an answer. |
| S09 | not_run | upstream_no_answer | This step did not run because S05, which it depends on, gave no answer. | Resolve the upstream step S05; this step can run once it gives an answer. |
| S10 | not_run | upstream_no_answer | This step did not run because S05, which it depends on, gave no answer. | Resolve the upstream step S05; this step can run once it gives an answer. |
| S11 | not_run | upstream_no_answer | This step did not run because S05, which it depends on, gave no answer. | Resolve the upstream step S05; this step can run once it gives an answer. |
| S12 | not_run | upstream_no_answer | This step did not run because S05, which it depends on, gave no answer. | Resolve the upstream step S05; this step can run once it gives an answer. |
| S13 | not_run | upstream_no_answer | This step did not run because S05, which it depends on, gave no answer. | Resolve the upstream step S05; this step can run once it gives an answer. |
| S14 | not_run | upstream_no_answer | This step did not run because S05, which it depends on, gave no answer. | Resolve the upstream step S05; this step can run once it gives an answer. |
| S15 | not_run | upstream_no_answer | This step did not run because S05, which it depends on, gave no answer. | Resolve the upstream step S05; this step can run once it gives an answer. |
| REVIEW | not_run | no_review_recorded | No investigator review had been recorded when this dossier was assembled. Every candidate variant is shown as not reviewed. | A named investigator records a decision in a human session. The platform never records one. |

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

Section status: ABSTAINED

At least one step in this section abstained, so the section is incomplete.

### S01 Deep phenotyping and candidate ranking

Status: ABSTAINED (upstream status ABSTAINED)

This step declined to answer at its stated error target.

**Reasons and limits stated by S01**

| Kind | Code | Reason | What would resolve it |
| --- | --- | --- | --- |
| abstention | SET_TOO_LARGE | These phenotypes do not separate the candidate diseases at your error budget (37 diseases remain plausible). Examining Seizure, Microcephaly or Hypotonia would narrow them most. | Examine Seizure, Microcephaly or Hypotonia, which would narrow the candidates most. |

### S05 Phenotype-genotype reconciliation

Status: NOT_RUN (upstream status BLOCKED)

This step did not run because an upstream step gave no answer. Nothing is shown for it, and its absence is not a finding.

**Reasons and limits stated by S05**

| Kind | Code | Reason | What would resolve it |
| --- | --- | --- | --- |
| not_run | upstream_no_answer | This step did not run because S01, which it depends on, gave no answer. | Resolve the upstream step S01; this step can run once it gives an answer. |

**Limits of this section**

- Listed genes and diseases are hypotheses shown with the evidence behind them. A list is not a diagnosis, and a gene or disease that is missing from it was not shown to be unrelated to the person.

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

Section status: NOT_RUN

No investigator review had been recorded when this dossier was assembled. Every candidate variant is shown as not reviewed.

**Why no review is shown**

| Kind | Code | Reason | What would resolve it |
| --- | --- | --- | --- |
| not_run | no_review_recorded | No investigator review had been recorded when this dossier was assembled. Every candidate variant is shown as not reviewed. | A named investigator records a decision in a human session. The platform never records one. |

**Limits of this section**

- Investigator review is a research decision recorded by the named person. It is not a clinical sign-out, laboratory classification or signature on a clinical document.

## Mechanism and functional evidence

Section status: NOT_RUN

At least one step in this section did not run, so the section is incomplete.

### S06 Mechanism and functional evidence

Status: NOT_RUN (upstream status BLOCKED)

This step did not run because an upstream step gave no answer. Nothing is shown for it, and its absence is not a finding.

**Reasons and limits stated by S06**

| Kind | Code | Reason | What would resolve it |
| --- | --- | --- | --- |
| not_run | upstream_no_answer | This step did not run because S05, which it depends on, gave no answer. | Resolve the upstream step S05; this step can run once it gives an answer. |

### S07 Multi-omics corroboration

Status: NOT_RUN (upstream status SKIPPED)

This step was skipped because its precondition did not apply. Nothing is shown for it, and its absence is not a finding.

**Reasons and limits stated by S07**

| Kind | Code | Reason | What would resolve it |
| --- | --- | --- | --- |
| not_run | no_omics_supplied | This step was skipped because no omics data were supplied. | The step stated no action that would resolve this. |

**Limits of this section**

- Mechanism and functional evidence is hypothesis-generating. Evidence that favours a mechanism does not prove it, and evidence that does not favour a mechanism does not rule it out.

## Targets, structure and existing compounds

Section status: NOT_RUN

At least one step in this section did not run, so the section is incomplete.

### S09 Target assessment

Status: NOT_RUN (upstream status BLOCKED)

This step did not run because an upstream step gave no answer. Nothing is shown for it, and its absence is not a finding.

**Reasons and limits stated by S09**

| Kind | Code | Reason | What would resolve it |
| --- | --- | --- | --- |
| not_run | upstream_no_answer | This step did not run because S05, which it depends on, gave no answer. | Resolve the upstream step S05; this step can run once it gives an answer. |

### S10 Structure and binding site

Status: NOT_RUN (upstream status BLOCKED)

This step did not run because an upstream step gave no answer. Nothing is shown for it, and its absence is not a finding.

**Reasons and limits stated by S10**

| Kind | Code | Reason | What would resolve it |
| --- | --- | --- | --- |
| not_run | upstream_no_answer | This step did not run because S05, which it depends on, gave no answer. | Resolve the upstream step S05; this step can run once it gives an answer. |

### S11 Compound and repurposing retrieval

Status: NOT_RUN (upstream status BLOCKED)

This step did not run because an upstream step gave no answer. Nothing is shown for it, and its absence is not a finding.

**Reasons and limits stated by S11**

| Kind | Code | Reason | What would resolve it |
| --- | --- | --- | --- |
| not_run | upstream_no_answer | This step did not run because S05, which it depends on, gave no answer. | Resolve the upstream step S05; this step can run once it gives an answer. |

### S12 Virtual screening and affinity

Status: NOT_RUN (upstream status BLOCKED)

This step did not run because an upstream step gave no answer. Nothing is shown for it, and its absence is not a finding.

**Reasons and limits stated by S12**

| Kind | Code | Reason | What would resolve it |
| --- | --- | --- | --- |
| not_run | upstream_no_answer | This step did not run because S05, which it depends on, gave no answer. | Resolve the upstream step S05; this step can run once it gives an answer. |

### S13 Perturbation and simulation screens

Status: NOT_RUN (upstream status BLOCKED)

This step did not run because an upstream step gave no answer. Nothing is shown for it, and its absence is not a finding.

**Reasons and limits stated by S13**

| Kind | Code | Reason | What would resolve it |
| --- | --- | --- | --- |
| not_run | upstream_no_answer | This step did not run because S05, which it depends on, gave no answer. | Resolve the upstream step S05; this step can run once it gives an answer. |

### S14 Safety and liability screen

Status: NOT_RUN (upstream status BLOCKED)

This step did not run because an upstream step gave no answer. Nothing is shown for it, and its absence is not a finding.

**Reasons and limits stated by S14**

| Kind | Code | Reason | What would resolve it |
| --- | --- | --- | --- |
| not_run | upstream_no_answer | This step did not run because S05, which it depends on, gave no answer. | Resolve the upstream step S05; this step can run once it gives an answer. |

**Limits of this section**

- Targets, structures and existing compounds are listed from public sources for retrieval and planning only. This report does not create or modify any compound, and it is not guidance for any person.

## Routing and translation

Section status: NOT_RUN

At least one step in this section did not run, so the section is incomplete.

### S08 Unsolved-case routing

Status: NOT_RUN (upstream status BLOCKED)

This step did not run because an upstream step gave no answer. Nothing is shown for it, and its absence is not a finding.

**Reasons and limits stated by S08**

| Kind | Code | Reason | What would resolve it |
| --- | --- | --- | --- |
| not_run | upstream_no_answer | This step did not run because S05, which it depends on, gave no answer. | Resolve the upstream step S05; this step can run once it gives an answer. |

### S15 Translation package

Status: NOT_RUN (upstream status BLOCKED)

This step did not run because an upstream step gave no answer. Nothing is shown for it, and its absence is not a finding.

**Reasons and limits stated by S15**

| Kind | Code | Reason | What would resolve it |
| --- | --- | --- | --- |
| not_run | upstream_no_answer | This step did not run because S05, which it depends on, gave no answer. | Resolve the upstream step S05; this step can run once it gives an answer. |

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
| Run id | SYNTH-RUN-0002 |
| Knowledge as of | 2026-12-23 |
| Assembled at | 2026-12-23 |
| Input hash (sha256) | d3f35d0e410c9d815a64e9e3dcdc5309b989651796cac37d7ac4144bdbe46746 |
| Content hash (sha256) | 9dde7b98e92a4a638bbfb7eb1644182fba2827a2bebb9a797aff5bb97a9a3ab2 |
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
- Run id: SYNTH-RUN-0002
- Knowledge as of: 2026-12-23
- Assembled at: 2026-12-23
- Input hash (sha256): d3f35d0e410c9d815a64e9e3dcdc5309b989651796cac37d7ac4144bdbe46746
- Content hash (sha256): 9dde7b98e92a4a638bbfb7eb1644182fba2827a2bebb9a797aff5bb97a9a3ab2
- Generator: genoarch_dossier 0.1.0
- Schema: genoarch.dossier/1
