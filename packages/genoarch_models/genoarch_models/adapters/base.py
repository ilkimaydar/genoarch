"""The adapter contract: `ModelAdapter` and the helpers every adapter shares.

An adapter turns a validated input into a provider-neutral request, sends it over an injected transport and parses the reply into an envelope. It never
holds a key (a `CredentialSource` is passed per call), never reads the clock (the retrieval date is passed in), never touches the network (the default
transport refuses unless `GENOARCH_ALLOW_NETWORK=1` and then still has nothing to forward to) and never decides licence questions itself (`can_call`
does, and `call` asks it first).

The four abstract methods are the contract:

* `describe()` - what the adapter is, which route names it uses, what it needs and which of its keys are UNVERIFIED;
* `validate_input(raw)` - raw mapping to a typed, frozen input, or `AdapterInputError` naming field paths (never values);
* `prepare_request(validated, ...)` - a `RequestEnvelope` with the payload, hashes and provenance;
* `parse_response(body, request)` - a `ResponseEnvelope`, or `ResponseParseError` naming keys (never values).

The wire format of every provider is UNVERIFIED in this layer: no plan file gives a request or response schema for CellGemma, AlphaGenome, MedGemma or
AlphaFold Server, so payload and body keys are this package's own names, listed in `unverified_keys` of every envelope.
"""
from __future__ import annotations

import re
from abc import ABC, abstractmethod
from typing import Any, ClassVar, Mapping, Optional, Tuple, Type, TypeVar

from pydantic import BaseModel, ValidationError

from .._base import IsoDate, ShortText, StrictModel, Token
from .._version import __version__
from ..credentials import CredentialSource, NoCredential
from ..envelope import (
    RequestEnvelope,
    ResponseEnvelope,
    compute_input_hash,
    make_provenance,
    status_for_decision,
)
from ..errors import (
    AdapterInputError,
    CredentialError,
    NetworkDisabledError,
    NoLiveTransportError,
    ReplayMissError,
    ResponseParseError,
    TransportError,
)
from ..gate import Decision, EndUserContext, OperatorProfile, ResolveAction, can_call
from ..hygiene import scan_text
from ..registry import ModelEntry, Registry, get_registry
from ..transport import GuardedTransport, Transport, TransportRequest
from ..vocab import (
    ActionName,
    Actor,
    CallMode,
    CredentialKind,
    LicenceClass,
    MayCall,
    ModelKind,
    ReasonCode,
    ResponseStatus,
    RevisionPolicy,
    revision_problem,
)

SYNTHETIC_REVISION = "0" * 40  # a plainly fake revision (the null object id): fixtures never carry a real model revision
_HEX40 = re.compile(r"^[0-9a-f]{40}$")
T = TypeVar("T", bound=BaseModel)


class AdapterDescription(StrictModel):
    """A summary of one adapter, built from the class constants and the registry entry."""

    adapter: Token
    model_id: Token
    name: ShortText
    kind: ModelKind
    execution: ShortText
    routes: Tuple[Token, ...]
    input_fields: Tuple[ShortText, ...]
    output_fields: Tuple[ShortText, ...]
    required_credential: CredentialKind
    licence_class: LicenceClass
    platform_class: ShortText
    may_call: MayCall
    revision_policy: RevisionPolicy
    revision_pinned: Optional[ShortText] = None
    unverified_keys: Tuple[ShortText, ...]
    registry_digest: ShortText
    licence_read_date: IsoDate
    notes: Tuple[ShortText, ...] = ()


def validation_message(error: ValidationError, limit: int = 12) -> str:
    """Field paths and rule messages from a pydantic error: never the offending values."""
    lines = []
    for item in error.errors(include_input=False, include_url=False):
        location = ".".join(str(part) for part in item["loc"]) or "<input>"
        lines.append(f"{location}: {item['msg']}")
    return "; ".join(sorted(set(lines))[:limit])


def check_free_text(text: str, field: str) -> str:
    """Refuse free text that looks like an e-mail address, a secret or a personal identifier. Names the field and the screen, never the text."""
    from genoarch_schema import identifier_shape

    hits = scan_text(text, allow_urls=True)
    kind = identifier_shape(text, digit_runs=False, phone=False)
    if kind is not None:
        hits.append(kind)
    if hits:
        raise AdapterInputError(f"{field}: the text trips the {', '.join(sorted(set(hits)))} screen; remove the identifier before use")
    return text


