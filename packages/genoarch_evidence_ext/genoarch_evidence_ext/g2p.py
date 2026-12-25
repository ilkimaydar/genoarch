"""SB4-07 leftover: the dated G2P snapshot reader and its Open Targets alternative (decision SB4:D4), feeding the 4e combiner of `genoarch_curation`.

The sibling package turns source terms into the shared inheritance list and mechanism set but has no reader for a source file. This module adds one that
reads a pinned CSV snapshot (default, option `pinned_g2p_panel_files`) or rows that were already fetched from Open Targets (option `open_targets_rows`).

What is checked, in this order:

1. The terms of the source. A LICENCE-flagged source stays UNVERIFIED: unless a person states that the terms were read (`terms_read_by_person=True`, which
   this package cannot check) only a file that starts with the synthetic notice line is read. Everything else is refused with `TERMS_NOT_READ`.
2. The pin (sha256 and byte size, from `genoarch_resources.Pin`). A file that does not match is not read (`PIN_MISMATCH`).
3. The header, against `G2P_HEADER` through the sibling's `check_source_header` (`SOURCE_SCHEMA_CHANGED`: the snapshot is not promoted).
4. Every row. One unreadable row means the snapshot is not promoted (`BAD_ROW`). No row text reaches a message.

The column names, the expected header and the Open Targets field names are this build's picks (UNVERIFIED): the real files were not read. G2P rows carry no
row dates, so the snapshot is chosen by the archive date the platform recorded (`snapshot_for`); an as-of date before the first archive is refused.
"""

from __future__ import annotations

import csv
import hashlib
import io
from dataclasses import dataclass, field
from typing import Any, Mapping, Optional, Sequence

from genoarch_curation import MappingTables, SourceRecord, check_source_header, combine_genes, snapshot_for
from genoarch_curation.shims import TOKEN
from genoarch_resources import Pin

from .settings import DEFAULT_SETTINGS, ExtSettings
from .wording import RUO_NOTICE, abstention

SYNTHETIC_LINE = "SYNTHETIC, not a real person"
G2P_HEADER = ("hgnc_id", "disease_id", "allelic_requirement", "mutation_consequence")  # UNVERIFIED: this build's pick
OPEN_TARGETS_FIELDS = ("hgnc_id", "disease_id", "allelicRequirements", "variantFunctionalConsequence")  # UNVERIFIED names (S09 lists them as inputs)
MAX_ROWS = 100000
D4 = "SB4:D4"


@dataclass(frozen=True)
class G2pRead:
    """What one read gave: the records by gene (empty when the read was refused), the archive date and a report that is plain data."""

    archive_date: Optional[str]
    by_gene: Mapping[str, tuple[SourceRecord, ...]] = field(default_factory=dict)
    report: Mapping[str, Any] = field(default_factory=dict)

    @property
    def refused(self) -> bool:
        return bool(self.report.get("abstentions"))


def _refuse(archive_date: Optional[str], source: str, settings: ExtSettings, abstentions: list[dict[str, Any]], **extra: Any) -> G2pRead:
    report: dict[str, Any] = {
        "source": source,
        "licence_status": "UNVERIFIED",
        "rows_read": 0,
        "genes": [],
        "abstentions": abstentions,
        "decisions": settings.stamps(D4),
        "notice": RUO_NOTICE,
    }
    report.update(extra)
    return G2pRead(archive_date=archive_date, by_gene={}, report=report)


def _not_selected(source: str, archive_date: Optional[str], settings: ExtSettings) -> G2pRead:
    item = abstention("SOURCE_NOT_SELECTED", ["choose_source_option"], source=source, decision_id=D4)
    return _refuse(archive_date, source, settings, [item])


def _term(text: Any) -> Optional[str]:
    if text is None or text == "":
        return None
    if not isinstance(text, str) or len(text) > 80 or not text.isprintable():
        raise ValueError("term")
    return text


