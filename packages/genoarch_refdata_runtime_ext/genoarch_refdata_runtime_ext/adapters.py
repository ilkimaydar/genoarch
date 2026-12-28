"""SF5 adapters to the F5 vocabulary (task T-16; OWNER D-SF5-5 under its default (a), label DEFAULT_ASSUMED).

* Stage flags to exact / approximate / refused: `asof_exact=false` (S10, S12) becomes approximate; `not_reproducible` (S09, S14) becomes refused for a past date
  (SF5 4.3). S14's `partial` and S11's flag values are not stated in SF5, so they are this package's picks and UNVERIFIED. S03's own flag is UNVERIFIED (none
  read).
* One case date under each stage's own field name (IFC04 theme TH07, option a).
* Pins to the shapes other packages use (IFC04 theme TH10, option a): `genoarch_schema.PinRef` at package boundaries and `genoarch_dag.ResourcePin` for the
  run record that `genoarch_prov` turns into a crate.
* `replay_mode_for`: a stage that uses a `history: none` service replays its stored output (SF5 4.3).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Optional

from genoarch_dag import AsofMode, ResourcePin
from genoarch_schema import PinRef

from ._common import parse_date
from .models import Pin, Registry

# IFC04 TH07: the field each spec uses for the one case date. Which of S02, S03, S04, S06 and S09 make it optional is UNVERIFIED (the theme text lists "S09
# optional").
ASOF_FIELD_BY_STAGE: dict[str, str] = {
    "S01": "as_of_date",
    "S02": "as_of",
    "S03": "as_of",
    "S04": "as_of",
    "S06": "as_of",
    "S09": "as_of",
    "S05": "knowledge_asof",
    "S10": "knowledge_asof",
    "S14": "knowledge_asof",
    "CaseSpec": "knowledge_asof",
    "S18": "asof",
    "S19": "intake_year",
}


class UnknownFlag(ValueError):
    """A stage flag value that SF5 gives no mapping for: refused rather than guessed."""


@dataclass(frozen=True)
class AdaptedFlag:
    """A stage's as-of flag in the F5 vocabulary, with the rule that gave it."""

    stage: str
    mode: str
    rule: str
    unverified: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {"stage": self.stage, "mode": self.mode, "rule": self.rule, "unverified": self.unverified}


def stage_asof_field(stage: str, knowledge_asof: str) -> dict[str, Any]:
    """The one case date passed to a stage under that stage's own field name. S19 takes a year (UNVERIFIED reading of `intake_year`)."""
    name = ASOF_FIELD_BY_STAGE[stage]
    parse_date(knowledge_asof)
    return {name: int(knowledge_asof[:4]) if name == "intake_year" else knowledge_asof}


def adapt_flag(stage: str, value: Any, *, asof_is_past: bool) -> AdaptedFlag:
    """Map a stage's flag to exact, approximate or refused. Raises `UnknownFlag` for a value with no stated mapping."""
    if stage in ("S10", "S12"):
        if value is True:
            return AdaptedFlag(stage, "exact", "asof_exact true")
        if value is False:
            return AdaptedFlag(stage, "approximate", "asof_exact false becomes approximate (SF5 4.3)")
    if stage in ("S09", "S14") and value == "not_reproducible":
        if asof_is_past:
            return AdaptedFlag(stage, "refused", "not_reproducible becomes refused for a past date (SF5 4.3)")
        return AdaptedFlag(stage, "approximate", "not_reproducible with today's date is kept approximate (this package's pick)", True)
    if stage == "S14" and value == "full":
        return AdaptedFlag(stage, "exact", "S14 completeness full (this package's reading)", True)
    if stage == "S14" and value == "partial":
        return AdaptedFlag(stage, "approximate", "S14 completeness partial (this package's pick)", True)
    if stage in ("S03", "S11") and value in ("exact", "approximate", "refused"):
        return AdaptedFlag(stage, str(value), "value already in the F5 vocabulary (the stage's own flag is UNVERIFIED)", True)
    raise UnknownFlag(f"no mapping for {stage} flag value {value!r}")


def replay_mode_for(registry: Registry, resource_id: str) -> str:
    """`replay_stored_output` for a resource with `history: none` (Ensembl map, CAid lookups) or none registered; `recompute` otherwise."""
    entry = registry.get(resource_id)
    return "replay_stored_output" if entry is None or entry.history == "none" else "recompute"


def to_pin_ref(pin: Pin, pin_id: int) -> PinRef:
    """`genoarch_schema.PinRef` for a pin. `date_quality` none becomes absent, as the schema has release and observed only."""
    return PinRef(
        pin_id=pin_id,
        resource_id=pin.resource_id,
        version_label=pin.release_id,
        published_at=pin.released_at,
        date_quality=pin.date_quality if pin.date_quality in ("release", "observed") else None,
        sha256=pin.sha256,
    )


def to_dag_resource_pin(pin: Pin, *, retrieved: str, artifact_retained: bool) -> ResourcePin:
    """`genoarch_dag.ResourcePin` for a pin, with the URL, retrieval date, digest and class the crate exporter needs (SF5 4.5). The `pin_kind` words are this
    package's picks (UNVERIFIED): `release_tag` for a dated release, `observed_snapshot` otherwise."""
    return ResourcePin(
        resource=pin.resource_id,
        pin_kind="release_tag" if pin.date_quality == "release" else "observed_snapshot",
        asof_mode=AsofMode(pin.status),
        artifact_retained=artifact_retained,
        pin=f"{pin.resource_id}@{pin.release_id}",
        url=pin.source_url,
        retrieved=retrieved,
        sha256=pin.sha256,
        licence_class=pin.licence_class,
    )


def stage_flags_to_mode(flags: Mapping[str, Optional[Any]], *, asof_is_past: bool) -> str:
    """The worst mode over several stages' adapted flags (refused over approximate over exact); an empty mapping is exact."""
    order = {"exact": 0, "approximate": 1, "refused": 2}
    worst = "exact"
    for stage, value in flags.items():
        mode = adapt_flag(stage, value, asof_is_past=asof_is_past).mode
        if order[mode] > order[worst]:
            worst = mode
    return worst
