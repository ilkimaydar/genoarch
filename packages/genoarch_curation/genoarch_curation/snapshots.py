"""As-of choice of an archived snapshot (SB4 section 6), built on the register's own selector.

Score files and G2P snapshots are exact only for releases the platform archived, and G2P rows carry no row dates, so an as-of date before the first
archive is `refused` (never filled with a later snapshot). The choice goes through `genoarch_resources.select_release`, so the rule is the register's.
"""

from __future__ import annotations

from datetime import date
from typing import Any, Dict, Optional, Sequence

from genoarch_resources import NoSnapshotError, Resource, select_release


def snapshot_for(as_of: Optional[str], archives: Sequence[str], *, series: str = "archive") -> Dict[str, Any]:
    """`{quality, snapshot}`: `exact` (newest archive dated on or before `as_of`), `current` (no as-of date: the newest archive) or `refused`.

    `archives` are `YYYY-MM-DD` dates of archived releases. An empty list, or an as-of date before the first archive, is `refused`.
    """
    dates = sorted({date.fromisoformat(a) for a in archives})
    if not dates:
        return {"quality": "refused", "snapshot": None}
    rows = [Resource(id=f"{series}-{d.isoformat()}", name=series, series=series, release_date=d) for d in dates]
    wanted = date.fromisoformat(as_of) if as_of else dates[-1]
    try:
        chosen = select_release(rows, wanted, label=series).resource
    except NoSnapshotError:
        return {"quality": "refused", "snapshot": None}
    return {"quality": "exact" if as_of else "current", "snapshot": chosen.release_date.isoformat() if chosen.release_date else None}
