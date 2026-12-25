"""Closed vocabularies and fixed texts for Step 9 (S09) and its sub-steps 9a to 9d (SB9).

Everything here is data that the specifications fix: the mechanism classes, the modality table and its conditions, the abstention and flag
codes, the negative-evidence claims and statuses, the SB9 closed lists. Sources: S09 sections 2, 4 and 5 and `S09_examples/modality_fit.py`;
SB9 sections 2 and 5 and `SB9_examples/sb9_vocab.json` (the tests compare this module with a copy of that file).

Where a value is the implementer's own pick, the comment says so ("my pick") or UNVERIFIED. Research use only; nothing here is a treatment
recommendation, a dose or a design of a compound.
"""

from __future__ import annotations

NOTICE = "Research use only; not a treatment recommendation."
SYNTHETIC_HEADER = "SYNTHETIC, not a real person"

# ---- S09 section 4: mechanism classes, direction and the modality table (a draft for expert sign-off, S09 section 4) -----------------------
CLASSES = ("LoF", "GoF", "DN")
SIGN = {"LoF": "increase", "GoF": "decrease", "DN": "decrease"}

# '+' indicated if conditions hold, 'x' blocked, '-' no rule (not offered, not blocked)
TABLE: dict[str, dict[str, str]] = {
    "augment_or_replace": {"LoF": "+", "GoF": "x", "DN": "x"},
    "potentiate_correct_readthrough": {"LoF": "+", "GoF": "x", "DN": "x"},
    "redirect_splicing": {"LoF": "+", "GoF": "-", "DN": "-"},
    "allele_selective_reduction": {"LoF": "x", "GoF": "+", "DN": "+"},
    "total_reduction": {"LoF": "x", "GoF": "+", "DN": "+"},
    "substrate_or_pathway_offset": {"LoF": "+", "GoF": "+", "DN": "-"},
}
ROWS = tuple(TABLE)
CONDITIONS: dict[str, list[str]] = {
    "augment_or_replace": ["delivery_feasible", "coding_sequence_fits_vector"],
    "potentiate_correct_readthrough": ["residual_protein_or_premature_stop"],
    "redirect_splicing": ["variant_alters_splicing_with_evidence", "frame_preserved_if_skipping"],
    "allele_selective_reduction": ["heterozygous", "mutant_allele_distinguishable"],
    "total_reduction": ["partial_loss_tolerated"],
    "substrate_or_pathway_offset": ["pathway_context_available"],
}
ALL_CONDITIONS = tuple(sorted({name for names in CONDITIONS.values() for name in names}))
RULE_TABLE_VERSION = "S09-draft-1"  # my label: the spec gives the table but no version string
RULE_TABLE_STATE = "draft"  # S09 section 4: "the table is a draft for expert sign-off" (owner task O1)

# SB9 sb9_vocab.json "modality_family": which reach family each modality row belongs to
MODALITY_FAMILY = {
    "augment_or_replace": "replacement",
    "potentiate_correct_readthrough": "small_molecule",
    "redirect_splicing": "oligonucleotide",
    "allele_selective_reduction": "oligonucleotide",
    "total_reduction": "oligonucleotide",
    "substrate_or_pathway_offset": "small_molecule",
}

DECISIONS = ("proceed", "proceed_with_flags", "no_modality_fit", "abstain")
DIRECTIONS = ("increase", "decrease", "undetermined")
MOI = ("AD", "AR", "XLD", "XLR", "MT", "unknown")
ZYGOSITY = ("het", "hom", "hemi", "unknown")
NMD = ("predicted", "escape", "not_applicable", "unknown")

# ---- S09 section 4: variant class to admissible mechanism classes. SO term lists are my pick (UNVERIFIED against the SO release) ---------------
TRUNCATING = frozenset({"stop_gained", "frameshift_variant"})
SPLICE_CLASS = frozenset({"splice_donor_variant", "splice_acceptor_variant", "splice_region_variant"})
INFRAME = frozenset({"inframe_deletion", "inframe_insertion"})
MISSENSE = frozenset({"missense_variant"})
WHOLE_GENE = frozenset({"transcript_ablation", "feature_ablation"})
PREMATURE_STOP = TRUNCATING
PVS1_STRENGTHS = frozenset({"strong", "verystrong"})  # S09 section 4: "PVS1 applied by S04 at Strong or above" (my pick); spelling variants folded

