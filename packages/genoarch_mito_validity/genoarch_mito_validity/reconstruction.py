"""Row-date reconstruction test (SF5 section 4.3, SB3-09, acceptance test A4).

A row-date filter on the current GenCC file may stand in for history only after this test: filter the current rows by row date at each archived release date,
compare with that release on a stable key, and admit if recall and precision are both at least 0.98 (SF5's pick, decision D-SF5-4) at every tested release,
with at least two archives (SB3-09: "needs two or more archives"). The numbers are stored with the verdict.
The package ships no archive: tests use synthetic tables.
"""

from __future__ import annotations

from typing import Dict, List, Sequence, Tuple

from .common import Strict, parse_date
from .validity import ArchivedTable, GenCCRow, ValidityStore

THRESHOLD = 0.98
MIN_ARCHIVES = 2


class ReleaseResult(Strict):
    """Recall and precision of the row-date filter against one archived release."""

    pin_date: str
    release_rows: int
    filtered_rows: int
    matched: int
    recall: float
    precision: float
    passed: bool


class ReconstructionReport(Strict):
    """The stored outcome of the test: one result per archive, the threshold used and whether the row-date filter is admitted."""

    threshold: float
    results: Tuple[ReleaseResult, ...]
    admitted: bool
    reason: str


def stable_key(row: GenCCRow) -> Tuple[str, str, str, str]:
    """The key rows are matched on: gene, disease, mode of inheritance and submitter (the term may be re-evaluated, so it is not part of the key)."""
    return (row.gene, row.disease, row.moi, row.submitter)


def _score(current: Sequence[GenCCRow], archive: ArchivedTable, threshold: float) -> ReleaseResult:
    cutoff = parse_date(archive.pin_date)
    filtered = {stable_key(r) for r in current if parse_date(r.evaluated) <= cutoff}
    release = {stable_key(r) for r in archive.rows}
    matched = len(filtered & release)
    recall = matched / len(release) if release else 0.0
    precision = matched / len(filtered) if filtered else 0.0
    return ReleaseResult(
        pin_date=archive.pin_date,
        release_rows=len(release),
        filtered_rows=len(filtered),
        matched=matched,
        recall=round(recall, 6),
        precision=round(precision, 6),
        passed=recall >= threshold and precision >= threshold,
    )


def reconstruction_test(current: Sequence[GenCCRow], archives: Sequence[ArchivedTable], threshold: float = THRESHOLD) -> ReconstructionReport:
    """Run the test. An empty archive, fewer than two archives, or any release below the threshold means the filter is not admitted."""
    results = tuple(_score(current, a, threshold) for a in sorted(archives, key=lambda a: a.pin_date))
    if len(results) < MIN_ARCHIVES:
        return ReconstructionReport(threshold=threshold, results=results, admitted=False, reason=f"fewer than {MIN_ARCHIVES} archives were supplied")
    failed: List[str] = [r.pin_date for r in results if not r.passed]
    if failed:
        return ReconstructionReport(
            threshold=threshold, results=results, admitted=False, reason="recall or precision below the threshold at " + ", ".join(failed)
        )
    return ReconstructionReport(threshold=threshold, results=results, admitted=True, reason="recall and precision met the threshold at every archived release")


def admit_row_filter(store: ValidityStore, report: ReconstructionReport) -> ValidityStore:
    """A copy of the store with the row-date filter admitted, only when the report says so; otherwise the store is returned unchanged."""
    if not report.admitted:
        return store
    fields: Dict[str, object] = {name: getattr(store, name) for name in type(store).model_fields}
    fields["row_filter_admitted"] = True
    return ValidityStore(**fields)
