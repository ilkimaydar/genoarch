"""Shared base model for the models of this package: frozen, no extra fields, and validation errors never echo the offending value."""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class StrictModel(BaseModel):
    """The same settings as the `genoarch_schema` base model (which keeps its own in a private module)."""

    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True, populate_by_name=True)
