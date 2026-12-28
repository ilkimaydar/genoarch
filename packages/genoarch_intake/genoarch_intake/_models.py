"""Shared base model and the safe field-path helper for the modules that define their own pydantic models.

`genoarch_schema` keeps its base model and `safe_error_paths` in a private module (`_types`). They are small, so they are restated here with the same
settings instead of importing a private name; a test compares the two helpers on the same errors so a drift shows up.
"""
from __future__ import annotations

import re
from typing import Any

from pydantic import BaseModel, ConfigDict, ValidationError


class StrictModel(BaseModel):
    """Frozen, no extra fields, and validation errors never echo the offending input value."""

    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True, populate_by_name=True)


_SAFE_PATH_PART = re.compile(r"^[A-Za-z0-9_\[\]-]{1,40}$")
MAX_PATHS = 20


def safe_path(parts: Any) -> str:
    """A dotted field path from a pydantic `loc`; any part that is not a short identifier-like token becomes `<invalid_key>` (a key can carry a value)."""
    parts = list(parts)
    if not parts:
        return "<model>"
    return ".".join(str(p) if _SAFE_PATH_PART.match(str(p)) else "<invalid_key>" for p in parts)


def safe_error_paths(error: ValidationError, limit: int = MAX_PATHS) -> list[str]:
    """Field paths of a pydantic ValidationError, sorted and capped, never the values. An error with no location is reported as `<model>`."""
    return sorted({safe_path(item["loc"]) for item in error.errors(include_input=False, include_url=False)})[:limit]


__all__ = ["MAX_PATHS", "StrictModel", "safe_error_paths", "safe_path"]
