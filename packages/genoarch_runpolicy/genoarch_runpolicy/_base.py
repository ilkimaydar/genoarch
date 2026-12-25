"""Shared base for the closed contract objects: frozen, unknown fields refused, rejected input never echoed in an error."""
from pydantic import BaseModel, ConfigDict


class Closed(BaseModel):
    """A closed object: no extra fields, immutable, and a validation error does not repeat the rejected value."""

    model_config = ConfigDict(frozen=True, extra="forbid", hide_input_in_errors=True)
