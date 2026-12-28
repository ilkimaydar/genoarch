"""As-of choice of an archived snapshot (SB4 section 6), built on the register's own selector.

Score files and G2P snapshots are exact only for releases the platform archived, and G2P rows carry no row dates, so an as-of date before the first
archive is `refused` (never filled with a later snapshot). The choice goes through `genoarch_resources.select_release`, so the rule is the register's.
"""

from __future__ import annotations

import re
from datetime import date
from typing import Any, Dict, Optional, Sequence

from genoarch_resources import NoSnapshotError, Resource, select_release

from .shims import ContractError

_DAY = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def _day(text: object, path: str) -> date:
    """The `date` of a text written YYYY-MM-DD, else `ContractError("NOT_A_DATE", path)`, which repeats no input text (a ValueError, as before).
    `date.fromisoformat` of Python 3.11 and later also takes 20260101 and 2026-W01-1, which 3.10 refuses, so the form is fixed here (the same answer on every
    supported interpreter)."""
    if isinstance(text, str) and _DAY.fullmatch(text):
        try:
            return date.fromisoformat(text)
        except ValueError:
            pass
    raise ContractError("NOT_A_DATE", path)


def snapshot_for(as_of: Optional[str], archives: Sequence[str], *, series: str = "archive") -> Dict[str, Any]:
    """`{quality, snapshot}`: `exact` (newest archive dated on or before `as_of`), `current` (no as-of date: the newest archive) or `refused`.

    `archives` are `YYYY-MM-DD` dates of archived releases, and `as_of` is written the same way (any other text is a `ContractError`, a ValueError).
    An empty list, or an as-of date before the first archive, is `refused`.
    """
    dates = sorted({_day(a, "archives") for a in archives})
    if not dates:
        return {"quality": "refused", "snapshot": None}
    rows = [Resource(id=f"{series}-{d.isoformat()}", name=series, series=series, release_date=d) for d in dates]
    wanted = _day(as_of, "as_of") if as_of else dates[-1]
    try:
        chosen = select_release(rows, wanted, label=series).resource
    except NoSnapshotError:
        return {"quality": "refused", "snapshot": None}
    return {"quality": "exact" if as_of else "current", "snapshot": chosen.release_date.isoformat() if chosen.release_date else None}
