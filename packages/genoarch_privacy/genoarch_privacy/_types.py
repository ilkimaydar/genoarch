"""Shared base model and coded types for the privacy models.

Every pattern uses explicit character classes ([0-9], not \\d) so that pydantic's regex engine, Python's `re` and ECMAScript agree on what a
pattern accepts. Validation errors never echo the offending input: a privacy request holds free text, so an error message must not repeat it.
"""
from __future__ import annotations

import re
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, StringConstraints, ValidationError


class StrictModel(BaseModel):
    """Frozen, no extra fields, and validation errors never echo the offending input value."""

    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True, populate_by_name=True)


Sha256Hex = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
IsoDate = Annotated[str, StringConstraints(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")]
# A lower-case token for service names, as in the F1 `processors_allowed` items.
ServiceName = Annotated[str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9._-]{1,39}$")]
TextId = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_.:-]{1,64}$")]
CaseId = Annotated[str, StringConstraints(pattern=r"^case_[0-9a-z]{8,26}$")]  # the SF1 CGR case id form
GovernanceId = Annotated[str, StringConstraints(pattern=r"^gov_[0-9a-z]{8,26}$")]
LangTag = Annotated[str, StringConstraints(pattern=r"^[a-z]{2,3}(?:-[A-Za-z0-9]{2,8}){0,3}$")]
CorpusId = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,63}$")]

_SAFE_PATH_PART = re.compile(r"^(?:[A-Za-z0-9_\[\]-]{1,40}|<unknown_field>)$")


def safe_error_paths(error: ValidationError, limit: int = 20) -> list[str]:
    """Field paths of a pydantic ValidationError, never the values.

    A path part that is not a short identifier-like token is replaced by `<invalid_key>`, because a dictionary key can itself carry a value, and the key
    of an unexpected field is replaced by `<unknown_field>`.
    """
    paths: set[str] = set()
    for item in error.errors(include_input=False, include_url=False):
        parts: list[Any] = list(item["loc"])
        if not parts:
            paths.add("<model>")
            continue
        if item.get("type") == "extra_forbidden":  # the unknown key is input, not a field name of ours
            parts[-1] = "<unknown_field>"
        paths.add(".".join(str(p) if _SAFE_PATH_PART.match(str(p)) else "<invalid_key>" for p in parts))
    return sorted(paths)[:limit]
