"""S19 to S05 and layer L4 (next evidence): the intake requests as `NextEvidence` items, listed before any assay (S19 task 9).

S19 section 5 proposes two new values for S05's `NextEvidence`: kind `intake_item` and source `S19`. S05's own model has the kind in its extended list
(`genoarch_reconcile.constants.SB5_EXTRA_KINDS`) but its `source` is a closed list that does not hold `S19`, so `S19NextEvidence` is an integration shim in
S05's field names. `gain` stays empty: no calibrated gain exists in v0 (S19 section 5). Items come in S19's order, HIGH then MEDIUM then LOW, with the effect
of leaving each open as the detail. They cost a form field, not an assay, so `merge_before_assays` puts them first.

Proposing the values is the DEFAULT_ASSUMED choice TH21 (option a); the S05 change itself is a proposed diff in docs/impl/IMP54/PATCH_NOTES.md.
"""
from __future__ import annotations

from collections.abc import Sequence
from typing import Any, Literal, Optional

from genoarch_schema.intake import TriageRequest

from ._models import StrictModel
from .policy import DEFAULT_POLICY, AdapterAbstention, AdapterPolicy, abstain

_RANK = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}


class S19NextEvidence(StrictModel):
    """Integration shim: S05's `NextEvidence` (kind, source, target_ranks, detail, gain) with the two proposed values."""

    kind: Literal["intake_item"] = "intake_item"
    source: Literal["S19"] = "S19"
    target_ranks: list[int] = []
    detail: str
    gain: Optional[float] = None


class L4Items(StrictModel):
    """The open intake requests as next-evidence items, or an abstention when the policy refuses new values."""

    items: list[S19NextEvidence]
    abstention: Optional[AdapterAbstention] = None


def to_next_evidence(requests: Sequence[TriageRequest], policy: AdapterPolicy = DEFAULT_POLICY) -> L4Items:
    """One item per request, HIGH then MEDIUM then LOW (a stable sort of S19's own order); the detail is the item code and the effect of leaving it open."""
    if policy.s05_new_values == "REFUSE":
        return L4Items(items=[], abstention=abstain("ADAPT_S05_VALUES_NOT_PROPOSED"))
    ordered = sorted(requests, key=lambda r: _RANK[r.priority])
    return L4Items(items=[S19NextEvidence(detail=f"{r.item_code}: {r.effect}") for r in ordered])


def merge_before_assays(intake_items: Sequence[Any], other_items: Sequence[Any]) -> list[Any]:
    """The intake items first, then the others in their own order (S19 section 5: S05 should list form fields before wet-lab items)."""
    return [*intake_items, *other_items]


def to_s05_model(item: S19NextEvidence, model: Optional[type] = None) -> Any:
    """The item as an instance of S05's `NextEvidence` (or of a widened model passed in); an abstention while S05's `source` list lacks S19."""
    from pydantic import ValidationError

    if model is None:
        from genoarch_reconcile.models_s05 import NextEvidence as model
    try:
        return model(**item.model_dump())
    except ValidationError:
        return abstain("ADAPT_S05_SOURCE_NOT_ACCEPTED")
