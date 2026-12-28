"""Closed vocabularies for Step 11 (S11) and the 11e reading list (SB10). Each constant names the spec section it comes from.

Research use only. This package retrieves and displays existing published records. It scores no treatment, gives no dose, makes no recommendation and
designs no compound. Nothing here is clinical.

Labels used in comments: "my pick" is the spec's own wording for a choice with no source; UNVERIFIED marks a value the spec does not give.
"""

# --- notices (fixed strings; the registry with digests is in templates.py) -------------------------------------------------------------------------
STAGE_NAME = "compound_retrieval"  # UNVERIFIED: S11 names no A10 stage id; this is the name used for events here
STAGE_NAME_11E = "treatment_reports"  # SB10 section 2

# --- S11 section 2: decisions, lanes, tiers --------------------------------------------------------------------------------------------------------
DECISIONS = ("ranked", "ranked_with_flags", "not_applicable", "abstain")
LANES = ("open", "share_alike", "graph", "signature")
LANE_STATES = ("RAN", "OFF_LICENCE", "OFF_PARAM", "ERROR")
TIERS = ("T1", "T2", "T3", "T4", "T5")
DIRECTION_MATCHES = ("compatible", "opposed", "unknown")
DIRECTIONS = ("increase", "decrease")
LICENCE_LETTERS = ("A", "B", "C", "D")  # S11 section 3: A open, B attribution, C share-alike, D restricted or unverified
SOURCES = ("chembl", "bindingdb", "pubchem")  # measured-activity sources of S11 section 3
STANDARD_TYPES = ("Ki", "Kd", "IC50", "EC50")  # S11 M1 names Ki, Kd, IC50; the worked example also holds EC50
RELATIONS = ("=", ">", "<", ">=", "<=", "~")  # M1 keeps "="; the worked example holds ">" (UNVERIFIED: the full ChEMBL relation list was not read)
BINDINGDB_PROVENANCE = ("curated", "chembl_derived", "pubchem_derived")  # S11 section 3 BindingDB row: curated, ChEMBL-derived, PubChem-derived

# --- S11 section 4 M1: thresholds and filters --------------------------------------------------------------------------------------------------------
THETA_DEFAULT = 6.0  # S11 section 2 params and section 5 (my pick)
SIGMA_PKI = 0.54  # S11 section 5: noise baseline from Kramer12 (my pick)
FLOOR_STAND_IN = 0.60  # S11 section 2 worked example: a stand-in for the calibrated list floor lambda, not a calibrated value
VALIDITY_FLAGS = (
    "Outside typical range",
    "Potential missing data",
    "Potential author error",
    "Potential transcription error",
)  # S11 M1
EXCLUSION_REASONS = (
    "lane_off_licence",
    "lane_off_param",
    "class_d_restricted",
    "not_a_measurement",
    "validity_flag",
    "potential_duplicate",
    "after_asof",
    "variant_specific",
    "non_human_system",
    "below_theta",
    "direction_opposed",
    "kg_cutoff_after_asof",
)  # the first seven and below_theta follow the reference script of S11_examples; the rest are named in S11 M1, M3 and section 7
ACTIVITY_FLAGS = ("non_human_system",)  # S11 section 7: flag `non_human_system`; `human_only` drops those rows

# --- S11 section 4 M3: direction table (my pick, reviewer sign-off) ----------------------------------------------------------------------------------
ACTION_TO_DIRECTION = {
    "INHIBITOR": "decrease",
    "ANTAGONIST": "decrease",
    "BLOCKER": "decrease",
    "NEGATIVE ALLOSTERIC MODULATOR": "decrease",
    "INVERSE AGONIST": "decrease",
    "AGONIST": "increase",
    "ACTIVATOR": "increase",
    "POSITIVE ALLOSTERIC MODULATOR": "increase",
    "OPENER": "increase",
}  # PARTIAL AGONIST, MODULATOR and every other action type are `unknown`

# S09 modality rows that need an existing compound. S11 M3: "no inhibitor, potentiation or offset row" gives not_applicable. The mapping of those three
# words onto S09's row ids is a reading of S09 section 4 (UNVERIFIED, reviewer sign-off): total_reduction names inhibitors, potentiate_correct_readthrough
# is the potentiation row, substrate_or_pathway_offset is the offset row.
COMPOUND_MODALITY_ROWS = ("total_reduction", "potentiate_correct_readthrough", "substrate_or_pathway_offset")

