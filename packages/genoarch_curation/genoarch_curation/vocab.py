"""Closed vocabularies, fixed message texts and dated constants for SB4 sub-steps 4b, 4e, 4f and 4g (task SB4-01).

Each term comes from "SB4 - Pathogenicity sub-steps 4b 4e 4f 4g.md" (cited by section) or from a file in its SB4_examples folder. A term that the
specification does not name is listed in `PICKS` with the reason, so a reader can see what this package added. Research use only: the messages
describe research triage of evidence items and give no advice about any person's care.
"""

from __future__ import annotations

from typing import Any, Dict, Mapping, Optional, Tuple

RUO_NOTICE = "Research use only. This is research triage of evidence items, not a clinical result, and it gives no advice about any person's care."

# ---- 4b (SB4 section 2 and section 4) -------------------------------------------------------------------------------------------------------------
LOCATION_CLASSES: Tuple[str, ...] = (
    "canonical_splice",
    "splice_region",
    "synonymous",
    "intronic_near",
    "deep_intronic",
    "utr5",
    "utr3",
    "regulatory",
    "intergenic",
)
ROUTES: Tuple[str, ...] = ("splice_scoring", "pvs1_tree", "display_only", "abstain")
# SB4 section 4, 4b step 1; the deep_intronic row follows conflict 1 (display-only scores, no points).
DEFAULT_ROUTES: Mapping[str, str] = {
    "canonical_splice": "pvs1_tree",
    "splice_region": "splice_scoring",
    "synonymous": "splice_scoring",
    "intronic_near": "splice_scoring",
    "deep_intronic": "display_only",
    "utr5": "abstain",
    "utr3": "abstain",
    "regulatory": "abstain",
    "intergenic": "abstain",
}
LICENCE_MODES: Tuple[str, ...] = ("open_only", "academic_nc", "byo")  # S04 section 2 `licence_mode`
OPERATOR_PROFILES: Tuple[str, ...] = ("non_commercial_org", "commercial")  # S06 section 2 `operator_profile`
NPID_DETAILS: Tuple[str, ...] = ("NONCODING_CLASS", "TRANSCRIPT_MISMATCH", "UNCALIBRATED_ONLY", "NO_ROW")  # SB4 section 5, row 4b
SLOT_CODES: Tuple[str, ...] = ("PVS1_Strength", "BP7", "PS1")  # SB4 section 4, 4b step 4 (the splicing recommendations, abstract read only)
SPLICE_CUTOFFS: Mapping[str, float] = {"pp3_min": 0.2, "bp4_max": 0.1}  # S04 section 4.2, taken from Walker 2023 unchanged
SPLICE_POINTS: Mapping[str, int] = {"PP3": 1, "BP4": -1}  # both Supporting (S04 section 4.2; section 4.5: Supporting counts 1 point)

# ---- 4e (SB4 section 2 and section 4) -------------------------------------------------------------------------------------------------------------
MOI_VALUES: Tuple[str, ...] = ("AD", "AR", "XLD", "XLR", "MT")  # plus "unknown" for the primary value
MOI_STATES: Tuple[str, ...] = ("CONCORDANT", "CONFLICT", "UNKNOWN")
MECHANISMS: Tuple[str, ...] = ("LoF", "GoF", "DN")  # plus "unknown"
FORBIDDEN_PRODUCERS: Tuple[str, ...] = ("S04", "S06", "S09")  # the firewall of SB4 section 4, 4e

# ---- 4f (SB4 section 2 and section 4) -------------------------------------------------------------------------------------------------------------
DRAFT_CODES: Tuple[str, ...] = ("PS2", "PM6", "PM3", "PS4", "PP1", "BS4")
GATE_NAMES: Tuple[str, ...] = ("identity", "contamination", "permits", "origin", "level", "phase", "second_allele", "count_confirmed", "rule_date")
S02_STATES: Tuple[str, ...] = ("OK", "CONTAMINATION", "IDENTITY_FAILURE")
PERMIT_KEYS: Tuple[str, ...] = ("singleton", "recessive", "denovo", "segregation", "mito")
# S04 section 4.5: Supporting, Moderate, Strong, Very Strong count 1, 2, 4, 8 points.
STRENGTH_POINTS: Mapping[str, int] = {"supporting": 1, "moderate": 2, "strong": 4, "very_strong": 8}

