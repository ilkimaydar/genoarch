"""INTEGRATION SHIM for S04's points arithmetic (S04 section 4.5). S04 itself is built by IMP25 and is not imported here.

Only what this package needs to show the effect of curated evidence on a total: the strength-to-points map, the tier bands, `points_to` and the
Bayesian posterior at prior 0.10 and Very Strong odds 350. The labels are the research-triage bands of S04 and carry no clinical meaning.
"""

from __future__ import annotations

from typing import Dict, Optional

from .vocab import STRENGTH_POINTS

PRIOR = 0.10
ODDS_VERY_STRONG = 350.0


def strength_label(points: Optional[float]) -> Optional[str]:
    """`supporting`, `moderate`, `strong` or `very_strong` when the magnitude is 1, 2, 4 or 8, else None. A fractional value has no label here."""
    if points is None or isinstance(points, bool):
        return None
    for label, value in STRENGTH_POINTS.items():
        if abs(points) == value:
            return label
    return None


def points_tier(total: float) -> str:
    """The research-triage band of a points total: P at 10 or more, LP 6 to 9, VUS 0 to 5, LB -1 to -6, B -7 or less (S04 section 4.5)."""
    if total >= 10:
        return "P"
    if total >= 6:
        return "LP"
    if total >= 0:
        return "VUS"
    if total >= -6:
        return "LB"
    return "B"


def points_to(total: float) -> Dict[str, float]:
    """Points still needed to reach the LP band (upwards) and the LB band (downwards)."""
    return {"LP": 6 - total, "LB": -1 - total}


def p_bayes(points: float, prior: float = PRIOR, odds_very_strong: float = ODDS_VERY_STRONG) -> float:
    """Model-based probability of the points total (S04 section 4.5). A model value, not a calibrated one."""
    odds = prior / (1 - prior) * odds_very_strong ** (points / 8.0)
    return odds / (1 + odds)


def summarise(base_points: Dict[str, float], curated_points: float) -> Dict[str, object]:
    """The `s04` block of the worked example: evidence lines, total, band and distance to the neighbouring bands."""
    total = sum(base_points.values()) + curated_points
    return {
        "base": dict(sorted(base_points.items())),
        "curated_points": curated_points,
        "total": total,
        "tier": points_tier(total),
        "points_to": points_to(total),
    }