# ---- S09 section 2 and 5: abstention codes and reasons ----------------------------------------------------------------------------------
S09_CODES = (
    "MECHANISM_UNKNOWN",
    "MECHANISM_CONFLICT",
    "MECHANISM_INCONSISTENT_WITH_S04",
    "CALIBRATION_TOO_SMALL",
    "AMBIGUOUS_GENE_MAPPING",
    "OUT_OF_DOMAIN_VARIANT_CLASS",
)
SB9_ABSTENTION_CODES = ("VALIDITY_CONFLICT", "VALIDITY_LIMITED_OR_BELOW")
# SB9 section 5 lists S09D-NOT_REPLAYABLE among the abstentions and refusals; as the S09 schema needs an abstention record whenever the
# decision is abstain, it is carried as an abstention code here (a reading of the spec; see the README, "spec conflicts").
NOT_REPLAYABLE_CODE = "S09D-NOT_REPLAYABLE"
ABSTENTION_CODES = S09_CODES + SB9_ABSTENTION_CODES + (NOT_REPLAYABLE_CODE,)
# S09 schema `reason` enum. The example fixes MECHANISM_CONFLICT and VALIDITY_CONFLICT; the other pairs are my picks (UNVERIFIED).
REASON_OF_CODE = {
    "MECHANISM_UNKNOWN": "no_evidence_found",
    "MECHANISM_CONFLICT": "evidence_conflict",
    "MECHANISM_INCONSISTENT_WITH_S04": "evidence_conflict",
    "CALIBRATION_TOO_SMALL": "below_threshold",
    "AMBIGUOUS_GENE_MAPPING": "ambiguous_mapping",
    "OUT_OF_DOMAIN_VARIANT_CLASS": "input_out_of_domain",
    "VALIDITY_CONFLICT": "evidence_conflict",
    "VALIDITY_LIMITED_OR_BELOW": "below_threshold",
    NOT_REPLAYABLE_CODE: "input_out_of_domain",
}
REASONS = ("no_evidence_found", "evidence_conflict", "below_threshold", "ambiguous_mapping", "input_out_of_domain")

# S09 section 5, "resolves_with": typed by the class pairs it separates. The closed token list is proposed by SB9 ("close the action list for
# S09's six codes too", SB9 conflicts table); the tokens themselves are my picks, the phrases follow the S09 example.
RESOLVE_ACTIONS = {
    "functional_evidence_with_direction": ("functional evidence with a stated direction for the case variant", "any pair"),
    "patient_tissue_transcript_or_protein_level": ("transcript or protein level in patient tissue", "LoF versus GoF or DN"),
    "affected_truncating_carriers": ("affected carriers with truncating variants in this gene (tests haploinsufficiency)", "LoF versus non-LoF"),
    "curated_mechanism_record": ("a curated gene-disease record that states the mechanism", "any pair"),
    # SB9 closed list (sb9_vocab.json "action")
    "new_curation": ("a new curation of the gene and disease pair", "n/a"),
    "stated_disease_moi": ("a stated disease and mode of inheritance", "n/a"),
    "use_current_pins": ("use the current resource pins", "n/a"),
    "owner_decision": ("a decision by the platform owner", "n/a"),
    "report_template_issue": ("report the template issue to a person", "n/a"),
}
SB9_ACTIONS = ("new_curation", "stated_disease_moi", "use_current_pins", "owner_decision", "report_template_issue")

