"""SB1 sub-step 2c, task SB1-11: the pinned exon table, the assessed-interval builder and the published BED.

What is built (decisions D169 = SB1-D4 and D175 = SB1-D10 apply, D174 = SB1-D9 names the release split; every output here is labelled
`DEFAULT_ASSUMED:D169`, `DEFAULT_ASSUMED:D175` or `DEFAULT_ASSUMED:D174` where it follows one):

* `pin_exon_table`: a SYNTHETIC exon table read through a `genoarch_resources` register pin (sha256 and size re-checked), GRCh38 only (D169), the transcript
  basis filtered by the optional `mane_status` column (D175: MANE Select, Plus Clinical optional), the pin recorded as the report's
  `exon_table_pin {resource, release, sha256}` (SB1 section 2c). A table on another build gives EXON_TABLE_UNAVAILABLE, never a lifted table.
* `assessed_intervals`: coding bases plus `flank_bp` on each intron-facing coding edge, clamped at neighbouring exons, UTR-only exons skipped and counted
  (SB1 section 4, 2c). The interval of an exon is the interval of the IMP22 coverage lens (imported, not copied).
* `published_bed`: one row per assessed exon named `transcript|rank`, the file a user runs a depth tool on (`mosdepth --by`), so that the coordinates of
  a returned thresholds table are checked against ours instead of trusted (SB1 section 4, 2b).
* `lens_from_named_counts`: the step that makes the builder checkable: a REGION_THRESHOLDS source with named rows becomes exon and gene states (SB1 section 4:
  "positional kinds become states when the exon table lands"). A row whose coordinates differ from our interval is not used (REGION_COORD_MISMATCH).

LICENCE: the terms of the real MANE table are UNVERIFIED (SB1 section 3). This release reads a synthetic fixture only; a table that is not synthetic cannot be
published as a BED without a recorded licence read (`licence_record`), which this package never creates.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from genoarch_resources import Register
from genoarch_variants import ExonTable, PinError, load_pinned_asset, make_abstention
from genoarch_variants.coverage import assessed_region
from genoarch_variants.intervals import length

from ._common import IngestError, has_marker, norm_contig
from .assumptions import DEFAULTS, SYNTHETIC_NOTICE, Assumptions, label
from .ingest import SeenMap

MANE_STATUS_COLUMN = "mane_status"  # optional tenth column; its name is this package's (UNVERIFIED), the SYNTHETIC example table has nine columns
PINNED_LABELS = {"builds": label("D169"), "basis": label("D175"), "release_split": label("D174")}


@dataclass(frozen=True)
class AssessedExon:
    """The assessed interval of one exon (0-based, end-exclusive). Coordinates stay on the device."""

    transcript: str
    gene: str
    rank: int
    contig: str
    lo: int
    hi: int

    @property
    def exon_id(self) -> str:
        return f"{self.transcript}|{self.rank}"


@dataclass(frozen=True)
class PinnedExonTable:
    table: ExonTable
    resource: str
    release: str
    sha256: str
    build: str
    synthetic: bool
    licence_status: str = "UNVERIFIED"
    dropped_by_basis: int = 0

    def pin(self) -> dict[str, str]:
        """The report's `exon_table_pin` (SB1 section 2c): resource, release and sha256."""
        return {"release": self.release, "resource": self.resource, "sha256": self.sha256}


@dataclass
class PinResult:
    pinned: Optional[PinnedExonTable]
    abstentions: list[dict[str, Any]] = field(default_factory=list)
    degraded: Optional[str] = None
    labels: dict[str, str] = field(default_factory=lambda: dict(PINNED_LABELS))


