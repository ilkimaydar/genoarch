"""A tolerant reader for the register TSV files.

Tolerant means: a byte-order mark, CRLF line endings, blank lines and spreadsheet-style quoted cells are accepted, and
header names are compared after normalisation (case, spaces and hyphens). It is not tolerant about structure: a row whose
cell count differs from the header is reported with its row number and skipped, because a short row can hide a lost tab.
Rows are numbered as a spreadsheet shows them: the header is row 1.
"""

import csv
import hashlib
import re
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Tuple

from .errors import ValidationIssue

_COLUMN_SEP = re.compile(r"[\s\-]+")


def normalise_column(name: str) -> str:
    """Lower-case a header name and turn spaces and hyphens into underscores: ``Licence Class`` -> ``licence_class``."""
    return _COLUMN_SEP.sub("_", name.strip().lstrip("\ufeff").lower()).strip("_")


@dataclass(frozen=True)
class TsvTable:
    """A parsed file: original header cells, normalised column names and ``(row number, cells)`` pairs."""

    file: str
    sha256: str
    header: Tuple[str, ...]
    columns: Tuple[str, ...]
    rows: Tuple[Tuple[int, Tuple[str, ...]], ...]


def read_tsv(path: Path) -> Tuple[Optional[TsvTable], List[ValidationIssue]]:
    """Read ``path``. Returns the table (None when the file is unusable) and the problems found.

    A missing file raises ``FileNotFoundError``: that is a usage error, not a register problem.
    """
    name = path.name
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    issues: List[ValidationIssue] = []
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        issues.append(ValidationIssue(name, 1, "*", f"file is not valid UTF-8 (byte {exc.start})"))
        return None, issues

    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    parsed: List[Tuple[int, List[str]]] = []
    for number, line in enumerate(lines, start=1):
        if not line.strip():
            continue
        cells = next(csv.reader([line], delimiter="\t", strict=False), [])
        parsed.append((number, [cell.strip() for cell in cells]))
    if not parsed:
        issues.append(ValidationIssue(name, 1, "*", "file is empty"))
        return None, issues

    header_row, header_cells = parsed[0]
    header = tuple(header_cells)
    columns = tuple(normalise_column(cell) for cell in header)
    seen = {}
    for index, column in enumerate(columns):
        if not column:
            issues.append(ValidationIssue(name, header_row, f"#{index + 1}", "header cell is empty"))
        elif column in seen:
            issues.append(ValidationIssue(name, header_row, header[index], f"duplicate column (same as {header[seen[column]]!r} after normalisation)"))
        else:
            seen[column] = index

    rows: List[Tuple[int, Tuple[str, ...]]] = []
    for number, cells in parsed[1:]:
        if len(cells) > len(header) and not any(cells[len(header) :]):
            cells = cells[: len(header)]
        if len(cells) != len(header):
            issues.append(ValidationIssue(name, number, "*", f"row has {len(cells)} cells but the header has {len(header)}"))
            continue
        rows.append((number, tuple(cells)))
    return TsvTable(file=name, sha256=digest, header=header, columns=columns, rows=tuple(rows)), issues
