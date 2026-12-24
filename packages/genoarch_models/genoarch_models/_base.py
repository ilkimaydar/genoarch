"""Shared base model and coded types (a small local copy of the genoarch_schema pattern, so that no private module of that package is imported)."""
from __future__ import annotations

import re
from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, StringConstraints


class StrictModel(BaseModel):
    """Frozen, no extra fields, and validation errors never echo the offending input value."""

    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True, populate_by_name=True)


def _real_date(value: str) -> str:
    datetime.strptime(value, "%Y-%m-%d")
    return value


# Explicit character classes ([0-9], not \d) so that pydantic's regex engine and Python's `re` agree on what a pattern accepts.
Token = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{1,47}$")]
IsoDate = Annotated[str, StringConstraints(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$"), AfterValidator(_real_date)]
Sha256Prefixed = Annotated[str, StringConstraints(pattern=r"^sha256:[0-9a-f]{64}$")]
Text = Annotated[str, StringConstraints(min_length=1, max_length=1200)]
ShortText = Annotated[str, StringConstraints(min_length=1, max_length=240)]

_WORD = re.compile(r"\S+")


def word_count(text: str) -> int:
    return len(_WORD.findall(text))