# ---- 4g (SB4 section 2 and section 4) -------------------------------------------------------------------------------------------------------------
HUMAN_ACTIONS: Tuple[str, ...] = ("accept", "modify", "reject", "defer", "endorse", "withdraw")
SYSTEM_ACTIONS: Tuple[str, ...] = ("draft", "payload_changed")  # lifecycle rows the system writes (SB4_examples/sb4_4g_events.json)
POLICIES: Tuple[str, ...] = ("single", "two_person")
ITEM_KINDS: Tuple[str, ...] = ("4b_slot", "4d", "4f", "6a", "S20", "manual")  # SB4 section 4, 4g: the producers that share one pending lane
ITEM_STATES: Tuple[str, ...] = ("pending", "accepted", "endorsed", "rejected", "withdrawn", "stale")
# The closed reason list of SB4_examples/sb4_4g_events.json; that it equals S17's list is UNVERIFIED (S17's list was not read).
DEFAULT_REASON_CODES: Tuple[str, ...] = (
    "SOURCE_CHECKED",
    "COUNT_CONFIRMED",
    "PHENOTYPE_STATED",
    "PARENTAGE_CONFIRMED",
    "PHASE_CONFIRMED",
    "STRENGTH_LOWERED",
    "DUPLICATE_COHORT",
    "SOURCE_RETRACTED",
    "NOT_APPLICABLE",
    "OUTSIDE_SCOPE",
)
AUDIT_CLASS = "signoff"  # SB4 section 4, 4g and conflict 12
AUDIT_ACTIONS: Mapping[str, str] = {"decide": "evidence.decide", "withdraw": "evidence.withdraw"}  # conflict 12 (requested, not yet in SF2's registry)

# ---- rule dates (SB4 section 6; PubMed e-publication dates read on 2026-12-23 by the specification) -----------------------------------------------
RULE_DATES: Mapping[str, str] = {
    "ellingford2022": "2022-07-19",
    "walker2023": "2023-06-22",
    "biesecker2023": "2023-12-15",  # S16's `clingen-2024` boundary
    "rowlands2024": "2024-09-24",  # PS4-LRCalc
}

# ---- messages (SB4 section 5; wording the specification does not give is marked in PICKS) ---------------------------------------------------------
MESSAGES: Mapping[str, str] = {
    "NO_PREDICTOR_IN_DOMAIN": (
        "No calibrated predictor covers {location_class} variants; computational evidence was not used. "
        "RNA or functional evidence can still be entered."
    ),
    "LICENCE_DENIED": "{predictor} was not used: its licence allows non-commercial use only and this run is {mode}.",
    "PREDICTOR_DISCORDANT": "{a} and {b} disagree, so computational evidence was set to 0 points.",
    "RULE_NOT_YET_PUBLISHED": "The rule behind this item was not yet published on the as-of date, so it was not applied.",
    "BYO_PROVENANCE_MISSING": "The supplied score file lacks {missing}, so its scores were not used.",
    "MECHANISM_UNKNOWN": (
        "No curated source in this snapshot states a mechanism for {gene}, so PVS1 was not assigned. A mechanism with a citation can be entered."
    ),
    "MOI_CONFLICT": "Curated sources disagree about the inheritance pattern of {gene}, so no single pattern is stated and the values are listed side by side.",
    "CIRCULAR_INPUT": "An input produced by {producer} was refused because this step feeds that stage.",
    "SOURCE_SCHEMA_CHANGED": "The source file header changed, so the snapshot was not promoted.",
    "PHENOTYPE_LEVEL_MISSING": "A de novo candidate is present, but no phenotype-match level has been stated, so no PS2 or PM6 points were drafted.",
    "PARENTAL_GENOTYPES_MISSING": "The origin of this variant is undetermined because parental genotypes are not on file, so no PS2 or PM6 draft was made.",
    "COUNT_UNCONFIRMED": "Case counts from the literature list are unconfirmed, so no PS4 draft was made.",
    "PHASE_NOT_TRANS": "The two variants are not confirmed in trans, so no PM3 draft was made.",
    "SECOND_ALLELE_UNCLASSED": "The second variant in this gene has no P or LP class on file, so no PM3 draft was made.",
    "N_TRANS_MISSING": "No in-trans observation count has been stated, so no PM3 points were drafted.",
    "GATE_IDENTITY": "A sample identity or contamination flag applies to this analysis, so no case-evidence draft was made.",
    "GATE_PERMITS": "The upstream quality step does not permit this criterion for this case, so no draft was made.",
    "SEGREGATION_ORIGIN_CONFLICT": "The segregation result and the origin result contradict each other, so no PP1 or BS4 draft was made.",
    "PENDING_NOT_COUNTED": "{n} evidence items await review and are not counted in this classification.",
}
# `resolves_with` tokens: the values named in SB4 section 5 (proposed members of the closed list shared with S05's NextEvidence and SG-7).
RESOLVES_WITH: Mapping[str, Tuple[str, ...]] = {
    "NO_PREDICTOR_IN_DOMAIN": ("rna_splicing_result", "byo_scores"),
    "LICENCE_DENIED": ("licence_mode_change",),
    "PREDICTOR_DISCORDANT": ("licence_mode_change",),
    "RULE_NOT_YET_PUBLISHED": (),
    "BYO_PROVENANCE_MISSING": ("byo_scores",),
    "MECHANISM_UNKNOWN": ("person_entered_mechanism", "new_snapshot"),
    "MOI_CONFLICT": ("person_entered_mechanism", "new_snapshot"),
    "CIRCULAR_INPUT": (),
    "SOURCE_SCHEMA_CHANGED": (),
    "PHENOTYPE_LEVEL_MISSING": ("phenotype_match_level",),
    "PARENTAL_GENOTYPES_MISSING": ("parental_genotypes",),
    "COUNT_UNCONFIRMED": ("count_confirmation",),
    "PHASE_NOT_TRANS": ("phase",),
    "SECOND_ALLELE_UNCLASSED": (),
    "N_TRANS_MISSING": (),
    "GATE_IDENTITY": (),
    "GATE_PERMITS": (),
    "SEGREGATION_ORIGIN_CONFLICT": (),
    "PENDING_NOT_COUNTED": ("reviewer_decision",),
}

