SYNTHETIC, not a real person. Invented genes, diseases and records; no real patient data; research use only.

# S18 feasibility note: GENE_A / SYNTH:DIS_A

Research use only. Internal profile. Target T1. Knowledge as of 2026-12-23.

State: NOTE_ISSUED

## Gene facts

- MANE Select: SYNTH:TX_3100; CDS length 3100 nt; coding exons 12; genomic span 45000 nt; isoform scope mane_select_only

## Rows (S09 states, copied unchanged)

| Row | Family | S09 state | Unmet conditions |
|---|---|---|---|
| augment_or_replace | replacement | conditional | delivery_feasible, coding_sequence_fits_vector |
| potentiate_correct_readthrough | small_molecule | supported | none |
| redirect_splicing | oligonucleotide | conditional | frame_preserved_if_skipping |
| allele_selective_reduction | oligonucleotide | blocked | none |
| total_reduction | oligonucleotide | blocked | none |
| substrate_or_pathway_offset | small_molecule | supported | none |

Mechanism assumed by the rows (S09's own): set LoF; tier 2; inheritance AR

## Public evidence by row

### augment_or_replace (conditional)

- Sensitivity warnings (9a): S09A-INCREASE_WITH_TS
- Reach (9b), tissue UBERON:9999991: conditional; conditions: tissue_in_documented_reach met (assumed), target_expressed_in_tissue met; flags: S09B-RULE_UNREVIEWED
- Criteria (9c): not applicable family
- Precedent (counts per rung, never summed): literature 1; individual-patient reports 0; registered interventional 0, observational 0; status ok

### potentiate_correct_readthrough (supported)

- Sensitivity warnings (9a): none
- Reach (9b), tissue UBERON:9999991: not_assessable; conditions: none; flags: none
- Criteria (9c): not applicable family
- Precedent (counts per rung, never summed): literature 0; individual-patient reports 0; registered interventional 0, observational 0; status none_retrieved
  - No records were retrieved for this query on this date. This is not evidence that none exist.

### redirect_splicing (conditional)

- Sensitivity warnings (9a): none
- Reach (9b), tissue UBERON:9999991: conditional; conditions: tissue_in_documented_reach met (assumed), target_expressed_in_tissue met; flags: S09B-RULE_UNREVIEWED
- Criteria (9c): splice_correction partly_met, exon_skipping not_met
- Precedent (counts per rung, never summed): literature 2; individual-patient reports 1; registered interventional 1, observational 0; status ok

### substrate_or_pathway_offset (supported)

- Sensitivity warnings (9a): none
- Reach (9b), tissue UBERON:9999991: not_assessable; conditions: none; flags: none
- Criteria (9c): not applicable family
- Precedent: not assessable for this row

## Population frame and therapy on record (echoed from S21, unchanged)

- population: {"epidemiology": {"band_per_100k": "0.1 to 1"}, "population": {"counts": {"lower_bound": true, "n_variant_observations": 2, "unit": "independent_reported_observations"}, "frame": {"label": "individualized", "rule_id": "SYN-FRAME-1"}}}
- therapy_on_record: {"rows": [], "scope": {"searched_on": "2026-12-23", "sources": ["synthetic_seed"]}, "status": "NO_THERAPY_FOUND_IN_SCOPE"}

## Pointers to regulatory documents

- US-PLAUSIBLE-MECHANISM-DRAFT: table SYN-reg-0.1; verified yes; signed off no
- US-INDIVIDUALIZED-ASO-DRAFT: table SYN-reg-0.1; verified yes; signed off no
- US-ORPHAN-DESIGNATION: table SYN-reg-0.1; verified yes; signed off no

## Retrieval bookkeeping

- Egress ceiling E2; sources {"pubmed": "ok", "registry": "ok"}; linked paper and registry pairs 1
- Excluded: after the as-of date 1; undated 0
- Unattributed: family_only_literature 1, no_technology_term_registered 1, technology_unverified_registered 1

## Evidence register (source, version, date)

| Id | Kind | Source | Version | Date | As-of precision | State |
|---|---|---|---|---|---|---|
| gene_size | gene_size | MANE Select annotation pin (SF5) | pin:101 | none | exact | ok |
| document:US-INDIVIDUALIZED-ASO-DRAFT | regulatory_pointer | S15 regulatory table | SYN-reg-0.1 | 2026-12-23 | exact | ok |
| document:US-ORPHAN-DESIGNATION | regulatory_pointer | S15 regulatory table | SYN-reg-0.1 | 2026-12-23 | exact | ok |
| document:US-PLAUSIBLE-MECHANISM-DRAFT | regulatory_pointer | S15 regulatory table | SYN-reg-0.1 | 2026-12-23 | exact | ok |
| population_frame | population_frame | S21 population frame (echoed) | none | none | not_dated | ok |
| therapy_on_record | therapy_on_record | S21 therapy triage (echoed) | none | 2026-12-23 | exact | ok |
| augment_or_replace:reach:UBERON:9999991 | tissue_reach | S09 9b reach_map | SYN-0.1 | none | not_dated | ok |
| augment_or_replace:sensitivity:S09A-INCREASE_WITH_TS | sensitivity_warning | S09 9a mechanism_map | none | none | not_dated | ok |
| augment_or_replace:precedent_literature | precedent_literature | PubMed (E-utilities) | none | 2026-12-23 | approximate | ok |
| augment_or_replace:precedent_registered | precedent_registered | ClinicalTrials.gov shared snapshot | none | 2026-12-23 | existence_only | none_retrieved |
| potentiate_correct_readthrough:reach:UBERON:9999991 | tissue_reach | S09 9b reach_map | SYN-0.1 | none | not_dated | not_assessable |
| potentiate_correct_readthrough:precedent_literature | precedent_literature | PubMed (E-utilities) | none | 2026-12-23 | approximate | none_retrieved |
| potentiate_correct_readthrough:precedent_registered | precedent_registered | ClinicalTrials.gov shared snapshot | none | 2026-12-23 | existence_only | none_retrieved |
| redirect_splicing:reach:UBERON:9999991 | tissue_reach | S09 9b reach_map | SYN-0.1 | none | not_dated | ok |
| redirect_splicing:criteria:exon_skipping | criteria_category | SYNTHETIC placeholder criteria | SYN-1 | none | not_dated | ok |
| redirect_splicing:criteria:splice_correction | criteria_category | SYNTHETIC placeholder criteria | SYN-1 | none | not_dated | ok |
| redirect_splicing:precedent_literature | precedent_literature | PubMed (E-utilities) | none | 2026-12-23 | approximate | ok |
| redirect_splicing:precedent_registered | precedent_registered | ClinicalTrials.gov shared snapshot | none | 2026-12-23 | existence_only | ok |
| substrate_or_pathway_offset:reach:UBERON:9999991 | tissue_reach | S09 9b reach_map | SYN-0.1 | none | not_dated | not_assessable |
| substrate_or_pathway_offset:precedent_literature | precedent_literature | PubMed (E-utilities) | none | none | approximate | not_assessable |
| substrate_or_pathway_offset:precedent_registered | precedent_registered | ClinicalTrials.gov shared snapshot | none | none | existence_only | not_assessable |

## Not assessed in this version

- null_genotype_immunogenicity (G02-007): Not assessed in this version. An empty slot is not a finding.
- allele_linkage_phasing (G02-009): Not assessed in this version. An empty slot is not a finding.
- cell_type_resolved_expression (G02-012): Not assessed in this version. An empty slot is not a finding.

## Standing lines

- UNVERIFIED:precedent_recall:retrieval_recall_unmeasured
- UNVERIFIED:s09_table:expert_sign_off_pending
- UNVERIFIED:technology_vocabulary:reviewer_sign_off_pending

## Fixed lines

Genome editing is not assessed in this version.

This note lists public evidence only. Whether any gene-directed approach is worth pursuing is a question for a clinical geneticist and the treating team.

Research use only; not a treatment recommendation.

---

# S18 feasibility note: GENE_B / SYNTH:DIS_B

Research use only. Internal profile. Target T2. Knowledge as of 2026-12-23.

State: NOTE_ISSUED

## Gene facts

- MANE Select: SYNTH:TX_5200; CDS length 5200 nt; coding exons 20; genomic span 90000 nt; isoform scope mane_select_only

## Rows (S09 states, copied unchanged)

| Row | Family | S09 state | Unmet conditions |
|---|---|---|---|
| augment_or_replace | replacement | blocked | none |
| potentiate_correct_readthrough | small_molecule | blocked | none |
| redirect_splicing | oligonucleotide | not_offered | none |
| allele_selective_reduction | oligonucleotide | conditional | mutant_allele_distinguishable |
| total_reduction | oligonucleotide | conditional | partial_loss_tolerated |
| substrate_or_pathway_offset | small_molecule | conditional | pathway_context_available |

Mechanism assumed by the rows (S09's own): set GoF; tier 2; inheritance AD

## Public evidence by row

### allele_selective_reduction (conditional)

- Sensitivity warnings (9a): none
- Reach (9b), tissue UBERON:9999991: conditional; conditions: tissue_in_documented_reach met (assumed), target_expressed_in_tissue met; flags: S09B-RULE_UNREVIEWED
- Criteria (9c): rna_knockdown partly_met
- Precedent (counts per rung, never summed): literature 1; individual-patient reports 1; registered interventional 0, observational 0; status ok

### total_reduction (conditional)

- Sensitivity warnings (9a): none
- Reach (9b), tissue UBERON:9999991: conditional; conditions: tissue_in_documented_reach met (assumed), target_expressed_in_tissue met; flags: S09B-RULE_UNREVIEWED
- Criteria (9c): rna_knockdown partly_met
- Precedent (counts per rung, never summed): literature 0; individual-patient reports 0; registered interventional 1, observational 0; status ok

### substrate_or_pathway_offset (conditional)

- Sensitivity warnings (9a): none
- Reach (9b), tissue UBERON:9999991: not_assessable; conditions: none; flags: none
- Criteria (9c): not applicable family
- Precedent: not assessable for this row

## Records that match a row the table does not offer

- augment_or_replace (blocked): relation to S09 inconsistent; records SYN-PM-0007
  - Public records name an approach that the target assessment table blocks for this mechanism. The table state is unchanged; the records are listed for a person to review.

## Population frame and therapy on record (echoed from S21, unchanged)

- population: {"epidemiology": {"band_per_100k": "0.1 to 1"}, "population": {"counts": {"lower_bound": true, "n_variant_observations": 2, "unit": "independent_reported_observations"}, "frame": {"label": "individualized", "rule_id": "SYN-FRAME-1"}}}
- therapy_on_record: {"rows": [], "scope": {"searched_on": "2026-12-23", "sources": ["synthetic_seed"]}, "status": "NO_THERAPY_FOUND_IN_SCOPE"}

## Pointers to regulatory documents

- none shown

## Retrieval bookkeeping

- Egress ceiling E2; sources {"pubmed": "ok", "registry": "ok"}; linked paper and registry pairs 0
- Excluded: after the as-of date 0; undated 0
- Unattributed: family_only_literature 0, no_technology_term_registered 0, technology_unverified_registered 0

## Evidence register (source, version, date)

| Id | Kind | Source | Version | Date | As-of precision | State |
|---|---|---|---|---|---|---|
| gene_size | gene_size | MANE Select annotation pin (SF5) | pin:101 | none | exact | ok |
| population_frame | population_frame | S21 population frame (echoed) | none | none | not_dated | ok |
| therapy_on_record | therapy_on_record | S21 therapy triage (echoed) | none | 2026-12-23 | exact | ok |
| allele_selective_reduction:reach:UBERON:9999991 | tissue_reach | S09 9b reach_map | SYN-0.1 | none | not_dated | ok |
| allele_selective_reduction:criteria:rna_knockdown | criteria_category | SYNTHETIC placeholder criteria | SYN-1 | none | not_dated | ok |
| allele_selective_reduction:precedent_literature | precedent_literature | PubMed (E-utilities) | none | 2026-12-23 | approximate | ok |
| allele_selective_reduction:precedent_registered | precedent_registered | ClinicalTrials.gov shared snapshot | none | 2026-12-23 | existence_only | none_retrieved |
| total_reduction:reach:UBERON:9999991 | tissue_reach | S09 9b reach_map | SYN-0.1 | none | not_dated | ok |
| total_reduction:criteria:rna_knockdown | criteria_category | SYNTHETIC placeholder criteria | SYN-1 | none | not_dated | ok |
| total_reduction:precedent_literature | precedent_literature | PubMed (E-utilities) | none | 2026-12-23 | approximate | none_retrieved |
| total_reduction:precedent_registered | precedent_registered | ClinicalTrials.gov shared snapshot | none | 2026-12-23 | existence_only | ok |
| substrate_or_pathway_offset:reach:UBERON:9999991 | tissue_reach | S09 9b reach_map | SYN-0.1 | none | not_dated | not_assessable |
| substrate_or_pathway_offset:precedent_literature | precedent_literature | PubMed (E-utilities) | none | none | approximate | not_assessable |
| substrate_or_pathway_offset:precedent_registered | precedent_registered | ClinicalTrials.gov shared snapshot | none | none | existence_only | not_assessable |

## Not assessed in this version

- null_genotype_immunogenicity (G02-007): Not assessed in this version. An empty slot is not a finding.
- allele_linkage_phasing (G02-009): Not assessed in this version. An empty slot is not a finding.
- cell_type_resolved_expression (G02-012): Not assessed in this version. An empty slot is not a finding.

## Standing lines

- UNVERIFIED:precedent_recall:retrieval_recall_unmeasured
- UNVERIFIED:s09_table:expert_sign_off_pending
- UNVERIFIED:technology_vocabulary:reviewer_sign_off_pending

## Fixed lines

Genome editing is not assessed in this version.

This note lists public evidence only. Whether any gene-directed approach is worth pursuing is a question for a clinical geneticist and the treating team.

Research use only; not a treatment recommendation.

---

# S18 feasibility note: GENE_C / SYNTH:DIS_C

Research use only. Internal profile. Target T3. Knowledge as of 2026-12-23.

State: SKIPPED

Upstream (S09) code: MECHANISM_UNKNOWN

The target assessment step abstained, so this screen did not run and made no outbound query. The upstream code is carried unchanged.

Resolves with: run_upstream_step

## Fixed lines

Research use only; not a treatment recommendation.

---

# S18 feasibility note: GENE_D / SYNTH:DIS_D

Research use only. Internal profile. Target T4. Knowledge as of 2026-12-23.

State: NOT_OFFERED

## Gene facts

- MANE Select: SYNTH:TX_2400; CDS length 2400 nt; coding exons 8; genomic span 20000 nt; isoform scope mane_select_only

## Rows (S09 states, copied unchanged)

| Row | Family | S09 state | Unmet conditions |
|---|---|---|---|
| augment_or_replace | replacement | blocked | none |
| potentiate_correct_readthrough | small_molecule | blocked | none |
| redirect_splicing | oligonucleotide | not_offered | none |
| allele_selective_reduction | oligonucleotide | not_applicable | none |
| total_reduction | oligonucleotide | not_applicable | none |
| substrate_or_pathway_offset | small_molecule | not_offered | none |

Mechanism assumed by the rows (S09's own): set DN; tier 2; inheritance AD

The target assessment table offers no row for this mechanism and these facts. This is a finding of the table, not a statement about the disease.

## Evidence register (source, version, date)

| Id | Kind | Source | Version | Date | As-of precision | State |
|---|---|---|---|---|---|---|
| gene_size | gene_size | MANE Select annotation pin (SF5) | pin:101 | none | exact | ok |

## Not assessed in this version

- null_genotype_immunogenicity (G02-007): Not assessed in this version. An empty slot is not a finding.
- allele_linkage_phasing (G02-009): Not assessed in this version. An empty slot is not a finding.
- cell_type_resolved_expression (G02-012): Not assessed in this version. An empty slot is not a finding.

## Standing lines

- UNVERIFIED:technology_vocabulary:reviewer_sign_off_pending
- UNVERIFIED:precedent_recall:retrieval_recall_unmeasured
- UNVERIFIED:s09_table:expert_sign_off_pending

## Fixed lines

Genome editing is not assessed in this version.

Research use only; not a treatment recommendation.

---

# S18 feasibility note: GENE_E / SYNTH:DIS_E

Research use only. Internal profile. Target T5. Knowledge as of 2026-12-23.

State: ABSTAINED

Abstention code: NO_TISSUE

No affected tissue is on record for this gene and disease, so this screen cannot show where an approach would need to act or whether the gene is expressed there, and it has not issued a feasibility note. Gene-level facts are shown with sources and dates. Research use only; not a treatment recommendation.

Resolves with: provide_affected_tissue, run_upstream_step

## Gene facts

- MANE Select: SYNTH:TX_1800; CDS length 1800 nt; coding exons 6; genomic span 15000 nt; isoform scope mane_select_only

## Evidence register (source, version, date)

| Id | Kind | Source | Version | Date | As-of precision | State |
|---|---|---|---|---|---|---|
| gene_size | gene_size | MANE Select annotation pin (SF5) | pin:101 | none | exact | ok |

## Standing lines

- UNVERIFIED:technology_vocabulary:reviewer_sign_off_pending
- UNVERIFIED:precedent_recall:retrieval_recall_unmeasured
- UNVERIFIED:s09_table:expert_sign_off_pending

## Fixed lines

Research use only; not a treatment recommendation.

---

# S18 feasibility note: GENE_G / SYNTH:DIS_G

Research use only. Internal profile. Target T6. Knowledge as of 2026-12-23.

State: NOTE_WITH_GAPS

## Gene facts

- MANE Select: SYNTH:TX_4100; CDS length 4100 nt; coding exons 15; genomic span 60000 nt; isoform scope mane_select_only

## Rows (S09 states, copied unchanged)

| Row | Family | S09 state | Unmet conditions |
|---|---|---|---|
| augment_or_replace | replacement | conditional | delivery_feasible, coding_sequence_fits_vector |
| potentiate_correct_readthrough | small_molecule | conditional | residual_protein_or_premature_stop |
| redirect_splicing | oligonucleotide | conditional | variant_alters_splicing_with_evidence, frame_preserved_if_skipping |
| allele_selective_reduction | oligonucleotide | blocked | none |
| total_reduction | oligonucleotide | blocked | none |
| substrate_or_pathway_offset | small_molecule | conditional | pathway_context_available |

Mechanism assumed by the rows (S09's own): set LoF; tier 2; inheritance AR

## Public evidence by row

### augment_or_replace (conditional)

- Sensitivity warnings (9a): none
- Reach (9b), tissue UBERON:9999991: conditional; conditions: tissue_in_documented_reach met (assumed), target_expressed_in_tissue met; flags: S09B-RULE_UNREVIEWED
- Criteria (9c): not applicable family
- Precedent (counts per rung, never summed): literature not assessed; individual-patient reports not assessed; registered interventional 0, observational 0; status partial
  - The lookup failed, so this item is not assessed. A failed lookup is not a negative result.

### potentiate_correct_readthrough (conditional)

- Sensitivity warnings (9a): none
- Reach (9b), tissue UBERON:9999991: not_assessable; conditions: none; flags: none
- Criteria (9c): not applicable family
- Precedent (counts per rung, never summed): literature not assessed; individual-patient reports not assessed; registered interventional 0, observational 0; status partial
  - The lookup failed, so this item is not assessed. A failed lookup is not a negative result.

### redirect_splicing (conditional)

- Sensitivity warnings (9a): none
- Reach (9b), tissue UBERON:9999991: not_assessable; conditions: none; flags: none
- Criteria (9c): splice_correction cannot_assess, exon_skipping cannot_assess
- Precedent (counts per rung, never summed): literature not assessed; individual-patient reports not assessed; registered interventional 0, observational 0; status partial
  - The lookup failed, so this item is not assessed. A failed lookup is not a negative result.

### substrate_or_pathway_offset (conditional)

- Sensitivity warnings (9a): none
- Reach (9b), tissue UBERON:9999991: not_assessable; conditions: none; flags: none
- Criteria (9c): not applicable family
- Precedent: not assessable for this row

## Pointers to regulatory documents

- none shown

## Retrieval bookkeeping

- Egress ceiling E2; sources {"pubmed": "error", "registry": "ok"}; linked paper and registry pairs 0
- Excluded: after the as-of date 0; undated 0
- Unattributed: family_only_literature 0, no_technology_term_registered 0, technology_unverified_registered 0

## Gaps (typed, never zero)

- precedent:augment_or_replace: partial; resolves with search_another_source, enable_trial_lookup
- precedent:potentiate_correct_readthrough: partial; resolves with search_another_source, enable_trial_lookup
- precedent:redirect_splicing: partial; resolves with search_another_source, enable_trial_lookup

## Evidence register (source, version, date)

| Id | Kind | Source | Version | Date | As-of precision | State |
|---|---|---|---|---|---|---|
| gene_size | gene_size | MANE Select annotation pin (SF5) | pin:101 | none | exact | ok |
| augment_or_replace:reach:UBERON:9999991 | tissue_reach | S09 9b reach_map | SYN-0.1 | none | not_dated | ok |
| augment_or_replace:precedent_literature | precedent_literature | PubMed (E-utilities) | none | none | approximate | NOT_ASSESSED_ERROR |
| augment_or_replace:precedent_registered | precedent_registered | ClinicalTrials.gov shared snapshot | none | 2026-12-23 | existence_only | none_retrieved |
| potentiate_correct_readthrough:reach:UBERON:9999991 | tissue_reach | S09 9b reach_map | SYN-0.1 | none | not_dated | not_assessable |
| potentiate_correct_readthrough:precedent_literature | precedent_literature | PubMed (E-utilities) | none | none | approximate | NOT_ASSESSED_ERROR |
| potentiate_correct_readthrough:precedent_registered | precedent_registered | ClinicalTrials.gov shared snapshot | none | 2026-12-23 | existence_only | none_retrieved |
| redirect_splicing:reach:UBERON:9999991 | tissue_reach | S09 9b reach_map | SYN-0.1 | none | not_dated | not_assessable |
| redirect_splicing:criteria:exon_skipping | criteria_category | SYNTHETIC placeholder criteria | SYN-1 | none | not_dated | not_assessable |
| redirect_splicing:criteria:splice_correction | criteria_category | SYNTHETIC placeholder criteria | SYN-1 | none | not_dated | not_assessable |
| redirect_splicing:precedent_literature | precedent_literature | PubMed (E-utilities) | none | none | approximate | NOT_ASSESSED_ERROR |
| redirect_splicing:precedent_registered | precedent_registered | ClinicalTrials.gov shared snapshot | none | 2026-12-23 | existence_only | none_retrieved |
| substrate_or_pathway_offset:reach:UBERON:9999991 | tissue_reach | S09 9b reach_map | SYN-0.1 | none | not_dated | not_assessable |
| substrate_or_pathway_offset:precedent_literature | precedent_literature | PubMed (E-utilities) | none | none | approximate | not_assessable |
| substrate_or_pathway_offset:precedent_registered | precedent_registered | ClinicalTrials.gov shared snapshot | none | none | existence_only | not_assessable |

## Not assessed in this version

- null_genotype_immunogenicity (G02-007): Not assessed in this version. An empty slot is not a finding.
- allele_linkage_phasing (G02-009): Not assessed in this version. An empty slot is not a finding.
- cell_type_resolved_expression (G02-012): Not assessed in this version. An empty slot is not a finding.

## Standing lines

- UNVERIFIED:precedent_recall:retrieval_recall_unmeasured
- UNVERIFIED:s09_table:expert_sign_off_pending
- UNVERIFIED:technology_vocabulary:reviewer_sign_off_pending

## Fixed lines

Genome editing is not assessed in this version.

This note lists public evidence only. Whether any gene-directed approach is worth pursuing is a question for a clinical geneticist and the treating team.

Research use only; not a treatment recommendation.

---

# S18 feasibility note: not shown / not shown

Research use only. Internal profile. Target T7. Knowledge as of 2026-12-23.

State: REFUSED

Refusal code: S18-REFUSE-ADMISSION (rule s09_unbound)

The request did not pass the admission guard because a field was unknown or the upstream object could not be matched to this run. Nothing was queried.

## Fixed lines

Research use only; not a treatment recommendation.

---

Audit events (metadata only)

- scope_guard.deny; rule s09_unbound; target T7
