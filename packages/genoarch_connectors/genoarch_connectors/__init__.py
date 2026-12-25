"""Connectors for public APIs behind an injected transport.

Adapters build requests and parse responses; a transport sends. Tests use `ReplayTransport` with stored fixtures. The live transport
refuses to run unless GENOARCH_ALLOW_NETWORK=1. See README.md for a runnable example and for what this package does not do.
"""

from __future__ import annotations

from .adapters.alphafold_server import AlphaFoldServerHandoff, AlphaFoldServerPreparer, NonCommercialAttestation
from .adapters.chembl import ChemblMechanism, ChemblTargetByUniprot
from .adapters.ensembl import EnsemblLookupSymbol, EnsemblVepRegion
from .adapters.europepmc import EuropePmcSearch
from .adapters.monarch import MonarchAssociations, MonarchSemsimCompare
from .adapters.ncbi import NcbiEFetch, NcbiESearch, NcbiESummary
from .adapters.opentargets import OpenTargetsAssociations
from .adapters.uniprot import UniProtEntry, UniProtSearch
from .client import fetch
from .errors import ConnectorError
from .fixtures_io import RECORDED, SYNTHETIC, Fixture, load_directory
from .registry import ADAPTERS, PREPARERS, all_policies, default_live_transport, get_adapter
from .results import ConnectorResult, format_timestamp
from .transports import LiveTransport, RecordingTransport, ReplayTransport, Transport

__version__ = "0.1.0"

__all__ = [
    "ADAPTERS",
    "PREPARERS",
    "RECORDED",
    "SYNTHETIC",
    "AlphaFoldServerHandoff",
    "AlphaFoldServerPreparer",
    "ChemblMechanism",
    "ChemblTargetByUniprot",
    "ConnectorError",
    "ConnectorResult",
    "EnsemblLookupSymbol",
    "EnsemblVepRegion",
    "EuropePmcSearch",
    "Fixture",
    "LiveTransport",
    "MonarchAssociations",
    "MonarchSemsimCompare",
    "NcbiEFetch",
    "NcbiESearch",
    "NcbiESummary",
    "NonCommercialAttestation",
    "OpenTargetsAssociations",
    "RecordingTransport",
    "ReplayTransport",
    "Transport",
    "UniProtEntry",
    "UniProtSearch",
    "__version__",
    "all_policies",
    "default_live_transport",
    "fetch",
    "format_timestamp",
    "get_adapter",
    "load_directory",
]