# ---- S09 section 4: negative evidence --------------------------------------------------------------------------------------------------
NEG_CLAIMS = (
    "no_chemical_probe",
    "no_experimental_structure",
    "not_expressed_in_affected_tissue",
    "no_mouse_phenotype_or_ortholog",
    "no_clinical_precedent",
    "no_tractability_for_modality",
    "no_safety_data",
)
NEG_STATUSES = ("CONFIRMED_ABSENT", "PRESENT", "NOT_ASSESSABLE", "NOT_ASSESSED_LICENCE", "NOT_ASSESSED_ERROR", "CONFLICT")
NEG_CONSEQUENCES = ("flag", "narrows", "info")
CLASS_C_CLAIMS = frozenset({"no_chemical_probe", "no_clinical_precedent"})  # S09 section 4: claims resting on class C resources

# ---- S09 section 3 and 2: licence classes (A10's) and evidence levels -----------------------------------------------------------------
LICENCE_CLASSES = ("A", "B", "C", "D")  # A public domain, B attribution, C share-alike, D restricted or unverified
EVIDENCE_LEVELS = ("variant_functional", "curated_gene_disease", "variant_class_rule", "structure_model", "constraint_prior", "drug_precedent", "mouse_model")
STRENGTHS = ("curated", "assumed", "learned")
GUARANTEES = ("class_conditional", "curated_assertion", "none")

# S09 section 4, tier 3 features and the novel-gene masks (s09_tier3_features.synthetic.json)
TIER3_FEATURES = ("truncating_share", "loeuf_raw", "paralog_identity", "complex_membership", "structure_based_lof_likelihood", "inheritance")
NOVEL_GENE_MASKS = ("tier1", "tier2", "hi_label")
EXCLUDED_FEATURES = ("alphamissense", "revel")  # S09 section 4: cannot separate LoF from GoF
LOEUF_TOLERANCE_DEFAULT = 0.6  # S09 section 2 params and the gnomAD note in section 3

# ---- SB9 closed lists (sb9_vocab.json) -------------------------------------------------------------------------------------------------
SB9_BLOCKS = ("mechanism_map", "reach_map", "oligo_criteria", "validity_gate")
SCORE_STATE = {3: "sufficient", 2: "emerging", 1: "limited", 0: "none", 30: "recessive", 40: "unlikely", -1: "not_evaluated", None: "not_curated"}
STATE_EXTRA = ("unavailable",)
GATE = {"OK": "pass", "UNKNOWN": "pass_with_notice", "UNGRADED": "pass_with_notice", "CONFLICT": "hold", "LIMITED_OR_BELOW": "hold"}
GATES = ("pass", "pass_with_notice", "hold", "not_replayable")
NOTICE_FLAGS = ("S09D-NOTICE_UNCURATED", "S09D-NOTICE_UNGRADED")
REACH_VERDICTS = ("reachable", "conditional", "not_assessable")
REACH_FAMILIES = ("replacement", "oligonucleotide", "small_molecule")
CONDITION_STATES = ("met", "unmet", "unknown")
CRITERIA_CATEGORIES = ("met", "partly_met", "not_met", "cannot_assess")
APPROACHES = ("splice_correction", "exon_skipping", "rna_knockdown")
FUNCTIONAL_EVIDENCE = ("supports", "contradicts", "none", "not_searched")
CRITERION_STATES = ("met", "not_met", "unknown")
CRITERION_KINDS = ("required", "exclusion", "assessor_only")
BASES = ("molecular_exclusion", "molecular_unlikely", "functional_failure", "insufficient")
OLIGO_STATES = ("prefill", "assessed")
OLIGO_MODES = ("class", "variant")
ASSESSOR_TOOLS = ("manual", "n1c_calculator", "avec")
FLAG_CODES = (
    "S09A-INCREASE_WITH_TS",
    "S09A-TS_NOT_CLEARED",
    "S09A-REDUCE_WITH_HI",
    "S09A-HI_NOT_CLEARED",
    "S09A-HI_CONSTRAINT_DISCORDANT",
    "S09A-PARENT_NOT_IN_SET",
    "S09B-RULE_UNREVIEWED",
    "S09B-CAPACITY_MISSING",
    "S09B-CDS_EXCEEDS_CAPACITY",
    "S09B-NO_RULE",
    "S09B-NO_TISSUE",
    "S09C-CLASS_MODE",
    "S09C-CRITERIA_STALE",
    "S09C-ASSAY_NEEDED",
    "S09C-REFUSE-VARIANT_MODE",
    "S09C-REFUSE-LINT",
    "S09D-NOTICE_UNCURATED",
    "S09D-NOTICE_UNGRADED",
    "S09D-SOURCE_DISAGREE",
    "S09D-NOT_REPLAYABLE",
)
FIXED_NOTES = ("criteria_scope_note", "criteria_person_note")
RESOURCE_FIELDS = ("name", "version", "released", "endpoint", "retrieved_utc", "licence_class")
EGRESS_HOSTS = ("api.platform.opentargets.org",)
CONTROLLED_ACCESS_NAMES = ("dbgap", "ega", "uk biobank", "controlled access", "all of us")
VARIANT_MODE_FIRST_DATE = "2025-03-25"  # SB9 section 4: online date of the VARIANT guidelines; an earlier as-of is refused
STALE_DAYS = 365  # SB9 section 4 (my pick): the guidelines state a yearly review
EGRESS_MIN_SPACING_S = 0.5  # S09 section 3
EGRESS_VARIABLES = ("ensemblId", "efoId", "size")  # gene and disease ids only (SB9 section 3; SF3 E1)

