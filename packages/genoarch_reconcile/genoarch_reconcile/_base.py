"""Shared pydantic base: immutable, unknown fields refused (the spec contracts are closed)."""
from __future__ import annotations

from datetime import date
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

HpoId = Annotated[str, StringConstraints(pattern=r"^HP:[0-9]{7}$")]
VariantId = Annotated[str, StringConstraints(pattern=r"^[\dXYM]+-\d+-[ACGT]+-[ACGT]+$")]  # S05 section 2: S03/S04 id, chrom-pos-ref-alt
DiseaseId = Annotated[str, StringConstraints(pattern=r"^[A-Za-z]+:[0-9]+$")]  # S05 section 2
Prob = Annotated[float, Field(ge=0, le=1)]
Label = Annotated[str, StringConstraints(min_length=1, max_length=200)]


class Strict(BaseModel):
    """Closed, immutable model. Python-side validation is the validator of record; the JSON examples are checked against it in the tests."""

    # An error names the place, never the value (a value may be a genotype or a name).
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)


def dump(model: BaseModel) -> dict:
    """Plain JSON-ready dictionary of a model (dates as ISO text, enums as values)."""
    return model.model_dump(mode="json")


__all__ = ["DiseaseId", "HpoId", "Label", "Prob", "Strict", "VariantId", "date", "dump"]
