"""Shared base model and coded types.

Every pattern uses explicit character classes ([0-9], not \\d) so that pydantic's regex engine, Python's `re` and ECMAScript
agree on what a pattern accepts. Python's `re` lets `$` match before a trailing newline; pydantic's engine does not.
Consumers that validate with Python's `jsonschema` should therefore not rely on `$` to reject a trailing newline.
"""
from __future__ import annotations

import re
from typing import Annotated, Any, Optional, Union

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StrictFloat, StrictInt, StringConstraints, ValidationError


class StrictModel(BaseModel):
    """Frozen, no extra fields, and validation errors never echo the offending input value."""

    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True, populate_by_name=True)


HpoId = Annotated[str, StringConstraints(pattern=r"^HP:[0-9]{7}$")]
Sha256Hex = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
Sha256Prefixed = Annotated[str, StringConstraints(pattern=r"^sha256:[0-9a-f]{64}$")]
HmacPrefixed = Annotated[str, StringConstraints(pattern=r"^hmac-sha256:[0-9a-f]{64}$")]
SpecHash = Annotated[str, StringConstraints(pattern=r"^(sha256|hmac-sha256):[0-9a-f]{64}$")]
# A lower-case snake token: stage names, resolves_with actions, provider names. No free text.
Token = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{1,47}$")]
IsoDate = Annotated[str, StringConstraints(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")]
IsoDateTimeZ = Annotated[str, StringConstraints(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$")]
# A non-negative JSON number: an integer or a finite float, never a string or a bool. The constraint sits on each member so that the exported
# JSON Schema carries `minimum` (pydantic drops constraints that sit on the union itself).
Quantity = Union[Annotated[StrictInt, Field(ge=0)], Annotated[StrictFloat, Field(ge=0, allow_inf_nan=False)]]

_SAFE_PATH_PART = re.compile(r"^[A-Za-z0-9_\[\]-]{1,40}$")


def safe_error_paths(error: ValidationError, limit: int = 20) -> list[str]:
    """Field paths of a pydantic ValidationError, never the values.

    A path part that is not a short identifier-like token is replaced by `<invalid_key>`, because a dictionary key
    can itself carry a value. An error with no location is reported as `<model>`.
    """
    paths: set[str] = set()
    for item in error.errors(include_input=False, include_url=False):
        parts: list[Any] = list(item["loc"])
        if not parts:
            paths.add("<model>")
            continue
        paths.add(".".join(str(p) if _SAFE_PATH_PART.match(str(p)) else "<invalid_key>" for p in parts))
    return sorted(paths)[:limit]


def _unique(items: list) -> list:
    keys = [item.model_dump_json() if isinstance(item, BaseModel) else item for item in items]
    if len(set(keys)) != len(keys):
        raise ValueError("items must be unique")
    return items


def unique_list(item_type: Any, max_length: int, *, sort: bool = False) -> Any:
    """A list of at most `max_length` distinct items (duplicates are an error), optionally sorted; exported with `uniqueItems`."""
    checks = [AfterValidator(_unique)] + ([AfterValidator(sorted)] if sort else [])
    return Annotated[(list[item_type], Field(max_length=max_length, json_schema_extra={"uniqueItems": True}), *checks)]


def sorted_unique_list(item_type: Any, *, min_length: int = 0, max_length: Optional[int] = None) -> Any:
    """A list normalised to sorted distinct items (duplicates are removed, not rejected), so equal sets hash alike.

    The length bounds count the list as given, before duplicates are removed, so they match the `minItems` and `maxItems` of the exported schema.
    """
    return Annotated[list[item_type], Field(min_length=min_length, max_length=max_length), AfterValidator(lambda items: sorted(set(items)))]
