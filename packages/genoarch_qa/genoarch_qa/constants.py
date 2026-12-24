"""Closed vocabularies of SL10 (`SL10 - Quality assurance and release management.md`) and the A10 abstention reasons.

Every tuple here is copied from the section named beside it. Nothing in this module is computed.
"""
from __future__ import annotations

# SL10 section 2: GateVerdict.rows[].class and .status; verdict values.
CLASSES = ("blocker", "fail_closed", "blocked_allowed", "report_only")
STATUSES = ("PASS", "FAIL", "FALLBACK", "BLOCKED", "NOT_RUN", "REPORTED")
VERDICTS = ("RELEASE", "ABSTAINED_NO_DECISION", "HOLD")  # ordered from best to worst outcome
GOLDEN_DIFF_KEYS = ("identical", "changed_attributed", "changed_unattributed")

# SL10 section 5: the reason codes of the exact abstention message and what resolves each.
REASON_CODES = ("NOT_RUN", "PIN_DRIFT", "LABELS_UNOBTAINABLE", "OWNER_INPUT_MISSING", "LEAKAGE_UNSTRATIFIED", "SNAPSHOT_UNAPPROVED")

# SL10 section 2: GoldenCase.tier, .use and the per-field comparison rules; section 4.1 for the tiers.
TIERS = ("T1", "T2", "T3")
USES = ("regression_only", "accuracy")
FIELD_RULES = ("exact", "abs_tol", "rank_set")
# A10 licence classes (SL10 section 3 names class A, B and C; section 12 and the S14 notes name class D).
LICENCE_CLASSES = ("A", "B", "C", "D")

# A10 section 2.3 `Abstention.reason` (read in `A10_platform_architecture.md` lines 287 to 290).
A10_REASONS = (
    "below_threshold", "no_evidence_found", "ambiguous_mapping", "licence_forbids", "input_out_of_domain", "upstream_abstained",
    "sequence_too_long", "insufficient_credits",
)
# V01 F15 names three further reasons that stage specs propose and nobody has settled; IMP01's `AbstentionReason` carries the third.
PROPOSED_REASONS = ("criteria_conflict", "inseparable_candidates", "evidence_conflict")

# SL10 section 8.2 item 1: the label type of an evaluation; item 5: the interventions that allow an accuracy claim.
LABEL_TYPES = ("latest-release", "as-of")
INTERVENTION_KINDS = ("none yet", "own_source_deletion", "as_of_rerun")

# SL10 section 4.2: headings follow Keep a Changelog 1.1.0 plus "Numbers that moved".
RELEASE_NOTE_HEADINGS = ("Added", "Changed", "Deprecated", "Removed", "Fixed", "Security", "Numbers that moved")
# SL10 section 4.2: the causes a moved number can have.
CAUSES = ("data pin", "code", "model", "calibration", "unattributable")
