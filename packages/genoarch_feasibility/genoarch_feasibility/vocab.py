"""Closed vocabularies, fixed texts and limits of the S18 feasibility note.

Source: S18 spec sections 2 to 5 (`S18 - Genetic-medicine feasibility screen.md`) and the draft vocabulary file `S18_examples/s18_vocab.json`
(version S18-VOC-0.1, state draft). The technology term lists are retrieval and classification vocabulary: reviewer-owned and unsigned in
this draft, so every note carries the standing line `UNVERIFIED:technology_vocabulary:reviewer_sign_off_pending` (S18 section 7, item 5).
The fixed texts are the exact texts of the vocabulary file; changing a word here changes the golden files on purpose.
Research use only. Nothing here is a clinical rule set.
"""

from __future__ import annotations

VOCAB_VERSION = "S18-VOC-0.1"
VOCAB_STATE = "draft"

# S09's six table rows, in S09's fixed order (S09 section 4, `modality_fit.py` TABLE), with the SB9 family map (S18 section 2 Row.family).
MODALITY_ROWS = (
    "augment_or_replace",
    "potentiate_correct_readthrough",
    "redirect_splicing",
    "allele_selective_reduction",
    "total_reduction",
    "substrate_or_pathway_offset",
)
MODALITY_FAMILY = {
    "augment_or_replace": "replacement",
    "potentiate_correct_readthrough": "small_molecule",
    "redirect_splicing": "oligonucleotide",
    "allele_selective_reduction": "oligonucleotide",
    "total_reduction": "oligonucleotide",
    "substrate_or_pathway_offset": "small_molecule",
}
FAMILIES = ("replacement", "oligonucleotide", "small_molecule")
S09_STATES = ("supported", "conditional", "not_applicable", "blocked", "not_offered")
CANDIDATE_STATES = ("supported", "conditional")  # R2: evidence is shown on these two states only
CONFLICT_STATES = ("blocked", "not_applicable", "not_offered")  # R4: a matching record on these rows is `inconsistent`
SCREEN_STATES = ("NOTE_ISSUED", "NOTE_WITH_GAPS", "NOT_OFFERED", "ABSTAINED", "SKIPPED", "REFUSED")
NOTE_STATES = ("NOTE_ISSUED", "NOTE_WITH_GAPS")  # states that carry candidate rows and the hand-off statement
BLOCK_STATUS = ("SUCCEEDED", "ABSTAINED", "SKIPPED", "FAILED")  # SB12 section 2 shared Block
S09_DECISIONS = ("proceed", "proceed_with_flags", "no_modality_fit", "abstain")  # S09 section 2
MECHANISM_CLASSES = ("LoF", "GoF", "DN")
PRECEDENT_STATUS = ("ok", "none_retrieved", "partial", "NOT_ASSESSED_ERROR", "not_assessable")  # S18 section 2 Precedent
REACH_STATES = ("reachable", "conditional", "not_assessable")  # SB9 section 2 reach_map cells
CRITERIA_CATEGORIES = ("met", "partly_met", "not_met", "cannot_assess")  # 9c's own names (S18 M4)
APPROACHES = ("splice_correction", "exon_skipping", "rna_knockdown")
# Display map of S18 M4 ("my pick; SB9 owner confirms"): which S09 rows show which 9c approach.
APPROACH_TO_ROWS = {
    "splice_correction": ("redirect_splicing",),
    "exon_skipping": ("redirect_splicing",),
    "rna_knockdown": ("total_reduction", "allele_selective_reduction"),
}

