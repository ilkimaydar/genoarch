"""Multi-family combination of segregation evidence (S16-17, the combination half; IMP88, edited and unverified).

Families that share no relative give independent likelihoods, so the combined Bayes factor is the product of the per-family factors, and on the points
scale of S04 (points = 8 ln(BF) / ln(350)) the points add before the cap. The product is taken as a sum of base-10 logarithms, so a long list cannot
overflow. Three limits are written into the output and not hidden: independence is assumed and not checked (the same label twice is refused, but a shared
ancestor under two labels would be counted twice); the multi-family strength tiers of [JB16] were not read, so none is given (UNVERIFIED); and the figure
is a research triage figure that a person confirms. Compound-heterozygous pair scoring, the other half of S16-17, is not built here.
"""
from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any, Optional

from .model import S16InputError
from .rules import SUPPORTING_ODDS, criterion_for, points_from_bf, tavtigian_strength
from .run import NOTICE

BASES = ("grid_worst_case", "nominal")
# PICK (UNVERIFIED): the rule `run` already applies to one family, now applied to the product. Points come from the end of the sensitivity grid that lies
# against the evidence (the smallest factor for PP1, the largest for BS4). "nominal" multiplies the factors at each family's own model setting instead.
BASIS = "grid_worst_case"
MIN_FAMILIES = 2  # PICK: one family is scored by `run` alone; a combination of one is refused
_LOG10_LIMIT = 300.0  # a factor beyond 10^300 either way is far past every cap, so the clamp changes no point
_LOG10_ONE_POINT = math.log10(SUPPORTING_ODDS)


def _log10(value: Any, path: str) -> float:
    """Base-10 logarithm of a Bayes factor figure; zero is minus infinity; a boolean, a negative, a non-number and a non-finite value are refused."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or math.isnan(value) or math.isinf(value) or value < 0:
        raise S16InputError("E_COMBINE_FIGURE", path)
    return -math.inf if value == 0 else math.log10(value)


def _total(logs: Sequence[float]) -> float:
    return -math.inf if any(math.isinf(x) for x in logs) else math.fsum(logs)


def _bf_from_log10(log10_bf: float) -> float:
    return 0.0 if math.isinf(log10_bf) else 10.0 ** max(-_LOG10_LIMIT, min(_LOG10_LIMIT, log10_bf))


def _grid(seg: Mapping[str, Any], path: str) -> Optional[tuple[float, float]]:
    grid = seg.get("sensitivity")
    if not isinstance(grid, Mapping):
        return None
    return _log10(grid.get("bf_min"), f"{path}.sensitivity"), _log10(grid.get("bf_max"), f"{path}.sensitivity")


def combine_families(outputs: Sequence[Mapping[str, Any]], *, basis: str = BASIS) -> dict[str, Any]:
    """Combine the segregation evidence of two or more families scored by `run`.

    Each output must hold a `segregation` block with status OK, and all must come under one ruleset. Raises `S16InputError` (a code and a path, never a
    value) for fewer than two families, an output that is not a scored family, a repeated family id, two rulesets, a figure that is not a usable number
    or a basis outside `BASES`. A worst case that reverses the direction of the evidence gives `status: WITHHELD` and no points."""
    if basis not in BASES:
        raise S16InputError("E_COMBINE_BASIS", "basis")
    if isinstance(outputs, (str, bytes)) or not isinstance(outputs, Sequence) or len(outputs) < MIN_FAMILIES:
        raise S16InputError("E_COMBINE_COUNT", "outputs")
    nominal: list[float] = []
    grids: list[Optional[tuple[float, float]]] = []
    seen: set[str] = set()
    rulesets: set[tuple[Any, Any]] = set()
    for index, item in enumerate(outputs):
        path = f"outputs[{index}]"
        seg = item.get("segregation") if isinstance(item, Mapping) else None
        if not isinstance(seg, Mapping) or seg.get("status") != "OK":
            raise S16InputError("E_COMBINE_NOT_SCORED", path)
        family = item.get("family_id")
        if not isinstance(family, str) or not family or family in seen:
            raise S16InputError("E_COMBINE_FAMILY", path)
        seen.add(family)
        rulesets.add((seg.get("ruleset"), seg.get("points_cap")))
        nominal.append(_log10(seg.get("bayes_factor"), f"{path}.bayes_factor"))
        grids.append(_grid(seg, path))
    if len(rulesets) != 1:
        raise S16InputError("E_COMBINE_RULESET", "outputs")
    ruleset, cap_pos = next(iter(rulesets))
    if not isinstance(ruleset, str) or isinstance(cap_pos, bool) or not isinstance(cap_pos, (int, float)):
        raise S16InputError("E_COMBINE_RULESET", "outputs")
    nominal_total = _total(nominal)
    direction = "PP1" if nominal_total >= _LOG10_ONE_POINT else ("BS4" if nominal_total <= -_LOG10_ONE_POINT else "none")
    without_grid: list[int] = []
    if basis == "nominal" or direction == "none":
        reported = nominal_total
    else:
        pick = 0 if direction == "PP1" else 1
        without_grid = [i for i, grid in enumerate(grids) if grid is None]
        reported = _total([nominal[i] if grid is None else grid[pick] for i, grid in enumerate(grids)])
    out: dict[str, Any] = {
        "status": "OK", "n_families": len(outputs), "basis": basis, "family_ids": [item["family_id"] for item in outputs], "direction": direction,
        "log10_bf_nominal": None if math.isinf(nominal_total) else nominal_total, "log10_bf_reported": None if math.isinf(reported) else reported,
        "families_without_grid": without_grid, "ruleset": ruleset, "points_cap": cap_pos, "points": None, "criterion": None, "strength_tavtigian": None,
        "independence": "assumed, not checked", "strength_jarvik2016_multi_family": None, "human_confirmation_required": True, "research_triage": True,
        "notice": NOTICE,
    }
    if basis == "grid_worst_case" and ((direction == "PP1" and reported < 0) or (direction == "BS4" and reported > 0)):
        out["status"] = "WITHHELD"
        out["withheld_reason"] = "the worst case over the sensitivity grids reverses the direction of the combined evidence, so no points are given"
        return out
    points = points_from_bf(_bf_from_log10(reported), cap_pos=float(cap_pos))
    assert points is not None
    out.update(points=points, criterion=criterion_for(points), strength_tavtigian=tavtigian_strength(points))
    return out


__all__ = ["BASES", "BASIS", "MIN_FAMILIES", "combine_families"]
