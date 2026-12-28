"""Dosage-sensitivity and recurrent-region replay tables, dosage flags, and the as-of resolver (S20 §4.2, §6; backlog S20-07 offline part).

Every table here is injected text (a replay fixture). The files in `examples/` are SYNTHETIC and in the column layout of the ClinGen gene curation list that the
spec's example uses; no ClinGen content is bundled and ClinGen's terms were not read (S20 §3, class D, decision D-S20-1). Scores 3, 30 and 40 mean sufficient
evidence, recessive and unlikely (S20 §3, "third-party code"); a text value or -1 is unscored; 0, 1 and 2 are kept as numbers and given no meaning here.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Optional

from genoarch_interop import normalise_contig

from .intervals import IntervalIndex, reciprocal_ok


class TableError(ValueError):
    """A replay table that cannot be read; the message names the line and the problem, never the line text."""


def parse_score(text: str) -> Optional[int]:
    """A dosage score as an integer, or None for text, -1 or an empty cell (unscored)."""
    cell = text.strip()
    if cell.isascii() and cell.isdigit():
        return int(cell)
    return None


def _location(text: str) -> Optional[tuple[str, int, int]]:
    """`chr3:1050001-1070000` as (contig, start, end), or None."""
    chrom_raw, _, span = text.partition(":")
    a, _, b = span.partition("-")
    chrom = normalise_contig(chrom_raw)
    if chrom is None or not (a.isascii() and a.isdigit() and b.isascii() and b.isdigit()) or int(b) < int(a):
        return None
    return chrom, int(a), int(b)


@dataclass(frozen=True)
class DosageRow:
    """One gene's haploinsufficiency (hi) and triplosensitivity (ts) scores; None means unscored."""

    symbol: str
    hi: Optional[int]
    ts: Optional[int]
    date_last_evaluated: Optional[str]


@dataclass(frozen=True)
class DosageRegion:
    """One curated region with its scores."""

    region_id: str
    chrom: str
    start: int
    end: int
    hi: Optional[int]
    ts: Optional[int]


class DosageSnapshot:
    """A dated, hashed snapshot of gene rows and region rows (S20 §6: an as-of run uses the newest snapshot not later than the date)."""

    def __init__(self, version: str, released: str, genes: dict[str, DosageRow], regions: list[DosageRegion], digest: str, synthetic: bool):
        self.version = version
        self.released = released
        self.genes = genes
        self.regions = regions
        self.digest = digest
        self.synthetic = synthetic
        self.resource_id = "synthetic_dosage" if synthetic else "clingen_dosage"
        by_chrom: dict[str, list[tuple[int, int, DosageRegion]]] = {}
        for region in regions:
            by_chrom.setdefault(region.chrom, []).append((region.start, region.end, region))
        self._index = {chrom: IntervalIndex(items) for chrom, items in by_chrom.items()}

    def row(self, symbol: str) -> Optional[DosageRow]:
        """The gene's row, or None when the gene is not in the snapshot (a missing row is not benign, S20 §7)."""
        return self.genes.get(symbol)

    def regions_overlapping(self, chrom: str, start: int, end: int) -> list[DosageRegion]:
        """Regions that share a base with the interval, sorted by (start, id)."""
        index = self._index.get(chrom)
        return sorted(index.query(start, end), key=lambda r: (r.start, r.end, r.region_id)) if index else []

    def resource(self) -> dict[str, object]:
        """The `resources[]` entry for this snapshot (S20 ex): name, version, released, sha256."""
        name = "dosage snapshot (synthetic)" if self.synthetic else "dosage snapshot"
        return {"name": name, "version": self.version, "released": self.released, "sha256": self.digest}


def load_dosage_snapshot(gene_text: str, *, version: str, released: str, region_text: Optional[str] = None, synthetic: bool) -> DosageSnapshot:
    """Read a gene table in the ClinGen-list column layout (header line starting `#Gene Symbol`) and an optional region table.

    `synthetic` has no default (VER11-012): True marks a SYNTHETIC fixture, which passes the licence gate; False names the real resource, which the gate
    refuses until its decision is recorded.

    Region table columns: `Region Name`, `Genomic Location`, `Haploinsufficiency Score`, `Triplosensitivity Score` (header line starting `#Region Name`).
    The digest is the SHA-256 of both texts joined by a newline, so a changed table changes the digest.
    """
    names: list[str] = []
    genes: dict[str, DosageRow] = {}
    for line_no, raw in enumerate(gene_text.split("\n"), 1):
        line = raw.rstrip("\r")
        if line.startswith("#Gene Symbol"):
            names = line.lstrip("#").split("\t")
            continue
        if not line.strip() or line.startswith("#"):
            continue
        if not names:
            raise TableError(f"line {line_no}: data before the header line")
        cells = line.split("\t")
        cell = {name: (cells[i] if i < len(cells) else "") for i, name in enumerate(names)}
        symbol = cell.get("Gene Symbol", "").strip()
        if not symbol or symbol in genes:
            raise TableError(f"line {line_no}: empty or repeated gene symbol")
        date = cell.get("Date Last Evaluated", "").strip() or None
        genes[symbol] = DosageRow(symbol, parse_score(cell.get("Haploinsufficiency Score", "")), parse_score(cell.get("Triplosensitivity Score", "")), date)
    regions: list[DosageRegion] = []
    if region_text is not None:
        header: list[str] = []
        for line_no, raw in enumerate(region_text.split("\n"), 1):
            line = raw.rstrip("\r")
            if line.startswith("#Region Name"):
                header = line.lstrip("#").split("\t")
                continue
            if not line.strip() or line.startswith("#"):
                continue
            cells = line.split("\t")
            row = {name: (cells[i] if i < len(cells) else "") for i, name in enumerate(header)}
            where = _location(row.get("Genomic Location", ""))
            if where is None or not row.get("Region Name"):
                raise TableError(f"region line {line_no}: location or name is invalid")
            regions.append(
                DosageRegion(
                    row["Region Name"],
                    where[0],
                    where[1],
                    where[2],
                    parse_score(row.get("Haploinsufficiency Score", "")),
                    parse_score(row.get("Triplosensitivity Score", "")),
                )
            )
    digest = hashlib.sha256((gene_text + "\n" + (region_text or "")).encode("utf-8")).hexdigest()
    return DosageSnapshot(version, released, genes, regions, digest, synthetic)


