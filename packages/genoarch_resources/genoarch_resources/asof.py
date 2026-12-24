"""As-of selection: the newest dated release of a resource that is not after a given date.

The two rules are those of SF5 section 5: ``on_or_before`` keeps a release dated on the as-of day, ``strictly_before`` does not.
Selection never substitutes: when no release qualifies the selector raises ``NoSnapshotError`` (code ASOF_NO_SNAPSHOT) and says
what the earliest held release is, and a release without a date is never eligible (its date is unknown, so it cannot be placed).
"""

from dataclasses import dataclass
from datetime import date
from typing import Dict, Iterable, List, Optional

from .errors import AmbiguousReleaseError, NoSnapshotError
from .models import Resource

ON_OR_BEFORE = "on_or_before"
STRICTLY_BEFORE = "strictly_before"
RULES = (ON_OR_BEFORE, STRICTLY_BEFORE)


@dataclass(frozen=True)
class Selection:
    """The chosen release and how far it lies before the as-of date (SF5 ``snapshot_gap_days``)."""

    resource: Resource
    asof: date
    rule: str
    snapshot_gap_days: int


def check_rule(rule: str) -> str:
    """Return ``rule`` or raise ``ValueError`` listing the two accepted values."""
    if rule not in RULES:
        raise ValueError(f"as-of rule {rule!r} is not one of: {', '.join(RULES)}")
    return rule


def qualifies(release_date: Optional[date], asof: date, rule: str) -> bool:
    """True when a dated release is eligible under ``rule``; an undated release never is."""
    if release_date is None:
        return False
    return release_date <= asof if rule == ON_OR_BEFORE else release_date < asof


def select_release(releases: Iterable[Resource], asof: date, rule: str = ON_OR_BEFORE, *, require_pins: bool = False, label: Optional[str] = None) -> Selection:
    """Pick the newest release dated on or before (or strictly before) ``asof``.

    ``releases`` are the rows of one series. With ``require_pins`` only rows that carry checksum pins are considered (a release that
    cannot be fetched and verified is not a snapshot). Raises ``NoSnapshotError`` when nothing qualifies and ``AmbiguousReleaseError``
    when two different rows share the newest date.
    """
    check_rule(rule)
    rows = [r for r in releases if (r.pins or not require_pins)]
    eligible = [r for r in rows if qualifies(r.release_date, asof, rule)]
    name = label or (rows[0].series_key if rows else "the resource")
    if not eligible:
        dated = sorted(r.release_date for r in rows if r.release_date is not None)
        raise NoSnapshotError(name, asof, rule, dated[0] if dated else None)
    newest = max(r.release_date for r in eligible if r.release_date is not None)
    tied = [r for r in eligible if r.release_date == newest]
    if len(tied) > 1:
        raise AmbiguousReleaseError(f"{name}: releases {', '.join(sorted(r.id for r in tied))} are all dated {newest.isoformat()}; the selector will not guess")
    return Selection(resource=tied[0], asof=asof, rule=rule, snapshot_gap_days=(asof - newest).days)


def pick_per_series(resources: Iterable[Resource], asof: date, rule: str = ON_OR_BEFORE) -> List[Selection]:
    """For every series with at least one eligible release, the newest eligible one. Series with none are left out, not substituted."""
    check_rule(rule)
    groups: Dict[str, List[Resource]] = {}
    for resource in resources:
        groups.setdefault(resource.series_key, []).append(resource)
    picks: List[Selection] = []
    for key in sorted(groups):
        try:
            picks.append(select_release(groups[key], asof, rule, label=key))
        except NoSnapshotError:
            continue
    return picks
