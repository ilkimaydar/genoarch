"""Prevalence band and literature discordance (task B2 logic, spec 4.2 and 4.3). Pure functions; the Orphadata file ingest is not built (format UNVERIFIED)."""

from __future__ import annotations

from typing import Any, Iterable, Optional

from .vocab import CLASS_BOUNDS_PER_100K, DISCORDANCE_RATIO


def _field(row: Any, name: str) -> Any:
    return row.get(name) if isinstance(row, dict) else getattr(row, "klass" if name == "class" else name, None)


def band(rows: Iterable[Any]) -> Optional[dict[str, Optional[float]]]:
    """The hull of the class bounds over validated rows (spec 4.2), never one number.

    Validated rows are used when there are any; otherwise all rows (the reference rule `s21_rules.band`). A row whose class carries no bounds
    ("Not yet documented", "Unknown") stays in the output rows and adds nothing to the hull. `high` is None when a used class is open-ended (">1/1,000").
    Returns None when no used row carries bounds. The bounds are the spec's own reading of the Orphadata class labels (UNVERIFIED against Orphadata).
    """
    rows = list(rows)
    use = [row for row in rows if _field(row, "validated")] or rows
    bounds = [CLASS_BOUNDS_PER_100K[_field(row, "class")] for row in use if _field(row, "class") in CLASS_BOUNDS_PER_100K]
    if not bounds:
        return None
    return {"low": min(b[0] for b in bounds), "high": None if any(b[1] is None for b in bounds) else max(b[1] for b in bounds if b[1] is not None)}


def discordant(n_pubmed: Optional[int], n_open_targets: Optional[int]) -> Optional[bool]:
    """True when the two literature counts differ by more than a factor of 5 (spec 4.3, MY PICK); None when either count is missing."""
    if n_pubmed is None or n_open_targets is None:
        return None
    ratio = max(n_open_targets, 1) / max(n_pubmed, 1)
    return ratio > DISCORDANCE_RATIO or ratio < 1 / DISCORDANCE_RATIO
