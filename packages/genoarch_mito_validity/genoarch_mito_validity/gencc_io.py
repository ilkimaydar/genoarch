"""Reader for a pinned GenCC-shaped table (SB3 section 3 and 7; backlog SB3-08).

SB3 read only the opening of the new GenCC format: `sgc_id, version_number, gene_curie`. Every other column name is UNVERIFIED, so the reader requires those
three first and takes the others from a column map the caller can change (defaults are this package's placeholders, used by the SYNTHETIC fixtures).
Anything that does not open with the three known names, a legacy file for instance, is refused (SB3 section 7).
The reader never fetches a file: callers pass text.
"""

from __future__ import annotations

import csv
import io
import re
from typing import Dict, List, Mapping, Optional, Sequence, Tuple

from pydantic import ValidationError

from .common import Strict
from .validity import GenCCRow

KNOWN_FIRST_COLUMNS: Tuple[str, ...] = ("sgc_id", "version_number", "gene_curie")
DEFAULT_COLUMNS: Dict[str, str] = {
    "disease": "disease_curie",
    "moi": "moi",
    "submitter": "submitter",
    "term": "classification",
    "evaluated": "evaluated_date",
    "submitted": "submitted_date",
    "pmids": "pmids",
}
_HGNC = re.compile(r"^HGNC:[0-9]{1,8}$")
_MONDO = re.compile(r"^MONDO:[0-9]{7}$")


class GenCCHeaderError(ValueError):
    """The table does not open with the known columns or lacks a mapped column; nothing is read. `code` is `GENCC_HEADER_UNKNOWN`."""

    code = "GENCC_HEADER_UNKNOWN"


class GenCCTable(Strict):
    """Rows read from the table, the problems found row by row, and how many rows were left out."""

    rows: Tuple[GenCCRow, ...]
    issues: Tuple[str, ...]
    skipped: int


def read_gencc_tsv(
    text: str,
    *,
    column_map: Optional[Mapping[str, str]] = None,
    disease_map: Optional[Mapping[str, str]] = None,
    exclude_submitters: Sequence[str] = (),
) -> GenCCTable:
    """Parse a tab-separated GenCC-shaped table. Gene ids must be HGNC curies; diseases must be MONDO curies or be mapped to one through `disease_map`.

    A bad row is skipped and listed in `issues` by row number (the header is row 1), with a short code and no cell text. Rows from `exclude_submitters` are
    dropped and counted as skipped. Raises `GenCCHeaderError` before reading any row when the header is not recognised.
    """
    mapping = dict(DEFAULT_COLUMNS)
    mapping.update(column_map or {})
    reader = csv.reader(io.StringIO(text), delimiter="\t")
    try:
        header = next(reader)
    except StopIteration as exc:
        raise GenCCHeaderError("the table is empty") from exc
    header = [name.strip() for name in header]
    if tuple(header[:3]) != KNOWN_FIRST_COLUMNS:
        raise GenCCHeaderError("the table does not open with sgc_id, version_number, gene_curie; legacy and unknown formats are refused")
    missing = sorted(name for name in mapping.values() if name not in header)
    if missing:
        raise GenCCHeaderError("mapped columns missing from the header: " + ", ".join(missing))
    position = {name: header.index(name) for name in header}
    issues: List[str] = []
    rows: List[GenCCRow] = []
    skipped = 0
    excluded = set(exclude_submitters)
    for number, record in enumerate(reader, start=2):
        if not record or all(not cell.strip() for cell in record):
            continue
        if len(record) != len(header):
            issues.append(f"row {number}: ROW_WIDTH")
            skipped += 1
            continue

        def cell(field: str, row: Sequence[str] = record) -> str:
            return row[position[mapping[field]]].strip()

        gene = record[position["gene_curie"]].strip()
        if not _HGNC.match(gene):
            issues.append(f"row {number}: GENE_NOT_HGNC")
            skipped += 1
            continue
        disease = cell("disease")
        if not _MONDO.match(disease):
            disease = (disease_map or {}).get(disease, "")
            if not _MONDO.match(disease):
                issues.append(f"row {number}: DISEASE_NOT_MONDO")
                skipped += 1
                continue
        if cell("submitter") in excluded:
            skipped += 1
            continue
        pmids = tuple(sorted({p for p in re.split(r"[;,|\s]+", cell("pmids")) if p}))
        try:
            rows.append(
                GenCCRow(
                    gene=gene,
                    disease=disease,
                    moi=cell("moi"),
                    submitter=cell("submitter"),
                    term=cell("term"),
                    evaluated=cell("evaluated"),
                    submitted=cell("submitted") or None,
                    pmids=pmids,
                )
            )
        except ValidationError:
            issues.append(f"row {number}: ROW_INVALID")
            skipped += 1
    return GenCCTable(rows=tuple(rows), issues=tuple(issues), skipped=skipped)
