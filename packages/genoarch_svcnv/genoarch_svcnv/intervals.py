"""Interval arithmetic on 1-based closed intervals, exact reciprocal overlap, and a small sorted index.

All coordinates are 1-based and closed, as in VCF POS and END. Reciprocal overlap is compared with integers (cross-multiplication), so a ratio that is
exactly the
minimum (4 of 5 bases against 0.8) passes without a float rounding surprise.
"""

from __future__ import annotations

from bisect import bisect_right
from fractions import Fraction
from typing import Generic, Iterable, Optional, TypeVar

T = TypeVar("T")


def length(start: int, end: int) -> int:
    """Number of bases in a closed interval; zero when the end is before the start."""
    return max(0, end - start + 1)


def overlap_len(a_start: int, a_end: int, b_start: int, b_end: int) -> int:
    """Number of bases two closed intervals share."""
    return max(0, min(a_end, b_end) - max(a_start, b_start) + 1)


def minimum_fraction(minimum: float) -> Fraction:
    """A threshold such as 0.8 as an exact fraction (a float is read through its shortest decimal form, so 0.8 is 4/5)."""
    if isinstance(minimum, bool) or not isinstance(minimum, (int, float)) or not 0 <= minimum <= 1:
        raise ValueError("the overlap threshold must be a number from 0 to 1")
    return Fraction(str(minimum))


def reciprocal_ok(a_start: int, a_end: int, b_start: int, b_end: int, minimum: float) -> bool:
    """True when the shared bases are at least `minimum` of each interval's own length (and the intervals are not empty)."""
    shared = overlap_len(a_start, a_end, b_start, b_end)
    len_a, len_b = length(a_start, a_end), length(b_start, b_end)
    if shared == 0 or len_a == 0 or len_b == 0:
        return False
    fraction = minimum_fraction(minimum)
    return shared * fraction.denominator >= fraction.numerator * len_a and shared * fraction.denominator >= fraction.numerator * len_b


def reciprocal_overlap(a_start: int, a_end: int, b_start: int, b_end: int) -> float:
    """The smaller of the two overlap fractions (0.0 when they do not overlap); for display, not for decisions."""
    shared = overlap_len(a_start, a_end, b_start, b_end)
    len_a, len_b = length(a_start, a_end), length(b_start, b_end)
    if shared == 0 or len_a == 0 or len_b == 0:
        return 0.0
    return min(shared / len_a, shared / len_b)


class IntervalIndex(Generic[T]):
    """Sorted index over (start, end, item) triples for one contig: `query(start, end)` returns every item whose closed interval touches the query.

    Built once; the order of results is by (start, end, insertion order), so repeated queries are deterministic.
    """

    def __init__(self, triples: Iterable[tuple[int, int, T]]):
        ordered = sorted(enumerate(triples), key=lambda pair: (pair[1][0], pair[1][1], pair[0]))
        self._starts = [pair[1][0] for pair in ordered]
        self._ends = [pair[1][1] for pair in ordered]
        self._items = [pair[1][2] for pair in ordered]
        running = 0
        self._max_end: list[int] = []
        for end in self._ends:
            running = max(running, end)
            self._max_end.append(running)

    def __len__(self) -> int:
        return len(self._items)

    def query(self, start: int, end: int) -> list[T]:
        """Items whose interval shares at least one base with [start, end]."""
        if end < start:
            return []
        upper = bisect_right(self._starts, end)
        found: list[int] = []
        i = upper - 1
        while i >= 0 and self._max_end[i] >= start:
            if self._ends[i] >= start:
                found.append(i)
            i -= 1
        return [self._items[i] for i in reversed(found)]


def hull(intervals: Iterable[tuple[int, int]]) -> Optional[tuple[int, int]]:
    """Smallest interval that holds all the given ones, or None for an empty input."""
    items = list(intervals)
    if not items:
        return None
    return min(item[0] for item in items), max(item[1] for item in items)
