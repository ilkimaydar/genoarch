"""Parser for BED-like or TSV copy-number call tables (S20 §4.1: "BED or TSV CNV calls (chromosome, start, end, DEL or DUP)"; backlog S20-04).

Columns: chrom, start, end, type, then an optional copy number. A header line that starts with `#chrom` may name the columns (`chrom`, `start`, `end`, `type`,
`copy_number`, `cipos`, `ciend`); `cipos` and `ciend` hold `low,high` offsets as in VCF. Lines starting with `#`, `track` or `browser` are skipped.
`coords="bed0"` reads BED's 0-based half-open start (so BED 999999 to 1180000 is POS 1,000,000 to END 1,180,000); `coords="tsv1"` reads 1-based closed
coordinates. The spec does not say which convention array exports use (UNVERIFIED), so the caller states it. A bad row is dropped with a code, never raised.
"""

from __future__ import annotations

import re
from typing import Optional

from genoarch_interop import normalise_contig

from .constants import MAX_LINE_BYTES, MAX_RECORDS
from .models import Drop, ParseResult, SvCall
from .parse_vcf import _int, _pair

_TYPE_WORDS = {"DEL": "DEL", "LOSS": "DEL", "DUP": "DUP", "GAIN": "DUP"}
_REQUIRED = ("chrom", "start", "end", "type")


def parse_cnv_table(text: str, *, caller: str, coords: str = "bed0", max_records: int = MAX_RECORDS) -> ParseResult:
    """Parse a BED-like or TSV table of copy-number calls into `SvCall` records (class CNV), with the same drop-code rules as the VCF parser."""
    if not isinstance(text, str):
        raise TypeError("text must be a string")
    if coords not in ("bed0", "tsv1"):
        raise ValueError("coords must be 'bed0' or 'tsv1'")
    result = ParseResult()
    columns = list(_REQUIRED) + ["copy_number"]
    for line_no, raw in enumerate(text.split("\n"), 1):
        line = raw.rstrip("\r")
        if not line.strip() or line.startswith(("track", "browser")):
            continue
        if line.startswith("#"):
            names = [name.strip().lower() for name in line.lstrip("#").split("\t")]
            if names[:4] == list(_REQUIRED):
                columns = names
            continue
        result.records += 1
        if result.records > max_records:
            result.truncated = True
            result.records -= 1
            break
        if len(line.encode("utf-8", "replace")) > MAX_LINE_BYTES:
            result.drops.append(Drop("RECORD_TOO_LONG", line_no, caller))
            continue
        outcome = _row(line, line_no, caller, columns, coords)
        if isinstance(outcome, str):
            result.drops.append(Drop(outcome, line_no, caller))
        else:
            result.calls.append(outcome)
    seen: set[tuple[str, int, int, str]] = set()
    unique: list[SvCall] = []
    for call in result.calls:
        signature = (call.chrom, call.pos, call.end, call.svtype)
        if signature in seen:
            result.drops.append(Drop("DUPLICATE_CALL", call.line_no, caller))
            continue
        seen.add(signature)
        unique.append(call)
    result.calls = unique
    return result


def _row(line: str, line_no: int, caller: str, columns: list[str], coords: str) -> object:
    """One table row: a drop code (str) or an `SvCall`."""
    cells = line.split("\t") if "\t" in line else line.split()
    if len(cells) < 4:
        return "CNV_FIELDS"
    row = {name: cells[i] for i, name in enumerate(columns) if i < len(cells)}
    chrom = normalise_contig(row.get("chrom"))
    if chrom is None:
        return "CONTIG_UNKNOWN"
    start, end = _int(row.get("start")), _int(row.get("end"))
    if start is None or end is None or start < 0:
        return "CNV_FIELDS"
    pos = start + 1 if coords == "bed0" else start
    if pos < 1:
        return "POS_INVALID"
    if end < pos:
        return "END_BEFORE_POS"
    copy_number: Optional[int] = _int(row["copy_number"]) if row.get("copy_number") not in (None, "", ".") else None
    word = row.get("type", "").upper()
    svtype = _TYPE_WORDS.get(word)
    if svtype is None:
        match = re.fullmatch(r"CN([0-9]{1,3})", word)
        if match:
            copy_number = int(match.group(1))
        if copy_number is None or copy_number == 2:
            return "CNV_TYPE_UNSUPPORTED"
        svtype = "DEL" if copy_number < 2 else "DUP"
    ci_pos = ci_end = (0, 0)
    for name in ("cipos", "ciend"):
        if row.get(name) not in (None, "", "."):
            pair = _pair(row[name])
            if pair is None:
                return "CI_INVALID"
            if name == "cipos":
                ci_pos = pair
            else:
                ci_end = pair
    return SvCall(
        call_id=f"{caller}:{line_no}",
        caller=caller,
        source_kind="cnv_bed",
        chrom=chrom,
        pos=pos,
        end=end,
        svtype=svtype,
        svlen=None,
        ci_pos=ci_pos,
        ci_end=ci_end,
        imprecise=ci_pos != (0, 0) or ci_end != (0, 0),
        copy_number=copy_number,
        line_no=line_no,
    )
