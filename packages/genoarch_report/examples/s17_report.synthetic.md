> **RESEARCH USE ONLY — NOT FOR CLINICAL USE**
>
> Genoarch is a research tool for generating hypotheses about biological mechanism in rare and undiagnosed disease. It is intended for use by researchers. It is not intended to diagnose, cure, mitigate, treat or prevent any disease in any individual, and not for use in clinical care or in any time-critical decision.
>
> Genoarch is not a medical device. It has not been reviewed, cleared or approved by the US Food and Drug Administration or any other regulator, and has not been clinically validated.
>
> Outputs are ranked hypotheses generated from public databases and statistical models. They are frequently incomplete and may be wrong. Each is shown with the evidence and sources that produced it so you can review that basis yourself. No output should be used to make a decision about any patient.
>
> Do not enter protected health information, personally identifiable information, or any data you are not authorised to disclose to a third party. See the Data Handling Statement.

# Research findings report

*SYNTHETIC EXAMPLE for the S17 spec. Invented genes (GENE\_A to GENE\_C), placeholder coordinates and accessions, invented numbers, hashes and reviewers. Not a real case. No validator, database or person was involved.*

## Run status

- Case: SYNTH-CASE-0001
- Run: SYNTH-RUN-0001
- Knowledge as of: 2026-12-23
- Assembled: 2026-12-23T12:00:00Z
- Composed status: candidate
- Answer withheld: yes
- Rule: monotone\_downgrade\_v1
- Composed guarantee: none claimed
- Routing status reported by S08: ANSWERED

The reconciliation stage answered for GENE\_A (SYNTH:0001), but S07 reports contradicted. This report therefore lists GENE\_A as a candidate and states no answer. This is a research-use-only result, not a diagnosis or clinical advice.

Downgraded by: S07 (contradicted)

- Supports: S06 (plausible)

This is a research findings report. It is not a clinical or laboratory report and must not be used for any decision about care.

No diagnosis is asserted by this document.

No end-to-end error guarantee is claimed. Stage guarantees are listed as reported and were not composed.

*Candidate hypotheses*

| Rank | Disease | Gene | Variants | Model-estimated probability | S06 | S07 |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | SYNTH:0001 | GENE\_A | 1-1000100-G-A, 1-1000900-T-C | 0.86 (calibrated\_marginal) | plausible | contradicted |
| 2 | SYNTH:0002 | GENE\_B | 2-2000200-C-T | 0.08 (reported\_by\_source) | unassessable | uninformative |
| 3 | SYNTH:0003 | GENE\_C | none | 0.03 (reported\_by\_source) | plausible | none |

Evidence that would change the status

- parental\_genotypes (S05): Parental genotypes would show whether the rank-1 variant is de novo (S04 resolving test).
- deeper\_rna\_coverage (S07): c1 allelic lane: at least 40 reads at the variant site
- investigator\_review (S17): 1 variants have no investigator review and 1 have a stale one.

## Abstentions and limits

Abstained means the platform declined to answer at its stated error target. It does not mean that nothing is wrong.

Every abstention, denial, step not run and limit from the stages, followed by the limits this report adds on its own account.

*Abstention ledger*

