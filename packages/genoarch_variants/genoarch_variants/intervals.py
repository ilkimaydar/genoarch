"""Half-open integer interval lists: the one interval engine under the coverage lens (SB1 section 2c, task SB1-08).

An interval is `(start, end)` with `start < end`, 0-based and end-exclusive, the convention of the exon table in
`examples/spec_copies/SB1/data/synthetic_exons.tsv`
(its device-only example prints `[1180, 1202]` for the 22 bases that a 1-based block `1181..1202` covers). Every function takes and returns lists
that are sorted,
non-overlapping and not touching, so the result of one call can go straight into the next.
"""

from __future__ import annotations

from collections.abc import Iterable

Interval = tuple[int, int]


def normalise(items: Iterable[Interval]) -> list[Interval]:
    """Sort, drop empty intervals and merge those that overlap or touch."""
    merged: list[Interval] = []
    for start, end in sorted(item for item in items if item[0] < item[1]):
        if merged and start <= merged[-1][1]:
            if end > merged[-1][1]:
                merged[-1] = (merged[-1][0], end)
        else:
            merged.append((start, end))
    return merged


def union(a: Iterable[Interval], b: Iterable[Interval]) -> list[Interval]:
    return normalise([*a, *b])


def intersect(a: Iterable[Interval], b: Iterable[Interval]) -> list[Interval]:
    """Positions in both lists (two-pointer sweep over normalised copies)."""
    left, right = normalise(a), normalise(b)
    out: list[Interval] = []
    i = j = 0
    while i < len(left) and j < len(right):
        start, end = max(left[i][0], right[j][0]), min(left[i][1], right[j][1])
        if start < end:
            out.append((start, end))
        if left[i][1] < right[j][1]:
            i += 1
        else:
            j += 1
    return out


def subtract(a: Iterable[Interval], b: Iterable[Interval]) -> list[Interval]:
    """Positions in `a` that are not in `b`."""
    out: list[Interval] = []
    cuts = normalise(b)
    for start, end in normalise(a):
        cursor = start
        for cut_start, cut_end in cuts:
            if cut_end <= cursor:
                continue
            if cut_start >= end:
                break
            if cut_start > cursor:
                out.append((cursor, cut_start))
            cursor = max(cursor, cut_end)
        if cursor < end:
            out.append((cursor, end))
    return out


def length(items: Iterable[Interval]) -> int:
    return sum(end - start for start, end in normalise(items))


__all__ = ["Interval", "intersect", "length", "normalise", "subtract", "union"]
