"""The calibration table of S04 sections 3, 4.2 and 6: score bands and points for the missense predictors, with its date and its as-of rule.

Source of the numbers: Table 1 of Bergquist 2025 (doi 10.1016/j.gim.2025.101402), as the S04 reference file `S04_examples/s04_reference.py` states them
(parsed by the specification's author from the NCBI full text on 2026-12-23). This package could not open the paper (no network), so the numbers are
UNVERIFIED against the original; a test compares them with the reference file when it is present. Each band is `(lower, upper, points)` on closed
intervals, `None` meaning unbounded. More negative is more pathogenic for esm1b only. Points run from -4 to +4.

Pejaver 2022 (doi 10.1016/j.ajhg.2022.10.013, published 2022-12) is named in S04 section 6 as an earlier table; its band values are not in the
specification files this package was built from, so it is registered without bands and an as-of date before the 2025 table gives no PP3/BP4 points.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Mapping, Optional

Band = tuple[Optional[float], Optional[float], int]

BANDS: Mapping[str, tuple[Band, ...]] = {
    "alphamissense": (
        (None, 0.07, -3),
        (0.071, 0.099, -2),
        (0.1, 0.169, -1),
        (0.17, 0.791, 0),
        (0.792, 0.905, 1),
        (0.906, 0.971, 2),
        (0.972, 0.989, 3),
        (0.99, None, 4),
    ),
    "esm1b": (
        (8.8, None, -3),
        (-3.1, 8.7, -2),
        (-6.3, -3.2, -1),
        (-10.6, -6.4, 0),
        (-12.1, -10.7, 1),
        (-13.9, -12.2, 2),
        (-23.9, -14.0, 3),
        (None, -24.0, 4),
    ),
    "revel": (
        (None, 0.016, -4),
        (0.017, 0.052, -3),
        (0.053, 0.183, -2),
        (0.184, 0.29, -1),
        (0.291, 0.643, 0),
        (0.644, 0.772, 1),
        (0.773, 0.878, 2),
        (0.879, 0.931, 3),
        (0.932, None, 4),
    ),
    "bayesdel": (
        (None, -0.52, -3),
        (-0.519, -0.36, -2),
        (-0.359, -0.18, -1),
        (-0.179, 0.129, 0),
        (0.13, 0.269, 1),
        (0.27, 0.409, 2),
        (0.41, 0.499, 3),
        (0.5, None, 4),
    ),
    "mutpred2": (
        (None, 0.01, -4),
        (0.011, 0.031, -3),
        (0.032, 0.197, -2),
        (0.198, 0.391, -1),
        (0.392, 0.736, 0),
        (0.737, 0.828, 1),
        (0.829, 0.894, 2),
        (0.895, 0.931, 3),
        (0.932, None, 4),
    ),
    "vest4": (
        (None, 0.077, -3),
        (0.078, 0.302, -2),
        (0.303, 0.449, -1),
        (0.45, 0.763, 0),
        (0.764, 0.86, 1),
        (0.861, 0.908, 2),
        (0.909, 0.964, 3),
        (0.965, None, 4),
    ),
    "varity_r": (
        (None, 0.036, -4),
        (0.037, 0.063, -3),
        (0.064, 0.116, -2),
        (0.117, 0.251, -1),
        (0.252, 0.674, 0),
        (0.675, 0.841, 1),
        (0.842, 0.914, 2),
        (0.915, 0.964, 3),
        (0.965, None, 4),
    ),
}


def period_end(date_text: str) -> str:
    """`YYYY-MM-DD` unchanged; `YYYY-MM` becomes the last day of that month (a month-only date is read at its latest, so that nothing dated inside the
    month counts as already published)."""
    if re.fullmatch(r"[0-9]{4}-[0-9]{2}", date_text):
        year, month = int(date_text[:4]), int(date_text[5:])
        leap = year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)
        last = {1: 31, 2: 29 if leap else 28, 3: 31, 4: 30, 5: 31, 6: 30, 7: 31, 8: 31, 9: 30, 10: 31, 11: 30, 12: 31}[month]
        return f"{year:04d}-{month:02d}-{last:02d}"
    return date_text


@dataclass(frozen=True)
class CalibrationTableRef:
    """One published table: id, DOI, publication date (month precision where that is all the specification gives) and whether its bands are encoded here."""

    table_id: str
    doi: str
    published: str
    bands: Optional[Mapping[str, tuple[Band, ...]]]

    def available_from(self) -> str:
        """The first day on which the table counts as published. A month-only date is read as the last day of that month, so a run dated inside the
        month does not see the table (fail closed)."""
        return period_end(self.published)


BG25 = CalibrationTableRef("BG25-T1", "10.1016/j.gim.2025.101402", "2025-06", BANDS)
PE22 = CalibrationTableRef("PE22", "10.1016/j.ajhg.2022.10.013", "2022-12", None)  # band values not read: UNVERIFIED, not encoded
REGISTERED_TABLES: tuple[CalibrationTableRef, ...] = (PE22, BG25)


def select_table(as_of: Optional[str]) -> Optional[CalibrationTableRef]:
    """The newest table with encoded bands that was published on or before `as_of` (None: the newest). None when no such table exists."""
    usable = [t for t in REGISTERED_TABLES if t.bands is not None and (as_of is None or t.available_from() <= as_of)]
    return max(usable, key=lambda t: t.available_from()) if usable else None


def earliest_table_date() -> str:
    """Date from which the first encoded table counts as published (used in the as-of message)."""
    return min(t.available_from() for t in REGISTERED_TABLES if t.bands is not None)


def band_points(score: float, bands: tuple[Band, ...]) -> int:
    """Points for a score under one predictor's closed intervals. A score in a rounding gap between two intervals takes the neighbour with fewer points
    in absolute value (the specification's reference does the same; it is the cautious choice)."""
    inf = float("inf")
    spans = [((-inf if lo is None else lo), (inf if hi is None else hi), pts) for lo, hi, pts in bands]
    for lo, hi, pts in spans:
        if lo <= score <= hi:
            return pts
    candidates = []
    below = [s for s in spans if s[1] < score]
    above = [s for s in spans if s[0] > score]
    if below:
        candidates.append(max(below, key=lambda s: s[1]))
    if above:
        candidates.append(min(above, key=lambda s: s[0]))
    return min(candidates, key=lambda s: abs(s[2]))[2]


def band_label(score: float, bands: tuple[Band, ...]) -> str:
    """Printable interval that holds the score, `[lo,hi]`, with an open end written as `-inf` or `inf`; the nearest interval when the score is in a gap."""
    points = band_points(score, bands)
    for lo, hi, pts in bands:
        if pts == points and ((lo is None or score >= lo) and (hi is None or score <= hi)):
            return f"[{'-inf' if lo is None else lo},{'inf' if hi is None else hi}]"
    for lo, hi, pts in bands:
        if pts == points:
            return f"[{'-inf' if lo is None else lo},{'inf' if hi is None else hi}]"
    raise ValueError("no band")
