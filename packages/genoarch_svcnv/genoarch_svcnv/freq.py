"""Population-frequency states from an injected replay table (S20 §4.2; backlog S20-10 offline part).

States (S20 §2): COMMON, RARE_OBSERVED, ABSENT_NOT_CERTIFIED. A match is a record of the same type with reciprocal overlap of at least `overlap_min` (0.8,
ClassifyCNV's
default); an event is COMMON when a match has an allele frequency of at least 0.01 (AnnotSV's `-benignAF`, S20 §4.2; that the maximum over matches decides
is my reading).
Absence is never called rare: detection sensitivity by type and size is unmeasured (S20 §4.2). With no table injected the state is NOT_QUERIED (my pick; the
spec has no
state for a lookup that was not made). A live gnomAD client is NOT built: the table is a SYNTHETIC replay fixture and a real client would implement
`FrequencySource`.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Optional, Protocol

from genoarch_interop import normalise_contig

from .constants import COMMON_AF, OVERLAP_MIN
from .dosage import TableError
from .intervals import reciprocal_ok
from .models import Event


@dataclass(frozen=True)
class FreqRecord:
    """One population SV record: contig, closed span, type and allele frequency."""

    chrom: str
    start: int
    end: int
    svtype: str
    af: float


class FrequencySource(Protocol):
    """What the pipeline needs from a frequency source: a dataset label and the records that match an interval."""

    dataset: str
    resource_id: str

    def matches(self, chrom: str, start: int, end: int, svtype: str, minimum: float) -> list[FreqRecord]:
        """Records of the same type and contig with reciprocal overlap of at least `minimum`."""
        ...


class ReplayFrequencySource:
    """A frequency source over an in-memory SYNTHETIC table. Build with `ReplayFrequencySource.from_text`."""

    def __init__(self, records: list[FreqRecord], dataset: str, digest: Optional[str] = None, *, resource_id: str):
        self.records = sorted(records, key=lambda r: (r.chrom, r.start, r.end, r.svtype, r.af))
        self.dataset = dataset
        self.digest = digest
        self.resource_id = resource_id

    @classmethod
    def from_text(cls, text: str, dataset: str, *, resource_id: str) -> "ReplayFrequencySource":
        """Tab-separated rows: chrom, start, end, type, af (allele frequency between 0 and 1). Lines starting `#` are skipped.

        `resource_id` has no default (VER11-012): a fixture has to say that it is one.
        """
        records = []
        for line_no, raw in enumerate(text.split("\n"), 1):
            line = raw.rstrip("\r")
            if not line.strip() or line.startswith("#"):
                continue
            cells = line.split("\t")
            chrom = normalise_contig(cells[0]) if len(cells) == 5 else None
            try:
                start, end, af = int(cells[1]), int(cells[2]), float(cells[4])
            except (ValueError, IndexError):
                chrom = None
            if chrom is None or end < start or not 0 <= af <= 1:
                raise TableError(f"frequency line {line_no}: invalid row")
            records.append(FreqRecord(chrom, start, end, cells[3].upper(), af))
        return cls(records, dataset, hashlib.sha256(text.encode("utf-8")).hexdigest(), resource_id=resource_id)

    def matches(self, chrom: str, start: int, end: int, svtype: str, minimum: float) -> list[FreqRecord]:
        return [r for r in self.records if r.chrom == chrom and r.svtype == svtype and reciprocal_ok(start, end, r.start, r.end, minimum)]


def frequency_state(event: Event, source: Optional[FrequencySource], *, overlap_min: float = OVERLAP_MIN, common_af: float = COMMON_AF) -> dict[str, object]:
    """`{dataset, state, matches}` for an event at its nominal interval (the shape of S20 ex `freq`)."""
    if source is None:
        return {"dataset": None, "state": "NOT_QUERIED", "matches": None}
    found = source.matches(event.chrom, event.start, event.end, event.svtype, overlap_min)
    if not found:
        return {"dataset": source.dataset, "state": "ABSENT_NOT_CERTIFIED", "matches": 0}
    state = "COMMON" if max(r.af for r in found) >= common_af else "RARE_OBSERVED"
    return {"dataset": source.dataset, "state": state, "matches": len(found)}
