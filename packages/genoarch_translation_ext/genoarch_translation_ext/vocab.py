"""Closed vocabularies for the SB13 blocks (15h to 15n).

Every tuple here is a closed list taken from SB13 section 2 (the contract) or section 4; a value marked "(my pick)" in the spec is a design choice
of the spec author, not a published list. Nothing in this module is a clinical vocabulary. Research use only.
"""

from __future__ import annotations

# SB12's values come first and are unchanged; SB13 widens them (SB13 section 2, "Only vocabularies widen").
SB12_RESOLVE = (
    "broaden_disease_term",
    "search_another_source",
    "enable_trial_lookup",
    "provide_disease_identifier",
    "check_official_page",
    "reviewer_sign_off",
    "pin_population_figure",
    "read_source_terms",
    "ask_counsel",
    "discuss_with_lab_partner",
)
SB12_FIXED_IDS = ("endpoint_note", "registry_note", "programme_note", "person_note", "patent_note", "funding_notice", "funding_note", "plan_note")
RESOLVE = SB12_RESOLVE + ("run_upstream_step", "reviewer_enter_document_content", "provide_claim_records", "provide_local_vcf", "correct_extract_file")
FIXED_IDS = SB12_FIXED_IDS + (
    "pathway_note",
    "mechanism_gap_note",
    "trial_coverage_note",
    "stop_reason_note",
    "claim_audit_note",
    "export_note",
    "extract_note",
)
# Keys that may leave the platform (SB12 / SF3 egress level E1); 15j and 15k send nothing, the shared fetch step uses this list.
OUTBOUND_KEYS = (
    "gene_symbol",
    "disease_id",
    "disease_term",
    "drug_id",
    "keyword",
    "nct_id",
    "opportunity_number",
    "status_filter",
    "page_size",
    "page_token",
)
MODALITIES = (
    "augment_or_replace",
    "potentiate_correct_readthrough",
    "redirect_splicing",
    "allele_selective_reduction",
    "total_reduction",
    "substrate_or_pathway_offset",
)  # S09 ids
BAND = ("individualized", "cluster", "broader", "not_assessable")  # S21 frame.label

# 15h. The six US routes, in the fixed display order (my pick): the order is never a ranking.
PATHWAYS = (
    "sponsor_investigator_ind",
    "plausible_mechanism_framework",
    "individualized_aso_guidance",
    "genome_editing_draft",
    "expanded_access",
    "right_to_try",
)
DOC_KINDS = ("guidance", "program_page", "regulation", "form", "roadmap_paper")  # (my pick)
MAPS_TO = ("s04_variant_call", "s06_functional_evidence", "s09_mechanism", "s09_modality", "s15i_element", "outside_platform")  # (my pick)
CASE_STATE = ("cited", "gap", "outside_platform_scope", "not_assessable")

# 15i. The five element names come from register row 15i and audit G02-024; the FDA draft's own text was not read (UNVERIFIED).
ELEMENTS = ("abnormality", "targeted_alteration", "natural_history", "target_engagement", "clinical_outcome")
ELEMENT_STATUS = ("source_cited", "no_source_cited", "not_assessable")
EVIDENCE_ACTIONS = (
    "functional_evidence_with_direction",
    "tissue_level_readout_in_patients",
    "carriers_with_truncating_variants",
    "curated_mechanism_record",
    "modality_precedent_for_gene",
    "natural_history_data",
    "target_engagement_readout",
    "clinical_outcome_measure",
)  # the first four are S09's evidence classes

# 15j and 15k.
PHASES = ("EARLY_PHASE1", "PHASE1", "PHASE2", "PHASE3", "PHASE4", "NA")  # as the MCP wrapper returns them
STUDY_TYPES = ("interventional", "observational", "expanded_access", "other")
TRIAL_STATUS = (
    "not_yet_recruiting",
    "recruiting",
    "enrolling_by_invitation",
    "active_not_recruiting",
    "completed",
    "suspended",
    "terminated",
    "withdrawn",
    "unknown",
    "other",
)
MATCH_BASIS = ("gene_in_title", "gene_in_summary", "condition_term", "intervention_term", "listed_by_s21")
MATCH_CONF = ("high", "medium", "low")  # (my pick)
N_OF_1 = ("enrollment_one", "title_term", "both", "none")
STOP_CLASSES = ("safety", "efficacy", "business", "enrollment", "unknown")  # register row 15k
INTERVENTION_TYPES = ("drug", "biological", "genetic", "device", "procedure", "behavioral", "other")
STOPPED_STATUSES = ("terminated", "withdrawn", "suspended")

# 15l.
CLAIM_ORIGINS = ("fixed", "template", "passthrough", "human", "model")
REF_KINDS = ("pin", "reg", "ledger", "prov_event", "doi", "pmid")
AUDIT_REASONS = ("NO_REF", "REF_NOT_FOUND", "REF_AFTER_ASOF", "NUMBER_MISMATCH", "RETRACTED_REF")  # (my pick)
AUDIT_FLAGS = ("preprint", "status_unchecked", "corrected", "published_version_exists", "undated_ref")
CITATION_STATUS = ("clear", "corrected", "retracted", "unchecked")  # SB3 4d

# 15m and 15n.
EXPORT_TARGETS = ("tsv", "json", "parquet", "vcf_annotated")
DTYPES = ("string", "integer", "number", "boolean", "date")
COLUMN_ORIGIN = ("key", "measured", "quoted", "fixed", "derived")
EXTRACT_REASONS = ("ROW_LEVEL", "SMALL_CELL", "SCHEMA_MISMATCH")
