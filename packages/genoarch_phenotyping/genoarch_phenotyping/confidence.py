"""Mention confidence and the review decision of the lexical proposer, in integer thousandths.

S01 section 4 defines the per-term confidence as an isotonic-calibrated logistic score over proposer agreement, retrieval margin, verifier
agreement, term IC and span length. Only the last two exist on the lexical path (there is one proposer, no retrieval and no verifier), and no
labelled text is available to calibrate anything. The score here is therefore a bounded sum of fixed contributions, NOT a probability and NOT
calibrated; the isotonic step (S01-10, ENG-164) replaces it. The contributions are in `constants.py` and the rule is in docs/lexical_rules.md.

Integer arithmetic keeps a JavaScript port bit-identical: no logistic function, no floating point until the final division by 1000.
"""
from __future__ import annotations

from collections.abc import Iterable

from . import constants as C


def match_kind(*, label: bool, exact: bool, abbreviation: bool) -> str:
    """Key into `CONF_BASE_MILLI`: label or synonym, exact words or only after stemming, or an abbreviation."""
    if abbreviation:
        return "abbreviation"
    return ("label" if label else "synonym") + ("_exact" if exact else "_stem")


def mention_conf_milli(*, kind: str, n_content: int, ic6: int, n_candidates: int, reasons: Iterable[str]) -> int:
    """Confidence of one mention in thousandths, clamped to `[CONF_FLOOR_MILLI, CONF_CAP_MILLI]`."""
    score = C.CONF_BASE_MILLI[kind]
    score += C.CONF_LEN_MILLI[min(max(n_content, 1), 3)]
    if ic6 >= C.CONF_IC_HIGH_IC6:
        score += C.CONF_IC_HIGH_MILLI
    elif ic6 >= C.CONF_IC_MID_IC6:
        score += C.CONF_IC_MID_MILLI
    if n_candidates > 1:
        score += max(C.CONF_AMBIGUITY_CAP_MILLI, C.CONF_AMBIGUITY_MILLI * (n_candidates - 1))
    for reason in reasons:
        score += C.CONF_ASSERTION_MILLI.get(reason, 0)
    return max(C.CONF_FLOOR_MILLI, min(C.CONF_CAP_MILLI, score))


def review_reasons(reasons: Iterable[str], conf_milli: int, n_candidates: int) -> tuple[str, ...]:
    """Reasons that hold a mention back from ranking until a person accepts it, in `REVIEW_REASONS` order (empty when none)."""
    have = set(reasons)
    held: set[str] = set()
    if "negation" in have and C.REVIEW_ON_NEGATION:
        held.add("negation")
    held.update(r for r in ("uncertain", "hypothetical", "family") if r in have)
    if conf_milli < C.TAU_REVIEW_FLOOR_MILLI:
        held.add("low_confidence")
    if n_candidates > 1:
        held.add("ambiguous")
    return tuple(r for r in C.REVIEW_REASONS if r in held)
