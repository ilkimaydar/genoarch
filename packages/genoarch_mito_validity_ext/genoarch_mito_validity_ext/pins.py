"""Pinned tables for 4a and 4c with hashes and as-of states (backlog SB3-04), read from recorded text only.

The gnomAD v3.1 mtDNA table, the MITOMAP lists and the rCRS gene annotation arrive as text that a caller supplies (a fixture here); nothing is fetched. SB3
section 3 says the real file names and columns are UNVERIFIED, so the column names below are this package's own fixture layout and every reader takes a
`column_map` for the real names. Licence status follows SB3 section 3: gnomAD is class D until O3 is settled (ODbL on the terms page against MIT on the AWS
listing), MITOMAP is class B (CC BY 3.0, undated page), the rCRS annotation has an NCBI policy that is UNVERIFIED. Under SB3-D2 (DEFAULT_ASSUMED) the gnomAD
table is never used for criteria unless the settings say so; see `hook.py`.
"""

from __future__ import annotations

import hashlib
import re
from typing import Dict, List, Literal, Mapping, Optional, Sequence, Tuple

from genoarch_mito_validity import FrequencyTable, GeneSpan, mt_id
from genoarch_resources import Pin
from pydantic import field_validator

from ._base import SYNTHETIC_HEADER, Strict, check_date

TableName = Literal["gnomad_v3.1_mtdna", "mitomap", "rcrs_annotation"]
LICENCE: Dict[str, Tuple[str, str]] = {
    "gnomad_v3.1_mtdna": ("D", "class D until O3 is settled: the terms page says ODbL, the AWS listing says MIT (SB3 section 3, L02A-01)"),
    "mitomap": ("B", "CC BY 3.0 on an undated page (SB3 section 3, L02A-62); attribution required"),
    "rcrs_annotation": ("D", "NCBI policy UNVERIFIED (SB3 section 3)"),
}
MITOMAP_STATUSES = ("confirmed", "reported")  # the two words SB3 section 7 uses; any other word is refused (vocabulary UNVERIFIED)
RCRS_COUNTS = {"protein": 13, "tRNA": 22, "rRNA": 2}  # NCBI efetch of NC_012920.1 returned 13 CDS, 22 tRNA and 2 rRNA genes (SB3 section 3, read live)
_ID = re.compile(r"^MT-([0-9]{1,5})-([ACGT])-([ACGT])$")
_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
_RELEASE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,47}$")


class TableError(ValueError):
    """A pinned table that cannot be read. The message names the column or line number and the problem, never the text of a line."""


class PinnedTable(Strict):
    """Identity of one pinned table: what it is, which release, when released (None when unknown), how many rows, the SHA-256 and size of the exact text."""

    name: TableName
    release: str
    released_at: Optional[str]
    rows: int
    digest: str
    size: int
    licence_class: Literal["A", "B", "C", "D"]
    licence_status: str
    synthetic: bool

    @field_validator("release")
    @classmethod
    def _release(cls, value: str) -> str:
        if not _RELEASE.match(value):
            raise ValueError("release is a short label")
        return value

    @field_validator("released_at")
    @classmethod
    def _released(cls, value: Optional[str]) -> Optional[str]:
        return check_date(value, "released_at")

    @field_validator("digest")
    @classmethod
    def _digest(cls, value: str) -> str:
        if not re.match(r"^[0-9a-f]{64}$", value):
            raise ValueError("digest must be 64 lower-case hex characters")
        return value


def _read(text: str, wanted: Sequence[str], column_map: Optional[Mapping[str, str]]) -> Tuple[List[Dict[str, str]], bool]:
    """Rows of a tab-separated table as dictionaries keyed by the wanted names. A first line equal to the SYNTHETIC header marks a fixture and is skipped."""
    lines = [line.rstrip("\r") for line in text.split("\n") if line.strip() and not line.startswith("#")]
    synthetic = bool(lines) and lines[0].strip() == SYNTHETIC_HEADER
    if synthetic:
        lines = lines[1:]
    if not lines:
        raise TableError("the table has no header line")
    header = lines[0].split("\t")
    mapping = {name: (column_map or {}).get(name, name) for name in wanted}
    missing = sorted(name for name, source in mapping.items() if source not in header)
    if missing:
        raise TableError("column(s) not found: " + ", ".join(missing))
    rows: List[Dict[str, str]] = []
    for number, line in enumerate(lines[1:], start=2):
        cells = line.split("\t")
        if len(cells) != len(header):
            raise TableError(f"data line {number - 1} has {len(cells)} fields, the header has {len(header)}")
        by_name = dict(zip(header, cells))
        rows.append({name: by_name[source].strip() for name, source in mapping.items()})
    return rows, synthetic


