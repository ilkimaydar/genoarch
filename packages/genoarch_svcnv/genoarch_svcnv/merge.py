"""Merging and de-duplication of calls from several callers (backlog S20-04, task text; S20 §4.1 says "Merging callers is upstream").

The tolerance is the one the spec states: reciprocal overlap of at least `overlap_min` (0.8, S20 §2 params and §4.2), on the same contig and the same type.
How calls are
grouped is a pick of this package (UNVERIFIED): calls are sorted by (contig, start, end, type, caller, call id) and each joins the first group whose first
member it
matches, so a chain of calls cannot drift far from the group's first member. The merged event keeps the coordinates of the member that appears first in the
input as nominal and widens its breakpoint
intervals to hold every member's interval, which can only make the later class check more cautious. Event ids are `sv-<chrom>-<start>-<end>-<type>` (S20 §2).
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Optional

from .constants import OVERLAP_MIN
from .intervals import reciprocal_ok
from .models import Event, SvCall

_HAS_ALT = {"1", "2", "3", "4", "5", "6", "7", "8", "9"}


def event_id(chrom: str, start: int, end: int, svtype: str) -> str:
    """The event id of S20 §2."""
    return f"sv-{chrom}-{start}-{end}-{svtype}"


def origin_of(members: Sequence[SvCall], roles_present: bool) -> str:
    """`de_novo_candidate` when the proband carries the call and both parents are genotyped without it in every member that has genotypes (S20 §4.4).

    `inherited` when a parent carries the call; `unknown` when parental genotypes are missing, partly missing or not requested. `inherited` and `unknown`
    are my words (the
    spec names only the first value).
    """
    if not roles_present:
        return "unknown"
    seen_parent = {"father": False, "mother": False}
    proband_alt = False
    for call in members:
        genotype = dict(call.genotypes)
        proband_alt = proband_alt or any(ch in _HAS_ALT for ch in genotype.get("proband", ""))
        for role in ("father", "mother"):
            value = genotype.get(role)
            if value is None:
                continue
            if any(ch in _HAS_ALT for ch in value):
                return "inherited"
            if value and "." not in value:
                seen_parent[role] = True
    if proband_alt and all(seen_parent.values()):
        return "de_novo_candidate"
    return "unknown"


def merge_calls(calls: Sequence[SvCall], *, overlap_min: float = OVERLAP_MIN, roles_present: bool = False) -> tuple[list[Event], int]:
    """Merge calls into events; returns `(events, duplicates_removed)`.

    Exact duplicates (same contig, span and type from the same caller) are removed first and counted. Events are listed in the order their first member
    appears in the input.
    """
    unique: dict[tuple[str, str, int, int, str], SvCall] = {}
    removed = 0
    for call in sorted(calls, key=lambda c: (c.caller, c.call_id)):
        signature = (call.caller, call.chrom, call.pos, call.end, call.svtype)
        if signature in unique:
            removed += 1
            continue
        unique[signature] = call
    ordered = sorted(unique.values(), key=lambda c: (_contig_rank(c.chrom), c.pos, c.end, c.svtype, c.caller, c.call_id))
    groups: list[list[SvCall]] = []
    for call in ordered:
        for group in groups:
            first = group[0]
            if first.chrom == call.chrom and first.svtype == call.svtype and _similar(first, call, overlap_min):
                group.append(call)
                break
        else:
            groups.append([call])
    order = {call.call_id: i for i, call in enumerate(calls)}
    events = [_event(group, roles_present, order) for group in groups]
    events.sort(key=lambda e: min(order[m] for m in e.members))  # first appearance in the input, as the spec's worked example lists them
    return events, removed


def _similar(a: SvCall, b: SvCall, minimum: float) -> bool:
    if a.svtype in ("INS", "BND"):  # a point event: same position within the wider of the two breakpoint intervals
        slack = max(a.ci_pos[1] - a.ci_pos[0], b.ci_pos[1] - b.ci_pos[0])
        same_mate = (a.mate_chrom, a.mate_pos) == (b.mate_chrom, b.mate_pos)
        return abs(a.pos - b.pos) <= slack and same_mate
    return reciprocal_ok(a.pos, a.end, b.pos, b.end, minimum)


def _contig_rank(chrom: str) -> int:
    return int(chrom) if chrom.isdigit() else {"X": 23, "Y": 24, "MT": 25}[chrom]


def _event(group: list[SvCall], roles_present: bool, order: dict[str, int]) -> Event:
    first = min(group, key=lambda c: order[c.call_id])  # the member that appears first in the input gives the nominal coordinates and the id
    starts = [(c.pos + c.ci_pos[0], c.pos + c.ci_pos[1]) for c in group]
    ends = [(c.end + c.ci_end[0], c.end + c.ci_end[1]) for c in group]
    ci_start = (min(s[0] for s in starts) - first.pos, max(s[1] for s in starts) - first.pos)
    ci_end = (min(e[0] for e in ends) - first.end, max(e[1] for e in ends) - first.end)
    copy_numbers: list[Optional[int]] = sorted({c.copy_number for c in group if c.copy_number is not None})  # type: ignore[arg-type]
    return Event(
        id=event_id(first.chrom, first.pos, first.end, first.svtype),
        chrom=first.chrom,
        start=first.pos,
        end=first.end,
        svtype=first.svtype,
        ci_start=ci_start,
        ci_end=ci_end,
        members=tuple(c.call_id for c in group),
        callers=tuple(sorted({c.caller for c in group})),
        imprecise=any(c.imprecise for c in group),
        copy_number=copy_numbers[0] if len(copy_numbers) == 1 else None,
        origin=origin_of(group, roles_present),
        genotypes=first.genotypes,
        mate_chrom=first.mate_chrom,
        mate_pos=first.mate_pos,
        subtype=first.subtype,
    )
