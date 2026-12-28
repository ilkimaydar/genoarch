"""The offline adapters. `ADAPTERS` maps an adapter name to its class; `get_adapter` builds one."""
from __future__ import annotations

from typing import Dict, Optional, Type

from ..errors import UnknownModelError
from ..registry import Registry
from .alphafold_server import AlphaFoldServerAdapter
from .alphagenome import AlphaGenomeAdapter
from .alphamissense import AlphaMissenseAdapter, LocalTableTransport
from .base import SYNTHETIC_REVISION, AdapterDescription, ModelAdapter
from .cellgemma import CellGemmaAdapter
from .medgemma import MedGemmaAdapter

ADAPTERS: Dict[str, Type[ModelAdapter]] = {
    CellGemmaAdapter.adapter_name: CellGemmaAdapter,
    AlphaGenomeAdapter.adapter_name: AlphaGenomeAdapter,
    MedGemmaAdapter.adapter_name: MedGemmaAdapter,
    AlphaMissenseAdapter.adapter_name: AlphaMissenseAdapter,
    AlphaFoldServerAdapter.adapter_name: AlphaFoldServerAdapter,
}


def get_adapter(name: str, registry: Optional[Registry] = None) -> ModelAdapter:
    """An adapter instance by name. Raises `UnknownModelError` for a name that has no adapter."""
    cls = ADAPTERS.get(name)
    if cls is None:
        raise UnknownModelError("no adapter has that name")
    return cls(registry)


__all__ = [
    "ADAPTERS", "SYNTHETIC_REVISION", "AdapterDescription", "AlphaFoldServerAdapter", "AlphaGenomeAdapter", "AlphaMissenseAdapter", "CellGemmaAdapter",
    "LocalTableTransport", "MedGemmaAdapter", "ModelAdapter", "get_adapter",
]
