"""SB1-15, the consumer edits (SB1 conflicts SB1-C2, C3, C5, C6, C10, C11), written as functions here because this package never edits another package.

What each consumer needs from this package, and the proposed edit to that consumer (the diffs themselves are in `docs/impl/IMP60/PATCH_NOTES.md`):

* C2 (S17 section 4.3, SU1 section 3): gene-level states at R1; S17 keeps `coverage_unknown` as its default when no row is sent: `s17_coverage_rows`,
  `s17_coverage_source`. Only the three reportable states are sent.
* C3 (S19, M01): the thin ledger uses S19's names; S19 supersedes it by test id: `feeds_s02_from_ledger` builds the same lists as S19's own triage.
* C5 (S02): four amendments, see `amend.py`.
* C6 (S19 section 2, S02 section 5): unknown coverage becomes SB1's abstention codes, not S02's: `lens.abstentions_from_feeds`; request codes
`ASK_COVERAGE:Txx`.
* C10 (S05, SB5 section 4, SB5-10): two new `NextEvidence` kinds and a source SB1; once S19 asks, SB1 suppresses its own request: `next_evidence_from_lenses`.
* C11 (S17 section 4.3, SI1-M094): SB1 sends state and payload, the fixed templates are only a fallback and S17's `NEG_TEXT` wins.

Cost classes of the two kinds (SB1 section 5: "my picks"): C3 (an assay on the same sample) for a gap fill and C0 (a record) for a prior-test request; both
rule items with a null gain. Names UNVERIFIED where this package chose them.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from typing import Any, Optional

from genoarch_schema.case import SEQ_METHODS

from .lens import STRENGTH

GAP_FILL = "coverage_gap_fill"
PRIOR_REQUEST = "prior_test_coverage_request"
COST_CLASS: dict[str, str] = {GAP_FILL: "C3", PRIOR_REQUEST: "C0"}
RUN_ID = "RUN"
REPORTABLE = tuple(STRENGTH)  # the three states a source may report to S17; `coverage_unknown` is S17's own default
S19_REQUEST_PREFIX = "ASK_COVERAGE:"


def s19_request_code(test_id: str) -> str:
    """The S19 request code that asks for the coverage of one prior test (S19 section 5)."""
    return f"{S19_REQUEST_PREFIX}{test_id}"


def _order(test_id: str) -> tuple[int, str]:
    return (0, test_id) if test_id == RUN_ID else (1, test_id)


def next_evidence_from_lenses(lenses: Sequence[Mapping[str, Any]], *, s19_requests: Collection[str] = ()) -> list[dict[str, str]]:
    """The coverage `NextEvidence` items for a list of lens records (SB1 section 5, conflict C10).

    A current-run gene (`test_id == "RUN"`) that is assessed with gaps or not assessed gets `coverage_gap_fill`. A prior-test gene whose coverage
    is unknown gets
    `prior_test_coverage_request`, unless S19 already asked for that test (`ASK_COVERAGE:<test_id>` in `s19_requests`). Order: the run first, then tests by id,
    then genes by name. No item says anything about the result of a test.
    """
    asked = set(s19_requests)
    items: dict[tuple[str, str, str], dict[str, str]] = {}
    for lens in lenses:
        test_id, gene, state = lens["test_id"], lens["gene"], lens["state"]
        if test_id == RUN_ID and state in ("assessed_with_gaps", "not_assessed"):
            kind = GAP_FILL
        elif test_id != RUN_ID and state == "coverage_unknown":
            if s19_request_code(test_id) in asked:
                continue
            kind = PRIOR_REQUEST
        else:
            continue
        items[(test_id, gene, kind)] = {"gene": gene, "kind": kind, "test_id": test_id}
    return [items[key] for key in sorted(items, key=lambda k: (_order(k[0]), k[1], k[2]))]


def _best_per_gene(lenses: Sequence[Mapping[str, Any]]) -> dict[str, Mapping[str, Any]]:
    """The strongest reportable lens per gene across tests. Ties go to the lower test id with the run first (a reading, UNVERIFIED)."""
    best: dict[str, Mapping[str, Any]] = {}
    for lens in sorted(lenses, key=lambda x: (_order(x["test_id"]), x["gene"])):
        if lens["state"] not in STRENGTH:
            continue
        held = best.get(lens["gene"])
        if held is None or STRENGTH[lens["state"]] > STRENGTH[held["state"]]:
            best[lens["gene"]] = lens
    return best


def s17_coverage_rows(lenses: Sequence[Mapping[str, Any]]) -> list[dict[str, Optional[str]]]:
    """Rows for S17's `CoverageSource`: gene, state, a reference naming the test, and a numbers-only detail. Genes whose best state is unknown are left out."""
    rows: list[dict[str, Optional[str]]] = []
    for gene, lens in sorted(_best_per_gene(lenses).items()):
        parts = []
        for key in ("callable_fraction", "unknown_fraction"):
            if lens.get(key) is not None:
                parts.append(f"{key.replace('_', ' ')} {lens[key]}")
        rows.append({"detail": "; ".join(parts) if parts else None, "gene": gene, "ref": f"SB1:{lens['test_id']}", "state": lens["state"]})
    return rows


def s17_coverage_source(lenses: Sequence[Mapping[str, Any]], *, source: str = "SB1") -> Any:
    """The same rows as the report package's own `CoverageSource` model (a strict model, so a wrong state or an extra field is refused)."""
    from genoarch_report.model import CoverageRow, CoverageSource

    return CoverageSource(source=source, rows=[CoverageRow(**row) for row in s17_coverage_rows(lenses)])


def feeds_s02_from_ledger(rows: Sequence[Mapping[str, Any]], *, pedigree_declared: bool = False) -> dict[str, Any]:
    """The `feeds.s02` block as S19's triage builds it, from thin-ledger rows (conflict C3): sequencing tests only; a coverage word of NONE or
    UNKNOWN is unknown."""
    seq = [r for r in rows if r["method"] in SEQ_METHODS]
    return {
        "coverage_ingest_test_ids": [r["test_id"] for r in seq if r["coverage"] not in ("NONE", "UNKNOWN")],
        "coverage_unknown_test_ids": [r["test_id"] for r in seq if r["coverage"] in ("NONE", "UNKNOWN")],
        "pedigree_declared": pedigree_declared,
    }


__all__ = [
    "COST_CLASS",
    "GAP_FILL",
    "PRIOR_REQUEST",
    "REPORTABLE",
    "RUN_ID",
    "S19_REQUEST_PREFIX",
    "feeds_s02_from_ledger",
    "next_evidence_from_lenses",
    "s17_coverage_rows",
    "s17_coverage_source",
    "s19_request_code",
]
