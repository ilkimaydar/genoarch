"""Genoarch model and service adapter layer (research use only): capability registry, operator and licence gate, key handling and offline adapters.

Nothing here makes a live model call, creates an account or a key, accepts terms or runs inference. The pieces:

* `registry` - the capability registry (`data/models.json`, one evidence-cited entry per model or service) and its validating loader;
* `gate` - `can_call(model_id, operator_profile, end_user_context)` answers allow, conditional, needs_human or deny, with a reason code
  and typed `resolves_with`;
* `credentials` - key sources that never store, log or serialise a key;
* `transport` - the guarded transport (refuses unless GENOARCH_ALLOW_NETWORK=1 and has no network code) and a replay transport for SYNTHETIC fixtures;
* `envelope` - typed request and response envelopes with model revision, licence class, retrieval date and a provenance stamp;
* `adapters` - the `ModelAdapter` contract and thin offline adapters for CellGemma, AlphaGenome, MedGemma, AlphaMissense lookups and
  the AlphaFold Server hand-off;
* `estimator` - cost and quota bands from the sourced HF01 and A6 tables;
* `matrix` - the byte-stable model matrix with the corrections to the owner's original matrix.
"""
from ._version import __version__
from .adapters import (
    ADAPTERS,
    SYNTHETIC_REVISION,
    AlphaFoldServerAdapter,
    AlphaGenomeAdapter,
    AlphaMissenseAdapter,
    CellGemmaAdapter,
    LocalTableTransport,
    MedGemmaAdapter,
    ModelAdapter,
    get_adapter,
)
from .credentials import CredentialRef, CredentialSource, NoCredential, PlatformHeldKey, SecretValue, SessionUserKey
from .envelope import Provenance, RequestEnvelope, ResponseEnvelope, stage_mapping, status_for_decision, to_denial, verify_stamp
from .errors import (
    AdapterInputError,
    CredentialError,
    EstimateError,
    ModelsError,
    NetworkDisabledError,
    NoLiveTransportError,
    RegistryError,
    ReplayMissError,
    ResponseParseError,
    TransportError,
    UnknownModelError,
)
from .estimator import check_caps, estimate_job, estimate_step, estimate_zerogpu, get_cost_table, hub_rate_limit
from .gate import Decision, EndUserContext, OperatorProfile, ResolveAction, can_call, can_call_all
from .matrix import build_matrix, check_matrix, render_json, render_markdown, write_matrix
from .registry import EvidenceRef, ModelEntry, Registry, get_registry, load_registry, parse_registry
from .transport import GuardedTransport, ReplayTransport, Transport, TransportRequest, TransportResponse, load_fixture, network_allowed, require_network_allowed
from .vocab import (
    CallMode,
    CredentialKind,
    Funding,
    LicenceClass,
    MayCall,
    ModelKind,
    OperatorKind,
    OrgType,
    ReasonCode,
    ResponseStatus,
    RuleCode,
    Verdict,
)

__all__ = [
    "ADAPTERS", "SYNTHETIC_REVISION", "AdapterInputError", "AlphaFoldServerAdapter", "AlphaGenomeAdapter", "AlphaMissenseAdapter", "CallMode",
    "CellGemmaAdapter", "CredentialError", "CredentialKind", "CredentialRef", "CredentialSource", "Decision", "EndUserContext", "EstimateError",
    "EvidenceRef", "Funding", "GuardedTransport", "LicenceClass", "LocalTableTransport", "MayCall", "MedGemmaAdapter", "ModelAdapter", "ModelEntry",
    "ModelKind", "ModelsError", "NetworkDisabledError", "NoCredential", "NoLiveTransportError", "OperatorKind", "OperatorProfile", "OrgType",
    "PlatformHeldKey", "Provenance", "ReasonCode", "Registry", "RegistryError", "ReplayMissError", "ReplayTransport", "RequestEnvelope", "ResolveAction",
    "ResponseEnvelope", "ResponseParseError", "ResponseStatus", "RuleCode", "SecretValue", "SessionUserKey", "Transport", "TransportError",
    "TransportRequest", "TransportResponse", "UnknownModelError", "Verdict", "__version__", "build_matrix", "can_call", "can_call_all", "check_caps",
    "check_matrix", "estimate_job", "estimate_step", "estimate_zerogpu", "get_adapter", "get_cost_table", "get_registry", "hub_rate_limit", "load_fixture",
    "load_registry", "network_allowed", "parse_registry", "render_json", "render_markdown", "require_network_allowed", "stage_mapping",
    "status_for_decision", "to_denial", "verify_stamp", "write_matrix",
]
