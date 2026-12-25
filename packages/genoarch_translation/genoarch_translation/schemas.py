"""JSON Schemas generated from the contract models (S15 task 1, SB12-01).

The schemas are derived, never hand-written, so they cannot drift from the models: ``dossier_schema()`` describes the output document, ``input_schema()``
the input document and ``block_schema(stage)`` one of the six blocks. Every model forbids extra fields, so each schema has ``additionalProperties: false``.
The drafts in the specification folders (``s15_dossier.schema.json`` and ``s15_input.schema.json``) are not used and not compared.
"""

from __future__ import annotations

from typing import Any, Dict

from .dossier import Dossier, DossierInput
from .models import BLOCK_MODELS


def dossier_schema() -> Dict[str, Any]:
    """The schema of a rendered dossier (what ``render_json`` writes)."""
    return Dossier.model_json_schema()


def input_schema() -> Dict[str, Any]:
    """The schema of the input document read by ``assemble_from_dict``."""
    return DossierInput.model_json_schema(by_alias=True)


def block_schema(stage: str) -> Dict[str, Any]:
    """The schema of one block: ``stage`` is ``S15b`` to ``S15g``."""
    return BLOCK_MODELS[stage].model_json_schema()


__all__ = ["block_schema", "dossier_schema", "input_schema"]