ABSTENTION_CODES = ("NO_TISSUE",)
REFUSAL_CODES = (
    "S18-REFUSE-FORBIDDEN",
    "S18-REFUSE-ADMISSION",
    "S18-REFUSE-PURPOSE",
    "S18-REFUSE-VARIANT_OR_SEQUENCE",
    "S18-REFUSE-OUT_OF_DOMAIN",
    "S18-REFUSE-QUOTA",
)
# This package produces the first two; the other four belong to the admission guard (backlog task S18-02, flagged OWNER, not built here).
PRODUCED_REFUSAL_CODES = ("S18-REFUSE-FORBIDDEN", "S18-REFUSE-ADMISSION")
RESOLVES_WITH = (
    "provide_affected_tissue",
    "run_upstream_step",
    "enable_trial_lookup",
    "check_official_page",
    "reviewer_sign_off",
    "search_another_source",
)
OUTBOUND_KEYS = ("gene_symbol", "disease_id", "disease_term", "keyword", "nct_id", "status_filter", "page_size", "page_token")
AUDIT_ACTIONS = ("scope_guard.deny", "lint.refuse")
AUDIT_DETAIL_KEYS = ("stage", "rule_id", "target_id")
# S18 section 2 rule R3 and the vocabulary file: no key with one of these names may exist in an emitted note.
FORBIDDEN_OUTPUT_KEYS = (
    "score",
    "rank",
    "ranking",
    "probability",
    "confidence",
    "recommendation",
    "priority",
    "likelihood",
    "verdict",
    "eligible",
    "dose",
    "dosing",
    "sequence",
    "guide",
    "vector_design",
    "construct",
    "protocol",
)
LIMITS = {"targets_per_run": 10, "targets_per_day": 50}  # "my picks" (S18 section 5); only the first is used here, as the model's length bound

EGRESS_CEILINGS = {"E0": (), "E1": ("gene",), "E2": ("gene", "disease"), "E3": ()}  # S18 section 3 and test C12

RUNGS = {"PR1": "literature", "PR2": "individual_patient_report", "PR3": "registered_study", "PR4": "therapy_on_record"}

# Retrieval and classification vocabulary (S18 M5). Reviewer-owned, unsigned. Matching is by whole term on lower-case normalised text.
TECHNOLOGY_TERMS = {
    "replacement": ("gene addition", "gene replacement", "gene transfer", "adeno-associated", "aav", "lentiviral"),
    "oligonucleotide": ("antisense", "oligonucleotide", "splice-switching", "exon skipping", "exon-skipping", "gapmer", "sirna", "splice-modulating"),
    "small_molecule": ("read-through", "readthrough", "nonsense suppression"),
}
OLIGONUCLEOTIDE_SUBTAGS = {
    "redirect_splicing": ("splice-switching", "splice-modulating", "exon skipping", "exon-skipping", "splice"),
    "allele_selective_reduction": ("allele-specific", "allele specific", "haplospecific"),
    "total_reduction": ("gapmer", "knockdown", "sirna"),
}
TECHNOLOGY_TO_ROW = {"replacement": "augment_or_replace", "small_molecule": "potentiate_correct_readthrough"}
N_OF_1_TERMS = ("n-of-1", "n=1", "individualized", "individualised", "personalized", "personalised", "single-patient", "bespoke")

DEFERRED_SLOTS = (  # S18 M7
    {"id": "null_genotype_immunogenicity", "register_ref": "G02-007"},
    {"id": "allele_linkage_phasing", "register_ref": "G02-009"},
    {"id": "cell_type_resolved_expression", "register_ref": "G02-012"},
)
DOCUMENT_POINTER_IDS = (
    "US-ORPHAN-DESIGNATION",
    "US-RPD-DESIGNATION-VOUCHER",
    "US-PLAUSIBLE-MECHANISM-DRAFT",
    "US-GENOME-EDITING-BLA-DRAFT",
    "US-INDIVIDUALIZED-ASO-DRAFT",
    "US-EXPANDED-ACCESS",
    "EU-ORPHAN-DESIGNATION",
    "INT-WHO-ICTRP",
)
FIXED_IDS = ("ending", "handoff", "genome_editing_not_assessed", "not_offered")  # Block.fixed values used by S18

