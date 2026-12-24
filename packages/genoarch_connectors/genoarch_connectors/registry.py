"""The list of adapters, their policies and the default live transport."""

from __future__ import annotations

from typing import Any

from .adapters.alphafold_server import AlphaFoldServerPreparer
from .adapters.base import Adapter
from .adapters.chembl import ChemblMechanism, ChemblTargetByUniprot
from .adapters.ensembl import EnsemblLookupSymbol, EnsemblVepRegion
from .adapters.europepmc import EuropePmcSearch
from .adapters.monarch import MonarchAssociations, MonarchSemsimCompare
from .adapters.ncbi import NcbiEFetch, NcbiESearch, NcbiESummary
from .adapters.opentargets import OpenTargetsAssociations
from .adapters.uniprot import UniProtEntry, UniProtSearch
from .hosts import HOST_INTERVALS_S
from .policy import AdapterPolicy
from .transports import LiveTransport

ADAPTER_CLASSES: tuple[type[Adapter], ...] = (
    EuropePmcSearch,
    NcbiESearch,
    NcbiESummary,
    NcbiEFetch,
    EnsemblLookupSymbol,
    EnsemblVepRegion,
    UniProtEntry,
    UniProtSearch,
    OpenTargetsAssociations,
    ChemblTargetByUniprot,
    ChemblMechanism,
    MonarchAssociations,
    MonarchSemsimCompare,
)
ADAPTERS: dict[str, type[Adapter]] = {cls.name: cls for cls in ADAPTER_CLASSES}
PREPARERS: dict[str, type[AlphaFoldServerPreparer]] = {AlphaFoldServerPreparer.name: AlphaFoldServerPreparer}


def get_adapter(name: str) -> Adapter:
    """A new instance of the adapter registered under `name`. Unknown names raise KeyError."""
    return ADAPTERS[name]()


def all_policies() -> dict[str, AdapterPolicy]:
    """Policy of every adapter and preparer, by name."""
    policies = {name: cls.policy for name, cls in ADAPTERS.items()}
    policies.update({name: cls.policy for name, cls in PREPARERS.items()})
    return policies


def default_live_transport(**overrides: Any) -> LiveTransport:
    """A LiveTransport with this package's per-host gaps and its host allow-list. Still refuses unless GENOARCH_ALLOW_NETWORK=1."""
    settings: dict[str, Any] = {"host_intervals_s": HOST_INTERVALS_S, "allowed_hosts": tuple(HOST_INTERVALS_S)}
    settings.update(overrides)
    return LiveTransport(**settings)