def read_g2p_snapshot(
    data: bytes, pin: Pin, *, archive_date: str, terms_read_by_person: bool = False, settings: ExtSettings = DEFAULT_SETTINGS, release: Optional[str] = None
) -> G2pRead:
    """Read one pinned CSV snapshot (option `pinned_g2p_panel_files` of SB4:D4). The first line of a fixture is the synthetic notice and is skipped."""
    if settings.value(D4) != "pinned_g2p_panel_files":
        return _not_selected("g2p", archive_date, settings)
    text_head = data[: len(SYNTHETIC_LINE)].decode("utf-8", errors="replace")
    fixture = text_head == SYNTHETIC_LINE
    if not terms_read_by_person and not fixture:
        return _refuse(archive_date, "g2p", settings, [abstention("TERMS_NOT_READ", ["owner_reads_terms"], source="g2p")], fixture_only=True)
    if hashlib.sha256(data).hexdigest() != pin.sha256 or len(data) != pin.size:
        return _refuse(archive_date, "g2p", settings, [abstention("PIN_MISMATCH", ["repin_snapshot"])], fixture_only=not terms_read_by_person)
    try:
        lines = data.decode("utf-8").splitlines()
        if fixture:
            lines = lines[1:]
        rows = list(csv.reader(io.StringIO("\n".join(lines))))
    except (UnicodeDecodeError, csv.Error):
        return _refuse(archive_date, "g2p", settings, [abstention("BAD_ROW", ["fix_file"])], fixture_only=not terms_read_by_person)
    header = rows[0] if rows else []
    changed = check_source_header(header, G2P_HEADER)
    if changed is not None:
        item = {"code": changed["code"], "message": changed.get("message", ""), "resolves_with": ["diff_mapping_tables"]}
        return _refuse(archive_date, "g2p", settings, [item], fixture_only=not terms_read_by_person)
    label = release or "g2p-" + archive_date
    by_gene: dict[str, list[SourceRecord]] = {}
    try:
        if len(rows) - 1 > MAX_ROWS:
            raise ValueError("size")
        for row in rows[1:]:
            if len(row) != len(G2P_HEADER) or not TOKEN.match(row[0]):
                raise ValueError("row")
            disease = row[1] or None
            record = SourceRecord(source="g2p", release=label, producer="g2p", disease_id=disease, moi_term=_term(row[2]), consequence_term=_term(row[3]))
            by_gene.setdefault(row[0], []).append(record)
    except Exception:  # a contract error of the sibling package is also a bad row; nothing of the row is echoed
        return _refuse(archive_date, "g2p", settings, [abstention("BAD_ROW", ["fix_file"])], fixture_only=not terms_read_by_person)
    report = {
        "source": "g2p",
        "release": label,
        "licence_status": "UNVERIFIED",
        "fixture_only": not terms_read_by_person,
        "pin": {"path": pin.path, "sha256": pin.sha256, "size": pin.size},
        "rows_read": len(rows) - 1,
        "genes": sorted(by_gene),
        "abstentions": [],
        "decisions": settings.stamps(D4),
        "notice": RUO_NOTICE,
    }
    return G2pRead(archive_date=archive_date, by_gene={k: tuple(v) for k, v in by_gene.items()}, report=report)


def read_open_targets_rows(rows: Sequence[Mapping[str, Any]], *, release: str, archive_date: str, settings: ExtSettings = DEFAULT_SETTINGS) -> G2pRead:
    """Read rows that were already fetched from Open Targets (option `open_targets_rows` of SB4:D4); nothing is fetched here. A row has the fields of
    `OPEN_TARGETS_FIELDS`; the two list fields give one record per entry. The release must be a token."""
    if settings.value(D4) != "open_targets_rows":
        return _not_selected("open_targets", archive_date, settings)
    if not isinstance(release, str) or not TOKEN.match(release):
        return _refuse(archive_date, "open_targets", settings, [abstention("BAD_ROW", ["fix_file"])])
    by_gene: dict[str, list[SourceRecord]] = {}
    try:
        for row in rows:
            if set(row) != set(OPEN_TARGETS_FIELDS) or not TOKEN.match(row["hgnc_id"]):
                raise ValueError("row")
            moi = list(row["allelicRequirements"]) or [None]
            mech = list(row["variantFunctionalConsequence"]) or [None]
            for term in moi:
                by_gene.setdefault(row["hgnc_id"], []).append(
                    SourceRecord(source="open_targets", release=release, producer="open_targets", disease_id=row["disease_id"] or None, moi_term=_term(term))
                )
            for term in mech:
                by_gene.setdefault(row["hgnc_id"], []).append(
                    SourceRecord(
                        source="open_targets", release=release, producer="open_targets", disease_id=row["disease_id"] or None, consequence_term=_term(term)
                    )
                )
    except Exception:  # nothing of the row is echoed
        return _refuse(archive_date, "open_targets", settings, [abstention("BAD_ROW", ["fix_file"])])
    report = {
        "source": "open_targets",
        "release": release,
        "licence_status": "UNVERIFIED",
        "fixture_only": True,
        "rows_read": len(rows),
        "genes": sorted(by_gene),
        "abstentions": [],
        "decisions": settings.stamps(D4),
        "notice": RUO_NOTICE,
    }
    return G2pRead(archive_date=archive_date, by_gene={k: tuple(v) for k, v in by_gene.items()}, report=report)


def combine_from_reads(
    reads: Sequence[G2pRead], tables: MappingTables, *, as_of: Optional[str] = None, settings: ExtSettings = DEFAULT_SETTINGS
) -> dict[str, Any]:
    """The 4e output over dated reads. The snapshot is chosen by `snapshot_for` over the archive dates of the reads that were not refused; an as-of date
    before the first archive reads nothing and every gene answers with an abstention (SB4 section 6). Refused reads are listed with their abstentions."""
    usable = [r for r in reads if not r.refused and r.archive_date]
    archives = [r.archive_date for r in usable if r.archive_date]
    choice = snapshot_for(as_of, archives)
    chosen = next((r for r in usable if r.archive_date == choice["snapshot"]), None)
    genes = {gene: () for r in usable for gene in r.by_gene}
    if chosen is not None:
        genes.update(chosen.by_gene)
    combined = combine_genes(genes, tables, as_of=as_of, archives=archives) if usable else {"genes": [], "snapshot": choice, "as_of": as_of}
    return {
        "genes": combined["genes"],
        "snapshot": combined["snapshot"],
        "as_of": as_of,
        "reads": [dict(r.report) for r in reads],
        "decisions": settings.stamps(D4),
        "notice": RUO_NOTICE,
    }