# What this package added beyond the specification text, each with the reason. The README and the report list the same rows.
PICKS: Mapping[str, str] = {
    "N_TRANS_MISSING": (
        "need code for a PM3 draft whose in-trans count is not stated; the specification names no code "
        "(the reference script leaves points empty without a need)"
    ),
    "SEGREGATION_ORIGIN_CONFLICT": (
        "block code when S16 returns PP1 or BS4 for a de novo candidate; SB4 section 4 says no PP1 is drafted then, "
        "and a contradiction must not pass silently"
    ),
    "empty resolves_with": (
        "RULE_NOT_YET_PUBLISHED, CIRCULAR_INPUT, SOURCE_SCHEMA_CHANGED, SECOND_ALLELE_UNCLASSED, GATE_IDENTITY, GATE_PERMITS: section 5 names no token"
    ),
    "message wording": (
        "RULE_NOT_YET_PUBLISHED, BYO_PROVENANCE_MISSING, MOI_CONFLICT, CIRCULAR_INPUT, SOURCE_SCHEMA_CHANGED, "
        "SECOND_ALLELE_UNCLASSED, GATE_IDENTITY, GATE_PERMITS: texts not given"
    ),
    "action states": (
        "the state table of the 4g workspace (which action is allowed in which state) is a design pick; "
        "the reference script checks only four rules at write time"
    ),
    "AUDIT_APPEND_FAILED": (
        "write-time refusal when the injected audit sink raises; "
        "SB4 section 7 says the decision is not stored"
    ),
    "CLOCK_SKEW and SEQ_CONFLICT": "write-time refusals for SB4 section 7 (clock skew; two tabs on one item), named here",
    "BYO transcript": "a BYO row must carry a transcript, because the contract row has none and A3 asks every score row to name one",
    "delta range": "a delta score outside 0 to 1 is refused at import; SpliceAI delta scores lie in that range, other tools are UNVERIFIED",
    "gate names": "the names of the gates in `gates: [{gate, ok}]`; section 8 C1 names the five (identity, contamination, permits, origin, level)",
    "lint": "the note and needs lints are stand-ins for the production SG-1 guard (SB4 section 12 G2, G3)",
}


class DecisionRefused(Exception):
    """A write-time refusal of the 4g workspace. `code` is one of the codes in `REFUSAL_CODES`; the text never repeats a submitted value."""

    def __init__(self, code: str, detail: Optional[str] = None) -> None:
        super().__init__(code if detail is None else f"{code}: {detail}")
        self.code = code
        self.detail = detail


REFUSAL_CODES: Tuple[str, ...] = (
    "HUMAN_SESSION_REQUIRED",
    "REASON_NOT_IN_LIST",
    "STALE_BOUND_HASH",
    "NOT_ACCEPTED",
    "ENDORSER_IS_ACCEPTOR",
    "BULK_DECISION_FORBIDDEN",
    "UNKNOWN_ITEM",
    "UNKNOWN_ACTION",
    "ACTION_NOT_ALLOWED_IN_STATE",
    "RAISE_NOT_ALLOWED",
    "NOTE_REFUSED",
    "SEQ_CONFLICT",
    "CLOCK_SKEW",
    "AUDIT_APPEND_FAILED",
    "POLICY_UNKNOWN",
    "POINTS_MISSING",
)


def render(code: str, **fields: Any) -> str:
    """The fixed message of `code` with its placeholders filled. A missing field raises KeyError (a programming error, never user input)."""
    return MESSAGES[code].format(**fields)


def make_abstention(code: str, *, detail: Optional[str] = None, **fields: Any) -> Dict[str, Any]:
    """An abstention in S04's shape `{code, message, resolves_with}`, with the 4b `detail` token when one is given (SB4 section 5)."""
    out: Dict[str, Any] = {"code": code}
    if detail is not None:
        out["detail"] = detail
    out["message"] = render(code, **fields)
    out["resolves_with"] = list(RESOLVES_WITH[code])
    return out


def risk_ledger(stage: str, **extra: Any) -> Dict[str, Any]:
    """The risk-ledger entry of a row. Nothing in 4e, 4f or 4g is calibrated, so the guarantee is `none` (SB4 section 5)."""
    entry: Dict[str, Any] = {"stage": stage, "guarantee": "none"}
    entry.update(extra)
    return entry