def _filter_basis(text: str, allowed: Sequence[str]) -> tuple[str, int]:
    """Drop the rows of a transcript whose `mane_status` is not allowed (D175). Without the column every row is kept (the basis is then unknown)."""
    lines = text.splitlines()
    header = next((ln.split("\t") for ln in lines if ln.startswith("transcript\t")), None)
    if header is None or MANE_STATUS_COLUMN not in header:
        return text, 0
    col = header.index(MANE_STATUS_COLUMN)
    kept, dropped = [], 0
    for ln in lines:
        cells = ln.split("\t")
        if ln.startswith("#") or ln.startswith("SYNTHETIC") or not ln.strip() or cells[0] == "transcript" or len(cells) <= col:
            kept.append(ln)
        elif cells[col] in allowed:
            kept.append(ln)
        else:
            dropped += 1
    return "\n".join(kept) + "\n", dropped


def _pin_labels(settings: Assumptions) -> dict[str, str]:
    """The DEFAULT_ASSUMED labels of the pin, only for the settings still at their default (a changed setting is a decision, not an assumption)."""
    have = settings.labels()
    return {
        key: have[name] for key, name in (("builds", "exon_table_builds"), ("basis", "transcript_basis"), ("release_split", "release_split")) if name in have
    }


def pin_exon_table(register: Register, resource_id: str, directory: Path, filename: str, *, settings: Assumptions = DEFAULTS) -> PinResult:
    """Read a pinned SYNTHETIC exon table. Any pin failure, a build outside `settings.exon_table_builds`, or a non-synthetic table gives an abstention."""
    try:
        asset = load_pinned_asset(register, resource_id, directory, filename)
    except PinError as exc:
        return PinResult(None, [make_abstention("EXON_TABLE_UNAVAILABLE").model_dump(mode="json")], degraded=exc.code, labels=_pin_labels(settings))
    build = asset.genome_build or "UNKNOWN"
    if build not in settings.exon_table_builds:
        return PinResult(
            None, [make_abstention("EXON_TABLE_UNAVAILABLE").model_dump(mode="json")], degraded=f"BUILD_{build}_NOT_PINNED", labels=_pin_labels(settings)
        )
    if not has_marker(asset.text):
        raise IngestError("NOT_MARKED_SYNTHETIC", "this release reads a synthetic exon table only")
    text, dropped = _filter_basis(asset.text, settings.transcript_basis)
    return PinResult(
        PinnedExonTable(ExonTable.from_text(text), asset.resource_id, asset.version, asset.sha256, build, True, dropped_by_basis=dropped),
        labels=_pin_labels(settings),
    )


def assessed_intervals(table: ExonTable, *, flank_bp: int = 2) -> tuple[list[AssessedExon], dict[str, int]]:
    """The assessed interval of every coding exon of every transcript, ordered by transcript then rank, and the count of UTR-only exons skipped per gene."""
    out: list[AssessedExon] = []
    skipped: dict[str, int] = {}
    for gene in table.genes():
        exons = table.exons_of(gene)
        for exon in exons:
            region = assessed_region(exon, exons, flank_bp)
            if not region:
                skipped[gene] = skipped.get(gene, 0) + 1
                continue
            out.append(AssessedExon(exon.transcript, gene, exon.rank, exon.contig, region[0][0], region[-1][1]))
    return sorted(out, key=lambda e: (e.transcript, e.rank)), skipped


def published_bed(pinned: PinnedExonTable, *, flank_bp: int = 2, licence_record: Optional[str] = None) -> str:
    """The BED (0-based, end-exclusive; rows named `transcript|rank`). A synthetic table starts with the synthetic line; a real one needs `licence_record`."""
    if not pinned.synthetic and not licence_record:
        raise IngestError("LICENCE_NOT_READ", "a table that is not synthetic is published only after a recorded licence read")
    exons, _ = assessed_intervals(pinned.table, flank_bp=flank_bp)
    rows = [f"{e.contig}\t{e.lo}\t{e.hi}\t{e.exon_id}" for e in exons]
    return "\n".join(([SYNTHETIC_NOTICE] if pinned.synthetic else []) + rows) + "\n"


def check_named_counts(seen: SeenMap, exons: Sequence[AssessedExon]) -> tuple[set[str], list[str]]:
    """Coordinates are checked, not trusted: a named row must match our interval exactly. Returns (flags, ids of the rows that did not match)."""
    ours = {e.exon_id: (norm_contig(e.contig), e.lo, e.hi) for e in exons}
    bad = sorted(name for name, (contig, start, end, _count) in seen.named_counts.items() if ours.get(name) != (contig, start, end))
    return ({"REGION_COORD_MISMATCH"} if bad else set()), bad


