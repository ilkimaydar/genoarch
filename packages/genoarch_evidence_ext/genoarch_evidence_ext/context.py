"""Backlog S4-09: constraint and haploinsufficiency context by release, built under decision S04:O3 (DEFAULT_ASSUMED).

S04 section 4.3 names two context sources and says both are context, not points: gnomAD constraint (the LOEUF cut-off differs by release: 0.35 for v2 and
0.45 for v4.1.1) and the ClinGen haploinsufficiency curation (score 3 means sufficient evidence, SB4 section 4, 4e). S04 section 6 says that a dated run
resolves each resource to the newest release published by the as-of date and refuses what cannot be dated. This module does exactly that on rows that the
caller supplies (the
tests use SYNTHETIC rows; no download and no service call is made here).

Decision S04:O3 is the gnomAD licence conflict. The default is the specification's own: class C (share-alike) until the owner decides, so the context
carries the share-alike taint. The other value, class A, is the reading "without restriction"; it removes the taint. The register row is L02A-01.

Only what the specification states is encoded: the cut-offs of v2 and v4.1.1, the dates of v4.0, v4.1 and v4.1.1, and "no constraint" for v4.0. The dates of
v2.1.1 and v3.1 and the constraint status of v3.1 and v4.1 are not in the specification (UNVERIFIED): such a release is refused in a dated run and shown without
a reading otherwise.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Collection, Mapping, Optional, Sequence

from genoarch_curation.snapshots import snapshot_for
from genoarch_resources import NoSnapshotError, Resource, select_release

from .cspec import _day
from .licence_gate import DATA_ROWS
from .settings import DEFAULT_SETTINGS, ExtSettings
from .wording import RUO_NOTICE, render


@dataclass(frozen=True)
class ReleaseInfo:
    """One gnomAD release as far as S04 states it. `constraint` is True, False or None (not stated); `published` is None when the date is not stated."""

    label: str
    published: Optional[str]
    constraint: Optional[bool]
    loeuf_cutoff: Optional[float]
    basis: str


GNOMAD_RELEASES: tuple[ReleaseInfo, ...] = (
    ReleaseInfo("v2.1.1", None, True, 0.35, "cut-off 0.35 from S04 sections 4.3 and 6; date not stated (UNVERIFIED)"),
    ReleaseInfo("v3.1", None, None, None, "listed in S04 section 6 without a date or a constraint statement (UNVERIFIED)"),
    ReleaseInfo("v4.0", "2023-11-01", False, None, "S04 section 6: no constraint"),
    ReleaseInfo("v4.1", "2024-04-19", None, None, "S04 section 6 gives the date only; constraint and cut-off not stated (UNVERIFIED)"),
    ReleaseInfo("v4.1.1", "2026-03-30", True, 0.45, "S04 sections 4.3 and 6: cut-off 0.45"),
)


@dataclass(frozen=True)
class ConstraintRow:
    """One gene's constraint value in one gnomAD release: `oe_lof_upper` is LOEUF (the field name of SB4 section 3, from A4)."""

    hgnc_id: str
    release: str
    oe_lof_upper: Optional[float]


@dataclass(frozen=True)
class HaploRow:
    """One gene's ClinGen haploinsufficiency score in one dated archive of the curation list (score 3: sufficient evidence)."""

    hgnc_id: str
    archive_date: str
    hi_score: Optional[int]


def _by_key(pairs: Sequence[tuple[tuple[str, str], Any]]) -> tuple[dict[tuple[str, str], Any], set[tuple[str, str]]]:
    """`{key: value}` and the keys that were given with different values. A key given twice with one value is one row; with two values it is a clash, and no
    value is kept silently for it (review VER21)."""
    table: dict[tuple[str, str], Any] = {}
    clashes: set[tuple[str, str]] = set()
    for key, value in pairs:
        if key in table and table[key] != value:
            clashes.add(key)
        table.setdefault(key, value)
    return table, clashes


def _as_of_day(as_of: Optional[str]) -> Any:
    """The `date` of an as-of text, None when there is no as-of text. Only YYYY-MM-DD is read, through the strict reader of the CSpec detector, because
    `date.fromisoformat` of Python 3.11 and later also takes 20260101 and 2026-W01-1 (3.10 refuses them); the message holds no input text (review VER21-012)."""
    if as_of is None:
        return None
    day = _day(as_of)
    if day is None:
        raise ValueError("as_of must be a calendar date written YYYY-MM-DD")
    return day