def safe_input_hash(model_id: str, raw: Any) -> str:
    """A hash of the raw input for envelopes built before validation; a value that cannot be canonicalised hashes as an empty input."""
    try:
        payload = dict(raw) if isinstance(raw, Mapping) else {}
        return compute_input_hash(model_id, "unvalidated", payload)
    except Exception:  # noqa: BLE001 - the canonicaliser's message could quote a value
        return compute_input_hash(model_id, "unvalidated", {})


class ModelAdapter(ABC):
    """Base class of the offline adapters. Subclasses set the class constants and implement the four abstract methods."""

    adapter_name: ClassVar[str]
    model_id: ClassVar[str]
    routes: ClassVar[Tuple[str, ...]]
    required_credential: ClassVar[CredentialKind] = CredentialKind.NONE
    unverified_keys: ClassVar[Tuple[str, ...]] = ()
    input_fields: ClassVar[Tuple[str, ...]] = ()
    output_fields: ClassVar[Tuple[str, ...]] = ()
    execution: ClassVar[str] = "provider-neutral request over an injected transport"

    def __init__(self, registry: Optional[Registry] = None) -> None:
        self.registry = registry if registry is not None else get_registry()
        self.entry: ModelEntry = self.registry.get(self.model_id)

    # ---- the contract -------------------------------------------------------------------------------------------------------
    @abstractmethod
    def describe(self) -> AdapterDescription:
        """What this adapter is and needs."""

    @abstractmethod
    def validate_input(self, raw: Mapping[str, Any]) -> BaseModel:
        """A typed input or `AdapterInputError`."""

    @abstractmethod
    def prepare_request(
        self,
        validated: BaseModel,
        *,
        retrieval_date: str,
        model_revision: Optional[str] = None,
        credential: Optional[CredentialSource] = None,
        call_mode: CallMode = CallMode.PLATFORM_CALL,
        synthetic: bool = False,
    ) -> RequestEnvelope:
        """A request envelope for the validated input."""

    @abstractmethod
    def parse_response(self, body: Mapping[str, Any], request: RequestEnvelope) -> ResponseEnvelope:
        """A response envelope for a provider body, or `ResponseParseError`."""

    # ---- shared helpers -----------------------------------------------------------------------------------------------------
    def _describe(self, notes: Tuple[str, ...] = ()) -> AdapterDescription:
        entry = self.entry
        return AdapterDescription(
            adapter=self.adapter_name, model_id=entry.id, name=entry.name, kind=entry.kind, execution=self.execution, routes=self.routes,
            input_fields=self.input_fields, output_fields=self.output_fields, required_credential=self.required_credential,
            licence_class=entry.licence.klass, platform_class=entry.platform_class, may_call=entry.may_call.value,
            revision_policy=entry.revision.policy, revision_pinned=entry.revision.pinned, unverified_keys=self.unverified_keys,
            registry_digest=self.registry.digest, licence_read_date=entry.date_read, notes=notes,
        )

    def _validate(self, model: Type[T], raw: Mapping[str, Any]) -> T:
        if not isinstance(raw, Mapping):
            raise AdapterInputError("<input>: the input must be a mapping of field names to values")
        try:
            return model.model_validate(dict(raw))
        except ValidationError as error:
            raise AdapterInputError(validation_message(error)) from None

    def resolve_revision(self, model_revision: Optional[str]) -> str:
        """The revision to stamp: the caller's, else the registry's pin. A branch name or floating label is refused, and so is a missing revision."""
        value = model_revision if model_revision is not None else self.entry.revision.pinned
        if value is None:
            raise AdapterInputError("model_revision: none is pinned in the registry, so the caller must supply one (a branch name such as main is refused)")
        problem = revision_problem(value)
        if problem is not None:
            raise AdapterInputError(f"model_revision: {problem}")
        if self.entry.revision.policy == RevisionPolicy.HUB_COMMIT_AT_DOWNLOAD and not _HEX40.match(value):
            raise AdapterInputError("model_revision: a Hub commit pin is 40 hexadecimal characters")
        return value

    def _build_request(
        self,
        route: str,
        payload: Mapping[str, Any],
        *,
        retrieval_date: str,
        model_revision: Optional[str],
        credential: Optional[CredentialSource],
        call_mode: CallMode,
        synthetic: bool,
        extra_unverified: Tuple[str, ...] = (),
    ) -> RequestEnvelope:
        if route not in self.routes:
            raise AdapterInputError("route: this adapter has no such route")
        revision = self.resolve_revision(model_revision)
        source = credential if credential is not None else NoCredential()
        data = dict(payload)
        input_hash = compute_input_hash(self.model_id, route, data)
        provenance = make_provenance(
            adapter=self.adapter_name, adapter_version=__version__, model_id=self.model_id, model_revision=revision, licence_class=self.entry.licence.klass,
            registry_digest=self.registry.digest, input_hash=input_hash, retrieval_date=retrieval_date, licence_read_date=self.entry.date_read,
            synthetic=synthetic,
        )
        return RequestEnvelope(
            model_id=self.model_id, adapter=self.adapter_name, route=route, model_revision=revision, licence_class=self.entry.licence.klass,
            platform_class=self.entry.platform_class, retrieval_date=retrieval_date, call_mode=call_mode, payload=data, input_hash=input_hash,
            credential_ref=source.reference(), provenance=provenance, taint=tuple(sorted(self.entry.taint)),
            unverified_keys=tuple(self.unverified_keys) + tuple(extra_unverified), synthetic=synthetic,
        )

    def _response(
        self,
        request: RequestEnvelope,
        result: Mapping[str, Any],
        *,
        labels: Tuple[str, ...] = (),
        obligations: Optional[Tuple[str, ...]] = None,
    ) -> ResponseEnvelope:
        """An OK envelope for a parsed result, carrying the request's revision, licence class, retrieval date and a fresh stamp."""
        provenance = request.provenance
        return ResponseEnvelope(
            status=ResponseStatus.OK, model_id=request.model_id, adapter=request.adapter, model_revision=request.model_revision,
            licence_class=request.licence_class, platform_class=request.platform_class, retrieval_date=request.retrieval_date, call_mode=request.call_mode,
            input_hash=request.input_hash, provenance=provenance, result=dict(result), labels=labels, taint=request.taint,
            obligations=tuple(self.entry.obligations) if obligations is None else obligations, unverified_keys=request.unverified_keys,
            synthetic=request.synthetic,
        )

    def _abstention(
        self,
        status: ResponseStatus,
        *,
        reason_code: ReasonCode,
        reason: str,
        input_hash: str,
        retrieval_date: str,
        call_mode: CallMode,
        model_revision: Optional[str],
        tags: Tuple[str, ...] = (),
        resolves_with: Tuple[ResolveAction, ...] = (),
        taint: Tuple[str, ...] = (),
        synthetic: bool = False,
    ) -> ResponseEnvelope:
        # An abstention may be built before any revision is known; the label says so and still is not a branch name.
        revision = model_revision if model_revision is not None and revision_problem(model_revision) is None else (self.entry.revision.pinned or "not_pinned")
        if revision_problem(revision) is not None:  # pragma: no cover - a pinned registry value is validated at load time
            revision = "not_pinned"
        provenance = make_provenance(
            adapter=self.adapter_name, adapter_version=__version__, model_id=self.model_id, model_revision=revision, licence_class=self.entry.licence.klass,
            registry_digest=self.registry.digest, input_hash=input_hash, retrieval_date=retrieval_date, licence_read_date=self.entry.date_read,
            synthetic=synthetic,
        )
        return ResponseEnvelope(
            status=status, model_id=self.model_id, adapter=self.adapter_name, model_revision=revision, licence_class=self.entry.licence.klass,
            platform_class=self.entry.platform_class, retrieval_date=retrieval_date, call_mode=call_mode, input_hash=input_hash, provenance=provenance,
            reason_code=reason_code, reason=reason, reason_tags=tags, resolves_with=resolves_with, taint=taint, unverified_keys=self.unverified_keys,
            synthetic=synthetic,
        )

    def blocked_response(
        self, decision: Decision, *, raw_input: Any, retrieval_date: str, model_revision: Optional[str] = None, synthetic: bool = False
    ) -> ResponseEnvelope:
        """The abstention for a gate decision that is not an allow (BLOCKED_BY_LICENCE, or NEEDS_USER_KEY when only the user's own key is missing)."""
        status = status_for_decision(decision)
        return self._abstention(
            status, reason_code=decision.reason_code, reason=decision.reason, input_hash=safe_input_hash(self.model_id, raw_input),
            retrieval_date=retrieval_date, call_mode=decision.call_mode, model_revision=model_revision, tags=decision.reason_tags,
            resolves_with=decision.resolves_with, taint=decision.taint, synthetic=synthetic,
        )

    def unavailable_response(
        self, cause: str, *, request: Optional[RequestEnvelope], raw_input: Any, retrieval_date: str, call_mode: CallMode, synthetic: bool = False
    ) -> ResponseEnvelope:
        """ABSTAINED_MODEL_UNAVAILABLE: the model could not be reached or its answer could not be read. `cause` is a fixed tag, never an exception text."""
        return self._abstention(
            ResponseStatus.ABSTAINED_MODEL_UNAVAILABLE, reason_code=ReasonCode.MODEL_UNAVAILABLE,
            reason=f"{self.entry.name} could not be reached or its reply could not be read ({cause}); no result was produced.",
            input_hash=request.input_hash if request is not None else safe_input_hash(self.model_id, raw_input), retrieval_date=retrieval_date,
            call_mode=call_mode, model_revision=request.model_revision if request is not None else None, tags=(cause,), taint=tuple(sorted(self.entry.taint)),
            synthetic=request.synthetic if request is not None else synthetic,
        )

    # ---- the flow -----------------------------------------------------------------------------------------------------------
    def call(
        self,
        raw_input: Mapping[str, Any],
        *,
        operator: OperatorProfile,
        context: EndUserContext,
        retrieval_date: str,
        credential: Optional[CredentialSource] = None,
        transport: Optional[Transport] = None,
        model_revision: Optional[str] = None,
        synthetic: bool = False,
    ) -> ResponseEnvelope:
        """Gate, validate, prepare, send, parse. A refusal or an unreachable model comes back as an abstention envelope; bad input raises.

        The gate sees the credential the source really holds, not what the context claims: a context that says "session key" with no key behind it
        is treated as no key.
        """
        source = credential if credential is not None else NoCredential()
        held = source.kind if source.available() else CredentialKind.NONE
        effective = context.model_copy(update={"credential": held})
        decision = can_call(self.model_id, operator, effective, registry=self.registry)
        if not decision.allowed:
            return self.blocked_response(decision, raw_input=raw_input, retrieval_date=retrieval_date, model_revision=model_revision, synthetic=synthetic)
        validated = self.validate_input(raw_input)
        transport = transport if transport is not None else GuardedTransport()
        request = self.prepare_request(
            validated, retrieval_date=retrieval_date, model_revision=model_revision, credential=source, call_mode=effective.call_mode,
            synthetic=synthetic or bool(getattr(transport, "synthetic", False)),
        )
        sent = TransportRequest(
            model_id=request.model_id, route=request.route, payload=request.payload, credential=source, model_revision=request.model_revision
        )

        def unavailable(cause: str) -> ResponseEnvelope:
            return self.unavailable_response(cause, request=request, raw_input=raw_input, retrieval_date=retrieval_date, call_mode=request.call_mode)

        try:
            reply = transport.send(sent)
        except CredentialError:
            if self.required_credential == CredentialKind.NONE:
                return unavailable("credential_unusable")
            return self._abstention(
                ResponseStatus.NEEDS_USER_KEY, reason_code=ReasonCode.BYOK_MISSING,
                reason=f"{self.entry.name} needs the end user's own key, and the key held for this session can no longer be used.",
                input_hash=request.input_hash, retrieval_date=retrieval_date, call_mode=request.call_mode, model_revision=request.model_revision,
                tags=("credential_unusable",),
                resolves_with=(ResolveAction(action=ActionName.ADD_BYOK_KEY, provider=source.provider, target=self.model_id, actor=Actor.USER),),
                taint=tuple(sorted(self.entry.taint)), synthetic=request.synthetic,
            )
        except NetworkDisabledError:
            return unavailable("network_disabled")
        except NoLiveTransportError:
            return unavailable("no_live_transport")
        except ReplayMissError:
            return unavailable("no_recorded_response")
        except TransportError:
            return unavailable("transport_error")
        if not 200 <= reply.status < 300:
            return unavailable("provider_status_5xx" if reply.status >= 500 else "provider_status_4xx" if reply.status >= 400 else "provider_status_other")
        try:
            return self.parse_response(reply.body, request)
        except ResponseParseError:
            return unavailable("unparseable_response")


def require_mapping(body: Any, what: str = "response body") -> Mapping[str, Any]:
    if not isinstance(body, Mapping):
        raise ResponseParseError(f"{what} is not an object")
    return body


def require_keys(body: Mapping[str, Any], keys: Tuple[str, ...]) -> None:
    missing = [key for key in keys if key not in body]
    if missing:
        raise ResponseParseError("the response body lacks the key(s): " + ", ".join(missing))


def reject_unknown_keys(body: Mapping[str, Any], allowed: Tuple[str, ...]) -> None:
    extra = sorted(str(key) for key in body if key not in allowed)
    if extra:
        raise ResponseParseError("the response body has unexpected key(s): " + ", ".join(extra[:8]))

