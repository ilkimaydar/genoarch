"""Every number this package decides by, with where it comes from.

`SPEC` values are quoted from `S01 - Deep phenotyping and candidate ranking.md` (section in the comment). `PICK` values are choices of the
implementing agent where the specification leaves the value open: each names an owner step and appears in `OPEN_CONSTANTS`, which the
report lists under "owner decisions". Nothing here was tuned on real clinical text, on a calibration run or on a benchmark: no such data
was available to this task.

All thresholds that act on information content are compared as integers in millionths (`ic6`), the unit the shipped index stores, so that the
Python and a JavaScript port decide identically.
"""
from __future__ import annotations

from typing import Any

# ---------------------------------------------------------------------------------------------------------------------------------- 1a
MAX_TEXT_CHARS = 200_000  # PICK: refuse longer input (a guard, not a clinical limit). TODO owner: confirm the limit for the browser path.
MAX_PHRASE_TOKENS = 24  # PICK (a guard): dictionary phrases longer than this are skipped; the longest phrase of the shipped index (2026-09-01) has 17.

# S01 section 5: abstain when "1a yields fewer than 2 terms with conf at least tau_term".
MIN_TERMS_FOR_1A = 2  # SPEC S01 section 5
TAU_TERM_MILLI = 700  # PICK: S01 names tau_term and gives no value. TODO owner: set from the term-confidence calibration (S01-10, ENG-164).
TAU_REVIEW_FLOOR_MILLI = 500  # PICK: below this a mention is held for review ("low_confidence"). TODO owner: same calibration.

# Confidence arithmetic (integer thousandths; see docs/lexical_rules.md). The structure follows S01 section 4 (span length and term IC are
# two of the features it lists); the weights are PICKs and are not fitted. TODO owner: replace with the isotonic calibrator of S01-10.
CONF_BASE_MILLI = {"label_exact": 900, "label_stem": 860, "synonym_exact": 820, "synonym_stem": 780, "abbreviation": 640}
CONF_LEN_MILLI = {1: -60, 2: 0, 3: 30}  # by number of content (non-stop-word) tokens; 3 means three or more
CONF_IC_HIGH_IC6 = 3_000_000
CONF_IC_HIGH_MILLI = 30
CONF_IC_MID_IC6 = 1_500_000
CONF_IC_MID_MILLI = 10
CONF_AMBIGUITY_MILLI = -80  # per extra term that shares the same dictionary key
CONF_AMBIGUITY_CAP_MILLI = -160
CONF_ASSERTION_MILLI = {"negation": -40, "uncertain": -200, "hypothetical": -200, "family": 0}
CONF_FLOOR_MILLI = 100
CONF_CAP_MILLI = 990  # a text-derived term never reaches 1.0; S01 section 2 gives conf 1 to user-supplied terms only

REVIEW_ON_NEGATION = True  # PICK: every lexically negated mention is held for review (S01 section 7). TODO owner: confirm, or lift for high confidence.

# ---------------------------------------------------------------------------------------------------------------------------------- 1b
MAX_REPLACED_BY_HOPS = 5  # SPEC S01 section 4: "obsolete ids follow replaced_by chains of at most five hops"
OVER_GENERAL_IC6 = 2_000_000  # SPEC S01 section 4: "over_general at IC below 2 [default, to tune]". TODO owner: tune.
MAX_UNRESOLVED_CHARS = 120  # PICK: an unresolved raw input string is cut to this length in the output
# PICK: name prefixes that mark a pair of opposite findings (S01 section 4 gives hypotonia and hypertonia as the example of "sibling antonyms").
# TODO owner: replace the prefix heuristic by a curated antonym list.
ANTONYM_PREFIX_PAIRS = (
    ("hyper", "hypo"), ("macro", "micro"), ("poly", "oligo"), ("increased", "decreased"), ("long", "short"), ("large", "small"), ("tall", "short"),
)

