"""Constants and small pure rules of S07 and SB6 (research use only).

Every number below carries its source. "my pick" in a source means the specification marks it as a design parameter, not a literature value.
Anything the specifications do not give is marked UNVERIFIED and is exposed as a parameter (see `EngineConfig` in `engine.py`).
"""

from __future__ import annotations

from typing import Literal

# --- S07 section 2 (S07Input defaults) and section 5 ---------------------------------------------------------------------------------------
LR_CAP = 18.7  # S07 section 2 `lr_cap`; Tavtigian "Strong" odds (S07 section 4)
ALPHA = 0.05  # S07 section 2 `alpha`; Bonferroni over the K pre-specified tests (section 4, my pick)
GATE_POWER = 0.5  # S07 section 2 `gate_power`: calibrated power lower bound below this makes a lane not testable (section 5, my pick)
CONTRADICT_POWER = 0.8  # S07 section 2 `contradict_power`: at or above this a clean result may be labelled `contradicted` (section 5, my pick)
V1_CAP = 4.3  # S07 section 5: "v1 corroborates only, capped at 4.3 (my pick)"; the same cap for an outlier-flagged sample (section 4 gates)
N_MIN = 30  # S07 section 5: "Floor n_min = 30 per cell"; SB6 section 5 applies it to the sensitivity and to the control counts (both are checked here)
N_REF_MIN = 30  # S07 section 4 gates: "n_ref at least 30 (my pick)"
CONCORDANCE_MIN = 0.85  # S07 section 4 gates: RNA-DNA concordance at least 0.85 (DROP cut-off)
CONFIDENCE = 0.90  # S07 section 5: one-sided 90% Clopper-Pearson bounds (my pick)

# --- strength words ------------------------------------------------------------------------------------------------------------------
# S07 section 4: "Strength labels use Tavtigian's odds (350, 18.7, 4.3, 2.08; 0.48, 0.053)". The words are those of S07_output.synthetic.json.
STRONG_FOR_ODDS = 18.7
MODERATE_FOR_ODDS = 4.3
SUPPORTING_FOR_ODDS = 2.08
VERY_STRONG_FOR_ODDS = 350.0
SUPPORTING_AGAINST_ODDS = 0.48
STRONG_AGAINST_ODDS = 0.053

LaneName = Literal["expression", "splicing", "allelic", "protein", "metabolite"]
Mechanism = Literal["LoF_NMD", "LoF_other", "splice", "dosage", "GoF_DN", "unknown"]
LANES: tuple[str, ...] = ("expression", "splicing", "allelic", "protein", "metabolite")
RNA_LANES: tuple[str, ...] = ("expression", "splicing", "allelic")  # S07 section 7: the RNA-DNA concordance gate applies to the RNA lanes

# --- S07 section 4 "Expected signatures (my pick; calibrated p_sig replaces them, section 5)" ---------------------------------------------
# "expected": absence of the signature may count against the candidate; "possible": only a hit counts; anything else: the lane is not used.
_EXPECTED: dict[str, frozenset[str]] = {
    "LoF_NMD": frozenset({"expression", "allelic", "protein"}),
    "splice": frozenset({"splicing"}),
    "dosage": frozenset({"expression", "allelic", "protein"}),
    "LoF_other": frozenset(),
    "GoF_DN": frozenset(),
    "unknown": frozenset(),
}
_POSSIBLE: dict[str, frozenset[str]] = {
    "LoF_NMD": frozenset({"splicing"}),
    "splice": frozenset({"expression", "allelic", "protein"}),
    "dosage": frozenset(),
    "LoF_other": frozenset({"protein"}),
    "GoF_DN": frozenset(),
    "unknown": frozenset(),
}
# UNVERIFIED: S07 section 4 gives no signature row for the metabolite lane (it says only "v1 only corroborates"). Here a metabolite hit may
# corroborate a mechanism that has any expected or possible lane, and a clean metabolite result never counts against anything.
_METABOLITE_MECHANISMS = frozenset({"LoF_NMD", "LoF_other", "splice", "dosage"})


def signature_status(mechanism: str, lane: str) -> Literal["expected", "possible", "none"]:
    """How a lane relates to a mechanism: `expected` (absence may count), `possible` (only a hit counts) or `none` (the lane is not used)."""
    if lane == "metabolite":
        return "possible" if mechanism in _METABOLITE_MECHANISMS else "none"
    if lane in _EXPECTED.get(mechanism, frozenset()):
        return "expected"
    if lane in _POSSIBLE.get(mechanism, frozenset()):
        return "possible"
    return "none"


def has_any_signature(mechanism: str) -> bool:
    """False for GoF_DN and unknown (S07 section 4: "nothing expected, so no lane can contradict"; AT6)."""
    return any(signature_status(mechanism, lane) != "none" for lane in LANES)


def strength_s07(lr: float) -> str:
    """The S07 strength word for a likelihood ratio (words as in S07_output.synthetic.json)."""
    if lr >= VERY_STRONG_FOR_ODDS:
        return "very_strong_for"
    if lr >= STRONG_FOR_ODDS:
        return "strong_for"
    if lr >= MODERATE_FOR_ODDS:
        return "moderate_for"
    if lr >= SUPPORTING_FOR_ODDS:
        return "supporting_for"
    if lr <= STRONG_AGAINST_ODDS:
        return "strong_against"
    if lr <= SUPPORTING_AGAINST_ODDS:
        return "supporting_against"
    return "indeterminate"


def strength_sb6_positive(lr: float) -> str:
    """The SB6 word for a match (words as in expected_7d.synthetic.json): very_strong, strong, moderate, supporting, none."""
    if lr >= VERY_STRONG_FOR_ODDS:
        return "very_strong"
    if lr >= STRONG_FOR_ODDS:
        return "strong"
    if lr >= MODERATE_FOR_ODDS:
        return "moderate"
    if lr >= SUPPORTING_FOR_ODDS:
        return "supporting"
    return "none"


def strength_sb6_negative(lr: float) -> str:
    """The SB6 word for a non-match: strong, supporting or none."""
    if lr <= STRONG_AGAINST_ODDS:
        return "strong"
    if lr <= SUPPORTING_AGAINST_ODDS:
        return "supporting"
    return "none"


_LANE_ABBREVIATION = {"expression": "expr", "splicing": "splice", "allelic": "allelic", "protein": "protein", "metabolite": "metabolite"}


def make_cell_id(lane: str, mechanism: str, tissue: str, s04_bin: str | None = None) -> str:
    """The calibration cell id: lane x mechanism x tissue (S07 section 5, Mondrian), plus the S04 bin for splicing.

    The forms `expr|LoF_NMD|cultured_fibroblast` and `splice|splice|cultured_fibroblast|s04_high` come from S07_output.synthetic.json. The
    abbreviations for the protein and metabolite lanes are UNVERIFIED (not in the examples).
    """
    parts = [_LANE_ABBREVIATION[lane], mechanism, tissue]
    if lane == "splicing":
        parts.append("s04_" + (s04_bin or "none"))
    return "|".join(parts)
