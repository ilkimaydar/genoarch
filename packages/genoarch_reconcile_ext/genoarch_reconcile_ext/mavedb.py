"""SB5-13: functional-assay scores from a snapshot, as a source of 6a rows, under decision SB5-D6 (default: upload now, snapshot or proxy later, no
live lookup).

What is built: a reader for a local snapshot file (the caller passes the text; the tests use a synthetic fixture), an as-of choice of the newest
snapshot not after the case date, a
licence gate (SB5 flag LICENCE: the terms of the real source are UNVERIFIED, so only a fixture, or a snapshot an owner has marked cleared, is read), a
score lookup, and a hand-over
of the owner-supplied calibration as one upload row for `intake6a`. What is not built: any live access (there is no MaveDB adapter in
`genoarch_connectors` at this base, and the
default does not want one), the browser lookup, and any fitting of a calibration: scores are classed only by thresholds a person supplied, with their
provenance, and the model
field `refitted` is the constant false. The field names of the snapshot are this package's own and sit in `FIELD_MAP` (UNVERIFIED against the real service).

The module sets no attestation: a row made from a snapshot still needs a person's four booleans before the engine will count it.
"""

from __future__ import annotations

import json
import math
from collections.abc import Mapping, Sequence
from datetime import date
from typing import Any, Literal, Optional

from genoarch_resources import ON_OR_BEFORE, NoSnapshotError, Resource, select_release
from pydantic import model_validator

from ._base import SYNTHETIC_NOTICE, Id, Short, Strict
from .defaults import DEFAULT_SETTINGS, ExtSettings, assumed, assumed_all

FIELD_MAP = {
    "snapshot_date": "snapshot_date",
    "sets": "sets",
    "set_id": "set_id",
    "gene": "gene",
    "scores": "scores",
    "calibration": "calibration",
}  # UNVERIFIED
LICENCE_STATES = ("UNVERIFIED", "CLEARED_BY_OWNER")


class SnapshotError(ValueError):
    """The snapshot text is not usable. The message names fields, never values."""


class Calibration(Strict):
    """Thresholds a person supplied for one score set. They are read, never fitted here."""

    provenance: Short
    abnormal_at_or_below: float
    normal_at_or_above: float
    n_p_abnormal: int = 0
    n_p_normal: int = 0
    n_b_abnormal: int = 0
    n_b_normal: int = 0
    oddspath_supplied: Optional[float] = None
    refitted: Literal[False] = False

    @model_validator(mode="after")
    def _thresholds_are_ordered(self) -> "Calibration":
        """Both thresholds are finite and the abnormal one lies below the normal one; otherwise a score could belong to both classes (review VER21)."""
        low, high = self.abnormal_at_or_below, self.normal_at_or_above
        if not (math.isfinite(low) and math.isfinite(high) and low < high):
            raise ValueError("the abnormal threshold must be a finite number below the normal threshold, which is a finite number too")
        return self


class ScoreSet(Strict):
    set_id: Id
    gene: Id
    assay_class: Short
    scores: dict[str, float]
    calibration: Optional[Calibration] = None


class Snapshot(Strict):
    snapshot_date: date
    licence_status: Literal["UNVERIFIED", "CLEARED_BY_OWNER"] = "UNVERIFIED"
    fixture: bool = False
    sets: list[ScoreSet]


def parse_snapshot(text: str) -> Snapshot:
    """The snapshot from JSON text. A top-level `synthetic_notice` equal to the standard line marks a fixture."""
    try:
        data = json.loads(text)
    except ValueError as exc:
        raise SnapshotError("the snapshot is not valid JSON") from exc
    if not isinstance(data, dict):
        raise SnapshotError("the snapshot is not a JSON object")
    fixture = data.pop("synthetic_notice", None) == SYNTHETIC_NOTICE
    try:
        return Snapshot(fixture=fixture, **data)
    except ValueError as exc:  # pydantic's error text can carry values; keep field places only
        places = sorted({".".join(str(p) for p in e["loc"]) for e in exc.errors()}) if hasattr(exc, "errors") else []  # type: ignore[attr-defined]
        raise SnapshotError("the snapshot has invalid fields: " + ", ".join(places or ["unknown"])) from None


class SnapshotChoice(Strict):
    mode: Literal["exact", "approximate", "refused"]
    snapshot_date: Optional[date] = None
    snapshot_gap_days: Optional[int] = None
    reason: Optional[Short] = None
    default_assumed: list[dict[str, Any]] = []


def select_snapshot(
    snapshots: Sequence[Snapshot], asof: date, rule: str = ON_OR_BEFORE, settings: ExtSettings = DEFAULT_SETTINGS
) -> tuple[SnapshotChoice, Optional[Snapshot]]:
    """The newest snapshot dated on or before `asof` (S05's replay rule); none, and the answer is `refused`, never a later snapshot."""
    by_id = {f"mave-{s.snapshot_date.isoformat()}": s for s in snapshots}
    resources = [
        Resource(id=k, name="score-snapshot", series="score-snapshot", release_or_version=k, release_date=s.snapshot_date, pins=()) for k, s in by_id.items()
    ]
    labels = assumed("SB5-D6", settings)
    try:
        sel = select_release(resources, asof, rule, require_pins=False, label="score-snapshot")
    except NoSnapshotError:
        return SnapshotChoice(mode="refused", reason="no snapshot is dated on or before the as-of date", default_assumed=labels), None
    chosen = by_id[sel.resource.release_or_version]
    mode: Literal["exact", "approximate"] = "exact" if sel.snapshot_gap_days == 0 else "approximate"
    return SnapshotChoice(mode=mode, snapshot_date=chosen.snapshot_date, snapshot_gap_days=sel.snapshot_gap_days, default_assumed=labels), chosen