# ---------------------------------------------------------------------------------------------------------------------------------- 1d
DEFAULT_K_MAX = 10  # PICK from the worked example's config (S01_worked_example.synthetic.json: k_max 10). TODO owner: S01-13 tunes it.
MIN_STRATUM_CAL = 100  # SPEC S01 section 4: "Strata under 100 calibration cases merge"
# PICK: the spec's examples show "n1-3" and "n4-6" only. TODO owner: ENG-166 fixes the bins with the calibration cases.
N_TERMS_BINS = ((1, 3, "n1-3"), (4, 6, "n4-6"), (7, 12, "n7-12"), (13, None, "n13+"))
IC_TERTILES = ("low", "mid", "high")  # the spec's examples show "low" and "mid"; the cut points come from the calibration artefact
NEXT_EVIDENCE_MAX = 3  # SPEC S01 section 5: the 1d message names three next findings
CONFORMAL_TOLERANCE = 1e-12  # PICK: slack when comparing a posterior with the quantile, against float noise
QUANTILE_TOLERANCE = 1e-9  # PICK: slack in ceil((n+1)(1-alpha)), against float noise (150 x 0.82 is 123.00000000000001, which would round up to 124)
BOUND_CONFIDENCE = 0.95  # SPEC S01 section 4: "one-sided 95% Clopper-Pearson upper bound"

# Closed vocabularies -----------------------------------------------------------------------------------------------------------------------
REVIEW_REASONS = ("negation", "uncertain", "hypothetical", "family", "low_confidence", "ambiguous")
# S01 section 2 and 4 list the first five codes (over_general, low_confidence, obsolete_mapped, family_history, non_phenotypic_aspect).
# The others are needed by rules the same sections state without naming a code; each is an extension to S01's list.
FLAG_CODES = (
    "over_general", "low_confidence", "obsolete_mapped", "family_history", "non_phenotypic_aspect",
    "antonym_pair", "absent_implied_by_present", "absent_folded",
    "replaced_chain_too_long", "replaced_by_cycle", "obsolete_no_replacement",
)
# Reason codes. SET_WITHIN_KMAX and SET_TOO_LARGE are S01 section 2. TOO_LITTLE_TEXT and CONTRADICTORY_FINDINGS are the code names of the SL11
# catalogue (S01 gives their messages only). SET_EMPTY (a set with no disease is not a proceed) and the rest are extensions this package needs.
ABSTAIN_1A = "TOO_LITTLE_TEXT"
ABSTAIN_1B = "CONTRADICTORY_FINDINGS"
REASON_PROCEED_A = "SET_WITHIN_KMAX"
REASON_ABSTAIN_A = "SET_TOO_LARGE"
REASON_ABSTAIN_EMPTY = "SET_EMPTY"
REASON_PROCEED_B = "SCORE_AT_OR_ABOVE_TAU"
REASON_ABSTAIN_B = "SCORE_BELOW_TAU"
REASON_UPSTREAM = "UPSTREAM_ABSTAINED"
REASON_NOT_CALIBRATED = "GATE_NOT_CALIBRATED"
REASON_CODES = (REASON_PROCEED_A, REASON_ABSTAIN_A, REASON_ABSTAIN_EMPTY, REASON_PROCEED_B, REASON_ABSTAIN_B, REASON_UPSTREAM, REASON_NOT_CALIBRATED)

