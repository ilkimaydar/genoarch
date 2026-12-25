"""What the 4d literature step hands to its readers (backlog SB3-14, owner decisions SB3-D5 and SB3-D8).

`genoarch_mito_validity.run_4d` already holds the retrieval, the as-of rule, the status check and the lexicographic triage (backlog SB3-14, built in the earlier
round, its label rules still unverified). This module adds only the views of that output for its readers:

- S05 (the reconciliation step) gets the reading list; the case counts reach it only when the recorded setting says so (DEFAULT_ASSUMED, SB3-D5).
- 4g (the curation step) gets the candidate labels and the per-group counts. The counts are always `unconfirmed` until a person confirms them there.
- S08 (the novelty step) gets only what a person has accepted; the engine hands over an empty list until then.

No language model is used anywhere in 4d (DEFAULT_ASSUMED, SB3-D8): `no_model_attestation` says so and the tests scan the package imports. No points
are computed
and no weights exist: a candidate label is a lead for a person to read, and a count is a number a person has not yet checked.
"""

from __future__ import annotations

from typing import Any, Dict, List, Mapping, Optional, Tuple

from genoarch_mito_validity import S4dOutput

from ._base import Strict, check_date, stamp
from .assumed import DEFAULT_SETTINGS, AssumptionRow, Settings, assumption_rows


class ReadingEntry(Strict):
    """One line of the reading list as S05 sees it."""

    id: str
    rank: int
    status: str
    match_basis: str
    design: str
    open_access: bool
    reasons: Tuple[str, ...]


class CountEntry(Strict):
    """One count read from a text. `status` is always `unconfirmed`."""

    id: str
    n: int
    unit: str
    status: str = "unconfirmed"


class S05View(Strict):
    """The 4d view for S05: a reading list and, only under the second recorded setting, the counts."""

    case_digest: str
    reading_list: Tuple[ReadingEntry, ...]
    counts: Tuple[CountEntry, ...]
    counts_included: bool
    assumptions: Tuple[AssumptionRow, ...]
    notice: str


class GroupCount(Strict):
    """A count of one group of reports about the same cases (D4Count shape of the curation step)."""

    group: str
    count: int
    status: str = "unconfirmed"


class CandidateRow(Strict):
    """A candidate label for one record: a lead for a person to read, never a code that was applied."""

    id: str
    codes: Tuple[str, ...]
    status: str = "candidate"
    counts_status: str = "unconfirmed"


class G4View(Strict):
    """The 4d view for 4g: candidate labels and group counts. Groups without a readable count are listed apart."""

    candidates: Tuple[CandidateRow, ...]
    group_counts: Tuple[GroupCount, ...]
    groups_without_count: Tuple[str, ...]
    notice: str


class S08View(Strict):
    """The 4d view for S08: accepted items only."""

    accepted: Tuple[str, ...]
    note: str


def no_model_attestation() -> Dict[str, Any]:
    """What 4d does and does not use (SB3-D8): rule-based text reading, a lexicographic order, no weights, no points, no language model."""
    return {
        "language_model": "none",
        "ranking": "lexicographic",
        "weights": "none",
        "points": "none",
        "decision": "SB3-D8",
    }


def _reasons(entry_reasons: Tuple[str, ...], prefix: str) -> str:
    for reason in entry_reasons:
        if reason.startswith(prefix + ":"):
            return reason.split(":", 1)[1]
    return "unknown"


def for_s05(output: S4dOutput, settings: Settings = DEFAULT_SETTINGS) -> S05View:
    """The reading list for S05. Counts are added only when `settings.s05_receives` is `reading_list_and_counts` (SB3-D5)."""
    by_id = {record.id: record for record in output.records}
    entries: List[ReadingEntry] = []
    for item in output.reading_list:
        record = by_id.get(item.id)
        entries.append(
            ReadingEntry(
                id=item.id,
                rank=item.rank,
                status=_reasons(item.reasons, "status"),
                match_basis=_reasons(item.reasons, "match"),
                design=_reasons(item.reasons, "design"),
                open_access=bool(record.oa) if record is not None and record.oa is not None else False,
                reasons=item.reasons,
            )
        )
    include = settings.s05_receives == "reading_list_and_counts"
    counts: List[CountEntry] = []
    if include:
        for record in output.records:
            for count in record.counts:
                counts.append(CountEntry(id=record.id, n=count.n, unit=count.unit))
    body = {"reading_list": [e.model_dump() for e in entries], "counts": [c.model_dump() for c in counts], "include": include}
    return S05View(
        case_digest=stamp(body),
        reading_list=tuple(entries),
        counts=tuple(counts),
        counts_included=include,
        assumptions=assumption_rows(settings, ("SB3-D5",)),
        notice=output.notice,
    )


def for_4g(output: S4dOutput) -> G4View:
    """Candidate labels and group counts for the curation step. A group whose count could not be read is named in `groups_without_count`."""
    candidates = tuple(
        CandidateRow(id=str(row["id"]), codes=tuple(str(c) for c in row["codes"]), counts_status=str(row.get("counts_status", "unconfirmed")))
        for row in output.handoffs.get("to_4g", {}).get("candidates", [])
    )
    counted: List[GroupCount] = []
    missing: List[str] = []
    for row in output.groups:
        count = row.get("count")
        if isinstance(count, int) and not isinstance(count, bool) and count >= 0:
            counted.append(GroupCount(group=str(row["group"]), count=count))
        else:
            missing.append(str(row["group"]))
    return G4View(candidates=candidates, group_counts=tuple(counted), groups_without_count=tuple(sorted(missing)), notice=output.notice)


def to_d4_dicts(view: G4View) -> Tuple[Mapping[str, Any], ...]:
    """The group counts as the plain dicts the curation shim reads (`{group, count, status}`)."""
    return tuple({"group": g.group, "count": g.count, "status": g.status} for g in view.group_counts)


def for_s08(output: S4dOutput) -> S08View:
    """Accepted items only: the engine hands over an empty list until a person accepts candidates in 4g."""
    handoff = output.handoffs.get("to_S08", {})
    accepted = tuple(str(x) for x in handoff.get("accepted", []))
    return S08View(accepted=accepted, note=str(handoff.get("note", "")))


def as_of_note(as_of: Optional[str]) -> str:
    """One line saying which date the literature view was built for: the date given, or the date of the run when none was."""
    if as_of is None:
        return "No as-of date was given: the view shows the index at the date of this run."
    check_date(as_of, "as_of")
    return f"The view was built for {as_of}: a record whose first index date or first publication date is later than that is left out."
