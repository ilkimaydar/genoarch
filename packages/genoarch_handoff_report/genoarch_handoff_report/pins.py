"""Pins as PinRef and as report pins (IFC02 adapter AD07; theme TH10; rows IF02-023, IF02-050, IF02-062, IF02-072, IF02-073, IF02-105).

Six pin shapes circulate. `genoarch_schema.PinRef` is the model: `{pin_id: int, resource_id, version_label, published_at, date_quality: release or
observed, sha256}`.
S07 lists pins as strings, S08 writes `resource` and a date quality of release or observed, S17 wants a table of pin objects with a licence class and a
retrieval
date that no stage knows. Words with no PinRef counterpart (exact, approximate, unknown) are refused, not coerced. The retrieval date and the licence class
come from
the resource register that the caller passes in (`genoarch_resources` keeps it); a pin with no register row is refused.
"""

from __future__ import annotations

from typing import Any, Mapping, Optional

from genoarch_dossier.constants import LICENCE_CLASSES
from genoarch_report.model import Pin as ReportPin
from genoarch_routing.contract import PinRecord, to_schema_pinref
from genoarch_schema import PinRef
from pydantic import ValidationError

from .codes import HandoffRefusal
from .picks import DEFAULT_PICKS, Picks, default_assumed

PINREF_QUALITIES = ("release", "observed")


@default_assumed("TH10")
def to_pinref(pin: Mapping[str, Any], pin_id: Optional[int] = None) -> PinRef:
    """Any of the pin spellings as a `PinRef`: `resource` to `resource_id`, `release` to `version_label`, `digest` to `sha256`. DEFAULT_ASSUMED TH10.

    `pin_id` is taken from the pin or from the argument; S07 pins are strings, so the integer id must be looked up first (see `s07_pin_ids`). A date quality
    other than release or observed is refused with `HR-PIN-QUALITY`; any other shape problem is `HR-PIN-FORM`.
    """
    quality = pin.get("date_quality")
    if quality not in PINREF_QUALITIES:
        raise HandoffRefusal("HR-PIN-QUALITY")
    try:
        return PinRef(
            pin_id=pin.get("pin_id", pin_id),
            resource_id=pin.get("resource_id") or pin.get("resource"),
            version_label=pin.get("version_label") or pin.get("release"),
            published_at=pin.get("published_at"),
            date_quality=quality,
            sha256=pin.get("sha256") or pin.get("digest"),
        )
    except ValidationError:
        raise HandoffRefusal("HR-PIN-FORM") from None


def s08_pin_to_pinref(pin: PinRecord) -> PinRef:
    """S08's pin record as a `PinRef`, through the conversion that `genoarch_routing` ships (the digest is not known to S08, so `sha256` stays empty)."""
    return to_schema_pinref(pin)


def s07_pin_ids(pins: list[str], lookup: Mapping[str, int]) -> list[int]:
    """S07 lists pins as resource-pin strings; S17 wants integer ids. A string with no id in the lookup is refused (`HR-PIN-REGISTER`), never numbered here."""
    ids: list[int] = []
    for name in pins:
        if name not in lookup or isinstance(lookup[name], bool) or not isinstance(lookup[name], int):
            raise HandoffRefusal("HR-PIN-REGISTER")
        ids.append(lookup[name])
    return ids


@default_assumed("TH10")
def pinref_to_report_pin(pin: PinRef, register: Mapping[str, Mapping[str, str]], picks: Picks = DEFAULT_PICKS) -> ReportPin:
    """A `PinRef` as the report's pin table row. DEFAULT_ASSUMED TH10.

    The register maps a resource id to `retrieved_at`, `licence_class` and `attribution_req`. The report reads a date quality of `exact` only (a pin dated after
    the as-of date or without an exact date makes the report refuse), so `release` becomes `picks.release_pin_quality` and `observed` stays `observed`,
    which the
    report then refuses on purpose. A pin with no release date, or a resource with no register row or an unknown licence class, is refused.
    """
    row = register.get(pin.resource_id)
    if row is None or row.get("licence_class") not in LICENCE_CLASSES:
        raise HandoffRefusal("HR-PIN-REGISTER")
    if pin.published_at is None or pin.date_quality is None:
        raise HandoffRefusal("HR-PIN-FORM")
    quality = picks.release_pin_quality if pin.date_quality == "release" else pin.date_quality
    try:
        return ReportPin(
            pin_id=pin.pin_id,
            resource=pin.resource_id,
            version_label=pin.version_label,
            published_at=pin.published_at,
            retrieved_at=row["retrieved_at"],
            date_quality=quality,
            licence_class=row["licence_class"],
            attribution_req=row["attribution_req"],
        )
    except (ValidationError, KeyError):
        raise HandoffRefusal("HR-PIN-FORM") from None


__all__ = ["PINREF_QUALITIES", "pinref_to_report_pin", "s07_pin_ids", "s08_pin_to_pinref", "to_pinref"]
