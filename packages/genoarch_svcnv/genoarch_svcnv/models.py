"""Plain records passed between the stages of the package (frozen dataclasses; standard library only).

`SvCall` is one record as one caller wrote it. `Drop` is a record that was not analysed, with a code and a line number but never the input text.
`Event` is one or more calls of the same type merged into one event (S20 §2: event ids are `sv-<chrom>-<start>-<end>-<type>`).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


@dataclass(frozen=True)
class SvCall:
    """One call as written by one caller, after validation. Coordinates are the file's own POS and END (1-based, closed)."""

    call_id: str
    caller: str
    source_kind: str
    chrom: str
    pos: int
    end: int
    svtype: str
    svlen: Optional[int] = None
    ci_pos: tuple[int, int] = (0, 0)
    ci_end: tuple[int, int] = (0, 0)
    imprecise: bool = False
    copy_number: Optional[int] = None
    genotypes: tuple[tuple[str, str], ...] = ()  # (role, genotype text) pairs, roles proband, father, mother
    mate_chrom: Optional[str] = None
    mate_pos: Optional[int] = None
    subtype: Optional[str] = None
    line_no: int = 0

    @property
    def size(self) -> int:
        """END minus POS, the size the spec's example uses (180,000 for POS 1,000,000 and END 1,180,000)."""
        return self.end - self.pos


@dataclass(frozen=True)
class Drop:
    """A record that was not analysed: `code` is a key of `constants.DROP_CODES`; the input text is never kept."""

    code: str
    line_no: int
    caller: str


@dataclass
class ParseResult:
    """What a parser returns: calls kept, records dropped (with codes), the raw record count and the header facts."""

    calls: list[SvCall] = field(default_factory=list)
    drops: list[Drop] = field(default_factory=list)
    records: int = 0
    contig_lengths: dict[str, int] = field(default_factory=dict)
    samples: tuple[str, ...] = ()
    truncated: bool = False
    mates_merged: int = 0

    def drop_counts(self) -> dict[str, int]:
        """Dropped records per code, sorted by code."""
        counts: dict[str, int] = {}
        for item in self.drops:
            counts[item.code] = counts.get(item.code, 0) + 1
        return dict(sorted(counts.items()))


@dataclass(frozen=True)
class Event:
    """One merged event. `start` and `end` are the nominal (representative) coordinates; `ci_start` and `ci_end` are offsets from them that hold every
    member's interval."""

    id: str
    chrom: str
    start: int
    end: int
    svtype: str
    ci_start: tuple[int, int]
    ci_end: tuple[int, int]
    members: tuple[str, ...]
    callers: tuple[str, ...]
    imprecise: bool
    copy_number: Optional[int]
    origin: str
    genotypes: tuple[tuple[str, str], ...] = ()
    mate_chrom: Optional[str] = None
    mate_pos: Optional[int] = None
    subtype: Optional[str] = None

    @property
    def size(self) -> int:
        """END minus POS, as for a call."""
        return self.end - self.start

    def corners(self) -> list[tuple[str, int, int]]:
        """The nominal call and the four breakpoint-interval corners as (label, start, end), nominal first, labels stable."""
        lo_s, hi_s = self.ci_start
        lo_e, hi_e = self.ci_end
        out = [("nominal", self.start, self.end)]
        for ds in (lo_s, hi_s):
            for de in (lo_e, hi_e):
                out.append((f"start{ds:+d},end{de:+d}", self.start + ds, self.end + de))
        seen: set[tuple[int, int]] = set()
        unique = []
        for label, s, e in out:
            if s >= 1 and s <= e and (s, e) not in seen:
                seen.add((s, e))
                unique.append((label, s, e))
        return unique