| Stage | Kind | Code | Message | Resolves with | Source |
| --- | --- | --- | --- | --- | --- |
| S07 | abstention | below\_threshold | c1 allelic lane: 8 reads at the variant site; calibrated power below gate | deeper\_rna\_coverage | S07/abstentions/0 |
| S06 | verdict | unassessable | S06 verdict unassessable for GENE\_B. |  | S06/payload/verdicts/1 |
| S06 | abstention | no\_evidence\_found | No consulted dataset covers the tissue implied by the phenotype (synthetic). | supply\_tissue\_expression | S06/payload/verdicts/1/abstentions/0 |
| S07 | lane | not\_testable | S07 allelic lane not testable: calibrated power below gate 0.5. |  | S07/payload/candidates/0/lanes/1 |
| S07 | lane | not\_testable | S07 all lane not testable: mechanism has no expected RNA or protein signature; absence cannot contradict. |  | S07/payload/candidates/1/lanes/0 |
| S17 | limit | stale\_signoff | The investigator review of 2-2000200-C-T was recorded on evidence that has since changed. | investigator\_review | S17/signoffs/so-0002 |
| S17 | limit | hgvs\_unvalidated | Nomenclature for 1-1000900-T-C has no passing validation record; coordinates are shown instead. | hgvs\_validation | S17/variants/1-1000900-T-C/nomenclature |
| S17 | limit | no\_review | No investigator review is recorded for 1-1000900-T-C. | investigator\_review | S17/variants/1-1000900-T-C/investigator\_review |
| S17 | limit | coverage\_unknown | GENE\_A: coverage state coverage\_unknown. | coverage\_report | S17/coverage/GENE\_A |
| S17 | limit | coverage\_unknown | GENE\_B: coverage state coverage\_unknown. | coverage\_report | S17/coverage/GENE\_B |
| S17 | limit | assessed\_with\_gaps | GENE\_C: coverage state assessed\_with\_gaps. | coverage\_report | S17/coverage/GENE\_C |
| S17 | limit | not\_assessed | structural\_and\_copy\_number was not assessed: no owning stage sent a successful result record. |  | S17/modalities/structural\_and\_copy\_number |
| S17 | limit | not\_assessed | repeat\_expansion was not assessed: no owning stage sent a successful result record. |  | S17/modalities/repeat\_expansion |
| S17 | limit | not\_assessed | mitochondrial\_genome was not assessed: no owning stage sent a successful result record. |  | S17/modalities/mitochondrial\_genome |
| S17 | limit | not\_assessed | mosaic\_variants was not assessed: no owning stage sent a successful result record. |  | S17/modalities/mosaic\_variants |
| S17 | limit | card\_incomplete | Method card not built: SYN2 lacks a failure class or an applicability limit. | method\_card | S17/method\_cards/SYN2 |
| S17 | limit | answer\_withheld | The composed status withholds an answer. |  | S17/verdict |
| S17 | limit | s08\_reads\_s05\_only | S08 reports ANSWERED because it reads the S05 gate only; the composed status here is lower. |  | S17/verdict |

*Unverified items*

| Pointer | Reason |
| --- | --- |
| S17/hgvs\_checks | validator records are synthetic; no validator was run |
| S07/payload/candidates | S07 candidate-to-S05 rank link is not in the S07 spec; S17 requires an explicit rank |

## Coverage and what was not tested

A gene or variant type missing from this report was not found, not covered or not assessed; the coverage table says which. Absence here is not evidence of absence in the person.

*Coverage by gene*

| Gene | State | Source | Detail |
| --- | --- | --- | --- |
| GENE\_A | coverage\_unknown |  |  |
| GENE\_B | coverage\_unknown |  |  |
| GENE\_C | assessed\_with\_gaps | S02c:synthetic-0009 | exons 2 and 5 below the run's depth threshold (synthetic) |

