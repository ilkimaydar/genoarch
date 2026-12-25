"""Shared base model, coded types and text helpers for genoarch_training.

Research use only. Everything here is label and text handling; nothing computes a scientific result.
"""

from __future__ import annotations

import re
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, StringConstraints

SYNTHETIC = "SYNTHETIC"
# SL11 section 2 (DemoCase), policy file `labelling.first_key`: every label starts with this word; the example header of the R12 brief is the long form.
EXAMPLE_HEADER = "SYNTHETIC, not a real person"
# The banner text of the shipped demo case and of `synthetic_case_policy.json` (`labelling.ui`).
UI_BANNER = "Synthetic example: generated from disease descriptions, not from a person"
DEFECT_SENTENCE = "We have no plain-language text for this yet"  # SL11 section 5 and the catalogue's `no_card_fallback`

Ident = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")]
StageName = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{0,62}$")]
ShortText = Annotated[str, StringConstraints(min_length=1, max_length=400, pattern=r"^[^\x00-\x1f\x7f]+$")]
IsoDate = Annotated[str, StringConstraints(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")]
HashRef = Annotated[str, StringConstraints(pattern=r"^sha256:[0-9a-f]{64}$")]


class StrictModel(BaseModel):
    """Frozen, no extra fields, and validation errors never echo the offending input value."""

    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True, populate_by_name=True)


_MD_SPECIAL = re.compile(r"([\\`*_\[\]<>&|#~])")
_CONTROL = re.compile(r"[\x00-\x1f\x7f]+")


def md_text(value: Any) -> str:
    """Escape a value for use in Markdown prose or a table cell: control characters become one space, and every Markdown or HTML special is escaped.

    Everything that comes from data goes through this function (or `md_code`), so a stored string such as an HTML tag stays visible text when a Markdown
    renderer allows raw HTML. The package writes no HTML itself.
    """
    text = _CONTROL.sub(" ", str(value)).strip()
    return _MD_SPECIAL.sub(r"\\\1", text)


def md_code(value: Any) -> str:
    """Wrap a value as inline code, with a fence longer than any run of backticks inside it (control characters become a space)."""
    text = _CONTROL.sub(" ", str(value)).strip() or " "
    longest = max((len(run) for run in re.findall(r"`+", text)), default=0)
    fence = "`" * (longest + 1)
    pad = " " if text.startswith("`") or text.endswith("`") else ""
    return f"{fence}{pad}{text}{pad}{fence}"


def is_unverified(value: str) -> bool:
    """True for an empty string or a string that only says UNVERIFIED (the project's word for a fact nobody has read)."""
    text = value.strip()
    return not text or text.upper().startswith("UNVERIFIED")
