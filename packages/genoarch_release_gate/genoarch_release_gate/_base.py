"""Shared base model and coded types for the contracts of this package.

The base model is frozen, forbids extra fields and never echoes an offending input value in an error. Patterns use explicit character classes so that
pydantic, Python's `re` and JSON Schema agree (the same convention as `genoarch_qa`, written again here so that no private module of a sibling is
imported).
"""

from __future__ import annotations

from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints

SYNTHETIC_NOTICE = "SYNTHETIC, not a real person"


class StrictModel(BaseModel):
    """Frozen, no extra fields, and validation errors never echo the offending input value."""

    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)


Ident = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")]
IsoDate = Annotated[str, StringConstraints(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")]
ShortText = Annotated[str, StringConstraints(min_length=1, max_length=300, pattern=r"^[^\x00-\x1f\x7f]+$")]
Sha40 = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{40}$")]
