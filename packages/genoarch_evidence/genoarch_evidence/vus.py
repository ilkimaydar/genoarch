"""Points to the next tier and the deterministic resolution list of S04 section 4.6 (v0, backlog S4-14 first half).

For a point total T the list names the evidence that a person could still enter and that would close the gap to the LP range (6 points) or the LB range
(-1 point), each criterion taken at the nominal strength of its code prefix, fewest items first. It lists only criteria that this release lets a person
enter and for which no item exists yet. v1 (expected information gain per cost) needs likelihoods that are sourced per test; the specification says it
waits, so the numeric fields stay null and the list says so.
"""

from __future__ import annotations

from itertools import combinations
from typing import Any

from .codes import ENTERED, GROUPS
from .points import LB_CEILING, LP_FLOOR, STRENGTH_POINTS

MAX_ITEMS = 3
MAX_OPTIONS = 6
_NOT_SUGGESTED = ("PM1",)  # not a test that someone can run for a variant


def _candidates(direction: str, used_groups: set[str]) -> list[tuple[str, int, str]]:
    """`(code, points, group)` for the strongest not-yet-used code of each test group in one direction."""
    best: dict[str, tuple[str, int, str]] = {}
    for entry in ENTERED:
        if entry.direction != direction or entry.group in used_groups or entry.code in _NOT_SUGGESTED:
            continue
        points = STRENGTH_POINTS[entry.nominal]
        if entry.group not in best or points > best[entry.group][1]:
            best[entry.group] = (entry.code, points, entry.group)
    return [best[group] for group in GROUPS if group in best]


def _options(need: int, direction: str, used_groups: set[str]) -> list[dict[str, Any]]:
    """Minimal combinations (by set inclusion) of up to MAX_ITEMS candidates whose nominal points reach `need` (a positive number)."""
    if need <= 0:
        return []
    pool = _candidates(direction, used_groups)
    found: list[tuple[int, int, tuple[str, ...], tuple[str, ...]]] = []
    for size in range(1, MAX_ITEMS + 1):
        for combo in combinations(pool, size):
            total = sum(c[1] for c in combo)
            codes = tuple(c[0] for c in combo)
            if total >= need and not any(set(prev[2]) <= set(codes) for prev in found):
                found.append((size, total, codes, tuple(c[2] for c in combo)))
    found.sort(key=lambda row: (row[0], row[1], row[2]))
    return [{"codes": list(codes), "groups": list(groups), "points_if_met": total} for _size, total, codes, groups in found[:MAX_OPTIONS]]


def resolution(total: int, used_groups: set[str]) -> dict[str, Any]:
    """`points_to` (S04 section 2: LP and LB), and the v0 option lists towards each tier."""
    to_lp = max(0, LP_FLOOR - total)
    to_lb = min(0, LB_CEILING - total)
    entries: list[dict[str, Any]] = []
    for reaches, need, direction in (("LP", to_lp, "pathogenic"), ("LB", -to_lb, "benign")):
        for option in _options(need, direction, used_groups):
            entries.append(
                {
                    "evidence_code": "+".join(option["codes"]),
                    "tests": option["groups"],
                    "points_if_met": option["points_if_met"] * (1 if direction == "pathogenic" else -1),
                    "reaches": reaches,
                    "gain_per_cost": None,
                    "p_reach_lp": None,
                }
            )
    return {"points_to": {"LP": to_lp, "LB": to_lb}, "vus_resolution": entries}