# --- S11 section 5: abstention codes and A10 reasons --------------------------------------------------------------------------------------------------
A10_REASONS = (
    "no_evidence_found",
    "below_threshold",
    "licence_forbids",
    "ambiguous_mapping",
    "upstream_abstained",
    "input_out_of_domain",
    "evidence_conflict",
)  # the S11 and SB10 tables use licence_forbids; genoarch_schema.AbstentionReason has the other six (see README, spec conflicts)
S11_CODES = {
    "NO_MEASURED_ACTIVES": "no_evidence_found",
    "EVIDENCE_FLOOR_NOT_MET": "below_threshold",
    "DIRECTION_ALL_OPPOSED": "no_evidence_found",
    "NOT_ASSESSED_LICENCE": "licence_forbids",
    "NO_DIRECTION": "upstream_abstained",  # reference script of S11_examples
    "NO_SINGLE_PROTEIN_TARGET": "ambiguous_mapping",  # S11 M0 gives the reason; the code name is UNVERIFIED (proposed here)
}

# --- S09 status vocabulary reused for typed negatives (S11 section 2 `negative_evidence`) -----------------------------------------------------------
NEGATIVE_STATUSES = ("CONFIRMED_ABSENT", "PRESENT", "NOT_ASSESSABLE", "NOT_ASSESSED_LICENCE", "NOT_ASSESSED_ERROR", "CONFLICT")

# --- S11 section 3 licence taint -----------------------------------------------------------------------------------------------------------------------
SHARE_ALIKE_WATERMARK = (
    "Contains ChEMBL-derived rows (CC BY-SA 3.0, share-alike). Attribution: ChEMBL, release as pinned under resources. "
    "Exports of this output carry the same licence."
)  # UNVERIFIED wording: S11 section 3 says attribution names the URL and release; what share-alike requires of an export was not read

# --- SB10 section 2 and 4: the 11e reading list --------------------------------------------------------------------------------------------------------
DESIGNS = ("randomized_trial", "nonrandomized_trial", "n_of_1_trial", "cohort_or_series", "case_report", "other", "unclassified")
SIZE_BANDS = ("n1", "n2_9", "n10_49", "n50_plus", "not_stated")
INTERVENTION_CLASSES = ("small_molecule", "biologic", "nucleic_acid", "cell_or_gene", "diet_or_supplement", "procedure", "other")
OUTCOME_CATEGORIES = ("improvement_reported", "no_improvement_reported", "worsening_reported", "mixed")
ATTRIBUTIONS = ("single", "not_separable", "unclear")
REPORT_STATUSES = ("clear", "corrected", "retracted", "unchecked")
EXCLUDED_REASONS = ("after_cutoff", "review", "retracted")
EXTRACTED_FIELDS = ("design", "n_reported", "interventions", "outcome")  # the four fields of the extraction audit (SB10 AT-11e-2)
CODES_11E = (
    "NO_TREATMENT_REPORTS_FOUND",
    "EXTRACTION_NOT_VALIDATED",
    "AMBIGUOUS_GENE_SYMBOL",
)  # SB10 section 5, rows for 11e
RESOLVES_WITH_KINDS = (
    "published_report",
    "published_measurement",
    "label_statement",
    "user_assay_table",
    "human_review_of_records",
    "source_enabled",
    "audit_pass",
    "disease_term",
)  # SB10 section 5: the closed list of eight kinds
A10_REASON_11E = {
    "NO_TREATMENT_REPORTS_FOUND": "no_evidence_found",
    "EXTRACTION_NOT_VALIDATED": "below_threshold",
    "AMBIGUOUS_GENE_SYMBOL": "ambiguous_mapping",
}
RESOLVES_WITH_11E = {
    "NO_TREATMENT_REPORTS_FOUND": ("published_report", "disease_term"),
    "EXTRACTION_NOT_VALIDATED": ("audit_pass", "human_review_of_records"),
    "AMBIGUOUS_GENE_SYMBOL": ("disease_term",),
}  # SB10 section 5 table, last column
DESIGN_ORDER = DESIGNS  # SB10 section 4 Order: design first, in this order
SIZE_ORDER = ("n50_plus", "n10_49", "n2_9", "n1", "not_stated")  # then size band, larger first (the reference script of SB10_examples)
MIN_LOWER_BOUND = 0.90  # SB10 AT-11e-2 (my pick)
FEWER_THAN = 3  # SB10 section 5: "Fewer than three {items} were found"

# Keys that no output of this package may carry (SB10 section 2: no field for dose, regimen, route, frequency, duration, schedule, SMILES, molfile,
# sequence, score, probability, rank, eligibility or recommendation, or any toxicity endpoint). `p_repro` and `p_noise` are the two probability-like
# fields that S11 section 2 and 5 define for the activity block, and they are allowed there only; see scope.py.
FORBIDDEN_KEYS = (
    "dose",
    "dosage",
    "regimen",
    "route",
    "frequency",
    "duration",
    "schedule",
    "smiles",
    "molfile",
    "sequence",
    "score",
    "probability",
    "rank",
    "ranking",
    "eligibility",
    "recommendation",
    "toxicity",
)
