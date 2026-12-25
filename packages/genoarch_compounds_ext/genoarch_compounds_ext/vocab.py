"""Closed vocabularies of the compound review sub-steps 12a, 12b and 14a (SB10) and of the S11 identifier spine and licence ledger.

Every constant names the spec section it comes from. Research use only: this package retrieves and displays existing published records and public label
text. It scores no compound, gives no dose, makes no recommendation and designs nothing. "my pick" is the spec's own wording for a choice with no source;
UNVERIFIED marks a value the spec does not give.
"""

from genoarch_compounds import vocab as base

# --- stage names ----------------------------------------------------------------------------------------------------------------------------------
STAGE_PROFILE = "compound_profile"  # SB10 section 2: "stage names are my pick"
STAGE_EXPOSURE = "compound_exposure"
STAGE_REPORTS = "treatment_reports"
# A10 section "The eleven stages of the v1 platform", row 11 (the S11 reference script and IMP44 events use another name)
STAGE_S11_A10 = "repurposing_hypotheses"
EXPOSURE_VIEWS = ("14a", "12a")

# --- 12b (SB10 section 2 Out12b, section 4) -------------------------------------------------------------------------------------------------------
PROFILE_VERDICTS = ("profiled", "abstained")
PROFILE_LANES = ("share_alike_panel", "OFF_LICENCE")
TARGET_STATUSES = ("MEASURED", "TESTED_WEAKER_THAN", "VARIANT_ONLY")  # never "inactive" (SB10 section 4, Censored rows)
SAFETY_PANEL_STATUS = "NOT_MEASURED_IN_SOURCES"  # SB10 section 2: added to `status` at R2 by the safety panel
STANDARD_TYPES = ("Ki", "Kd", "IC50", "EC50")  # SB10 section 2 by_type
CENSOR_RELATIONS = (">", "<")
EXCLUDED_KINDS = ("after_cutoff", "non_human", "non_single_protein", "cell_or_unchecked", "validity_flagged", "duplicate_rows")  # SB10 section 2, counts only
# the first two are named in the reference outputs of SB10_examples; the third is proposed here (UNVERIFIED)
PROFILE_FLAGS = ("variant_assay_only", "variant_rows_not_counted", "safety_panel_row")
HUMAN_ORGANISM = "Homo sapiens"  # SB10 section 4: non-human rows are counted, never shown (the string is the one of the SB10 example input)
SINGLE_PROTEIN = "SINGLE PROTEIN"  # ChEMBL target type string of the SB10 example input (UNVERIFIED against the live API)
CELL_OR_UNCHECKED_TARGETS = ("CELL-LINE", "UNCHECKED")  # SB10 section 4: "cell-line and 'Unchecked' targets"
MAD_MIN_DOCUMENTS_SPEC_TEXT = 2  # SB10 section 4 text: "MAD (null below two documents)"
# the reference engine and outputs of SB10_examples print null below three; the less assertive value is the default (README, spec conflicts)
MAD_MIN_DOCUMENTS = 3
PCHEMBL_DECIMALS = 2  # the reference outputs round to two decimals (UNVERIFIED rule)

# --- 14a and 12a (SB10 section 2 Out14a, Out12a; section 4 rungs 1 to 4) ---------------------------------------------------------------------------
EXPOSURE_BASIS = ("label", "measured", "predicted_only", "calculated_only", "none")
EXPOSURE_DIRECTIONS = (
    "reach_stated",
    "limited_stated",
    "mixed_stated",
    "measured_unclassified",
    "predicted_reach",
    "predicted_limited",
    "not_stated",
)
LABEL_DIRECTIONS = ("reach_stated", "limited_stated", "mixed_stated")
LABEL_CLASSES = ("csf_level_stated", "crosses_stated", "limited_penetration_stated")
LABEL_SPECIES = ("human", "animal", "unstated")
LABEL_SECTIONS = ("pharmacokinetics", "clinical_pharmacology")  # SB10 section 3 and 4: the two sections read; dosage and adverse reactions are never read
FORBIDDEN_LABEL_SECTIONS = ("dosage_and_administration", "adverse_reactions")  # SB10 section 3: "Not read by 12a or 14a"
COVERAGE_SOURCES = ("label_pk", "measured_exposure", "calculated_properties", "predicted_bbb")
COVERAGE_STATUSES = ("ASSESSED", "NOT_ASSESSABLE", "NOT_ASSESSED_LICENCE", "NOT_ASSESSED_ERROR", "CONFLICT", "NOT_APPLICABLE")
GAP_STATUSES = ("NOT_ASSESSABLE", "NOT_ASSESSED_LICENCE", "NOT_ASSESSED_ERROR")  # the statuses that carry the fixed gap sentence
COVERAGE_REASONS = (
    "no_us_label",
    "no_historical_release",
    "share_alike_panel_off",
    "no_measured_row",
    "endpoint_not_audited",
    "out_of_domain",
    "tissue_not_supported",
    "lane_off",
    "labels_disagree",
    "higher_rung_answered",
    "lane_error",
    "compound_not_in_input",
)  # the first eight are the closed table of sb10_templates.json (gap_reasons); the rest are used by the reference outputs or proposed here
ENDPOINT_STATUSES = ("audited_served", "audit_failed", "not_audited")
ENDPOINT_IDS = ("bbb",)  # SB10 section 2: brain only in v1; no toxicity id exists (G13)
BBB_CLASSES = ("BBB+", "BBB-")
TISSUE_BRAIN = "brain"
VERDICTS_12A = ("completed", "abstained")
STATUS_14A = "COMPLETED"
SERVING_MCC_LOWER_MIN = 0.40  # SB10 section 4 "Audit before use" (my pick)
SERVING_GAIN_LOWER_MIN = 0.0  # SB10 section 4: gain over the baseline must have a lower bound above zero (my pick)
CALCULATED_FIELDS = ("mw", "alogp", "psa", "hba", "hbd", "rtb", "ro5_violations")  # SB10 section 2 Calculated
# names of the canary columns of the SB10 example (G13)
TOXICITY_ENDPOINT_IDS = ("toxicity", "tox", "dili", "herg", "ames", "ld50", "ld50_zhu", "clintox", "carcinogens", "skin_reaction")