def _pinned(name: TableName, text: str, rows: int, release: str, released_at: Optional[str], synthetic: bool) -> PinnedTable:
    raw = text.encode("utf-8")
    licence_class, status = LICENCE[name]
    return PinnedTable(
        name=name,
        release=release,
        released_at=released_at,
        rows=rows,
        digest=hashlib.sha256(raw).hexdigest(),
        size=len(raw),
        licence_class=licence_class,  # type: ignore[arg-type]
        licence_status=status,
        synthetic=synthetic,
    )


def _variant(cell: str, line_hint: int) -> str:
    match = _ID.match(cell)
    if not match:
        raise TableError(f"data line {line_hint}: the variant id is not MT-<pos>-<ref>-<alt>")
    try:
        return mt_id(int(match.group(1)), match.group(2), match.group(3))
    except ValueError:
        raise TableError(f"data line {line_hint}: the position is outside the rCRS") from None


def read_frequency_tsv(
    text: str, *, n: int, release: str, released_at: Optional[str] = None, complete: bool = False, column_map: Optional[Mapping[str, str]] = None
) -> Tuple[FrequencyTable, PinnedTable]:
    """Allele counts per `MT-<pos>-<ref>-<alt>` (columns `variant_id`, `ac`) as the `FrequencyTable` that `run_4a` reads, plus the pin.

    `n` is the number of genomes behind the table (SB3 section 4a: 56,434 for gnomAD v3.1); it is the caller's value and is not read from the text.
    `complete` says an id absent from the table was seen in no genome; it stays False unless the caller knows the table lists every observed variant.
    """
    rows, synthetic = _read(text, ("variant_id", "ac"), column_map)
    counts: Dict[str, int] = {}
    for index, row in enumerate(rows, start=1):
        vid = _variant(row["variant_id"], index)
        if vid in counts:
            raise TableError(f"data line {index}: the variant id repeats")
        if not row["ac"].isascii() or not row["ac"].isdigit():
            raise TableError(f"data line {index}: ac is not a whole number")
        counts[vid] = int(row["ac"])
    pinned = _pinned("gnomad_v3.1_mtdna", text, len(rows), release, released_at, synthetic)
    try:
        table = FrequencyTable(n=n, counts=counts, complete=complete, table_digest=pinned.digest, released=released_at)
    except ValueError:
        raise TableError("an allele count is above n, or n is below 1") from None
    return table, pinned


def read_haplogroup_markers_tsv(
    text: str, *, release: str, released_at: Optional[str] = None, column_map: Optional[Mapping[str, str]] = None
) -> Tuple[Dict[str, Tuple[str, ...]], PinnedTable]:
    """Marker variants per haplogroup (columns `haplogroup`, `variant_id`), the shape of `S4aInput.haplogroup_markers`, plus the pin (a MITOMAP list,
    SB3 section 3)."""
    rows, synthetic = _read(text, ("haplogroup", "variant_id"), column_map)
    markers: Dict[str, List[str]] = {}
    for index, row in enumerate(rows, start=1):
        if not _NAME.match(row["haplogroup"]):
            raise TableError(f"data line {index}: the haplogroup name is not a short name")
        vid = _variant(row["variant_id"], index)
        if vid in markers.setdefault(row["haplogroup"], []):
            raise TableError(f"data line {index}: the marker repeats")
        markers[row["haplogroup"]].append(vid)
    return {name: tuple(sorted(ids)) for name, ids in sorted(markers.items())}, _pinned("mitomap", text, len(rows), release, released_at, synthetic)


