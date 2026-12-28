"""genoarch_resources: resource register, licence conflicts, version pins and a content-addressed cache.

Research use only. The package reads the licence registers of the project (L02A, L02B and the dataset registers), answers
which resources a stage may use and what stands in the way, lists the rows that wait for a person, pins releases by checksum
and generates ``docs/LICENCE_REGISTER.md``. It never accepts terms, applies for access or reaches the network unless
``GENOARCH_ALLOW_NETWORK=1`` is set. It is information for the owner, not legal advice.
"""

from .asof import ON_OR_BEFORE, STRICTLY_BEFORE, Selection, pick_per_series, select_release
from .cache import CacheClient, sha256_file
from .conflicts import field_conflicts, natural_key
from .declare import DEFAULT_DECLARATIONS, ResourceDeclarations, resource, resources_of
from .docs import check_licence_register, render_licence_register, write_licence_register
from .enums import CommercialUse, Cost, DatedReleases, IntendedUse, Kind, LicenceClass, OwnerActionKind, ReachableVia, Severity, Status, Tri
from .errors import (
    AmbiguousReleaseError,
    CacheCorruptionError,
    CacheMissError,
    DownloadInterruptedError,
    DuplicateResourceError,
    FetchError,
    HashMismatchError,
    NetworkRefusedError,
    NoSnapshotError,
    OfflineMissError,
    PinNotFoundError,
    RangeNotSatisfiableError,
    RegisterValidationError,
    ReleaseNotAllowedError,
    ResourcesError,
    SizeMismatchError,
    TransientFetchError,
    UnknownResourceError,
    ValidationIssue,
)
from .fetch import FetchResponse, HttpFetcher, network_allowed, require_network_allowed
from .loaders import LoadResult, SourceInfo, load_file
from .models import Conflict, OwnerAction, Pin, Resource
from .register import Register
from .rules import Rule, load_rules

__version__ = "0.1.0"

__all__ = [
    "AmbiguousReleaseError",
    "CacheClient",
    "CacheCorruptionError",
    "CacheMissError",
    "CommercialUse",
    "Conflict",
    "Cost",
    "DEFAULT_DECLARATIONS",
    "DatedReleases",
    "DownloadInterruptedError",
    "DuplicateResourceError",
    "FetchError",
    "FetchResponse",
    "HashMismatchError",
    "HttpFetcher",
    "IntendedUse",
    "Kind",
    "LicenceClass",
    "LoadResult",
    "NetworkRefusedError",
    "NoSnapshotError",
    "ON_OR_BEFORE",
    "OfflineMissError",
    "OwnerAction",
    "OwnerActionKind",
    "Pin",
    "PinNotFoundError",
    "RangeNotSatisfiableError",
    "ReachableVia",
    "Register",
    "RegisterValidationError",
    "ReleaseNotAllowedError",
    "Resource",
    "ResourceDeclarations",
    "ResourcesError",
    "Rule",
    "STRICTLY_BEFORE",
    "Selection",
    "Severity",
    "SizeMismatchError",
    "SourceInfo",
    "Status",
    "Tri",
    "TransientFetchError",
    "UnknownResourceError",
    "ValidationIssue",
    "check_licence_register",
    "field_conflicts",
    "load_file",
    "load_rules",
    "natural_key",
    "network_allowed",
    "pick_per_series",
    "render_licence_register",
    "require_network_allowed",
    "resource",
    "resources_of",
    "select_release",
    "sha256_file",
    "write_licence_register",
]
