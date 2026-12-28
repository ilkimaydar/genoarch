"""Shared base model, text constants and small helpers for genoarch_collab_training_ext.

Research use only. Everything here is label and text handling; nothing computes a scientific result.
"""

from __future__ import annotations

import re
from typing import Annotated, Any

from genoarch_prov import NOTICE as RUO_NOTICE
from genoarch_review import allowed
from pydantic import BaseModel, ConfigDict, StringConstraints

__all__ = ["EXAMPLE_HEADER", "RUO_NOTICE", "Hex64", "Id", "StrictModel", "md_cell", "role_allowed"]

# The R13 brief (item 7): every text example file starts with this line, every JSON example carries it in `synthetic_notice`.
EXAMPLE_HEADER = "SYNTHETIC, not a real person"

Id = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$")]
Hex64 = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]


class StrictModel(BaseModel):
    """Frozen, no extra fields, and a validation error never repeats the input value (a canary in a field must not travel into a message)."""

    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True, populate_by_name=True)


_CELL_SPECIAL = re.compile(r"([\\|`])")
_CONTROL = re.compile(r"[\x00-\x1f\x7f]+")


def md_cell(value: Any) -> str:
    """Make a value safe to place in a Markdown table cell: control characters become one space, pipes, backticks and backslashes are escaped."""
    return _CELL_SPECIAL.sub(r"\\\1", _CONTROL.sub(" ", str(value)).strip())


def role_allowed(action: str, role: str) -> bool:
    """`genoarch_review.allowed` without its KeyError that repeats an unknown value (review finding VER15-29): an unknown role or action is simply not
    allowed."""
    try:
        return allowed(action, role)
    except KeyError:
        return False
