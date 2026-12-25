"""Bayes factor to points, caps and the ruleset registry (S16 section 4.3, section 6 and task S16-06).

Points follow S04's arithmetic: points = 8 ln(BF) / ln(350) (prior 0.10; Supporting, Moderate, Strong and Very Strong are 1, 2, 4 and 8 points, section 4.3),
truncated toward zero to 0.1, capped at +5.0 under `clingen-2024` (the cap is shared with PP4, hence `pp4_coupled`) or +4.0 under `jarvik-2016`, and floored at
-4.0 for the negative side (the floor is S16's own pick: [B24] does not quantify BS4). The ruleset follows the as-of date (section 6): on or after 2023-12-15
`clingen-2024`, from 2016-06-01 `jarvik-2016` (both boundaries are the spec's picks and the online date of Jarvik 2016 is UNVERIFIED), earlier none. The labels
are research triage labels, not a clinical classification. Dates are text; nothing here reads a clock.
"""
from __future__ import annotations

import math
import re
from datetime import date
from typing import Any, Optional

from .model import S16InputError

_DATE_TEXT = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
LN350 = math.log(350.0)
TAVTIGIAN_POINTS = {"Supporting": 1, "Moderate": 2, "Strong": 4, "VeryStrong": 8}
SUPPORTING_ODDS = 350.0 ** (1.0 / 8.0)  # 2.0797: the Bayes factor worth one point
CAP_NEGATIVE = -4.0
RULESETS = (("2023-12-15", "clingen-2024", 5.0), ("2016-06-01", "jarvik-2016", 4.0))  # (valid from, id, cap on positive points)
JARVIK_SINGLE_FAMILY = (("Strong", 32.0), ("Moderate", 16.0), ("Supporting", 8.0))  # single-family tiers BF 8, 16, 32 [JB16]
JARVIK_TOLERANCE = 1e-6  # the identity BF = 2^m holds only as the allele frequency tends to zero, so a tier is met within this relative tolerance
RESOURCE_PINS: tuple[dict[str, str], ...] = (  # dated-knowledge pins of S16 section 6; the retrieval stamp is the date the spec's author read each one
    {"name": "phenopacket-schema", "version": "2.0.0", "released": "2021-10-21", "retrieved_utc": "2026-12-23T00:00:00Z"},
    {"name": "clingen-svi-pp1-bs4-pp4 (Biesecker 2024, doi:10.1016/j.ajhg.2023.11.009)", "version": "AJHG 111:24-38", "released": "2023-12-15",
     "retrieved_utc": "2026-12-23T00:00:00Z"},
    {"name": "s04-points-arithmetic", "version": "prior 0.10, odds 350 at 8 points", "released": "2026-12-23", "retrieved_utc": "2026-12-23T00:00:00Z"},
    {"name": "s16-default-penetrance-table", "version": "0.1.0 (illustrative, my pick)", "released": "2026-12-23", "retrieved_utc": "2026-12-23T00:00:00Z"},
)


def parse_as_of(text: Any, path: str = "as_of") -> str:
    """A real calendar date written YYYY-MM-DD, or `S16InputError` (code E_AS_OF; it names the path, never the value)."""
    if not isinstance(text, str) or not _DATE_TEXT.match(text):
        raise S16InputError("E_AS_OF", path)
    try:
        date.fromisoformat(text)
    except ValueError:
        raise S16InputError("E_AS_OF", path) from None
    return text


def ruleset_for(as_of: str) -> Optional[dict[str, Any]]:
    """The ruleset in force on a date (`{"id", "cap_pos"}`), or None when the date predates the published segregation rules."""
    for start, ruleset_id, cap in RULESETS:
        if as_of >= start:
            return {"id": ruleset_id, "cap_pos": cap}
    return None


def points_from_bf(bf: Optional[float], cap_pos: float = 5.0, cap_neg: float = CAP_NEGATIVE) -> Optional[float]:
    """Continuous points, truncated toward zero to 0.1 and capped. A Bayes factor of zero scores the negative cap; None stays None."""
    if bf is None:
        return None
    if bf <= 0:
        return cap_neg
    points = max(cap_neg, min(cap_pos, 8.0 * math.log(bf) / LN350))
    return math.floor(points * 10 + 1e-9) / 10 if points >= 0 else -math.floor(-points * 10 + 1e-9) / 10


def tavtigian_strength(points: float) -> str:
    """Label of the absolute points: VeryStrong from 8, Strong from 4, Moderate from 2, Supporting from 1, else None (section 4.3)."""
    for label in ("VeryStrong", "Strong", "Moderate", "Supporting"):
        if abs(points) >= TAVTIGIAN_POINTS[label]:
            return label
    return "None"


def jarvik_strength_single_family(bf: float) -> str:
    """Single-family tier of a Bayes factor (8, 16, 32 for Supporting, Moderate, Strong [JB16]); "None" below 8.

    Multi-family tiers are not implemented (UNVERIFIED)."""
    for label, threshold in JARVIK_SINGLE_FAMILY:
        if bf >= threshold * (1.0 - JARVIK_TOLERANCE):
            return label
    return "None"


def criterion_for(points: float) -> str:
    """PP1 from +1.0 points, BS4 from -1.0, otherwise none: a research triage label for a human reviewer, not a classification."""
    return "PP1" if points >= 1 else ("BS4" if points <= -1 else "none")


__all__ = [
    "CAP_NEGATIVE", "JARVIK_SINGLE_FAMILY", "LN350", "RESOURCE_PINS", "RULESETS", "SUPPORTING_ODDS", "TAVTIGIAN_POINTS", "criterion_for",
    "jarvik_strength_single_family", "parse_as_of", "points_from_bf", "ruleset_for", "tavtigian_strength",
]
