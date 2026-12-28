"""The thin prior-test ledger of sub-step 2b and its migration to S19 (tasks SB1-09 and SB1-10, decision D166 = SB1-D1).

The thin ledger keeps six fields of S19's `PriorTest` (SB1 section 2b: it "copies S19's names, enums and ids, so S19 supersedes it by test_id"). The
shipped `genoarch_schema.PriorTest` is that S19 model, so the rows are validated by building one: the other six fields are filled with UNKNOWN (an
unknown is an answer that lowers the verdict, never an absent field). That construction is also the migration map to S19.

Label: DEFAULT_ASSUMED:D166 on every ledger output.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, Optional

from genoarch_schema import PriorTest
from pydantic import ValidationError

from .assumptions import label

LEDGER_FIELDS = ("test_id", "method", "report_year", "analysis_scope", "genome_build", "coverage")
_UNKNOWN_FILL: dict[str, Any] = {
    "gene_count": "UNKNOWN",
    "setting": "UNKNOWN",
    "result": "UNKNOWN",
    "design": "UNKNOWN",
    "reanalysis": "UNKNOWN",
    "data_available": [],
}

# IFC01-S02COV: neither spec writes the mapping between the schema's Coverage words and the seven source kinds. This table is read off the SYNTHETIC expected
# example (T01 per-gene table, T02 region file, T03 statements) and is UNVERIFIED. A capture design describes the test, so it fits every word.
KIND_FOR_COVERAGE: dict[str, frozenset[str]] = {
    "PER_GENE_TABLE": frozenset({"PER_GENE_TABLE", "TARGET_DESIGN_BED"}),
    "REGION_FILE": frozenset({"TARGET_DESIGN_BED", "REGION_THRESHOLDS", "REGION_MEAN", "PER_BASE"}),
    "REPORT_STATEMENT": frozenset({"REPORT_STATEMENT", "TARGET_DESIGN_BED"}),
    "NONE": frozenset(),
    "UNKNOWN": frozenset(),
}

LEDGER_LABEL = label("D166")


def to_prior_test(row: Mapping[str, Any]) -> PriorTest:
    """Migration map thin ledger -> S19 `PriorTest` (raises pydantic's ValidationError for a row that S19 would refuse)."""
    return PriorTest(**dict(row), **_UNKNOWN_FILL)


def validate_thin_ledger(rows: Sequence[Mapping[str, Any]]) -> list[str]:
    """Error codes, one per problem, as `row<i>:<FIELD>`; an empty list means the ledger is valid. No free text is accepted."""
    errors: list[str] = []
    seen: set[str] = set()
    for i, row in enumerate(rows):
        if set(row) != set(LEDGER_FIELDS):
            errors.append(f"row{i}:FIELDS")
            continue
        try:
            to_prior_test(row)
        except ValidationError as exc:
            errors.extend(sorted({f"row{i}:{str(err['loc'][0]).upper()}" for err in exc.errors() if err["loc"]}))
            continue
        if row["test_id"] in seen:
            errors.append(f"row{i}:DUPLICATE_TEST_ID")
        seen.add(row["test_id"])
    return errors


def ledger_as_of(rows: Sequence[Mapping[str, Any]], as_of_year: Optional[int]) -> tuple[list[dict[str, Any]], list[str]]:
    """SB1 section 6 (2b): a row whose `report_year` is after the as-of year is dropped. Returns (kept rows, dropped test ids).

    A row with no year is kept (an unknown year is not a later year).
    """
    kept: list[dict[str, Any]] = []
    dropped: list[str] = []
    for row in rows:
        year = row.get("report_year")
        if as_of_year is not None and year is not None and year > as_of_year:
            dropped.append(str(row["test_id"]))
        else:
            kept.append(dict(row))
    return kept, dropped


def link_source(summary: Mapping[str, Any], ledger: Sequence[Mapping[str, Any]]) -> list[str]:
    """Test linking: every source names a test of the ledger (or `RUN`), its kind fits the test's coverage word and its build tag fits the test's build.

    Codes (the names are this package's, UNVERIFIED): TEST_NOT_IN_LEDGER, KIND_NOT_MATCHING_COVERAGE, BUILD_DISAGREES_WITH_LEDGER. A gene-level source has
    no coordinates, so its build tag UNKNOWN never disagrees.
    """
    test_id = summary["test_id"]
    if test_id == "RUN":
        return []
    row = next((r for r in ledger if r["test_id"] == test_id), None)
    if row is None:
        return ["TEST_NOT_IN_LEDGER"]
    codes: list[str] = []
    if summary["kind"] not in KIND_FOR_COVERAGE.get(row["coverage"], frozenset()):
        codes.append("KIND_NOT_MATCHING_COVERAGE")
    if summary["build"] != "UNKNOWN" and row["genome_build"] not in ("UNKNOWN", summary["build"]):
        codes.append("BUILD_DISAGREES_WITH_LEDGER")
    return codes


__all__ = ["KIND_FOR_COVERAGE", "LEDGER_FIELDS", "LEDGER_LABEL", "ledger_as_of", "link_source", "to_prior_test", "validate_thin_ledger"]
