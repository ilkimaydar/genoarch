"""Registry views: a per-case summary, a JSON export and a Beacon-shaped use-limit view (SF1 backlog task 11, section 2 "consent and data-use registry").

The registry is the set of governance records plus these views. No view holds free text: ids, enumerations, counts, hashes and the DUO ids with their labels.
The labels come from `genoarch_gov.display_label`, whose table marks every label UNVERIFIED (the full DUO labels were not read), so the label text is a
display aid and never a verified fact. The Beacon shape is SF1 section 3's own list of fields (id, label, required version, modifiers): LICENCE-flagged,
read from the spec only, not checked against the Beacon v2 schema or its repository terms (UNVERIFIED), so the view is "Beacon-shaped" and claims no
conformance.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Iterable, Optional

import genoarch_gov as gov
from genoarch_schema import canonical_json

from .attestation import is_live
from .constants import LABEL_UNVERIFIED

BEACON_SHAPE_STATUS = LABEL_UNVERIFIED


def beacon_duo_data_use(record: Any) -> list[dict[str, Any]]:
    """`duoDataUse` items: `id`, `label`, `version` (the DUO release the item requires) and `modifiers` (each with `id` and `label`). An unusable
    record gives an empty list."""
    loaded, _rejection = gov.load_record(record)
    if loaded is None:
        return []
    data = gov.record_data(loaded)
    items = []
    for item in data["use_limits"]["duo"]:
        items.append(
            {
                "id": item["id"],
                "label": gov.display_label(item["id"]),
                "version": item["version"],
                "modifiers": [{"id": m["id"], "label": gov.display_label(m["id"])} for m in item["modifiers"]],
            }
        )
    return items


def case_summary(record: Any, now: datetime) -> Optional[dict[str, Any]]:
    """One row for the registry: the stage-facing projection, plus the use-limit ids, the retention days, and counts of attestations and register entries.

    Returns None for an unusable record. Dates in the row are the record's own; nothing here is a legal conclusion.
    """
    loaded, _rejection = gov.load_record(record)
    if loaded is None:
        return None
    data = gov.record_data(loaded)
    view = gov.project(record).as_dict()
    return {
        **view,
        "case_id": data["case_id"],
        "governance_id": data["governance_id"],
        "record_version": data["record_version"],
        "purge_after_days": data["retention"]["purge_after_days"],
        "duo_ids": sorted({d["id"] for d in data["use_limits"]["duo"]} | {m["id"] for d in data["use_limits"]["duo"] for m in d["modifiers"]}),
        "attestations_total": len(data["attestations"]),
        "attestations_live": sum(1 for a in data["attestations"] if is_live(a, now)),
        "access_register_entries": len(data["access_register"]),
        "processors_allowed": sorted(data["processors_allowed"]),
        "duo_release_pinned": gov.PINNED_RELEASE,
    }


def registry_export(records: Iterable[Any], now: datetime, *, synthetic: bool = False) -> str:
    """The registry as canonical JSON text: one summary per usable record, sorted by governance id and version; unusable records are counted, not listed.

    With `synthetic=True` the export carries the top-level `synthetic_notice`, for example files.
    """
    rows, skipped = [], 0
    for record in records:
        row = case_summary(record, now)
        if row is None:
            skipped += 1
        else:
            rows.append(row)
    rows.sort(key=lambda r: (r["governance_id"], r["record_version"]))
    body: dict[str, Any] = {"beacon_shape_status": BEACON_SHAPE_STATUS, "records": rows, "skipped_unusable": skipped}
    if synthetic:
        from .constants import SYNTHETIC_NOTICE

        body["synthetic_notice"] = SYNTHETIC_NOTICE
    return canonical_json(body)