# Messages. The first three are verbatim from S01 section 5 ("Messages (exact)"); the others are author wording and say so.
MSG_1A = "Not enough clinical text to extract phenotypes. Add findings or enter HPO terms directly."
MSG_1B = "The findings contradict each other: {term} is recorded as both present and excluded. Resolve the conflict to continue."
MSG_1D = (
    "These phenotypes do not separate the candidate diseases at your error budget ({N} diseases remain plausible). "
    "Examining {next_1}, {next_2} or {next_3} would narrow them most."
)
MSG_1D_HEAD = "These phenotypes do not separate the candidate diseases at your error budget ({N} diseases remain plausible)."  # first sentence of MSG_1D
MSG_1D_HEAD_NO_N = "These phenotypes do not separate the candidate diseases at your error budget."  # AUTHOR WORDING: used by rule B, which has no set size
MSG_1D_NEXT = {  # the second sentence of MSG_1D for three suggestions; the shorter ones are AUTHOR WORDING derived from it
    3: " Examining {next_1}, {next_2} or {next_3} would narrow them most.",
    2: " Examining {next_1} or {next_2} would narrow them most.",
    1: " Examining {next_1} would narrow them most.",
    0: "",
}
MSG_SET_EMPTY = "No disease in the index reaches the confidence needed at your error budget."  # AUTHOR WORDING: not in S01 or the SL11 catalogue
MSG_NOT_CALIBRATED = (  # AUTHOR WORDING, not in S01 or the SL11 catalogue. TODO owner: replace with catalogue text.
    "No calibration is available for this gate, so a proceed verdict cannot be certified. The ranking below is not filtered by this gate."
)
MSG_OPEN_WORLD = (  # AUTHOR WORDING from S01 section 7 ("Proceed never claims exclusion; UI says novel diseases cannot be excluded")
    "The open-world test did not find these phenotypes better than random phenotype sets. A proceed verdict does not show that the "
    "true disease is in the index, and diseases that are not in it cannot be excluded."
)

# Strict-evaluation pair (skill udp-evidence-honesty, Decision D-130): any mention of Step 1 ranking accuracy carries both pairs.
EVIDENCE_PAIR = (
    "Headline (case's own paper in the index): disease top-1 0.613, gene top-1 0.658. "
    "Strict (case's own paper withheld, E0b, provisional AI-agent run): disease top-1 0.232 (95% interval 0.175 to 0.284), gene top-1 0.305."
)

# Open constants: the list the report prints under "owner decisions". (name, value, source, owner step)
OPEN_CONSTANTS: tuple[tuple[str, Any, str, str], ...] = (
    ("TAU_TERM_MILLI", TAU_TERM_MILLI, "PICK (S01 section 5 names tau_term, no value)", "set from the term-confidence calibration, ENG-164"),
    ("TAU_REVIEW_FLOOR_MILLI", TAU_REVIEW_FLOOR_MILLI, "PICK", "set from the same calibration"),
    ("CONF_* weights", CONF_BASE_MILLI, "PICK (structure from S01 section 4, weights not fitted)", "replace by the isotonic calibrator, ENG-164"),
    ("REVIEW_ON_NEGATION", REVIEW_ON_NEGATION, "PICK (S01 section 7 reading)", "confirm that lexical negation is always reviewed"),
    ("OVER_GENERAL_IC6", OVER_GENERAL_IC6, "SPEC value, marked 'to tune' by S01", "tune on the Phenopacket Store slice"),
    ("MAX_TEXT_CHARS", MAX_TEXT_CHARS, "PICK (guard)", "confirm for the browser path"),
    ("DEFAULT_K_MAX", DEFAULT_K_MAX, "PICK from the worked example config", "ENG-166 (fixed-sequence testing) sets it"),
    ("N_TERMS_BINS", N_TERMS_BINS, "PICK beyond the two bins the spec's examples show", "ENG-166"),
    ("ANTONYM_PREFIX_PAIRS", ANTONYM_PREFIX_PAIRS, "PICK (S01 names the flag and one example, not the rule)", "curate an antonym list"),
    ("alpha_spent", "alpha on proceed, none on abstain", "PICK (the worked example's abstain has no record)", "align with the L1 risk ledger (V01 F25)"),
    ("MSG_NOT_CALIBRATED, MSG_SET_EMPTY, MSG_1D_HEAD_NO_N, MSG_1D_NEXT[0..2], MSG_OPEN_WORLD", "author wording", "PICK", "replace with SL11 catalogue text"),
    ("alpha, tau, q_hat, n_cal, IC-mass cut points", None, "come from a calibration artefact that does not exist yet", "ENG-166 produces it"),
)