class Gate(Strict):
    allowed: bool
    reasons: list[Short]
    default_assumed: list[dict[str, Any]]


def gate(snapshot: Snapshot, settings: ExtSettings = DEFAULT_SETTINGS) -> Gate:
    """Decision SB5-D6 and the licence flag: reading a snapshot needs the setting `snapshot` and a fixture or an owner-cleared licence status."""
    reasons = []
    if settings.mavedb_path != "snapshot":
        reasons.append("SB5-D6 default is upload: snapshot lookups are off")
    if not snapshot.fixture and snapshot.licence_status != "CLEARED_BY_OWNER":
        reasons.append("licence of the source UNVERIFIED and the snapshot is not a fixture")
    return Gate(allowed=not reasons, reasons=reasons, default_assumed=assumed_all(("SB5-D6",), settings))


class ScoreLookup(Strict):
    set_id: Id
    variant: Short
    score: Optional[float]
    result: Literal["abnormal", "normal", "indeterminate", "not_in_set"]
    source_label: Short = "snapshot value, not a live lookup"
    calibration_provenance: Optional[Short] = None
    default_assumed: list[dict[str, Any]] = []


def classify(score: float, cal: Calibration) -> Literal["abnormal", "normal", "indeterminate"]:
    if score <= cal.abnormal_at_or_below:
        return "abnormal"
    if score >= cal.normal_at_or_above:
        return "normal"
    return "indeterminate"


def lookup(sc: ScoreSet, variant_protein: str, settings: ExtSettings = DEFAULT_SETTINGS) -> ScoreLookup:
    """The score of one protein change in a set and its class by the supplied thresholds; without thresholds the class is `indeterminate`, never guessed."""
    if variant_protein not in sc.scores:
        return ScoreLookup(set_id=sc.set_id, variant=variant_protein, score=None, result="not_in_set", default_assumed=assumed("SB5-D6", settings))
    s = sc.scores[variant_protein]
    cal = sc.calibration
    return ScoreLookup(
        set_id=sc.set_id,
        variant=variant_protein,
        score=s,
        result=classify(s, cal) if cal else "indeterminate",
        calibration_provenance=cal.provenance if cal else None,
        default_assumed=assumed("SB5-D6", settings),
    )


def to_upload_row(
    sc: ScoreSet, found: ScoreLookup, *, assay_id: str, case_variant: str, transcript: str, result_date: date, licence: str = "unknown"
) -> dict[str, str]:
    """One row in the layout of `intake6a.COLUMNS` for a found score. The controls and the odds figure are the supplied calibration's; plate flags
    stay false and the
    attestation is not in the row. A score outside the set or without thresholds is not turned into a row (ValueError)."""
    cal = sc.calibration
    if found.result in ("not_in_set",) or cal is None:
        raise ValueError("no row: the score is missing or has no supplied thresholds")
    return {
        "assay_id": assay_id,
        "citation": f"score snapshot, set {sc.set_id}",
        "origin": "mavedb",
        "licence": licence,
        "result_date": result_date.isoformat(),
        "gene": sc.gene,
        "variant": case_variant,
        "assay_variant": found.variant,
        "target_transcript": transcript,
        "assay_class": sc.assay_class,
        "result": found.result,
        "plate_negative": "false",
        "plate_positive": "false",
        "replicates": "false",
        "n_p_abnormal": str(cal.n_p_abnormal),
        "n_p_normal": str(cal.n_p_normal),
        "n_b_abnormal": str(cal.n_b_abnormal),
        "n_b_normal": str(cal.n_b_normal),
        "n_indeterminate": "0",
        "dynamic_range_attested": "false",
        "route": "oddspath" if cal.oddspath_supplied is not None else "control_count",
        "oddspath_supplied": "" if cal.oddspath_supplied is None else repr(cal.oddspath_supplied),
    }


def sets_for_gene(snapshot: Snapshot, gene: str) -> list[ScoreSet]:
    return [s for s in snapshot.sets if s.gene == gene]


def field_map() -> Mapping[str, str]:
    return dict(FIELD_MAP)


__all__ = [
    "FIELD_MAP",
    "LICENCE_STATES",
    "Calibration",
    "Gate",
    "ScoreLookup",
    "ScoreSet",
    "Snapshot",
    "SnapshotChoice",
    "SnapshotError",
    "classify",
    "field_map",
    "gate",
    "lookup",
    "parse_snapshot",
    "select_snapshot",
    "sets_for_gene",
    "to_upload_row",
]
