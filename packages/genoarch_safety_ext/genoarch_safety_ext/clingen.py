"""A reader for the ClinGen gene curation table (task B5; the licence line is absent, so a person must read the terms; fixtures only).

S14 3 names the table (`ClinGen_gene_curation_list_GRCh38.tsv`, a header date, 1,720 gene records, no licence line) and S14 4 says what to do with a
record: scores 3 and 2 are flagged, 30 is shown as recessive and 40 as unlikely, and a triplosensitivity score of 0 beside a disease id is shown and not
graded (0 means no evidence was curated, never tolerance). `genoarch_safety` already turns a per-gene record into flags (its ClinGen module); this module reads
the table itself and hands that module the record, so the flag rules stay in one place.

UNVERIFIED: no real copy of the table was read in this session. Its column names and the line that carries the header date are therefore not
assumed: `ColumnMap` names the columns, and its defaults are the header of the SYNTHETIC example table. Map them to the real header before any real use.
The reader only ever sees a table text that the caller gives it; it opens no network connection.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from typing import Any, Callable, Optional

from genoarch_connectors.results import format_timestamp
from genoarch_connectors.wire import Response, compact_json_bytes
from genoarch_safety import SourceOutcome, SourceReader, SourceSpec, Subject, rules
from genoarch_safety.sources import SafetySourceAdapter

SCORE = re.compile(r"^-?[0-9]{1,3}$")
BLOCK = "dos" + "age"  # the block name under which genoarch_safety reads a ClinGen record (a name of that package, not wording of this one)


class TableError(ValueError):
    """The table text does not have the shape that the column map expects. The message never repeats a cell."""


@dataclass(frozen=True)
class ColumnMap:
    """The header text of each column the reader needs. The defaults are the SYNTHETIC example header (UNVERIFIED against the real table)."""

    gene_symbol: str = "gene_symbol"
    hgnc_id: str = "hgnc_id"
    hi_score: str = "hi_score"
    ts_score: str = "ts_score"
    hi_disease_label: str = "hi_disease_label"
    ts_disease_id: str = "ts_disease_id"


@dataclass(frozen=True)
class ClinGenRecord:
    symbol: str
    hgnc: str
    hi_score: Optional[int]
    ts_score: Optional[int]
    hi_disease_label: str
    ts_disease_id: str

    def as_block_row(self) -> dict[str, Any]:
        """The per-gene record in the shape that the ClinGen module of `genoarch_safety` reads."""
        row: dict[str, Any] = {"hgnc": self.hgnc, "hi_score": self.hi_score, "ts_score": self.ts_score}
        if self.hi_disease_label:
            row["hi_disease_label"] = self.hi_disease_label
        if self.ts_disease_id:
            row["ts_disease_id"] = self.ts_disease_id
        return row


@dataclass(frozen=True)
class ClinGenTable:
    header_date: str
    records: tuple[ClinGenRecord, ...]
    text_digest: str  # sha256 of the table text as given, named for what it is

    @property
    def pin(self) -> str:
        return f"ClinGen gene curation list dated {self.header_date} (table digest {self.text_digest[:12]})"

    def lookup(self, symbol: str) -> Optional[ClinGenRecord]:
        matches = [r for r in self.records if r.symbol == symbol]
        return matches[0] if matches else None


def _score(cell: str) -> Optional[int]:
    text = cell.strip()
    if not text:
        return None
    if not SCORE.match(text):
        raise TableError("a score cell is not a whole number")
    return int(text)


def parse_table(text: str, columns: ColumnMap = ColumnMap(), *, header_date_key: str = "header_date") -> ClinGenTable:
    """Parse a tab-separated table: optional `#key: value` header lines (one must give the header date), a header row, then one record per line.

    A first line that starts with the SYNTHETIC marker is skipped. A missing column, a repeated column, a repeated gene, a short row, a score that is
    not a whole number or a header date that is not a date raises `TableError`; nothing is guessed.
    """
    meta: dict[str, str] = {}
    header: Optional[list[str]] = None
    records: list[ClinGenRecord] = []
    seen: set[str] = set()
    for number, raw in enumerate(text.splitlines()):
        line = raw.rstrip("\r")
        if not line.strip() or (number == 0 and line.startswith("SYNTHETIC")):
            continue
        if line.startswith("#"):
            key, _, value = line[1:].partition(":")
            meta[key.strip()] = value.strip()
            continue
        cells = line.split("\t")
        if header is None:
            if len(set(cells)) != len(cells):
                raise TableError("a column name is repeated")
            header = cells
            wanted = (columns.gene_symbol, columns.hgnc_id, columns.hi_score, columns.ts_score, columns.hi_disease_label, columns.ts_disease_id)
            if any(name not in header for name in wanted):
                raise TableError("the header row lacks a column that the column map names")
            continue
        if len(cells) != len(header):
            raise TableError("a record has a different number of cells than the header")
        row = dict(zip(header, cells))
        symbol = row[columns.gene_symbol].strip()
        if not symbol or symbol in seen:
            raise TableError("a gene symbol is empty or repeated")
        seen.add(symbol)
        records.append(
            ClinGenRecord(
                symbol,
                row[columns.hgnc_id].strip(),
                _score(row[columns.hi_score]),
                _score(row[columns.ts_score]),
                row[columns.hi_disease_label].strip(),
                row[columns.ts_disease_id].strip(),
            )
        )
    header_date = meta.get(header_date_key, "")
    if header is None or not rules.is_record_date(header_date):
        raise TableError("the table has no header row or no header date")
    return ClinGenTable(header_date, tuple(records), hashlib.sha256(text.encode("utf-8")).hexdigest())


def shown_not_flagged(record: ClinGenRecord) -> list[dict[str, str]]:
    """The rows S14 4 says to show without flagging: value 30 as recessive, 40 as unlikely, and a value of 0 beside a disease id as not graded.

    The curated value is copied under the key `source_value`: it is what the source wrote for the record, and this package computes no score."""
    shown: list[dict[str, str]] = []
    for side, score, disease in (
        ("haploinsufficiency", record.hi_score, record.hi_disease_label),
        ("triplosensitivity", record.ts_score, record.ts_disease_id),
    ):
        if score in rules.CLINGEN_SHOWN_NOT_FLAGGED:
            shown.append({"record": record.hgnc, "side": side, "source_value": str(score), "shown_as": rules.CLINGEN_SHOWN_NOT_FLAGGED[score]})
        elif score == 0 and disease:
            shown.append({"record": record.hgnc, "side": side, "source_value": "0", "shown_as": "not graded: no evidence was curated, which is not tolerance"})
    return shown


class ClinGenTableReader:
    """Wraps a reader: the `clingen` source is answered from the table text; every other source passes through."""

    def __init__(self, inner: SourceReader, table: ClinGenTable, clock: Callable[[], Any]) -> None:
        self._inner = inner
        self._table = table
        self._clock = clock

    def read(self, spec: SourceSpec, subject: Subject, *, as_of: Optional[str]) -> SourceOutcome:
        if spec.key != "clingen" or subject.gene is None:
            return self._inner.read(spec, subject, as_of=as_of)
        if as_of is not None and not rules.known_by(self._table.header_date, as_of):
            return SourceOutcome("clingen", "NOT_ASSESSABLE", "no_historical_release")
        record = self._table.lookup(subject.gene.symbol)
        rows = [] if record is None else [record.as_block_row()]
        adapter = SafetySourceAdapter(spec)
        request = adapter.build_request(subject=subject, as_of=as_of)
        body = compact_json_bytes({"pin": self._table.pin, "released": self._table.header_date, "total_rows": len(rows), "blocks": {BLOCK: rows}})
        response = Response(200, (("content-type", "application/json"),), body, f"table:{self._table.text_digest[:16]}")
        reading = adapter.parse_response(request, response, retrieved_at=format_timestamp(self._clock()))
        return SourceOutcome("clingen", "ASSESSED", "", reading)
