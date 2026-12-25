"""Gene models and overlap (S20 §4.2; backlog S20-06): a MANE-like table read from a fixture, parts, exon hits, an NMD reading and gene counts.

LICENCE flag: the terms and build path of MANE are UNVERIFIED (S20 §3), so the table is read from a SYNTHETIC fixture only and the real resource id `mane_genes`
stays closed in `genoarch_svcnv.licence_gate` (its policy row names no decision). The assumed default is OD-031 option A (a source whose terms nobody
read is class D:
request-scoped, never persisted); the bundle says so in `licence` and in `default_assumed`.

What this module adds to `genoarch_svcnv.GeneTable`: a reader for a table that carries a transcript set (only `mane_select` rows are loaded, one per
gene), an empty-table
refusal (VER11-006: an empty table made every event VUS with no abstention in the base build), `protein_coding_count`, `section3_points`, `nmd_effect` and
`overlap_report`. The NMD reading is the LAST-EXON rule of S20's reference script (`partial_3prime_code`: a loss that touches only the last exon is
the 2D-2 or 2D-3
case): the spec states no other NMD rule, and the 50-nucleotide boundary rule is not in S20 or S04, so it is NOT applied (UNVERIFIED). The reading
frame is not assessed.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Optional

from genoarch_svcnv import GeneTable, GeneTableError, gene_part
from genoarch_svcnv.constants import SECTION3_POINTS, SECTION3_THRESHOLDS
from genoarch_svcnv.genes import Gene
from genoarch_svcnv.intervals import overlap_len

from .constants import SYNTHETIC_NOTICE
from .decisions import DEFAULT_SETTINGS, DecisionSettings
from .licence import require_licence

COLUMNS = (
    "symbol",
    "gene_id",
    "transcript_id",
    "transcript_set",
    "chrom",
    "start",
    "end",
    "strand",
    "cds_start",
    "cds_end",
    "biotype",
    "pathogenic_in_last_exon",
    "exons",
)
SELECT = "mane_select"  # PICK (UNVERIFIED): the value of `transcript_set` that marks the one transcript kept per gene
NMD_STATUSES = ("not_applicable", "gene_removed", "no_exon_hit", "last_exon_only", "other_exons_hit")  # PICK names (UNVERIFIED)
NMD_BASIS = "last-exon reading of the S20 reference script; the 50-nucleotide boundary rule is not stated in S20 or S04 (UNVERIFIED) and is not applied"


@dataclass(frozen=True)
class GeneModelBundle:
    """A loaded gene table with what was kept and skipped. `licence` says what is known about the source's terms."""

    table: GeneTable
    transcripts: dict[str, str]
    n_rows: int
    skipped_non_select: int
    digest: str
    resource_id: str
    licence: dict[str, Any]
    default_assumed: tuple[dict[str, Any], ...]


def read_gene_models(
    text: str,
    *,
    resource_id: str,
    decisions: Optional[Mapping[str, str]] = None,
    settings: DecisionSettings = DEFAULT_SETTINGS,
) -> GeneModelBundle:
    """Read a MANE-like fixture (13 tab-separated columns, see `COLUMNS`; a first line equal to the SYNTHETIC notice and `#` lines are skipped).

    The resource must pass `require_licence` (a fixture id starts with `synthetic`); only rows whose `transcript_set` is `mane_select` are kept.
    Raises `LicenceDenied`,
    or `GeneTableError` for a malformed or empty table (the message names a line number, never a line's text).
    """
    require_licence(resource_id, decisions, settings)
    kept: list[str] = []
    transcripts: dict[str, str] = {}
    n_rows = skipped = 0
    for line_no, raw in enumerate(text.split("\n"), 1):
        line = raw.rstrip("\r")
        if not line.strip() or line.startswith("#") or (line_no == 1 and line == SYNTHETIC_NOTICE):
            continue
        cells = line.split("\t")
        if len(cells) != len(COLUMNS):
            raise GeneTableError(f"line {line_no}: expected {len(COLUMNS)} tab-separated columns")
        n_rows += 1
        row = dict(zip(COLUMNS, cells))
        if row["transcript_set"] != SELECT:
            skipped += 1
            continue
        if not row["transcript_id"]:
            raise GeneTableError(f"line {line_no}: a kept row needs a transcript id")
        transcripts[row["symbol"]] = row["transcript_id"]
        kept.append("\t".join(row[c] for c in COLUMNS if c not in ("transcript_id", "transcript_set")))
    if not kept:
        raise GeneTableError("a gene table with at least one kept gene is needed")
    table = GeneTable.from_text("\n".join(kept), source="MANE-like fixture (terms UNVERIFIED)", resource_id=resource_id)
    licence = {"class": "D", "terms": "UNVERIFIED", "persist": False, "note": "primary terms unread (S20 §3, OD-031 option A): request-scoped, never persisted"}
    return GeneModelBundle(
        table,
        transcripts,
        n_rows,
        skipped,
        hashlib.sha256(text.encode("utf-8")).hexdigest(),
        resource_id,
        licence,
        tuple(settings.stamp("OD-031")),
    )