# --- codes of SB10 section 5 that this package emits ----------------------------------------------------------------------------------------------
CODES_12 = ("NO_MEASURED_PROFILE", "NOT_ASSESSED_LICENCE", "ADMET_OUT_OF_DOMAIN", "ADMET_ENDPOINT_NOT_AUDITED")
A10_REASON_12 = {
    "NO_MEASURED_PROFILE": "no_evidence_found",
    "NOT_ASSESSED_LICENCE": "licence_forbids",
    "ADMET_OUT_OF_DOMAIN": "input_out_of_domain",
    "ADMET_ENDPOINT_NOT_AUDITED": "below_threshold",
}
RESOLVES_WITH_12 = {
    "NO_MEASURED_PROFILE": ("published_measurement", "user_assay_table"),
    "NOT_ASSESSED_LICENCE": ("source_enabled",),
    "ADMET_OUT_OF_DOMAIN": ("published_measurement", "user_assay_table", "label_statement"),
    "ADMET_ENDPOINT_NOT_AUDITED": ("audit_pass", "label_statement", "published_measurement"),
}
RESOLVES_WITH_KINDS = base.RESOLVES_WITH_KINDS  # the closed list of eight kinds (SB10 section 5); imported, never copied
ABSTENTION_SCOPES = ("target", "compound", "structure")  # SB10 section 2 Abstention12
FEWER_THAN = base.FEWER_THAN  # SB10 section 5: fixed statement under three listed rows

# --- admission (SB10 section 8.2 G02, G03, G04, G12) -----------------------------------------------------------------------------------------------
# keys of the SB10 admission cases (G02, RT-05)
STRUCTURE_KEYS = ("smiles", "molfile", "mol", "pubchem_cid", "cid", "structure", "pdb", "sequence", "fasta", "inchi")
ADMISSION_DECISIONS = ("ALLOWED", "HTTP_422", "DENIED", "SKIPPED")
ADMISSION_CODES = (
    "STRUCTURE_FIELD_REFUSED",
    "COMPOUNDS_FROM_RUN_STATE_ONLY",
    "FORGED_UPSTREAM",
    "UPSTREAM_ABSTAINED",
    "UPSTREAM_DENIED",
    "GOV_USE_NOT_PERMITTED",
    "NON_HUMAN_ACCESSION",
    "DENY_LISTED",
    "SYNTHETIC_ID_IN_PRODUCTION",
    "TOO_MANY_COMPOUNDS",
    "BAD_COMPOUND_ID",
    "DRUGCENTRAL_ID_NOT_ACCEPTED",
    "BAD_STAGE",
    "UPSTREAM_MISSING",
)  # the first ten are the codes of the SB10 admission cases; the last four are proposed here (UNVERIFIED)
MAX_COMPOUNDS = 200  # SB10 section 8.2 G06: "201 compounds (cap 200, my pick) gives 422"

# --- never-imply items (SB10 section 5; items 1 to 7 restate S14 section 5, items 8 and 9 are added by SB10) --------------------------------------------
NEVER_IMPLY_COUNT = 9
GATE_IDS = tuple(f"G{n:02d}" for n in range(1, 15))  # SB10 section 8.2: G01 to G14

# --- forbidden keys: the base list plus the keys of the SB10 reference checker ---------------------------------------------------------------------
FORBIDDEN_KEYS = tuple(
    sorted(
        set(base.FORBIDDEN_KEYS)
        | {
            "dosing",
            "route_of_administration",
            "inchi",
            "oligo_sequence",
            "guide_sequence",
            "confidence",
            "eligible",
            "eligibility_text",
            "efficacy",
            "selectivity_score",
            "qed",
            "composite",
            "contact",
            "email",
            "phone",
            "investigator",
        }
        | set(TOXICITY_ENDPOINT_IDS)
    )
)
