"""S17-1: the shared dossier core and the pin boundary (S17 task 1; owner decision D-S17-1, default: share; IFC04 theme TH10).

Sharing means import, never copy: the notice and the fixed statements are the one byte-exact copy in `genoarch_dossier.constants` that `genoarch_report` already
re-exports. `shared_notice_ok` checks that this is still true (the notice digest starts with the prefix S17 section 5 gives). The option "copy" is not built.

The pin boundary: the report's input pin (S17 section 2: `resource`, `date_quality` such as `exact`, `licence_class`, `attribution_req`) and the
schema package's
`PinRef` (`resource_id`, `date_quality` of `release` or `observed`, `sha256`) are two shapes of one row. The adapter maps the names (TH10) and nothing else: a
`date_quality` word outside the `PinRef` list is left empty and said so (the mapping of `exact` is UNVERIFIED), the licence class and the attribution
string have
no place in a `PinRef` and are listed as dropped, and going back needs an attribution and a class from a table the caller holds. Research use only.
"""

from __future__ import annotations

from collections.abc import Mapping
from hashlib import sha256
from typing import Any, Optional

from genoarch_dossier.constants import RUO_NOTICE, RUO_NOTICE_SHA256_PREFIX
from genoarch_schema.stage import PinRef
from pydantic import ValidationError

from .decisions import Settings, assumed, default_settings, require_built
from .errors import ExtRefused

REF_DATE_QUALITY = ("release", "observed")
DROPPED = ("licence_class", "attribution_req")


def shared_notice_ok(settings: Optional[Settings] = None) -> bool:
    """True when the notice that the report package prints is the shared one, byte for byte (D-S17-1 at its default); refuses the unbuilt option `copy`."""
    s = settings or default_settings()
    require_built(s, "s17_core")
    from genoarch_report import RUO_NOTICE as report_notice

    return report_notice == RUO_NOTICE and sha256(RUO_NOTICE.encode("utf-8")).hexdigest().startswith(RUO_NOTICE_SHA256_PREFIX)


def input_pin_to_ref(pin: Any, *, settings: Optional[Settings] = None) -> dict[str, Any]:
    """The `PinRef` of an input pin, with the fields that had no place in it. Refuses (`PIN_FIELD_MISSING`) a pin that `PinRef` itself rejects."""
    s = settings or default_settings()
    if not isinstance(pin, Mapping):
        raise ExtRefused("PIN_FIELD_MISSING")
    quality = pin.get("date_quality")
    mapped = quality if quality in REF_DATE_QUALITY else None
    try:
        ref = PinRef(
            pin_id=pin.get("pin_id"),
            resource_id=pin.get("resource"),
            version_label=pin.get("version_label"),
            published_at=pin.get("published_at"),
            date_quality=mapped if pin.get("published_at") else None,
            sha256=pin.get("sha256"),
        )
    except ValidationError:
        raise ExtRefused("PIN_FIELD_MISSING") from None
    return {
        "ref": ref.model_dump(),
        "dropped": [k for k in DROPPED if k in pin],
        "date_quality_unmapped": quality is not None and mapped is None,
        "default_assumed": assumed(s, "D-S17-1"),
    }


def ref_to_input_pin(ref: PinRef, *, attribution_by_resource: Mapping[str, str], class_by_resource: Mapping[str, str], retrieved_at: str) -> dict[str, Any]:
    """An input pin from a `PinRef`: the attribution string, the licence class and the retrieval date come from the caller and are never made up."""
    if not isinstance(retrieved_at, str) or not retrieved_at:
        raise ExtRefused("PIN_FIELD_MISSING")
    attribution, klass = attribution_by_resource.get(ref.resource_id), class_by_resource.get(ref.resource_id)
    if not attribution or not klass:
        raise ExtRefused("PIN_ATTRIBUTION_UNKNOWN")
    return {
        "pin_id": ref.pin_id,
        "resource": ref.resource_id,
        "version_label": ref.version_label,
        "published_at": ref.published_at,
        "retrieved_at": retrieved_at,
        "licence_class": klass,
        "attribution_req": attribution,
    }


__all__ = ["DROPPED", "REF_DATE_QUALITY", "input_pin_to_ref", "ref_to_input_pin", "shared_notice_ok"]