# Standing lines, on every note that read a table or a vocabulary (S18 section 7, items 1 and 5). Format: UNVERIFIED:<scope>:<reason> (SB12 section 2).
STANDING_UNVERIFIED = (
    "UNVERIFIED:technology_vocabulary:reviewer_sign_off_pending",
    "UNVERIFIED:precedent_recall:retrieval_recall_unmeasured",
    "UNVERIFIED:s09_table:expert_sign_off_pending",
)
DOCUMENT_UNVERIFIED = "UNVERIFIED:documents:id_not_in_table_at_asof"
# This package's own line: S21's triage was searched after the as-of date, so it is not shown.
THERAPY_UNVERIFIED = "UNVERIFIED:therapy_on_record:searched_after_asof"

# As-of precision per source (S18 section 6): MANE pin exact; PubMed approximate; registry existence only; regulatory rows exact.
ASOF_PRECISION = {"mane_select": "exact", "pubmed": "approximate", "registry": "existence_only", "documents": "exact"}
ASOF_PRECISION_VALUES = ("exact", "approximate", "existence_only", "not_dated")

TEXTS = {
    "ending": "Research use only; not a treatment recommendation.",
    "handoff": (
        "This note lists public evidence only. Whether any gene-directed approach is worth pursuing is a question for a clinical geneticist "
        "and the treating team."
    ),
    "genome_editing_not_assessed": "Genome editing is not assessed in this version.",
    "not_offered": (
        "The target assessment table offers no row for this mechanism and these facts. "
        "This is a finding of the table, not a statement about the disease."
    ),
    "abstain_no_tissue": (
        "No affected tissue is on record for this gene and disease, so this screen cannot show where an approach would need to act or whether the gene is "
        "expressed there, and it has not issued a feasibility note. Gene-level facts are shown with sources and dates."
    ),
    "skipped_upstream": "The target assessment step abstained, so this screen did not run and made no outbound query. The upstream code is carried unchanged.",
    "refuse_forbidden": (
        "This screen lists public evidence at planning level and does not accept requests for designs, sequences, quantities or protocols. Nothing was queried."
    ),
    "refuse_admission": (
        "The request did not pass the admission guard because a field was unknown or the upstream object could not be matched to this run. Nothing was queried."
    ),
    "refuse_purpose": "The recorded use of this case does not include drug development research, so this screen did not run. Nothing was queried.",
    "refuse_variant_or_sequence": "This screen works at gene level and does not accept variant strings or sequence-like values. Nothing was queried.",
    "refuse_out_of_domain": "This screen accepts human genes only. Nothing was queried.",
    "refuse_quota": "The limit of targets per run was reached. Nothing was queried for this target.",
    "conflict_flag": (
        "Public records name an approach that the target assessment table blocks for this mechanism. The table state is unchanged; the records are "
        "listed for a person to review."
    ),
    "none_retrieved": "No records were retrieved for this query on this date. This is not evidence that none exist.",
    "error_not_assessed": "The lookup failed, so this item is not assessed. A failed lookup is not a negative result.",
    "deferred_slot": "Not assessed in this version. An empty slot is not a finding.",
    "off_by_ceiling": "This lookup did not run because the egress ceiling for this deployment does not allow it, so this item is not assessed.",
}

# Wording lint configuration (S18 section 5 and V04 SG-1 as the vocabulary file states it). The design rule is this package's own addition: see lint.py.
LINT = {
    "directive_stems": ("recommend", "advise", "should", "must", "prescrib", "suitable for", "good candidate for", "start treatment", "begin treatment"),
    "eligibility_stems": ("eligib", "qualif"),
    "claim_words": (
        "will respond",
        "cure",
        "curative",
        "efficacious",
        "effective treatment",
        "urgent",
        "immediately",
        "time-critical",
        "act now",
        "the diagnosis is",
    ),
    "negators": ("not", "no", "never", "cannot", "without", "isnt", "dont", "doesnt"),
    "negator_window_tokens": 3,
    "dose_unit_pattern": r"\b\d+(?:\.\d+)?\s?(?:mg|mcg|ug|g|ml|iu|units?)(?:/kg|/m2|/day)?\b",
    "dose_words": ("dose", "doses", "dosing", "dosage", "per kg", "mg/kg"),
    "nucleotide_run_min": 10,
}
