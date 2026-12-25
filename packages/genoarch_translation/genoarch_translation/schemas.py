"""JSON Schemas generated from the contract models (S15 task 1, SB12-01).

The schemas are derived, never hand-written, so they cannot drift from the models: ``dossier_schema()`` describes the output document, ``input_schema()``
the input document and ``block_schema(stage)`` one of the six blocks. Every model forbids extra fields, so each schema has ``additionalProperties: false``.
The drafts in the specification folders (``s15_dossier.schema.json`` and ``s15_input.schema.json``) are not used and not compared.
"""

from __future__ import annotations

import copy
from functools import lru_cache
from typing import Any, Dict

from .dossier import Dossier, DossierInput
from .models import BLOCK_MODELS


@lru_cache(maxsize=None)
def _generate(name: str) -> Dict[str, Any]:
    if name == "dossier":
        return Dossier.model_json_schema()
    if name == "input":
        return DossierInput.model_json_schema(by_alias=True)
    return BLOCK_MODELS[name].model_json_schema()


def dossier_schema() -> Dict[str, Any]:
    """The schema of a rendered dossier (what ``render_json`` writes). Generated once per process; each call returns a copy."""
    return copy.deepcopy(_generate("dossier"))


def input_schema() -> Dict[str, Any]:
    """The schema of the input document read by ``assemble_from_dict``."""
    return copy.deepcopy(_generate("input"))


def block_schema(stage: str) -> Dict[str, Any]:
    """The schema of one block: ``stage`` is ``S15b`` to ``S15g``."""
    return copy.deepcopy(_generate(stage))


__all__ = ["block_schema", "dossier_schema", "input_schema"]