def read_mitomap_status_tsv(
    text: str, *, release: str, released_at: Optional[str] = None, column_map: Optional[Mapping[str, str]] = None
) -> Tuple[Dict[str, str], PinnedTable]:
    """MITOMAP status per mitochondrial gene (columns `gene`, `status`; `confirmed` or `reported`), plus the pin. Any other status word is refused."""
    rows, synthetic = _read(text, ("gene", "status"), column_map)
    statuses: Dict[str, str] = {}
    for index, row in enumerate(rows, start=1):
        if not _NAME.match(row["gene"]):
            raise TableError(f"data line {index}: the gene name is not a short name")
        if row["status"] not in MITOMAP_STATUSES:
            raise TableError(f"data line {index}: the status is not one of " + ", ".join(MITOMAP_STATUSES))
        if row["gene"] in statuses:
            raise TableError(f"data line {index}: the gene repeats")
        statuses[row["gene"]] = row["status"]
    return dict(sorted(statuses.items())), _pinned("mitomap", text, len(rows), release, released_at, synthetic)


def read_gene_annotation_tsv(
    text: str, *, release: str, released_at: Optional[str] = None, column_map: Optional[Mapping[str, str]] = None
) -> Tuple[Tuple[GeneSpan, ...], PinnedTable]:
    """The rCRS gene annotation (columns `name`, `start`, `end`, `kind`) as `GeneSpan` entries, plus the pin. Real coordinates are never invented here."""
    rows, synthetic = _read(text, ("name", "start", "end", "kind"), column_map)
    genes: List[GeneSpan] = []
    for index, row in enumerate(rows, start=1):
        if not (row["start"].isascii() and row["start"].isdigit() and row["end"].isascii() and row["end"].isdigit()):
            raise TableError(f"data line {index}: start and end are whole numbers")
        try:
            genes.append(GeneSpan(name=row["name"], start=int(row["start"]), end=int(row["end"]), kind=row["kind"]))  # type: ignore[arg-type]
        except ValueError:
            raise TableError(f"data line {index}: not a valid gene entry (name, position 1 to 16569, kind)") from None
    if len({g.name for g in genes}) != len(genes):
        raise TableError("a gene name repeats")
    return tuple(genes), _pinned("rcrs_annotation", text, len(rows), release, released_at, synthetic)


def check_rcrs_annotation(genes: Sequence[GeneSpan]) -> List[str]:
    """Problems with a gene annotation that is meant to be the rCRS one: the counts SB3 section 3 read (13 CDS, 22 tRNA, 2 rRNA) and a control region
    across the origin."""
    problems: List[str] = []
    for kind, expected in RCRS_COUNTS.items():
        found = sum(1 for g in genes if g.kind == kind)
        if found != expected:
            problems.append(f"{kind}: {found} found, {expected} expected")
    if not any(g.kind == "control" and g.start > g.end for g in genes):
        problems.append("no control region spans the origin (start above end)")
    return problems


def to_resource_pin(pinned: PinnedTable) -> Pin:
    """The `genoarch_resources.Pin` of the table: a relative path made of the table name and release, the SHA-256 and the size."""
    return Pin(path=f"{pinned.name}/{pinned.release}", sha256=pinned.digest, size=pinned.size)


def pin_asof(pinned: PinnedTable, as_of: Optional[str]) -> str:
    """`current` without an as-of date; `refused` when the release date is unknown or later than the date (SB3 section 6); else `exact`, or
    `observed` for MITOMAP."""
    if check_date(as_of, "as_of") is None:
        return "current"
    if pinned.released_at is None or pinned.released_at > as_of:  # type: ignore[operator]
        return "refused"
    return "observed" if pinned.name == "mitomap" else "exact"


class MitomapBeside(Strict):
    """A mitochondrial gene with its MITOMAP status and its GenCC state side by side. No equivalence between the two is claimed (SB3 section 7)."""

    gene: str
    mitomap_status: Literal["confirmed", "reported", "not_in_table"]
    gencc_state: Optional[str]
    note: str


def mitomap_beside(genes: Sequence[str], statuses: Mapping[str, str], gencc_states: Optional[Mapping[str, str]] = None) -> Tuple[MitomapBeside, ...]:
    """One entry per gene name, in the order given. A gene absent from MITOMAP says nothing either way, and neither does a missing GenCC row (SB3 section 7)."""
    out: List[MitomapBeside] = []
    for gene in genes:
        status = statuses.get(gene, "not_in_table")
        out.append(
            MitomapBeside(
                gene=gene,
                mitomap_status=status,  # type: ignore[arg-type]
                gencc_state=(gencc_states or {}).get(gene),
                note="The two sources are shown side by side; no equivalence is claimed, and a missing row in either one is not a statement about the gene.",
            )
        )
    return tuple(out)
