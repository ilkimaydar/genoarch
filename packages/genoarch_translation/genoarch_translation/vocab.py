"""Closed vocabularies of S15 and SB12 (one source of truth: each Literal alias below also gives the tuple used by tests and the linter).

Vocabularies marked "my pick" in SB12 section 2 are the spec author's design choices, not published lists; the seven biomarker categories are the
ones named in the abstract of Califf 2018 (SB12 section 4.2). Nothing here is a clinical, regulatory or legal list.
"""

from __future__ import annotations

from typing import Literal, Tuple, get_args

ResolveWith = Literal[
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
]
FixedId = Literal["endpoint_note", "registry_note", "programme_note", "person_note", "patent_note", "funding_notice", "funding_note", "plan_note"]
OutboundKey = Literal[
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
]
BestCategory = Literal["diagnostic", "monitoring", "pharmacodynamic_response", "predictive", "prognostic", "safety", "susceptibility_risk"]
CoaType = Literal["patient_reported", "clinician_reported", "observer_reported", "performance"]
MechanismRelation = Literal["consistent_with_s09_set", "inconsistent_with_s09_set", "not_stated", "not_comparable"]
PrecedentId = Literal[
    "fda_surrogate_endpoint_resources",
    "fda_best_glossary",
    "fda_biomarker_qualification",
    "fda_rdea_pilot",
    "fda_pfdd_coa_guidance",
    "comet_database",
]
RegistryKind = Literal[
    "patient_registry",
    "natural_history_study",
    "biobank_cohort",
    "expert_centre_network",
    "data_platform",
    "patient_organisation",
    "unclassified",
]
ChecklistItemName = Literal[
    "population_comparable",
    "outcome_definition_comparable",
    "assessment_timing_comparable",
    "data_completeness_documented",
    "access_terms_read",
]
CriterionKind = Literal["population_threshold", "disease_severity", "evidence_stage", "procedural", "sponsor", "other"]
CounselQuestion = Literal["scope_of_claims", "jurisdiction_coverage", "legal_status", "assignee_licensing", "use_for_indication"]
FundingFlag = Literal["forecast_not_open", "stale_forecast", "superseded_forecast", "closed"]
AssayClass = Literal[
    "expression_level_readout",
    "splicing_readout",
    "protein_function_readout",
    "localisation_readout",
    "electrophysiology_readout",
    "cell_phenotype_readout",
    "organismal_phenotype_readout",
    "rescue_readout",
    "allele_specific_expression_readout",
    "pathway_reporter_readout",
]
ModelClass = Literal[
    "patient_derived_cell_line",
    "ipsc_derived_cell",
    "engineered_cell_line",
    "mouse",
    "rat",
    "zebrafish",
    "fly",
    "worm",
    "in_silico_only",
]
ResourceDb = Literal["MGI", "ZFIN", "FlyBase", "WormBase", "RGD", "IMPC", "Alliance", "Cellosaurus", "hPSCreg"]
ModelLimit = Literal["no_direct_ortholog", "many_to_many_orthology", "no_public_allele", "terms_unread", "not_in_alliance_v0"]
Guarantee = Literal["stratum", "marginal", "class_conditional", "gate", "curated_assertion", "none"]
MeasuredLabel = Literal["calibrated_stratum", "calibrated_marginal", "uncalibrated", "reported_by_source", "derived"]
Direction = Literal["increase", "decrease", "undetermined", "none"]
Mechanism = Literal["LoF", "GoF", "DN"]
PartnerType = Literal["clinical_geneticist", "functional_wet_lab", "biobank_or_registry", "trial_methodologist", "regulatory_affairs", "bioethics_or_irb"]
S15FixedId = Literal[
    "no_rec",
    "no_dx",
    "no_e2e",
    "fewer3",
    "trial_note",
    "reg_note",
    "prepared_not_sent",
    "retro_trial",
    "redacted_variants",
    "licence_c",
    "safety_note",
]

BLOCK_STAGES: Tuple[str, ...] = ("S15b", "S15c", "S15d", "S15e", "S15f", "S15g")
RESOLVE = get_args(ResolveWith)
FIXED_IDS = get_args(FixedId)
OUTBOUND_KEYS = get_args(OutboundKey)
BEST = get_args(BestCategory)
COA = get_args(CoaType)
MECH_REL = get_args(MechanismRelation)
PRECEDENT_IDS = get_args(PrecedentId)
REGISTRY_KINDS = get_args(RegistryKind)
CHECK_ITEMS = get_args(ChecklistItemName)
CRITERION_KINDS = get_args(CriterionKind)
COUNSEL_QUESTIONS = get_args(CounselQuestion)
FUNDING_FLAGS = get_args(FundingFlag)
ASSAY_CLASSES = get_args(AssayClass)
MODEL_CLASSES = get_args(ModelClass)
RESOURCE_DBS = get_args(ResourceDb)
S15_STAGES: Tuple[str, ...] = tuple(f"S{n:02d}" for n in range(1, 15))
S15_REFUSAL_CODES: Tuple[str, ...] = (
    "RUO",
    "INPUT",
    "LEDGER",
    "UNVERIFIED",
    "PROVENANCE",
    "LABEL",
    "FORBIDDEN",
    "LICENCE",
    "ASOF",
    "CONSENT",
    "DIRECTION",
    "HYPOTHESES",
)
# Patent candidate sources named in SB12 section 4.5 and the audit (all terms unread in this release)
PATENT_CANDIDATES: Tuple[str, ...] = ("lens", "epo_ops", "google_patents", "uspto_open_data_portal", "fda_orange_book_patent_file")
# Calendar rules that SB12 marks "my pick" (staleness of a regulatory reading, stale forecast, quoted text cap)
STALE_AFTER_DAYS = 90
STALE_FORECAST_DAYS = 365
QUOTED_MAX_CHARS = 500
