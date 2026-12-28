"""Shared base model and coded types for the QA contracts.

Every pattern uses explicit character classes so that pydantic's regex engine, Python's `re` and JSON Schema agree.
"""
from __future__ import annotations

from typing import Annotated, Optional, Union

from genoarch_schema.case import identifier_shape
from pydantic import BaseModel, ConfigDict, Field, StrictFloat, StrictInt, StringConstraints


class StrictModel(BaseModel):
    """Frozen, no extra fields, and validation errors never echo the offending input value."""

    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True, populate_by_name=True)


# Identifiers: criterion ids (S01-A1, EVAL-LEAKAGE, S08-a), case ids (SYN-014, T2-SYN-0001), release ids (R1-rc2-SYNTHETIC), record ids.
Ident = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")]
IsoDate = Annotated[str, StringConstraints(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")]
# A hash reference: a full SHA-256, a placeholder in a synthetic example, or the shortened display form the SL10 example uses for a real pin.
HashRef = Annotated[
    str,
    StringConstraints(
        pattern=r"^([0-9a-f]{64}|sha256:[0-9a-f]{64}|SYNTHETIC[A-Za-z0-9-]{0,48}|[0-9a-f]{8}\.\.\.[0-9a-f]{4,5}( \(shortened in this example\))?)$"
    ),
]
Sha256Full = Annotated[str, StringConstraints(pattern=r"^(sha256:)?[0-9a-f]{64}$")]
# Visible text: no control characters (no newline or tab either); bounded because it is stored in records and printed in notes.
Text = Annotated[str, StringConstraints(min_length=1, max_length=2000, pattern=r"^[^\x00-\x1f\x7f]+$")]
ShortText = Annotated[str, StringConstraints(min_length=1, max_length=300, pattern=r"^[^\x00-\x1f\x7f]+$")]
Share = Annotated[float, Field(ge=0.0, le=1.0, allow_inf_nan=False)]
SignedShare = Annotated[float, Field(ge=-1.0, le=1.0, allow_inf_nan=False)]
FiniteFloat = Annotated[StrictFloat, Field(allow_inf_nan=False)]
Measured = Optional[Union[StrictInt, FiniteFloat, ShortText]]


def screen_free_text(text: Optional[str]) -> Optional[str]:
    """Return `text` unchanged, or raise ValueError when it looks like an email address, government number or record number."""
    if text is not None and identifier_shape(text, digit_runs=False, phone=False) is not None:
        raise ValueError("free text must not look like an email address, government number or record number")
    return text
