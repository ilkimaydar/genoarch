"""Shared base: immutable closed models whose validation errors never repeat the input, notices, canonical hashing (one function, TH11 default)."""

from __future__ import annotations

import re
from typing import Annotated, Any

from genoarch_dag.hashing import canonical_json, sha256_hex
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError

SYNTHETIC_NOTICE = "SYNTHETIC, not a real person"  # R13 brief item 7: first line of a text example, `synthetic_notice` of a JSON example
RUO_NOTICE = "Research use only. Not a diagnosis, not clinical advice, not a test order."  # same sentence as genoarch_reconcile.constants.RUO_NOTICE
Prob = Annotated[float, Field(ge=0, le=1)]
Short = Annotated[str, StringConstraints(min_length=1, max_length=200)]
ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:/-]{0,79}$")
Id = Annotated[str, StringConstraints(pattern=ID_PATTERN.pattern)]  # an identifier, never free text


class Strict(BaseModel):
    """Closed, immutable; `hide_input_in_errors` keeps an invalid value out of the error text (VER13-002)."""

    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)


def safe_id(text: str) -> str:
    """The text itself when it has the shape of an identifier, else a fixed marker (free text is never echoed into a result)."""
    return text if ID_PATTERN.match(text) else "<non-identifier>"


def dump(model: BaseModel) -> dict[str, Any]:
    """JSON-ready dictionary of a model (dates as ISO text, enums as values)."""
    return model.model_dump(mode="json")


def digest(obj: Any) -> str:
    """SHA-256 of the canonical JSON of `obj` (the `genoarch_dag` function, so every package hashes alike)."""
    return sha256_hex(obj)


def error_places(error: ValidationError) -> list[str]:
    """Dotted field paths of a validation error, never the values (a dictionary key can itself carry a value, so long or odd parts are masked)."""
    places: set[str] = set()
    for item in error.errors(include_input=False, include_url=False):
        parts = [str(p) if len(str(p)) <= 40 and str(p).replace("_", "").replace("[", "").replace("]", "").isalnum() else "<masked>" for p in item["loc"]]
        places.add(".".join(parts) or "<model>")
    return sorted(places)[:20]


__all__ = ["ID_PATTERN", "Id", "Prob", "RUO_NOTICE", "SYNTHETIC_NOTICE", "Short", "Strict", "canonical_json", "digest", "dump", "error_places", "safe_id"]
