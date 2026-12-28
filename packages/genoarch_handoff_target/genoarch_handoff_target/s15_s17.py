"""S15 to S17 (IFC03 rows 83 to 88; sketch A16): the shared types of the two reports, as pairs of converters.

No result flows from S15 to S17; they share a core, and each package wrote its own copy: a pin (date words, version kind, digest, attribution), an envelope
(`stage_version` against `model_version`, provenance references as text against integers) and a date. Both pins also convert to the shipped boundary
type `genoarch_schema.PinRef` (theme TH10 option a). Where one side needs a value the other does not have, the caller passes it in or the converter
refuses; nothing is made up. VER14 F18 asked for one pin adapter tested in both directions.
"""

from __future__ import annotations

import re
from datetime import date
from typing import Mapping, Optional, Sequence

import genoarch_report.model as s17
from genoarch_schema import PinRef
from genoarch_translation.dossier import Pin as S15Pin
from genoarch_translation.dossier import RiskLedger as S15RiskLedger
from genoarch_translation.dossier import StageEnvelope
from pydantic import ValidationError

from .errors import refuse

# IFC03 row 84: S15 has release, observed and unknown; S17 has exact, approximate, observed and unknown.
# A release date is read as exact (my reading, UNVERIFIED).
DATE_QUALITY_S15_TO_S17 = {"release": "exact", "observed": "observed", "unknown": "unknown"}
# S17 `approximate` has no S15 word; it becomes `unknown`, the weaker one, never `release`.
DATE_QUALITY_S17_TO_S15 = {"exact": "release", "observed": "observed", "unknown": "unknown", "approximate": "unknown"}
# genoarch_schema.PinRef holds release and observed only; `unknown` is None.
DATE_QUALITY_TO_PINREF = {"release": "release", "exact": "release", "observed": "observed", "approximate": None, "unknown": None}
ATTRIBUTION_UNVERIFIED = "UNVERIFIED"
_PROV_EVENT = re.compile(r"^prov_event:(\d+)$")
_NOT_SLUG = re.compile(r"[^a-z0-9_:/.-]+")


def pin_to_s17(pin: S15Pin, attribution_by_resource: Optional[Mapping[str, str]] = None) -> s17.Pin:
    """An S15 pin as an S17 pin. S17 needs an attribution text that S15 does not carry: it comes from the table, else the word UNVERIFIED.

    S17 holds `published_at` as text and requires it; a pin without a release date gets the retrieval date there, with date quality `unknown`.
    """
    published = pin.published_at.isoformat() if pin.published_at else pin.retrieved_at.date().isoformat()
    quality = DATE_QUALITY_S15_TO_S17[pin.date_quality] if pin.published_at else "unknown"
    try:
        return s17.Pin(
            pin_id=pin.pin_id,
            resource=pin.resource,
            version_label=pin.version_label,
            published_at=published,
            retrieved_at=pin.retrieved_at.isoformat().replace("+00:00", "Z"),
            date_quality=quality,
            licence_class=pin.licence_class,
            attribution_req=(attribution_by_resource or {}).get(pin.resource, ATTRIBUTION_UNVERIFIED),
        )
    except ValidationError as exc:
        raise refuse("HO_BAD_SHAPE", f"S17 rejected the pin: {type(exc).__name__}", rows=("IFC03-L084",)) from exc


def pin_to_s15(pin: s17.Pin, *, digest: str, version_kind: str) -> S15Pin:
    """An S17 pin as an S15 pin. The digest and the version kind are S15 fields S17 lacks: the caller supplies them. Both verification flags are false.

    A licence class U (unresolved) has no S15 word and is refused: S15 reads A to D only.
    """
    if pin.licence_class == "U":
        raise refuse("HO_PENDING_OWNER_DECISION", "S15 has no word for licence class U", rows=("IFC03-L113",), resolves_with=("provide_licence_class",))
    try:
        return S15Pin(
            pin_id=pin.pin_id,
            resource=pin.resource,
            version_label=pin.version_label,
            version_kind=version_kind,
            published_at=None if pin.date_quality == "unknown" else date.fromisoformat(pin.published_at[:10]),
            retrieved_at=pin.retrieved_at.replace("Z", "+00:00"),
            digest=digest,
            date_quality=DATE_QUALITY_S17_TO_S15[pin.date_quality],
            licence_class=pin.licence_class,
            verified=False,
            licence_verified=False,
        )
    except (ValueError, ValidationError) as exc:
        raise refuse("HO_BAD_SHAPE", f"S15 rejected the pin: {type(exc).__name__}", rows=("IFC03-L084",)) from exc