def _gene_state(states: Sequence[str], callable_total: int, unknown_total: int) -> str:
    """SB1 section 4, 2c: adequate only if every exon is FULL; not assessed if every exon is NONE; unknown if nothing is callable and something is unknown."""
    if states and all(s == "FULL" for s in states):
        return "assessed_adequately"
    if states and all(s == "NONE" for s in states):
        return "not_assessed"
    if callable_total == 0 and unknown_total > 0:
        return "coverage_unknown"
    return "assessed_with_gaps"


def lens_from_named_counts(
    pinned: PinnedExonTable, seen: SeenMap, genes: Sequence[str], *, min_fraction: float = 1.0, flank_bp: int = 2
) -> list[dict[str, Any]]:
    """Exon and gene lenses of a REGION_THRESHOLDS source whose rows are named `transcript|rank` (SB1 section 4, 2b and 2c).

    An exon with no matching row is UNKNOWN (a missing row is no evidence); a row with other coordinates than ours is not used and sets
    REGION_COORD_MISMATCH. Unknown is never turned into zero: the callable fraction of a gene with nothing known is null.
    """
    exons, skipped = assessed_intervals(pinned.table, flank_bp=flank_bp)
    mismatch_flags, bad = check_named_counts(seen, exons)
    lenses: list[dict[str, Any]] = []
    for gene in genes:
        mine = [e for e in exons if e.gene == gene]
        if not mine:
            continue
        rows, c_total, u_total, a_total = [], 0, 0, 0
        for e in mine:
            size = length([(e.lo, e.hi)])
            row = seen.named_counts.get(e.exon_id)
            usable = row is not None and e.exon_id not in bad
            callable_len = row[3] if usable and row else 0
            unknown_len = 0 if usable else size
            state = "FULL" if usable and callable_len / size >= min_fraction else "NONE" if usable and callable_len == 0 else "PARTIAL" if usable else "UNKNOWN"
            rows.append({"callable_fraction": round(callable_len / size, 4), "rank": e.rank, "state": state, "unknown_fraction": round(unknown_len / size, 4)})
            c_total, u_total, a_total = c_total + callable_len, u_total + unknown_len, a_total + size
        state = _gene_state([r["state"] for r in rows], c_total, u_total)
        flags = set(mismatch_flags) if any(e.exon_id in bad for e in mine) else set()
        if skipped.get(gene):
            flags.add("NONCODING_EXONS_SKIPPED")
        unknown_gene = state == "coverage_unknown"
        lenses.append(
            {
                "assurance": "none" if unknown_gene else seen.assurance,
                "callable_fraction": None if unknown_gene else round(c_total / a_total, 4),
                "exons": rows,
                "flags": sorted(flags),
                "gene": gene,
                "source_kinds": [seen.kind],
                "state": state,
                "test_id": seen.test_id,
                "transcript": mine[0].transcript,
                "unknown_fraction": round(u_total / a_total, 4),
            }
        )
    return lenses


def table_for_build(
    tables: Mapping[str, PinnedExonTable], build: str, *, settings: Assumptions = DEFAULTS
) -> tuple[Optional[PinnedExonTable], list[dict[str, Any]]]:
    """D169: the pinned table for a build, or EXON_TABLE_UNAVAILABLE. A build outside `settings.exon_table_builds` never gets a table, even a pinned one."""
    if build in settings.exon_table_builds and build in tables:
        return tables[build], []
    return None, [make_abstention("EXON_TABLE_UNAVAILABLE").model_dump(mode="json")]


__all__ = [
    "PINNED_LABELS",
    "AssessedExon",
    "PinResult",
    "PinnedExonTable",
    "assessed_intervals",
    "check_named_counts",
    "lens_from_named_counts",
    "pin_exon_table",
    "published_bed",
    "table_for_build",
]