def protein_coding_count(table: GeneTable, chrom: str, start: int, end: int) -> int:
    """Protein-coding genes that share at least one base with the closed interval (S20 §4.2 `k`)."""
    return sum(1 for gene in table.overlapping(chrom, start, end) if gene.protein_coding)


def section3_points(kind: str, n_genes: int) -> int:
    """Section 3 points in hundredths for `n_genes` protein-coding genes (S20 §4.3: loss 0.45 from 25 and 0.90 from 35; gain from 35 and 50)."""
    if kind not in SECTION3_THRESHOLDS:
        raise ValueError("kind is loss or gain")
    low, high = SECTION3_THRESHOLDS[kind]
    return SECTION3_POINTS[1] if n_genes >= high else SECTION3_POINTS[0] if n_genes >= low else 0


def nmd_effect(gene: Gene, start: int, end: int, svtype: str) -> dict[str, Any]:
    """A reading of a deletion against one transcript: the last-exon rule only (see the module docstring). Never a prediction of the protein."""
    base: dict[str, Any] = {"rule": "last_exon", "basis": NMD_BASIS, "reading_frame": "not_assessed"}
    if svtype != "DEL" or not gene.protein_coding or gene.cds_start is None:
        return {**base, "status": "not_applicable", "reading": None}
    if start <= gene.start and end >= gene.end:
        return {**base, "status": "gene_removed", "reading": None}
    hits = [i for i, (ex_s, ex_e) in enumerate(gene.exons) if overlap_len(ex_s, ex_e, start, end) > 0]
    if not hits:
        return {**base, "status": "no_exon_hit", "reading": None}
    last = len(gene.exons) - 1 if gene.strand == "+" else 0
    if hits == [last]:
        return {**base, "status": "last_exon_only", "reading": "escape_candidate"}
    return {**base, "status": "other_exons_hit", "reading": "nmd_candidate"}


def overlap_report(table: GeneTable, chrom: str, start: int, end: int, svtype: str) -> dict[str, Any]:
    """Genes under one closed interval: part, exon hits, coding involvement, the NMD reading, the protein-coding count and the Section 3 points."""
    rows = []
    for gene in table.overlapping(chrom, start, end):
        part = gene_part(gene, start, end, svtype)
        rows.append(
            {
                "symbol": part.symbol,
                "part": part.part,
                "exons_hit": part.exons_hit,
                "n_exons": part.n_exons,
                "coding_involved": part.coding_involved,
                "protein_coding": part.protein_coding,
                "nmd": nmd_effect(gene, start, end, svtype),
            }
        )
    k = sum(1 for row in rows if row["protein_coding"])
    kind = "loss" if svtype == "DEL" else "gain" if svtype == "DUP" else None
    return {"genes": rows, "protein_coding_count": k, "section3_points": section3_points(kind, k) if kind else None}


TEXTS = {"nmd_basis": NMD_BASIS}
