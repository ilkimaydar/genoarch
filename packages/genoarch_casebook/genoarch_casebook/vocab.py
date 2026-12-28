"""Closed vocabularies of SX3 (rows 5c, 17f and 8i). Every list names the section of the specification it comes from.

Source: `SX3 - Case lookup, limits view and hypothesis ledger 5c 17f 8i.md` (called "the spec" below) and its synthetic examples folder. Where a
list is read only from the synthetic examples (the spec names the field but not its members) the comment says so, and the list is UNVERIFIED
against any production list.
"""

from __future__ import annotations

RESEARCH_USE_ONLY_LINE = "Research use only; not a treatment recommendation."  # spec section 4.7 (17f closing line) and section 5 (8i next_action texts)

# Spec section 5: "New members of the closed resolves_with list: pin_corpus, card_added, dossier_hash, person_confirm; reused: extra_hpo_terms (S05),
# report_template_issue (SB9), enter_outcome (SB7)". Adding the four new members now is SX3-D4 default (a); the owner may defer it (OD-044).
RESOLVES_REUSED = ("extra_hpo_terms", "report_template_issue", "enter_outcome")
RESOLVES_NEW = ("pin_corpus", "card_added", "dossier_hash", "person_confirm")
RESOLVES_WITH = RESOLVES_REUSED + RESOLVES_NEW

# Spec section 5, column A10: the A10 abstention reason a row maps to, or `none` for the two 17f page-level refusals.
A10_COLUMN = ("input_out_of_domain", "no_evidence_found", "none")
# The eight A10 reasons a ledger code may carry on a card (the synthetic 17f input lists these eight; the schema package lists seven, see README).
CARD_A10_REASONS = (
    "below_threshold",
    "no_evidence_found",
    "ambiguous_mapping",
    "licence_forbids",
    "input_out_of_domain",
    "upstream_abstained",
    "sequence_too_long",
    "insufficient_credits",
)

# Spec section 2: "`diagnosis`, `dose`, `route`, `eligibility`, `recommendation`, `name` and `contact` cannot exist". The remaining names come from
# the reference check I10 of the examples (sx3_checks.py): identifiers and free text that must never be a key of an entry or an output.
FORBIDDEN_KEYS = frozenset(
    {
        "diagnosis",
        "dose",
        "route",
        "eligibility",
        "recommendation",
        "name",
        "contact",
        "mrn",
        "dob",
        "patient",
        "email",
        "phone",
        "free_text",
        "address",
    }
)

# Spec section 4.4: strata of folded present terms: 4 to 5, 6 to 8, 9 to 12, 13 or more. Spec section 5 (phenotype_nonspecific): fewer than four.
STRATA = ("4-5", "6-8", "9-12", "13+")
MIN_TERMS = 4
MAX_ROWS = 10  # spec section 4.5: top 10
FEW_ROWS_BELOW = 3  # spec section 4.5: one or two rows carry the fixed short-list statement
SHARED_FRACTION = 0.5  # spec section 4.5: "at least half the term's own information" (the spec calls it "my pick")
MAX_LISTED_FEATURES = 5  # cap of the reference scorer in the examples (sx3_checks.py `parts`); not in the spec text: UNVERIFIED

# Spec section 4.7: more than 12 kinds are grouped under a fixed line.
MAX_GROUPS = 12
# Spec section 8 (17f): Flesch-Kincaid grade at most 9. The 600-word bound is the example check F6 ("one page"), not the spec text: UNVERIFIED.
MAX_FK_GRADE = 9.0
MAX_PAGE_WORDS = 600

# Spec section 4.7: "Five section ids with fixed headings"; the ids are those of the example view.
SECTION_IDS = ("s1_looked_at", "s2_not_looked_at", "s3_not_answered", "s4_could_change", "s5_please_read")
TITLE_SECTION_ID = "s0_title"
COVERAGE_STATES = ("assessed_adequately", "assessed_with_gaps", "not_assessed", "coverage_unknown")  # spec section 4.7

# Spec section 2: S8iEntry kinds, outcome kinds, source types, entered_by, candidate states and `auto_scored: false`.
ENTRY_KINDS = ("hypothesis", "outcome", "candidate")
HYPOTHESIS_STATES = ("active", "tombstoned")
OUTCOME_KINDS = ("approval", "trial_result", "own_test")
SOURCE_TYPES = ("NCT", "FDA_APPL", "PMID", "OWN_RECORD")
ENTERED_BY = ("person", "person_confirmed")
CANDIDATE_STATES = ("suggested", "accepted", "dismissed")
# Closed lists read from the synthetic ledger example (`closed_lists`): the spec names `result?`, `note_code` and `observed_status` only.
RESULT_TRIAL = ("met_endpoint", "not_met", "mixed", "terminated")
RESULT_OWN_TEST = ("supported", "not_supported", "inconclusive")
NOTE_CODES = ("none", "small_sample", "single_site", "replication_pending")
CANDIDATE_STATUSES = ("approved", "recruiting", "completed", "terminated", "results_posted")

ZERO_HASH = "sha256:" + "0" * 64  # first prev_hash of a chain (the examples' value)
SUPPRESS_BELOW = 5  # spec section 8 (8i): "CSV prints <5"; cells of 1 to 4 are shown as <5

# Spec section 4.8 / 8: the fixed label of the summary, text as in the example summary.
SUMMARY_LABEL = "Self-reported counts from this group's own ledger. Not a performance estimate of the platform or of any method."

# Spec section 2: egress of a 5c lookup.
EGRESS_LEVEL_5C = "E0"
