"""Gene and exon overlap against an injected gene table (S20 §4.2, backlog S20-06): part, exon hits and the protein-coding count.

The table is injected text. The one the package ships in `examples/toy_genes.tsv` is SYNTHETIC (invented genes and coordinates, 1-based and closed); MANE
Select and
its build path are UNVERIFIED (S20 §3), so no real gene model is bundled. The NMD rule that backlog S20-06 lists is NOT built: the spec does not state it.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Optional

from genoarch_interop import normalise_contig

from .intervals import IntervalIndex, overlap_len


class GeneTableError(ValueError):
    """A gene table that cannot be read; the message names the line number and the problem, never the line text."""


@dataclass(frozen=True)
class Gene:
    """One gene: closed 1-based span, strand, coding span (None for a non-coding gene), biotype and sorted exons."""

    symbol: str
    gene_id: str
    chrom: str
    start: int
    end: int
    strand: str
    cds_start: Optional[int]
    cds_end: Optional[int]
    biotype: str
    pathogenic_in_last_exon: bool
    exons: tuple[tuple[int, int], ...]

    @property
    def protein_coding(self) -> bool:
        """True for biotype `protein_coding` (S20 §4.2 counts protein-coding genes)."""
        return self.biotype == "protein_coding"


@dataclass(frozen=True)
class GenePart:
    """How an interval meets one gene. `part` is one of whole, 5p, 3p, intragenic, breakpoint_intragenic (S20 §2 `genes[].part`)."""

    symbol: str
    part: str
    exons_hit: int
    n_exons: int
    coding_involved: bool
    protein_coding: bool


def _int(text: str, line_no: int, what: str) -> int:
    if not text.isascii() or not text.isdigit():
        raise GeneTableError(f"line {line_no}: {what} is not a non-negative integer")
    return int(text)


class GeneTable:
    """Genes by contig with an interval index. Build with `GeneTable.from_text`."""

    def __init__(self, genes: list[Gene], source: str = "injected", *, resource_id: str, digest: Optional[str] = None):
        self.genes = sorted(genes, key=lambda g: (g.chrom, g.start, g.end, g.symbol))
        self.source = source
        self.resource_id = resource_id
        self.digest = digest
        by_chrom: dict[str, list[tuple[int, int, Gene]]] = {}
        for gene in self.genes:
            by_chrom.setdefault(gene.chrom, []).append((gene.start, gene.end, gene))
        self._index = {chrom: IntervalIndex(items) for chrom, items in by_chrom.items()}
        self.by_symbol = {gene.symbol: gene for gene in self.genes}

    @classmethod
    def from_text(cls, text: str, source: str = "injected", *, resource_id: str) -> "GeneTable":
        """Read tab-separated rows: symbol, gene_id, chrom, start, end, strand, cds_start, cds_end, biotype, pathogenic_in_last_exon, exons (`a-b;c-d`).

        `resource_id` has no default (VER11-012): an id that starts with `synthetic` marks a fixture and passes the licence gate, any other id is checked.
        """
        genes: list[Gene] = []
        for line_no, raw in enumerate(text.split("\n"), 1):
            line = raw.rstrip("\r")
            if not line.strip() or line.startswith("#"):
                continue
            cells = line.split("\t")
            if len(cells) != 11:
                raise GeneTableError(f"line {line_no}: expected 11 tab-separated columns")
            symbol, gene_id, chrom_raw, start, end, strand, cds_s, cds_e, biotype, last_exon, exons_raw = cells
            chrom = normalise_contig(chrom_raw)
            if chrom is None or strand not in ("+", "-") or last_exon not in ("true", "false") or not symbol:
                raise GeneTableError(f"line {line_no}: contig, strand, last-exon flag or symbol is invalid")
            gs, ge = _int(start, line_no, "start"), _int(end, line_no, "end")
            cds = (None, None) if cds_s == "." or cds_e == "." else (_int(cds_s, line_no, "cds_start"), _int(cds_e, line_no, "cds_end"))
            exons = []
            for item in exons_raw.split(";"):
                a, _, b = item.partition("-")
                exons.append((_int(a, line_no, "exon start"), _int(b, line_no, "exon end")))
            if gs < 1 or ge < gs or not exons or any(e < s or s < gs or e > ge for s, e in exons) or exons != sorted(exons):
                raise GeneTableError(f"line {line_no}: coordinates or exons are inconsistent")
            genes.append(Gene(symbol, gene_id, chrom, gs, ge, strand, cds[0], cds[1], biotype, last_exon == "true", tuple(exons)))
        if len({g.symbol for g in genes}) != len(genes):
            raise GeneTableError("duplicate gene symbol")
        return cls(genes, source, resource_id=resource_id, digest=hashlib.sha256(text.encode("utf-8")).hexdigest())

    def overlapping(self, chrom: str, start: int, end: int) -> list[Gene]:
        """Genes whose span shares at least one base with the closed interval, sorted by (start, symbol)."""
        index = self._index.get(chrom)
        if index is None:
            return []
        return sorted(index.query(start, end), key=lambda g: (g.start, g.end, g.symbol))

    def containing_point(self, chrom: str, position: int) -> list[Gene]:
        """Genes whose span holds one base."""
        return self.overlapping(chrom, position, position)


def _coding_involved(gene: Gene, start: int, end: int) -> bool:
    """True when the interval overlaps at least one exon base inside the coding span."""
    if gene.cds_start is None or gene.cds_end is None:
        return False
    for ex_s, ex_e in gene.exons:
        lo, hi = max(ex_s, gene.cds_start), min(ex_e, gene.cds_end)
        if hi >= lo and overlap_len(lo, hi, start, end) > 0:
            return True
    return False


def gene_part(gene: Gene, start: int, end: int, svtype: str, mate_in_gene: bool = False) -> GenePart:
    """How the closed interval [start, end] of an event of type `svtype` meets `gene`.

    Copy-number types (DEL, DUP): `whole` when both gene ends are covered, `intragenic` when neither is, otherwise `5p` or `3p` by strand (the covered end is
    the transcript end that lies at the lower genomic coordinate on the plus strand). Other types (INV, INS, BND): `breakpoint_intragenic` when a breakpoint
    lies
    in the gene span, `whole` when the gene sits inside the interval with no breakpoint in it (no copy-number change is implied).
    """
    exons_hit = sum(1 for ex_s, ex_e in gene.exons if overlap_len(ex_s, ex_e, start, end) > 0)
    coding = _coding_involved(gene, start, end)
    if svtype in ("DEL", "DUP"):
        covers_left, covers_right = start <= gene.start, end >= gene.end
        if covers_left and covers_right:
            part = "whole"
        elif not covers_left and not covers_right:
            part = "intragenic"
        elif covers_left:
            part = "5p" if gene.strand == "+" else "3p"
        else:
            part = "3p" if gene.strand == "+" else "5p"
    else:
        points = [start] if svtype == "INS" else [start, end]
        inside = any(gene.start <= p <= gene.end for p in points) or mate_in_gene
        part = "breakpoint_intragenic" if inside else "whole"
    return GenePart(gene.symbol, part, exons_hit, len(gene.exons), coding, gene.protein_coding)
