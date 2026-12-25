"""Dated, hashed snapshots and the as-of index (S20 §6; backlog S20-07, the offline core of the T4 snapshotter). OWNER+LICENCE decision D-S20-1, with O3.

The spec's T4 job downloads ClinGen (both builds), STRchive tags and a thinned gnomAD-SV track and stores a dated, hashed snapshot weekly (S20 §6, "my
pick"). This
module holds what can be tested offline: fetching is injected (the caller hands in the bytes), so no URL is ever opened here. It builds
`SnapshotRecord`s (series, date,
SHA-256 of the exact bytes, row count, storage mode), an append-only `SnapshotIndex` with the as-of rule (the newest snapshot not later than D; before
the first one
the resolver refuses, `genoarch_svcnv.AsOfRefused`), a weekly-due check, a dosage diff between two snapshots, and the thinned gnomAD-SV track.

Defaults (`decisions.DEFAULT_SETTINGS`, label DEFAULT_ASSUMED): D-S20-1 `digest_only` (DEC01 pack OD-031 option A and OD-018 option A with C: a source
whose terms nobody read
is class D, request-scoped, never persisted, so only the digest and the metadata are stored for class C and D sources; a class B source such as
STRchive keeps its body)
and O3 `none` (no thinned track is redistributed, so `thin_gnomad_sv_sites` returns no text). Another value changes the output (tests show both).
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from typing import Any, Optional

from genoarch_interop import normalise_contig
from genoarch_schema import sha256_hex
from genoarch_svcnv import AsOfRefused, SnapshotRef, load_dosage_snapshot, resolve_snapshot
from genoarch_svcnv.constants import RESOURCE_POLICY

from .constants import SNAPSHOT_INTERVAL_DAYS, SYNTHETIC_NOTICE
from .decisions import DEFAULT_SETTINGS, DecisionSettings

BUILDS = ("GRCh38", "GRCh37")  # S20 §2
KINDS = {  # resource id (a key of the svcnv policy table) -> the kinds of file it holds
    "clingen_dosage": ("gene_curation", "region_curation"),
    "strchive": ("str_loci",),
    "gnomad_sv": ("sv_sites_thin",),
}
# What the T4 job would fetch, as read in S20 §3. The strings are spec text, not addresses this package opens. The GRCh37 names follow the GRCh38
# pattern and are UNVERIFIED.
SOURCE_PLAN = (
    {
        "resource_id": "clingen_dosage",
        "kind": "gene_curation",
        "build": "GRCh38",
        "locator": "ClinGen_gene_curation_list_GRCh38.tsv on the ClinGen file server",
        "as_read": True,
    },
    {
        "resource_id": "clingen_dosage",
        "kind": "region_curation",
        "build": "GRCh38",
        "locator": "ClinGen_region_curation_list_GRCh38.tsv on the ClinGen file server",
        "as_read": True,
    },
    {"resource_id": "clingen_dosage", "kind": "gene_curation", "build": "GRCh37", "locator": "the GRCh37 gene list (file name UNVERIFIED)", "as_read": False},
    {
        "resource_id": "clingen_dosage",
        "kind": "region_curation",
        "build": "GRCh37",
        "locator": "the GRCh37 region list (file name UNVERIFIED)",
        "as_read": False,
    },
    {"resource_id": "strchive", "kind": "str_loci", "build": None, "locator": "dashnowlab/STRchive, data/STRchive-loci.json at a pinned tag", "as_read": True},
    {
        "resource_id": "gnomad_sv",
        "kind": "sv_sites_thin",
        "build": None,
        "locator": "the gnomAD v4.1 genome SV sites file, streamed (size UNVERIFIED)",
        "as_read": True,
    },
)


class SnapshotError(ValueError):
    """A snapshot cannot be taken or added; the message names the rule, never the data."""


@dataclass(frozen=True)
class SnapshotRecord:
    """One stored snapshot. `sha256` is the bare hex digest of the exact bytes; `storage` is `digest_only` or `body_kept`."""

    resource_id: str
    kind: str
    build: Optional[str]
    version_label: str
    taken_on: str
    sha256: str
    size_bytes: int
    row_count: int
    storage: str
    licence_class: str

    def series(self) -> tuple[str, str, Optional[str]]:
        """The series this record belongs to: resource, kind and build."""
        return (self.resource_id, self.kind, self.build)

    def to_dict(self) -> dict[str, Any]:
        """The record as plain JSON values."""
        return {
            "resource_id": self.resource_id,
            "kind": self.kind,
            "build": self.build,
            "version_label": self.version_label,
            "taken_on": self.taken_on,
            "sha256": self.sha256,
            "size_bytes": self.size_bytes,
            "row_count": self.row_count,
            "storage": self.storage,
            "licence_class": self.licence_class,
        }


def _iso(day: str, what: str) -> date:
    try:
        return date.fromisoformat(day)
    except ValueError:
        raise SnapshotError(f"{what} is not an ISO date") from None


def count_rows(kind: str, body: bytes) -> int:
    """Data rows in a snapshot body: table and VCF-like kinds count lines that are not blank, not `#` comments and not the SYNTHETIC notice; `str_loci`
    counts the list of loci."""
    text = body.decode("utf-8")
    if kind == "str_loci":
        data = json.loads(text)
        loci = data.get("loci") if isinstance(data, dict) else data
        if not isinstance(loci, list):
            raise SnapshotError("a STR locus file holds a list of loci")
        return len(loci)
    return sum(1 for line in text.split("\n") if line.strip() and not line.startswith("#") and line.rstrip("\r") != SYNTHETIC_NOTICE)


def take_snapshot(
    resource_id: str,
    kind: str,
    body: bytes,
    *,
    taken_on: str,
    build: Optional[str] = None,
    version_label: Optional[str] = None,
    settings: DecisionSettings = DEFAULT_SETTINGS,
) -> tuple[SnapshotRecord, Optional[bytes]]:
    """Describe one fetched file: its digest, size, rows and how it is kept. Returns the record and the body to keep (None when only the digest is stored).

    `version_label` defaults to `snapshot-<taken_on>` because ClinGen files carry no version (S20 §6); a STRchive snapshot passes its tag. Class C
    and D sources (ClinGen,
    gnomAD-SV) are `digest_only` under the default D-S20-1 setting and `body_kept` under the other value; a class B source always keeps its body.
    """
    if resource_id not in KINDS or kind not in KINDS[resource_id]:
        raise SnapshotError("unknown resource or kind")
    if resource_id == "clingen_dosage" and build not in BUILDS:
        raise SnapshotError("a ClinGen snapshot needs a build, GRCh38 or GRCh37")
    _iso(taken_on, "taken_on")
    licence_class = RESOURCE_POLICY[resource_id][0]
    keep = licence_class == "B" or settings.snapshot_storage == "body_kept"
    record = SnapshotRecord(
        resource_id,
        kind,
        build,
        version_label or f"snapshot-{taken_on}",
        taken_on,
        sha256_hex_bytes(body),
        len(body),
        count_rows(kind, body),
        "body_kept" if keep else "digest_only",
        licence_class,
    )
    return record, (body if keep else None)


def sha256_hex_bytes(body: bytes) -> str:
    """Bare hex SHA-256 of bytes (the form `genoarch_schema` and `genoarch_prov` write)."""
    return hashlib.sha256(body).hexdigest()


class SnapshotIndex:
    """An append-only list of snapshot records with bodies for the records that keep one. `append` returns a new index; nothing is edited in place."""

    def __init__(self, records: Iterable[SnapshotRecord] = (), bodies: Optional[Mapping[tuple[Any, ...], bytes]] = None) -> None:
        self._records = tuple(sorted(records, key=lambda r: (r.resource_id, r.kind, r.build or "", r.taken_on, r.version_label)))
        self._bodies = dict(bodies or {})

    @property
    def records(self) -> tuple[SnapshotRecord, ...]:
        """Every record, sorted by series and date."""
        return self._records

    def series(self, resource_id: str, kind: str, build: Optional[str]) -> list[SnapshotRecord]:
        """The records of one series, oldest first."""
        return [r for r in self._records if r.series() == (resource_id, kind, build)]

    def append(self, record: SnapshotRecord, body: Optional[bytes] = None) -> "SnapshotIndex":
        """A new index with `record` added. A date may not go back or repeat within a series; a record that keeps its body needs bytes with the
        recorded digest."""
        existing = self.series(*record.series())
        if existing and record.taken_on <= existing[-1].taken_on:
            raise SnapshotError("a snapshot is dated after the series' last one")
        if (record.storage == "body_kept") != (body is not None):
            raise SnapshotError("a body is given exactly when the record keeps it")
        if body is not None and sha256_hex_bytes(body) != record.sha256:
            raise SnapshotError("the body does not match the recorded digest")
        bodies = dict(self._bodies)
        if body is not None:
            bodies[(*record.series(), record.taken_on)] = body
        return SnapshotIndex((*self._records, record), bodies)

    def resolve(self, resource_id: str, kind: str, build: Optional[str], as_of: str) -> SnapshotRecord:
        """The newest snapshot of the series taken on or before `as_of`. Raises `AsOfRefused` before the first one (S20 §6: filtering rows by date
        would hide later changes)."""
        _iso(as_of, "as_of")
        series = self.series(resource_id, kind, build)
        refs = [SnapshotRef(r.version_label, r.taken_on, r.sha256) for r in series]
        chosen = resolve_snapshot(refs, as_of)
        return next(r for r in series if (r.version_label, r.taken_on) == (chosen.version, chosen.released))

    def body_of(self, record: SnapshotRecord) -> Optional[bytes]:
        """The stored bytes of a record, or None when only the digest is kept."""
        return self._bodies.get((*record.series(), record.taken_on))

    def digest(self) -> str:
        """SHA-256 of the canonical JSON of every record: changing, removing or adding a record changes it."""
        return sha256_hex([r.to_dict() for r in self._records])

    def verify_body(self, record: SnapshotRecord, body: bytes) -> bool:
        """True when supplied bytes (for example a user's own copy) match the digest of the record."""
        return sha256_hex_bytes(body) == record.sha256

    def manifest(self, settings: DecisionSettings = DEFAULT_SETTINGS) -> dict[str, Any]:
        """The index as a JSON manifest: records, the index digest and the label rows of the storage decision (D-S20-1) the records were taken under."""
        return {"records": [r.to_dict() for r in self._records], "index_digest": self.digest(), "default_assumed": settings.stamp("D-S20-1")}


def due(index: SnapshotIndex, resource_id: str, kind: str, build: Optional[str], today: str) -> bool:
    """True when the series has no snapshot or its last one is at least `SNAPSHOT_INTERVAL_DAYS` old (S20 §6: weekly, a pick)."""
    series = index.series(resource_id, kind, build)
    if not series:
        return True
    return (_iso(today, "today") - _iso(series[-1].taken_on, "taken_on")).days >= SNAPSHOT_INTERVAL_DAYS


def dosage_changes(old_text: str, new_text: str, *, synthetic: bool) -> list[dict[str, Any]]:
    """Genes whose haploinsufficiency or triplosensitivity score, or evaluation date, differ between two gene tables (S20 §6: a date filter on
    rows would hide such changes).

    `synthetic` has no default on purpose (VER11-012: a default of True labelled real-layout data as a fixture). A gene in one table only is
    listed as added or removed.
    """
    old = load_dosage_snapshot(old_text, version="old", released="1970-01-01", synthetic=synthetic).genes
    new = load_dosage_snapshot(new_text, version="new", released="1970-01-01", synthetic=synthetic).genes
    out = []
    for symbol in sorted(set(old) | set(new)):
        a, b = old.get(symbol), new.get(symbol)
        if a is None or b is None:
            out.append({"gene": symbol, "change": "added" if a is None else "removed"})
        elif (a.hi, a.ts, a.date_last_evaluated) != (b.hi, b.ts, b.date_last_evaluated):
            out.append(
                {
                    "gene": symbol,
                    "change": "changed",
                    "hi": [a.hi, b.hi],
                    "ts": [a.ts, b.ts],
                    "date_last_evaluated": [a.date_last_evaluated, b.date_last_evaluated],
                }
            )
    return out


@dataclass(frozen=True)
class ThinResult:
    """The thinned gnomAD-SV track: five columns per record (chrom, start, end, type, af) for `genoarch_svcnv.ReplayFrequencySource.from_text`, or None."""

    text: Optional[str]
    n_in: int
    n_out: int
    n_dropped: int
    reason: Optional[str]
    default_assumed: tuple[dict[str, Any], ...] = ()


def thin_gnomad_sv_sites(vcf_text: str, *, settings: DecisionSettings = DEFAULT_SETTINGS) -> ThinResult:
    """Reduce a gnomAD-SV-like sites file to the five columns a frequency lookup needs. Under the default O3 setting no track is produced (nothing
    derived is stored or redistributed).

    Reads `SVTYPE`, `END` and `AF` from INFO of a SYNTHETIC fixture; that real gnomAD-SV files use these names is UNVERIFIED. A record without all
    three, with an unknown contig
    or with a frequency outside 0 to 1 is dropped and counted. `thinned` means fewer columns, not fewer records: the thinning rule of the spec is
    not stated (UNVERIFIED).
    """
    rows: list[str] = []
    n_in = dropped = 0
    for raw in vcf_text.split("\n"):
        line = raw.rstrip("\r")
        if not line.strip() or line.startswith("#") or line == SYNTHETIC_NOTICE:
            continue
        n_in += 1
        cells = line.split("\t")
        chrom = normalise_contig(cells[0]) if len(cells) >= 8 else None
        info = dict(item.partition("=")[::2] for item in cells[7].split(";")) if len(cells) >= 8 else {}
        try:
            start, end, freq = int(cells[1]), int(info["END"]), float(info["AF"])
            svtype = info["SVTYPE"].upper()
        except (KeyError, ValueError, IndexError):
            chrom = None
        if chrom is None or end < start or not 0 <= freq <= 1:
            dropped += 1
            continue
        rows.append(f"{chrom}\t{start}\t{end}\t{svtype}\t{freq:.4f}")
    if settings.redistribution != "thinned_track":
        return ThinResult(None, n_in, 0, dropped, "O3 default: no derived track is stored or redistributed", tuple(settings.stamp("O3")))
    return ThinResult(
        "#thinned track: chrom, start, end, type, af\n" + "\n".join(sorted(rows)) + "\n", n_in, len(rows), dropped, None, tuple(settings.stamp("O3"))
    )


def plan(settings: DecisionSettings = DEFAULT_SETTINGS) -> dict[str, Any]:
    """What the owner's T4 job would fetch, with the storage mode each source gets under `settings` and the label rows. Opens no address."""
    rows = []
    for item in SOURCE_PLAN:
        licence_class = RESOURCE_POLICY[item["resource_id"]][0]
        storage = "body_kept" if licence_class == "B" or settings.snapshot_storage == "body_kept" else "digest_only"
        rows.append({**item, "licence_class": licence_class, "storage": storage})
    return {"interval_days": SNAPSHOT_INTERVAL_DAYS, "sources": rows, "default_assumed": settings.stamp("D-S20-1", "O3")}


__all__ = [
    "AsOfRefused",
    "SnapshotError",
    "SnapshotIndex",
    "SnapshotRecord",
    "ThinResult",
    "count_rows",
    "dosage_changes",
    "due",
    "plan",
    "take_snapshot",
    "thin_gnomad_sv_sites",
]
