"""SF5 4.3 as-of resolver (task T-04): both rules, exact / approximate / refused, replay_impossible and the gap instruments.

`resolve` turns an `AsOfRequest` and a `Registry` into an `AsOfResolution`. It never substitutes another release silently: a required resource with no
pin ends the run `refused` with an `ASOF_NO_SNAPSHOT` abstention, an optional one is withheld and listed. Run mode is the worst required pin (SF5 4.3).

Dates and rules: `on_or_before` takes releases dated <= D, `strictly_before` (the rule E1 uses) takes releases dated < D. Gap instruments:
`snapshot_gap_days` = D minus the release date (negative when the pin postdates D), `calibration_gap_days` = D minus a calibrator's `fit_asof`.
"""

from __future__ import annotations

import re
from datetime import date
from typing import Any, Optional

from ._common import gap_days, parse_date
from .decisions import Settings
from .licence import effective_class, mirror_ok
from .models import AsOfRequest, AsOfResolution, Pin, Registry, Release, Resource, Withheld
from .texts import ASOF_NO_SNAPSHOT, no_snapshot_message, replay_impossible_message


class AsOfDateRequired(ValueError):
    """The request has no date and no `today` was given: the resolver does not read a clock."""


class AsOfNoResources(ValueError):
    """The request names no resource, so there is nothing to resolve (VER20-58-3)."""


def _eligible(release: Release, asof: date, rule: str) -> bool:
    if release.released_at is None:
        return False
    when = parse_date(release.released_at)
    return when < asof if rule == "strictly_before" else when <= asof


def _pin(resource: Resource, release: Release, asof: date, status: str, direction: Optional[str], why: Optional[str], settings: Settings) -> Pin:
    return Pin(
        resource_id=resource.resource_id,
        release_id=release.release_id,
        sha256=release.sha256,
        released_at=release.released_at,
        date_quality=release.date_quality,
        source_url=release.source_url,
        licence_class=effective_class(resource, release),
        mirror_allowed=mirror_ok(resource, release, settings),
        status=status,
        direction=direction,
        why=why,
        snapshot_gap_days=int(gap_days(asof, release.released_at) or 0),
    )


def resolve_one(resource: Resource, asof: date, rule: str, allow_approximate: bool, settings: Settings = Settings()) -> dict[str, Any]:
    """One resource: `{"pin": Pin}` or `{"refused": why, "earliest": date-or-None}`."""
    dated = [r for r in resource.releases if r.released_at]
    if resource.history == "none" or not dated:
        return {"refused": "no_dated_history", "earliest": None}
    candidates = [r for r in dated if _eligible(r, asof, rule)]
    if candidates:
        newest_date = max(r.released_at for r in candidates if r.released_at)
        newest = [r for r in candidates if r.released_at == newest_date]
        if len(newest) > 1:
            return {"refused": "ambiguous_release_date", "earliest": None}
        chosen = newest[0]
        if resource.history != "archived_release" or chosen.date_quality != "release":
            return {"pin": _pin(resource, chosen, asof, "approximate", "stale", "completeness_unproven", settings)}
        position = resource.releases.index(chosen)
        if any(not later.released_at for later in resource.releases[position + 1 :]):
            return {"pin": _pin(resource, chosen, asof, "approximate", "stale", "undated_later_release", settings)}
        return {"pin": _pin(resource, chosen, asof, "exact", None, None, settings)}
    first = min(dated, key=lambda r: str(r.released_at))
    if resource.row_date_admitted:
        newest_any = max(dated, key=lambda r: str(r.released_at))
        return {"pin": _pin(resource, newest_any, asof, "approximate", "both", "row_date_filter", settings)}
    if allow_approximate:
        return {"pin": _pin(resource, first, asof, "approximate", "leak", "pin_postdates_asof", settings)}
    return {"refused": "no_release_before_asof", "earliest": first.released_at}


_SAFE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.\-]{0,63}\Z")
NOT_AN_ID = "(not a resource id)"