def choose_release(as_of: Optional[str], releases: Sequence[ReleaseInfo] = GNOMAD_RELEASES) -> dict[str, Any]:
    """The gnomAD release of a run: the newest published by `as_of` (or the newest dated one without a date). Releases without a date written YYYY-MM-DD are
    listed as refused in a dated run. Returns `{release, refused, abstention}`; `release` is a `ReleaseInfo` or None. `as_of` must be written YYYY-MM-DD, else
    ValueError; an empty list of dated releases in a run without an as-of date is an abstention, not an error."""
    as_of_day = _as_of_day(as_of)
    dated = [r for r in releases if _day(r.published) is not None]
    refused = [r.label for r in releases if _day(r.published) is None] if as_of is not None else []
    rows = [Resource(id=f"gnomad-{r.label}", name="gnomad", series="gnomad", release_date=_day(r.published)) for r in dated]
    if as_of_day is None and not rows:
        return {
            "release": None,
            "refused": refused,
            "abstention": {
                "code": "NO_RELEASE_LISTED",
                "message": render("NO_RELEASE_LISTED", source="gnomad"),
                "resolves_with": ["supply_release_list"],
            },
        }
    wanted = as_of_day or max(r.release_date for r in rows if r.release_date is not None)
    try:
        chosen = select_release(rows, wanted, label="gnomad").resource
    except NoSnapshotError:
        return {
            "release": None,
            "refused": refused,
            "abstention": {
                "code": "ASOF_BEFORE_FIRST_RELEASE",
                "message": render("ASOF_BEFORE_FIRST_RELEASE", source="gnomad", as_of=as_of or "none"),
                "resolves_with": ["choose_later_asof"],
            },
        }
    label = chosen.id.split("gnomad-", 1)[1]
    return {"release": next(r for r in releases if r.label == label), "refused": refused, "abstention": None}


def _constraint_entry(
    hgnc_id: str, release: ReleaseInfo, rows: Mapping[tuple[str, str], Optional[float]], clashes: Collection[tuple[str, str]] = ()
) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "release": release.label,
        "release_date": release.published,
        "cutoff": release.loeuf_cutoff,
        "oe_lof_upper": None,
        "reading": "no_value",
    }
    notes: list[dict[str, Any]] = []
    if release.constraint is False:
        notes.append({"code": "NO_CONSTRAINT_IN_RELEASE", "message": render("NO_CONSTRAINT_IN_RELEASE", release=release.label)})
        entry["notes"] = notes
        return entry
    if (hgnc_id, release.label) not in rows:
        notes.append({"code": "NO_ROW_FOR_GENE", "message": render("NO_ROW_FOR_GENE", gene=hgnc_id, release=release.label)})
        entry["notes"] = notes
        return entry
    if (hgnc_id, release.label) in clashes:
        notes.append({"code": "CONTRADICTORY_ROWS", "message": render("CONTRADICTORY_ROWS", gene=hgnc_id, release=release.label)})
        entry["notes"] = notes
        return entry
    value = rows[(hgnc_id, release.label)]
    entry["oe_lof_upper"] = value
    if value is None:
        entry["notes"] = notes
        return entry
    if release.loeuf_cutoff is None:
        notes.append({"code": "NO_CUTOFF_FOR_RELEASE", "message": render("NO_CUTOFF_FOR_RELEASE", release=release.label)})
        entry["reading"] = "shown_without_reading"
    else:
        entry["reading"] = "below_cutoff" if value < release.loeuf_cutoff else "at_or_above_cutoff"
    entry["notes"] = notes
    return entry


def gene_context(
    genes: Sequence[str],
    constraint_rows: Sequence[ConstraintRow],
    haplo_rows: Sequence[HaploRow],
    *,
    as_of: Optional[str] = None,
    settings: ExtSettings = DEFAULT_SETTINGS,
    releases: Sequence[ReleaseInfo] = GNOMAD_RELEASES,
) -> dict[str, Any]:
    """Context for each gene (HGNC id): the constraint reading in the release chosen for the as-of date and the haploinsufficiency score in the archive chosen
    for it. Neither adds points. The output names the gnomAD licence class under decision S04:O3."""
    _as_of_day(as_of)
    chosen = choose_release(as_of, releases)
    table, table_clashes = _by_key([((r.hgnc_id, r.release), r.oe_lof_upper) for r in constraint_rows])
    archives = sorted({h.archive_date for h in haplo_rows})
    snapshot = snapshot_for(as_of, archives, series="clingen_haplo")
    haplo, haplo_clashes = _by_key([((h.hgnc_id, h.archive_date), h.hi_score) for h in haplo_rows])
    out_genes = []
    for gene in sorted(set(genes)):
        row: dict[str, Any] = {"hgnc_id": gene, "adds_points": False}
        row["constraint"] = (
            _constraint_entry(gene, chosen["release"], table, table_clashes)
            if chosen["release"] is not None
            else {"release": None, "reading": "no_value", "notes": [chosen["abstention"]]}
        )
        clash = bool(snapshot["snapshot"]) and (gene, snapshot["snapshot"]) in haplo_clashes
        score = None if clash else (haplo.get((gene, snapshot["snapshot"])) if snapshot["snapshot"] else None)
        row["haploinsufficiency"] = {
            "quality": snapshot["quality"],
            "archive_date": snapshot["snapshot"],
            "hi_score": score,
            "sufficient_evidence": None if score is None else score == 3,
        }
        if clash:
            row["haploinsufficiency"]["notes"] = [
                {"code": "CONTRADICTORY_ROWS", "message": render("CONTRADICTORY_ROWS", gene=gene, release=snapshot["snapshot"])}
            ]
        out_genes.append(row)
    gnomad_class = settings.value("S04:O3")
    return {
        "as_of": as_of,
        "genes": out_genes,
        "refused_releases": chosen["refused"],
        "licence": {"gnomad": {"class": gnomad_class, "rows": list(DATA_ROWS["gnomad"]), "taint": "share_alike" if gnomad_class == "C" else None}},
        "decisions": settings.stamps("S04:O3"),
        "context_note": render("CONTEXT_ONLY"),
        "notice": RUO_NOTICE,
    }
