"""SB12-08 leftovers: classes for outcome measures, from a person's label file or from a lexicon rule behind a gold-set gate (SB12 4.2 step 5).

SB12-D8 default (DEFAULT_ASSUMED): release 1 shows link-outs only, ``classified_by`` stays ``none``; rule-based classes wait for a gold set written by
a second author. This module builds all three modes and applies the one the settings name. A class never appears without its classifier (the
sibling model refuses it), a lexicon match that is empty or ambiguous gives no class, and a rule is applied only after a gold-set report says
``accepted``. SB12 names no agreement threshold, so by default no report is ever accepted (UNVERIFIED). The package ships no lexicon: every term
in a lexicon is domain content that a reviewer owns; the worked example uses an invented one.
"""

from __future__ import annotations

from typing import Dict, List, Literal, Optional, Tuple

from genoarch_translation.keys import group_key, normalise_measure
from genoarch_translation.models import Classification, S15bOutput
from genoarch_translation.vocab import BEST, COA
from pydantic import field_validator

from .base import Ext, unverified
from .defaults import DEFAULT_SETTINGS, DefaultLabel, DefaultSettings, label


class PersonLabel(Ext):
    group_key: str
    best: Literal["diagnostic", "monitoring", "pharmacodynamic_response", "predictive", "prognostic", "safety", "susceptibility_risk"]
    coa: Optional[Literal["patient_reported", "clinician_reported", "observer_reported", "performance"]] = None


class PersonLabelFile(Ext):
    labels: List[PersonLabel]


class Lexicon(Ext):
    version: str
    best_terms: Dict[str, List[str]]
    coa_terms: Dict[str, List[str]] = {}

    @field_validator("best_terms")
    @classmethod
    def _best_keys_closed(cls, value: Dict[str, List[str]]) -> Dict[str, List[str]]:
        if not set(value) <= set(BEST):
            raise ValueError("lexicon classes must be among the seven categories of SB12 section 2")
        return value

    @field_validator("coa_terms")
    @classmethod
    def _coa_keys_closed(cls, value: Dict[str, List[str]]) -> Dict[str, List[str]]:
        if not set(value) <= set(COA):
            raise ValueError("lexicon assessment types must be among the four of SB12 section 2")
        return value


class GoldItem(Ext):
    text: str
    best: Literal["diagnostic", "monitoring", "pharmacodynamic_response", "predictive", "prognostic", "safety", "susceptibility_risk"]


class GoldReport(Ext):
    n_items: int
    n_agree: int
    n_no_class: int
    agreement: float
    second_author: bool
    min_agreement: Optional[float]
    status: Literal[
        "accepted",
        "not_accepted_not_second_author",
        "not_accepted_no_threshold",
        "not_accepted_below_threshold",
    ]


class ClassificationSummary(Ext):
    mode: str
    applied: str
    n_rows: int
    n_classified: int
    by_classifier: Dict[str, int]
    gold: Optional[GoldReport] = None
    default_assumed: List[DefaultLabel]
    unverified: List[str]


def classify_text(text: str, lexicon: Lexicon) -> Optional[Classification]:
    """A class from a lexicon: exactly one category must match, else no class (never a guess). A single assessment type is added when one matches."""
    norm = normalise_measure(text)
    hits = [c for c in BEST if any(term.casefold() in norm for term in lexicon.best_terms.get(c, []) if term)]
    if len(hits) != 1:
        return None
    coa_hits = [c for c in COA if any(term.casefold() in norm for term in lexicon.coa_terms.get(c, []) if term)]
    return Classification(classified_by="rule", best=hits[0], coa=coa_hits[0] if len(coa_hits) == 1 else None)  # type: ignore[arg-type]


def evaluate_gold(lexicon: Lexicon, gold: List[GoldItem], *, second_author: bool, settings: DefaultSettings = DEFAULT_SETTINGS) -> GoldReport:
    """Agreement of the rule's category with a gold set. The set counts only when a second author wrote it (the caller states that)."""
    results = [classify_text(item.text, lexicon) for item in gold]
    agree = sum(1 for r, item in zip(results, gold) if r is not None and r.best == item.best)
    none = sum(1 for r in results if r is None)
    agreement = round(agree / len(gold), 4) if gold else 0.0
    threshold = settings.d8_min_agreement
    if not second_author:
        status = "not_accepted_not_second_author"
    elif threshold is None:
        status = "not_accepted_no_threshold"
    else:
        status = "accepted" if agreement >= threshold else "not_accepted_below_threshold"
    return GoldReport(
        n_items=len(gold), n_agree=agree, n_no_class=none, agreement=agreement, second_author=second_author, min_agreement=threshold, status=status
    )  # type: ignore[arg-type]


def apply_classification(
    block: S15bOutput,
    settings: DefaultSettings = DEFAULT_SETTINGS,
    *,
    labels: Optional[PersonLabelFile] = None,
    lexicon: Optional[Lexicon] = None,
    gold: Optional[GoldReport] = None,
) -> Tuple[S15bOutput, ClassificationSummary]:
    """Apply the mode ``settings.d8_classification`` names to a 15b block and say what was applied and why."""
    mode = settings.d8_classification
    flags = [unverified("15b", "classification_threshold_not_in_spec")] if settings.d8_min_agreement is None else []
    new_rows = list(block.rows)
    applied = "none"
    if mode == "person_labels" and labels is not None:
        by_key = {item.group_key: item for item in labels.labels}
        new_rows = [
            r.model_copy(
                update={
                    "classification": Classification(
                        classified_by="person", best=by_key[group_key(r.measure.text)].best, coa=by_key[group_key(r.measure.text)].coa
                    )
                }
            )
            if group_key(r.measure.text) in by_key
            else r
            for r in block.rows
        ]
        applied = "person_labels"
    elif mode == "rule_after_gold" and lexicon is not None and gold is not None and gold.status == "accepted":
        new_rows = [r.model_copy(update={"classification": classify_text(r.measure.text, lexicon) or r.classification}) for r in block.rows]
        applied = "rule"
    result = S15bOutput.model_validate(block.model_copy(update={"rows": new_rows}).model_dump()) if applied != "none" else block
    counts: Dict[str, int] = {"none": 0, "person": 0, "rule": 0}
    for row in result.rows:
        counts[row.classification.classified_by] += 1
    summary = ClassificationSummary(
        mode=mode,
        applied=applied,
        n_rows=len(result.rows),
        n_classified=counts["person"] + counts["rule"],
        by_classifier=counts,
        gold=gold,
        default_assumed=[label("SB12-D8", settings)],
        unverified=flags,
    )
    return result, summary
