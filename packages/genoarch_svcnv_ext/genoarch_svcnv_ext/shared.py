"""Shared SX3 pieces (SX3-01; OWNER decision SX3-D4, built under its default `add_now`): the closed `resolves_with` list, the eight SI1 message rows
and the A10 entries.

`genoarch_casebook` already holds the eight fixed abstentions (`TEMPLATES`), the four new `resolves_with` members and the forbidden keys. This module
adds what depends on the owner's
open choice: whether the four new members are in the closed list yet. Under `add_now` (DEFAULT_ASSUMED, SX3 §10 SX3-D4) they are; under `defer` they
wait for OD-044 and every row that
needs one is marked `deferred`. Nothing here edits the register or the schema package: the rows are proposals for the SI1 register, listed in PATCH_NOTES.md.
"""

from __future__ import annotations

from typing import Any

from genoarch_casebook import RESOLVES_NEW, RESOLVES_REUSED, forbidden_key_paths, message_rows

from .decisions import DEFAULT_SETTINGS, DecisionSettings


def resolves_with_members(settings: DecisionSettings = DEFAULT_SETTINGS) -> tuple[str, ...]:
    """The closed `resolves_with` members this build may use: the three reused ones, plus the four new ones under `add_now`."""
    return RESOLVES_REUSED + (RESOLVES_NEW if settings.resolves_with_enum == "add_now" else ())


def closed_resolves_with(token: str, settings: DecisionSettings = DEFAULT_SETTINGS) -> bool:
    """True when `token` is a member of the closed list under `settings`."""
    return token in resolves_with_members(settings)


def si1_message_rows(settings: DecisionSettings = DEFAULT_SETTINGS) -> list[dict[str, Any]]:
    """The eight message rows for the SI1 register (SX3 §5), each with the status of its `resolves_with` member under SX3-D4."""
    rows = []
    for row in message_rows():
        listed = closed_resolves_with(row["resolves_with"], settings)
        rows.append(
            {**row, "resolves_with_status": "in_closed_list" if listed else "deferred_to_OD-044", "decision": "SX3-D4", "label": settings.label_of("SX3-D4")}
        )
    return rows


def a10_entries(settings: DecisionSettings = DEFAULT_SETTINGS) -> dict[str, Any]:
    """The proposed A10 entries: each reason with its A10 reason class (`none` for the two page-level 17f refusals) and each new member with its
    status; labelled DEFAULT_ASSUMED."""
    reasons = [{"reason": row["reason"], "a10": row["a10"], "platform_value": None if row["a10"] == "none" else row["a10"]} for row in message_rows()]
    members = [{"member": member, "status": "proposed" if settings.resolves_with_enum == "add_now" else "blocked_by_OD-044"} for member in RESOLVES_NEW]
    return {"reasons": reasons, "new_members": members, "default_assumed": settings.stamp("SX3-D4")}


def closed_model_paths(obj: Any) -> list[str]:
    """Paths of forbidden keys (`diagnosis`, `dose`, `route`, `eligibility`, `recommendation`, `name`, `contact` and the rest of the closed set)
    anywhere in `obj` (SX3 §2)."""
    return forbidden_key_paths(obj)
