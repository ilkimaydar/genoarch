"""Person-entered evidence (S04 section 4.4, backlog S4-12): the screen that turns what a person typed into evidence items, or into a coded refusal.

The software never asserts these criteria. Three guards keep that true: `EvidenceItem` refuses an automatic item with a person-only code (model level),
`screen_user_evidence` accepts only items whose `origin` says a person wrote them or a person accepted a curated draft (items from sub-step 4g carry
`origin` `curated_draft` and the identifier of the acceptance record), and the evaluators of `criteria` can only build items through the same model.

An item must carry a citation (a DOI, a PubMed identifier or a PubMed Central identifier: public identifiers only), an as-of date that is not after the
run's own, and a pseudonymous reviewer reference. A refused item is listed with a code and a fixed sentence; nothing the person typed is repeated, and one
refusal never stops the run.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Optional

from genoarch_interop import is_canonical_key

from .codes import AUTOMATED_CODES, ENTERED_BY_CODE, WITHHELD_BY_DESIGN
from .models import AS_OF_SHAPE, CITATION, Direction, EvidenceItem, Strength
from .tables import period_end
from .wording import REFUSAL_MESSAGES

_ITEM_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{1,63}$")
REQUIRED_KEYS = frozenset({"variant", "code", "strength", "citation", "as_of", "origin", "asserted_by_ref"})
OPTIONAL_KEYS = frozenset({"direction", "points", "item_id"})
ORIGINS = ("person", "curated_draft")


@dataclass(frozen=True)
class Refusal:
    """One refused item: which variant and criterion it named (only when they have the right shape), the refusal code and its fixed sentence."""

    variant: Optional[str]
    code: Optional[str]
    refusal: str
    message: str

    def to_dict(self) -> dict[str, Any]:
        return {"variant": self.variant, "code": self.code, "refusal": self.refusal, "message": self.message}


@dataclass(frozen=True)
class AcceptedItem:
    """An accepted item with the variant it belongs to."""

    variant: str
    item: EvidenceItem


@dataclass(frozen=True)
class ScreenResult:
    """Accepted items and refusals, both in input order."""

    accepted: tuple[AcceptedItem, ...]
    refused: tuple[Refusal, ...]


def _refuse(raw: Any, refusal: str) -> Refusal:
    variant = raw.get("variant") if isinstance(raw, dict) else None
    code = raw.get("code") if isinstance(raw, dict) else None
    shown_code = code if isinstance(code, str) and len(code) <= 5 and code.isalnum() and code.upper() == code else None
    return Refusal(variant if isinstance(variant, str) and is_canonical_key(variant) else None, shown_code, refusal, REFUSAL_MESSAGES[refusal])


def screen_user_evidence(raw_items: list[Any], *, variant_ids: set[str], run_as_of: Optional[str]) -> ScreenResult:
    """Check each raw item in order and return the accepted ones and the refusals. Checks, first failure wins: shape, origin, draft record, criterion
    list, direction, strength and points, citation, variant, date against the run's as-of date, one item per test group and variant."""
    accepted: list[AcceptedItem] = []
    refused: list[Refusal] = []
    seen_groups: set[tuple[str, str]] = set()
    for raw in raw_items:
        if not isinstance(raw, dict) or not REQUIRED_KEYS <= set(raw) or set(raw) - REQUIRED_KEYS - OPTIONAL_KEYS:
            refused.append(_refuse(raw, "ITEM_MALFORMED"))
            continue
        problem = _check(raw, variant_ids, run_as_of, seen_groups)
        if isinstance(problem, str):
            refused.append(_refuse(raw, problem))
            continue
        accepted.append(AcceptedItem(raw["variant"], problem))
        seen_groups.add((raw["variant"], ENTERED_BY_CODE[raw["code"]].group))
    return ScreenResult(tuple(accepted), tuple(refused))


def _check(raw: dict[str, Any], variant_ids: set[str], run_as_of: Optional[str], seen_groups: set[tuple[str, str]]) -> Any:
    """The accepted `EvidenceItem`, or a refusal code."""
    if raw["origin"] not in ORIGINS:
        return "ORIGIN_NOT_ALLOWED"
    if raw["origin"] == "curated_draft" and not (isinstance(raw.get("item_id"), str) and raw["item_id"]):
        return "DRAFT_NEEDS_ITEM_ID"
    code = raw["code"]
    if not isinstance(code, str):
        return "ITEM_MALFORMED"
    if code in AUTOMATED_CODES:
        return "CODE_IS_AUTOMATED"
    if code in WITHHELD_BY_DESIGN:
        return "CODE_WITHHELD_BY_DESIGN"
    entry = ENTERED_BY_CODE.get(code)
    if entry is None:
        return "CODE_NOT_ENTERABLE"
    if raw.get("direction") is not None and raw["direction"] != entry.direction:
        return "DIRECTION_MISMATCH"
    try:
        strength = Strength(raw["strength"])
    except ValueError:
        return "ITEM_MALFORMED"
    direction = Direction(entry.direction)
    if raw.get("points") is not None and (isinstance(raw["points"], bool) or raw["points"] != direction.sign * strength.points):
        return "POINTS_NOT_FROM_STRENGTH"
    if not isinstance(raw["citation"], str) or not CITATION.match(raw["citation"]):
        return "CITATION_INVALID"
    if not isinstance(raw["variant"], str):
        return "ITEM_MALFORMED"
    if raw["variant"] not in variant_ids:
        return "VARIANT_NOT_IN_INPUT"
    as_of = raw["as_of"]
    if not isinstance(as_of, str) or not AS_OF_SHAPE.match(as_of):
        return "ITEM_MALFORMED"
    if run_as_of is not None and period_end(as_of) > run_as_of:
        return "AFTER_ASOF"
    if (raw["variant"], entry.group) in seen_groups:
        return "GROUP_DUPLICATE"
    detail: dict[str, Any] = {"origin": raw["origin"], "group": entry.group}
    if raw.get("item_id") is not None:
        if not isinstance(raw["item_id"], str) or not _ITEM_ID.match(raw["item_id"]):
            return "ITEM_MALFORMED"
        detail["item_id"] = raw["item_id"]
    try:
        return EvidenceItem(
            code=code,
            direction=direction,
            strength=strength,
            points=direction.sign * strength.points,
            automation="person",
            asserted_by="person",
            asserted_by_ref=raw["asserted_by_ref"],
            source=raw["citation"],
            as_of=as_of,
            detail=detail,
        )
    except ValueError:
        return "ITEM_MALFORMED"