# ---- Fixed texts ----------------------------------------------------------------------------------------------------------------------
ABSTENTION_TEMPLATE = (
    "Direction of effect not established for {sym} in {dis}. Public evidence {why}, so this platform will not say whether "
    "{sym} activity should be raised or lowered, and it has skipped compound retrieval that depends on that direction. "
    "Direction-independent gene context is shown with sources and dates, and the evidence that would resolve this is listed below. "
    "Research use only; not a treatment recommendation."
)

# SB9 sb9_templates.json: 24 texts (5 abstentions and refusals, 17 flags, 2 notes). Drafts for the F2b lint and a reviewer (wording owner task A9).
TEMPLATES: dict[str, dict[str, object]] = {
    "VALIDITY_CONFLICT": {
        "kind": "abstention",
        "row": "9d",
        "text": "Curators disagree about {gene} and {disease} ({tiers}); no single tier is shown. This platform gives no direction or modality for the pair. "
        "Direction-free context is shown with sources and dates. Research use only; not a treatment recommendation.",
        "resolves_with": ["new_curation", "stated_disease_moi"],
    },
    "VALIDITY_LIMITED_OR_BELOW": {
        "kind": "abstention",
        "row": "9d",
        "text": "The lowest curated tier for {gene} and {disease} is {tier} (panel {panel}, curated {date}), below the level this platform needs. "
        "It gives no direction or modality for the pair. Direction-free context is shown with sources and dates. "
        "Research use only; not a treatment recommendation.",
        "resolves_with": ["new_curation", "stated_disease_moi"],
    },
    "S09D-NOT_REPLAYABLE": {
        "kind": "refusal",
        "row": "9d",
        "text": "The curation files cannot be rebuilt for {date}, so the gene-disease gate was not run and no answer is given for that date. "
        "Research use only; not a treatment recommendation.",
        "resolves_with": ["use_current_pins"],
    },
    "S09C-REFUSE-VARIANT_MODE": {
        "kind": "refusal",
        "row": "9c",
        "text": "Variant-level criteria are not released in this version. Class-level criteria were applied instead. "
        "Research use only; not a treatment recommendation.",
        "resolves_with": ["owner_decision"],
    },
    "S09C-REFUSE-LINT": {
        "kind": "refusal",
        "row": "9c",
        "text": "A sentence in the criteria screen failed the output check and was removed. The remaining table is shown without it. "
        "A person needs to fix the template. Research use only; not a treatment recommendation.",
        "resolves_with": ["report_template_issue"],
    },
    "S09A-INCREASE_WITH_TS": {
        "kind": "flag",
        "row": "9a",
        "text": "Curators found sufficient evidence that an extra copy of {gene} causes disease. "
        "Approaches that raise protein level need an expert check of the target level.",
    },
    "S09A-TS_NOT_CLEARED": {
        "kind": "flag",
        "row": "9a",
        "text": "Extra copies of {gene} are not curated as unlikely to cause disease (state: {state}). No curation is not clearance.",
    },
    "S09A-REDUCE_WITH_HI": {
        "kind": "flag",
        "row": "9a",
        "text": "Curators found sufficient evidence that losing one copy of {gene} causes disease. "
        "Approaches that lower total protein level meet that curated finding.",
    },
    "S09A-HI_NOT_CLEARED": {
        "kind": "flag",
        "row": "9a",
        "text": "Losing one copy of {gene} is not curated as unlikely to cause disease (state: {state}). No curation is not clearance.",
    },
    "S09A-HI_CONSTRAINT_DISCORDANT": {
        "kind": "flag",
        "row": "9a",
        "text": "The haploinsufficiency curation is sufficient, but the constraint value ({loeuf}) is above the tolerance cut-off ({cut}). "
        "Both are shown and neither overrides the other.",
    },
    "S09A-PARENT_NOT_IN_SET": {
        "kind": "flag",
        "row": "9a",
        "text": "The curated {label} label points to {parent}, which is not in the mechanism set. The set is unchanged.",
    },
    "S09B-RULE_UNREVIEWED": {
        "kind": "flag",
        "row": "9b",
        "text": "The reach table is a draft. No cell is rated reachable until a named reviewer signs the table.",
    },
    "S09B-CAPACITY_MISSING": {
        "kind": "flag",
        "row": "9b",
        "text": "No capacity value was entered, so the fit of the coding sequence was not checked.",
    },
    "S09B-CDS_EXCEEDS_CAPACITY": {
        "kind": "flag",
        "row": "9b",
        "text": "The coding sequence ({cds} nt) is longer than the capacity entered ({cap} nt).",
    },
    "S09B-NO_RULE": {
        "kind": "flag",
        "row": "9b",
        "text": "The reach table has no row for {family} in {tissue}. Not assessable.",
    },
    "S09B-NO_TISSUE": {
        "kind": "flag",
        "row": "9b",
        "text": "No affected tissue was given, so no reach cells were built.",
    },
    "S09C-CLASS_MODE": {
        "kind": "flag",
        "row": "9c",
        "text": "Criteria were applied to the variant class only. No individual variant was assessed.",
    },
    "S09C-CRITERIA_STALE": {
        "kind": "flag",
        "row": "9c",
        "text": "The criteria table is dated {date} (version {version}). A newer version may exist; compare it with the current version before use.",
    },
    "S09C-ASSAY_NEEDED": {
        "kind": "flag",
        "row": "9c",
        "text": "Molecular criteria are met for {approach}, but no functional result is on file. A laboratory result would be needed to move the category.",
    },
    "S09D-NOTICE_UNCURATED": {
        "kind": "flag",
        "row": "9d",
        "text": "No curation was found for {gene} and {disease}. This is expected for a novel candidate and is not a refutation. The gate did not hold.",
    },
    "S09D-NOTICE_UNGRADED": {
        "kind": "flag",
        "row": "9d",
        "text": "A curation exists for {gene} and {disease} but its tier is not in the standard list. The gate did not hold.",
    },
    "S09D-SOURCE_DISAGREE": {
        "kind": "flag",
        "row": "9d",
        "text": "Open Targets shows tier {ot_tier} for {gene} and {disease}; the curation resolver shows {tier}. The resolver result was used.",
    },
    "criteria_scope_note": {
        "kind": "note",
        "row": "9c",
        "text": "These are published criteria applied to a variant class. They do not assess any person. "
        "The treating clinician and the programme team decide. Research use only.",
    },
    "criteria_person_note": {
        "kind": "note",
        "row": "9c",
        "text": "This tool compares published criteria at the variant-class level only. It cannot say whether any person meets a programme's "
        "or trial's entry rules. The programme or trial team and the treating clinician decide.",
    },
}