@dataclass(frozen=True)
class RecurrentRegion:
    """A named recurrent-rearrangement region (injected replay table; the shipped one is SYNTHETIC)."""

    region_id: str
    chrom: str
    start: int
    end: int
    label: str


class RecurrentTable:
    """Recurrent regions by contig. An event is flagged when it matches a region with reciprocal overlap of at least `overlap_min` (my reading of S20 §7)."""

    def __init__(self, regions: list[RecurrentRegion], version: str, digest: Optional[str] = None, *, resource_id: str):
        self.regions = sorted(regions, key=lambda r: (r.chrom, r.start, r.end, r.region_id))
        self.version = version
        self.digest = digest
        self.resource_id = resource_id

    @classmethod
    def from_text(cls, text: str, version: str, *, resource_id: str) -> "RecurrentTable":
        """Tab-separated rows: region_id, chrom, start, end, label (1-based, closed). `resource_id` has no default (VER11-012)."""
        regions = []
        for line_no, raw in enumerate(text.split("\n"), 1):
            line = raw.rstrip("\r")
            if not line.strip() or line.startswith("#"):
                continue
            cells = line.split("\t")
            chrom = normalise_contig(cells[1]) if len(cells) == 5 else None
            if chrom is None or not (cells[2].isdigit() and cells[3].isdigit()) or int(cells[3]) < int(cells[2]):
                raise TableError(f"recurrent line {line_no}: invalid row")
            regions.append(RecurrentRegion(cells[0], chrom, int(cells[2]), int(cells[3]), cells[4]))
        return cls(regions, version, hashlib.sha256(text.encode("utf-8")).hexdigest(), resource_id=resource_id)

    def matches(self, chrom: str, start: int, end: int, minimum: float) -> list[RecurrentRegion]:
        """Regions on the contig with reciprocal overlap of at least `minimum` against the interval."""
        return [r for r in self.regions if r.chrom == chrom and reciprocal_ok(start, end, r.start, r.end, minimum)]


DOSAGE_FLAG_NAMES = {3: "ESTABLISHED", 30: "RECESSIVE", 40: "UNLIKELY"}  # S20 §3: 3 sufficient, 30 recessive, 40 unlikely


def dosage_flags(symbols: list[str], snapshot: DosageSnapshot, direction: Optional[str]) -> list[dict[str, object]]:
    """Per-gene dosage flags for the dimension that matches the event's direction (loss reads HI, gain reads TS); nothing for other types.

    A gene absent from the snapshot or unscored gives no flag: a missing row is not benign (S20 §7).
    """
    if direction not in ("loss", "gain"):
        return []
    kind = "HI" if direction == "loss" else "TS"
    flags = []
    for symbol in symbols:
        row = snapshot.row(symbol)
        score = None if row is None else (row.hi if kind == "HI" else row.ts)
        if score is not None:
            flags.append({"gene": symbol, "kind": kind, "score": score, "flag": f"{kind}_{DOSAGE_FLAG_NAMES.get(score, 'SCORE_' + str(score))}"})
    return flags


def direction_consistent(direction: Optional[str], flags: list[dict[str, object]]) -> Optional[bool]:
    """S20 §4.4: a loss in a gene with HI evidence, or a gain with TS evidence, is direction-consistent. Evidence is read as score 3 (my reading).

    None when the event has no copy-number direction; otherwise True when some gene carries a score of 3 in the matching dimension, else False.
    """
    if direction not in ("loss", "gain"):
        return None
    return any(item["score"] == 3 for item in flags)


@dataclass(frozen=True)
class SnapshotRef:
    """One entry of an as-of index: a snapshot version, its release date and its digest."""

    version: str
    released: str
    digest: str


class AsOfRefused(ValueError):
    """No snapshot is dated on or before the requested day (S20 §6: before the first snapshot the resolver refuses)."""


def resolve_snapshot(index: list[SnapshotRef], as_of: str) -> SnapshotRef:
    """The newest snapshot released on or before `as_of` (ISO dates compare as text). Raises `AsOfRefused` before the first snapshot."""
    candidates = sorted((ref for ref in index if ref.released <= as_of), key=lambda ref: (ref.released, ref.version))
    if not candidates:
        raise AsOfRefused("no snapshot is dated on or before the requested day")
    return candidates[-1]