- No candidate variant passed the platform filters in GENE\_C. Coverage had gaps (exons 2 and 5 below the run's depth threshold (synthetic); S02c:synthetic-0009), so variants in those regions could not be seen. This is not an exclusion of any variant.

A gene with no coverage source reads coverage\_unknown.

*Modalities*

| Kind | State | Owning stages |
| --- | --- | --- |
| snv\_indel | assessed\_see\_gene\_coverage | S02, S03, S04 |
| structural\_and\_copy\_number | not\_assessed | S20 |
| repeat\_expansion | not\_assessed | none |
| mitochondrial\_genome | not\_assessed | none |
| mosaic\_variants | not\_assessed | none |

## Candidate variants

A listed candidate is a hypothesis shown with its evidence. Its points tier is computed by the platform; it becomes a classification only if a named investigator records one.

*Variant*

| Variant | Gene | Validated names | Points tier (platform) | Points total | Review |
| --- | --- | --- | --- | --- | --- |
| 1-1000100-G-A | GENE\_A | NM\_SYNTH0001.1:c.100G\>A, NM\_SYNTH0001.1:p.Gly34Arg | VUS | 4 | live |
| 2-2000200-C-T | GENE\_B | NM\_SYNTH0002.1:c.250C\>T, NM\_SYNTH0002.1:p.Arg84Cys | LP | 7 | stale |
| 1-1000900-T-C | GENE\_A | not\_printed\_unvalidated | VUS | 2 | not\_reviewed |

Points tier computed by the platform; not a classification.

## Investigator review

Investigator review is a research decision recorded by the named person. It is not a clinical sign-out, laboratory classification or signature on a clinical document.

Reviews: 1 live, 1 stale, 1 not reviewed, 3 variants in all.

*Review*

| Variant | Decision | Class | Reason code | Reviewer | Decided |
| --- | --- | --- | --- | --- | --- |
| 1-1000100-G-A | candidate | uncertain\_significance | evidence\_reviewed | Synthetic Reviewer A | 2026-12-22T15:04:00Z |

*Sign-off records*

| Record | Variant | State | Decision | Class | Reason code | Reviewer | Decided |
| --- | --- | --- | --- | --- | --- | --- | --- |
| so-0001 | 1-1000100-G-A | live | candidate | uncertain\_significance | evidence\_reviewed | Synthetic Reviewer A | 2026-12-22T15:04:00Z |
| so-0002 | 2-2000200-C-T | stale | candidate | not\_provided | segregation\_pending | Synthetic Reviewer B | 2026-12-10T09:30:00Z |

## How to read this report

- This is a research findings report. It is not a clinical or laboratory report and must not be used for any decision about care.
- No diagnosis is asserted by this document.
- No end-to-end error guarantee is claimed. Stage guarantees are listed as reported and were not composed.
- A gene or variant type missing from this report was not found, not covered or not assessed; the coverage table says which. Absence here is not evidence of absence in the person.
- A listed candidate is a hypothesis shown with its evidence. Its points tier is computed by the platform; it becomes a classification only if a named investigator records one.
- Abstained means the platform declined to answer at its stated error target. It does not mean that nothing is wrong.
- Investigator review is a research decision recorded by the named person. It is not a clinical sign-out, laboratory classification or signature on a clinical document.
- Secondary findings were not sought and no pharmacogenomic result is produced. This report says nothing about either.

Assembled by genoarch\_report 0.1.0; no clock, network or language model was used.

## Data and model versions

*Stages and model versions*

| Stage | State | Version |
| --- | --- | --- |
| S01 | SUCCEEDED | phenotype-ranker 0.1.0-spec (synthetic) |
| S02 | SUCCEEDED | none |
| S03 | SUCCEEDED | none |
| S04 | SUCCEEDED | points ruleset tavtigian2020\_points v1 (synthetic) |
| S05 | SUCCEEDED | reconcile 0.1.0-spec (no trained weights) |
| S06 | SUCCEEDED | none |
| S07 | SUCCEEDED | none |
| S08 | SUCCEEDED | none |

*Stage guarantees as reported (not composed)*

| Stage | Guarantee | Stratum | Calibration cases |
| --- | --- | --- | --- |
| S01 | none | none | none |
| S02 | none | none | none |
| S03 | none | none | none |
| S04 | none | none | none |
| S05 | marginal | SYNTH-stratum | 500 |
| S06 | none | none | none |
| S07 | cell | expr\|LoF\_NMD\|cultured\_fibroblast | 40 |
| S08 | none | none | none |

End-to-end guarantee: none claimed

*Resource versions*

| Resource | Version | Published | Age at as-of date (days) | Licence class | Attribution |
| --- | --- | --- | --- | --- | --- |
| hpo | v2026-09-01 | 2026-09-01 | 113 | B | Human Phenotype Ontology, release v2026-09-01 (synthetic attribution string) |
| clinvar | 2026-11 monthly release (synthetic label) | 2026-11-02 | 51 | B | ClinVar, NCBI (synthetic attribution string) |

*Nomenclature validators*

| Id | Version | Run on |
| --- | --- | --- |
| SYNTHETIC-validator | 0.0 | 2026-12-23 |

Template set: genoarch.report.templates 1 sha256:a0da6e85d90bdf8d68458dad32a38a97fc9abc3382081d6d4628e44f31b4bbfb

Items only the authors can supply

- study design and participants
- ethics and consent statement
- funding and conflicts
- AI-use declaration
- conclusions

### Method and validation card: SYN1@0.3.0

```text
<<CARD
Method card: SYN1 (version 0.3.0)
Intended use: Ranks invented candidates from invented terms for hypothesis generation.
Inputs: terms
Pins: HPO 2026-09-01 a1b2c3d4e5f6
Validation:
  top-1 rate: 0.50 (latest-release, 70% own-source overlap); 0.20 with the case's own source withheld (strict, provisional)
  gene top-1 rate: Figure withheld: no record shows how much of the test material shares a source with its answers.
  as-of top-1 rate: not measured on this release
  disease top-1 rate: Figure withheld: the matching figure with the case's own source removed is missing.
Known failure classes:
  Cases with very few terms are ranked from little evidence.
  A case whose source paper is in the index is ranked more easily than a new one.
Applicability limits:
  Not validated for cases outside the invented test population.
Research use only. This card describes a method; it is not a clinical validation.
CARD>>
```

sha256:329695f92f75ac8e05eaf9f0b76fcf2eefcf39de5650a5317f867a5d6a0dc2fa

### Method and validation card: SYN3@0.1.0

```text
<<CARD
Method card: SYN3 (version 0.1.0)
Intended use: Retrieves invented public records for a gene identifier.
Inputs: gene_id
Pins: none
Validation:
  records found: 12 (as-of 2026-12-02)
Known failure classes:
  Genes with no public record return nothing.
Applicability limits:
  Reads public records only; says nothing about a person.
Research use only. This card describes a method; it is not a clinical validation.
CARD>>
```

sha256:e0547f7c33d25b1d22251f5b60d2f447672d9fba7dd98d16768fe784f7fc7a31

## Provenance

Each claim below cites the evidence ids that support it; each evidence id resolves to a record of this run.

*Claims and their evidence*

| Id | Kind | Place in the report | Evidence |
| --- | --- | --- | --- |
| clm-0001 | coverage | /coverage/genes/2 | prov\_event:1101, prov\_event:2001, prov\_event:2002, prov\_event:2003, ledger:S17 |
| clm-0002 | hypothesis | /hypotheses/0 | prov\_event:3001, prov\_event:3002 |
| clm-0003 | number | /hypotheses/0/posterior | prov\_event:3001, prov\_event:3002 |
| clm-0004 | hypothesis | /hypotheses/1 | prov\_event:3001, prov\_event:3003 |
| clm-0005 | number | /hypotheses/1/posterior | prov\_event:3001, prov\_event:3003 |
| clm-0006 | hypothesis | /hypotheses/2 | prov\_event:3001 |
| clm-0007 | number | /hypotheses/2/posterior | prov\_event:3001 |
| clm-0008 | number | /pins/0/age\_days\_at\_asof | pin:41 |
| clm-0009 | number | /pins/1/age\_days\_at\_asof | pin:52 |
| clm-0010 | review | /variants/0/investigator\_review | prov\_event:2001, prov\_event:2002, prov\_event:2003 |
| clm-0011 | nomenclature | /variants/0/nomenclature | prov\_event:2001, prov\_event:2002, prov\_event:2003 |
| clm-0012 | assessment | /variants/0/platform\_assessment | prov\_event:2001, prov\_event:2002, prov\_event:2003 |
| clm-0013 | number | /variants/0/platform\_assessment/points\_total | prov\_event:2001, prov\_event:2002, prov\_event:2003 |
| clm-0014 | nomenclature | /variants/1/nomenclature | prov\_event:2001, prov\_event:2002, prov\_event:2003 |
| clm-0015 | assessment | /variants/1/platform\_assessment | prov\_event:2001, prov\_event:2002, prov\_event:2003 |
| clm-0016 | number | /variants/1/platform\_assessment/points\_total | prov\_event:2001, prov\_event:2002, prov\_event:2003 |
| clm-0017 | assessment | /variants/2/platform\_assessment | prov\_event:2001, prov\_event:2002, prov\_event:2003 |
| clm-0018 | number | /variants/2/platform\_assessment/points\_total | prov\_event:2001, prov\_event:2002, prov\_event:2003 |
| clm-0019 | verdict | /verdict | prov\_event:3001, prov\_event:3002, prov\_event:3003, prov\_event:5001, prov\_event:5002, ledger:S05 |
| clm-0020 | number | /verdict/resolving\_evidence/0/gain | prov\_event:3001, prov\_event:3002, prov\_event:3003 |
| clm-0021 | number | /verdict/resolving\_evidence/1/eig\_bits | prov\_event:5001, prov\_event:5002 |
| clm-0022 | number | /verdict/resolving\_evidence/1/power\_model | prov\_event:5001, prov\_event:5002 |
| clm-0023 | verdict | /verdict/supports/0 | prov\_event:4001 |

*Evidence index*

| Id | Kind | Stage | Source | Digest |
| --- | --- | --- | --- | --- |
| prov\_event:1101 | prov\_event | S02 | input\_envelope | none |
| prov\_event:2001 | prov\_event | S04 | input\_envelope | none |
| prov\_event:2002 | prov\_event | S04 | input\_envelope | none |
| prov\_event:2003 | prov\_event | S04 | input\_envelope | none |
| prov\_event:3001 | prov\_event | S05 | input\_envelope | none |
| prov\_event:3002 | prov\_event | S05 | input\_envelope | none |
| prov\_event:3003 | prov\_event | S05 | input\_envelope | none |
| prov\_event:4001 | prov\_event | S06 | input\_envelope | none |
| prov\_event:5001 | prov\_event | S07 | input\_envelope | none |
| prov\_event:5002 | prov\_event | S07 | input\_envelope | none |
| pin:41 | pin | none | pin\_table | none |
| pin:52 | pin | none | pin\_table | none |
| ledger:S05 | ledger | S05 | stage\_ledger | none |
| ledger:S17 | ledger | S17 | own\_ledger | none |

Content hash: sha256:2f199980f0d413a8ba119c6240efd94fad45a83924cccbae67744c4bd51a0b70

> **RESEARCH USE ONLY — NOT FOR CLINICAL USE**
>
> Genoarch is a research tool for generating hypotheses about biological mechanism in rare and undiagnosed disease. It is intended for use by researchers. It is not intended to diagnose, cure, mitigate, treat or prevent any disease in any individual, and not for use in clinical care or in any time-critical decision.
>
> Genoarch is not a medical device. It has not been reviewed, cleared or approved by the US Food and Drug Administration or any other regulator, and has not been clinically validated.
>
> Outputs are ranked hypotheses generated from public databases and statistical models. They are frequently incomplete and may be wrong. Each is shown with the evidence and sources that produced it so you can review that basis yourself. No output should be used to make a decision about any patient.
>
> Do not enter protected health information, personally identifiable information, or any data you are not authorised to disclose to a third party. See the Data Handling Statement.