def resource_slug(name: str) -> str:
    """`PinRef.resource_id` is a lower-case slug (`^[a-z][a-z0-9_:/.-]{1,79}$`); the pins carry a display name. Same name, same slug; a name that cannot
    make a slug is refused by `PinRef` (the mapping is this package's own and is listed in PATCH_NOTES.md)."""
    return _NOT_SLUG.sub("_", name.lower()).strip("_")


def pin_to_pinref(pin: object) -> PinRef:
    """Either kind of pin as the shipped boundary type. The digest prefix `sha256:` is removed; an S17 pin has no digest (None)."""
    if isinstance(pin, S15Pin):
        digest = pin.digest.split(":", 1)[1]
        quality = DATE_QUALITY_TO_PINREF[pin.date_quality]
        published = pin.published_at.isoformat() if pin.published_at else None
        resource, label, pin_id = pin.resource, pin.version_label, pin.pin_id
    elif isinstance(pin, s17.Pin):
        digest, quality, published = None, DATE_QUALITY_TO_PINREF[pin.date_quality], None if pin.date_quality == "unknown" else pin.published_at[:10]
        resource, label, pin_id = pin.resource, pin.version_label, pin.pin_id
    else:
        raise refuse("HO_BAD_SHAPE", "not an S15 or S17 pin", rows=("IFC03-L108",))
    try:
        return PinRef(pin_id=pin_id, resource_id=resource_slug(resource), version_label=label, published_at=published, date_quality=quality, sha256=digest)
    except ValidationError as exc:
        raise refuse("HO_BAD_SHAPE", f"PinRef rejected the pin: {type(exc).__name__}", rows=("IFC03-L108",)) from exc


def prov_to_int(events: Sequence[str]) -> list[int]:
    """`prov_event:<n>` text (S15) as the integer sequence numbers of the provenance log (S17, genoarch_prov). Any other text is refused."""
    numbers = []
    for event in events:
        match = _PROV_EVENT.match(event)
        if match is None:
            raise refuse("HO_BAD_SHAPE", "a provenance reference is not of the form prov_event:<n>", rows=("IFC03-L085",))
        numbers.append(int(match.group(1)))
    return numbers


def prov_to_text(numbers: Sequence[int]) -> list[str]:
    """Integer sequence numbers as S15 text references."""
    return [f"prov_event:{n}" for n in numbers]


def envelope_to_s17(envelope: StageEnvelope) -> s17.Envelope:
    """An S15 envelope as an S17 envelope: `stage_version` becomes `model_version`, provenance references become integers.

    The as-of date and `ran_for` are dropped (S17 has no slot for them).
    """
    try:
        return s17.Envelope(
            stage=envelope.stage,
            status=envelope.status,
            research_use_only=True,
            abstentions=[dict(item) for item in envelope.abstentions],
            risk_ledger=envelope.risk_ledger.model_dump(mode="json"),
            pins=list(envelope.pins),
            prov_events=prov_to_int(envelope.prov_events),
            model_version=envelope.stage_version,
            payload=dict(envelope.payload),
            output_hash=envelope.output_hash,
        )
    except ValidationError as exc:
        raise refuse("HO_BAD_SHAPE", f"S17 rejected the envelope: {type(exc).__name__}", rows=("IFC03-L085", "IFC03-L086")) from exc


def envelope_to_s15(envelope: s17.Envelope, *, case_date: Optional[date], version_if_missing: Optional[str] = None) -> StageEnvelope:
    """An S17 envelope as an S15 envelope. The states PENDING, READY and RUNNING have no S15 word and are refused.

    A missing version needs `version_if_missing`.
    """
    version = envelope.model_version or version_if_missing
    if version is None:
        raise refuse("HO_BAD_SHAPE", "the S17 envelope has no model version and none was passed", rows=("IFC03-L086",))
    try:
        ledger = S15RiskLedger(**{key: value for key, value in envelope.risk_ledger.items() if key in S15RiskLedger.model_fields})
        return StageEnvelope(
            stage=envelope.stage,
            stage_version=version,
            status=envelope.status,
            research_use_only=True,
            knowledge_asof=case_date,
            abstentions=[dict(item) for item in envelope.abstentions],
            risk_ledger=ledger,
            pins=list(envelope.pins),
            prov_events=prov_to_text(envelope.prov_events),
            payload=dict(envelope.payload),
            output_hash=envelope.output_hash,
        )
    except ValidationError as exc:
        raise refuse("HO_BAD_SHAPE", f"S15 rejected the envelope: {type(exc).__name__}", rows=("IFC03-L085", "IFC03-L086")) from exc