def _abstention(resource_id: str, asof: str, rule: str, refused: str, earliest: Optional[str]) -> dict[str, Any]:
    # VER20-58-4: an unregistered id is caller text; a string that is not shaped like an id is never put into the package's own sentence or its resolve hints.
    if not isinstance(resource_id, str) or _SAFE_ID.match(resource_id) is None:
        resource_id = NOT_AN_ID
    if refused == "unregistered_resource":
        resolves = [{"kind": "register_resource", "resource_id": resource_id}]
    elif earliest is not None:
        resolves = [{"kind": "later_date", "value": earliest}, {"kind": "upload_archive", "resource_id": resource_id}]
    else:
        resolves = [{"kind": "alternative_resource"}, {"kind": "drop_as_of"}]
    return {
        "code": ASOF_NO_SNAPSHOT,
        "resource_id": resource_id,
        "resolves_with": resolves,
        "message": no_snapshot_message(asof, resource_id, rule, earliest=earliest, reason=refused),
    }


def resolve(registry: Registry, request: AsOfRequest, *, today: Optional[str] = None, settings: Settings = Settings()) -> AsOfResolution:
    """Resolve every requested resource against the registry as of the request's date (or `today`, which is stored when the request has no date)."""
    asof_text = request.knowledge_asof or today
    if asof_text is None:
        raise AsOfDateRequired("the request has no knowledge_asof and no today date was given")
    if not request.resources:
        # VER20-58-3: no resource named means nothing was resolved; `exact` and `replay possible` over no pins would state a result that was never checked.
        raise AsOfNoResources("the request names no resource (validate_request reports REQ_NO_RESOURCES)")
    asof = parse_date(asof_text)
    by_id = registry.by_id()
    pins: list[Pin] = []
    withheld: list[Withheld] = []
    required_pins: list[Pin] = []
    abstention: Optional[dict[str, Any]] = None
    for item in request.resources:
        resource = by_id.get(item.resource_id)
        if resource is None:
            outcome: dict[str, Any] = {"refused": "unregistered_resource", "earliest": None}
        else:
            outcome = resolve_one(resource, asof, request.rule, item.allow_approximate, settings)
        if "pin" in outcome:
            pins.append(outcome["pin"])
            if item.required:
                required_pins.append(outcome["pin"])
        elif item.required:
            abstention = abstention or _abstention(item.resource_id, asof_text, request.rule, outcome["refused"], outcome["earliest"])
        else:
            withheld.append(Withheld(item.resource_id, outcome["refused"]))
    if abstention:
        mode = "refused"
    elif any(p.status == "approximate" for p in required_pins):
        mode = "approximate"
    else:
        mode = "exact"
    lost = [p for p in pins if not by_id[p.resource_id].bytes_available]
    notices = tuple({"code": "REPLAY_IMPOSSIBLE", "message": replay_impossible_message(p.resource_id, p.release_id, p.sha256)} for p in lost)
    gaps = [p.snapshot_gap_days for p in pins]
    return AsOfResolution(
        knowledge_asof=asof_text,
        rule=request.rule,
        mode=mode,
        replay="replay_impossible" if lost else "possible",
        pins=tuple(pins),
        withheld=tuple(withheld),
        newest_pin_gap_days=min(gaps) if gaps else None,
        oldest_pin_gap_days=max(gaps) if gaps else None,
        abstention=abstention,
        replay_notices=notices,
    )


def calibration_gap_days(asof: str, fit_asof: str) -> int:
    """The as-of date minus a calibrator's fit date (SF5 section 5). Negative when the calibrator was fitted after the as-of date."""
    return (parse_date(asof) - parse_date(fit_asof)).days


def stage_snapshot_gap(pins: list[Pin], used: list[str]) -> Optional[int]:
    """S15's stage value: the minimum snapshot gap over the pins the stage used (SF5 section 5); None when none of them is pinned."""
    gaps = [p.snapshot_gap_days for p in pins if p.resource_id in used]
    return min(gaps) if gaps else None
