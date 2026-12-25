"""Typed request and response envelopes, the provenance stamp and the mapping from an abstention to a stage status.

Every envelope carries the model revision (never a branch name such as `main`), the licence class, the retrieval date and a provenance stamp: the
SHA-256 of the canonical JSON of the fields that identify what was asked of which model under which terms. The stamp can be recomputed from the
envelope itself (`verify_stamp`), so a changed field is detectable. The retrieval date is always injected by the caller; nothing here reads a clock.

The three abstentions of the brief are statuses of the response envelope:

* `ABSTAINED_MODEL_UNAVAILABLE` - the model could not be reached (no transport, network off, no recorded response, provider error);
* `BLOCKED_BY_LICENCE` - the gate refused (deny, needs_human, or a conditional the platform cannot meet);
* `NEEDS_USER_KEY` - the only thing missing is the end user's own key.

`stage_mapping` says how each maps onto IMP01's stage statuses (A10: BLOCKED means a required upstream stage failed, DENIED means a licence or quota
refused the call before it was made).
"""
from __future__ import annotations

from typing import Any, Dict, Literal, Optional, Tuple

from genoarch_schema.canonical import sha256_hex
from pydantic import field_validator, model_validator

from ._base import IsoDate, Sha256Prefixed, ShortText, StrictModel, Text, Token
from .credentials import CredentialRef
from .gate import Decision, ResolveAction
from .hygiene import scan_text
from .vocab import (
    ABSTENTION_STATUSES,
    SL06_REASON_CODES,
    CallMode,
    LicenceClass,
    ReasonCode,
    ResponseStatus,
    Verdict,
    revision_problem,
)

ENVELOPE_VERSION = 1
PlatformLetter = Literal["A", "B", "C", "D", "U"]


def _check_revision(value: str) -> str:
    problem = revision_problem(value)
    if problem is not None:
        raise ValueError(problem)
    return value


def _check_payload(value: Dict[str, Any]) -> Dict[str, Any]:
    """A payload must be canonical JSON and carry no secret or e-mail address in any string."""
    try:
        sha256_hex(value)
    except Exception:  # noqa: BLE001 - the canonicaliser's own message could quote a value
        raise ValueError("the payload is not canonical JSON (finite numbers, string keys, no sets or bytes)") from None

    def walk(item: Any) -> None:
        if isinstance(item, str):
            if scan_text(item, allow_urls=True):
                raise ValueError("a payload string trips a secret or identifier screen")
        elif isinstance(item, dict):
            for key, part in item.items():
                walk(key)
                walk(part)
        elif isinstance(item, (list, tuple)):
            for part in item:
                walk(part)

    walk(value)
    return value


def compute_input_hash(model_id: str, route: str, payload: Dict[str, Any]) -> str:
    return "sha256:" + sha256_hex({"model_id": model_id, "payload": payload, "route": route})


class Provenance(StrictModel):
    """Who asked what of which model under which terms, and a stamp over all of it."""

    stamp: Sha256Prefixed
    adapter: Token
    adapter_version: ShortText
    model_id: Token
    model_revision: ShortText
    licence_class: LicenceClass
    registry_digest: Sha256Prefixed
    input_hash: Sha256Prefixed
    retrieval_date: IsoDate
    licence_read_date: IsoDate
    synthetic: bool = False

    _revision = field_validator("model_revision")(_check_revision)


def compute_stamp(
    *,
    adapter: str,
    adapter_version: str,
    model_id: str,
    model_revision: str,
    licence_class: str,
    registry_digest: str,
    input_hash: str,
    retrieval_date: str,
    licence_read_date: str,
    synthetic: bool,
) -> str:
    return "sha256:" + sha256_hex(
        {
            "adapter": adapter,
            "adapter_version": adapter_version,
            "input_hash": input_hash,
            "licence_class": licence_class,
            "licence_read_date": licence_read_date,
            "model_id": model_id,
            "model_revision": model_revision,
            "registry_digest": registry_digest,
            "retrieval_date": retrieval_date,
            "synthetic": synthetic,
        }
    )


def make_provenance(
    *,
    adapter: str,
    adapter_version: str,
    model_id: str,
    model_revision: str,
    licence_class: LicenceClass,
    registry_digest: str,
    input_hash: str,
    retrieval_date: str,
    licence_read_date: str,
    synthetic: bool,
) -> Provenance:
    stamp = compute_stamp(
        adapter=adapter, adapter_version=adapter_version, model_id=model_id, model_revision=model_revision, licence_class=licence_class.value,
        registry_digest=registry_digest, input_hash=input_hash, retrieval_date=retrieval_date, licence_read_date=licence_read_date, synthetic=synthetic,
    )
    return Provenance(
        stamp=stamp, adapter=adapter, adapter_version=adapter_version, model_id=model_id, model_revision=model_revision, licence_class=licence_class,
        registry_digest=registry_digest, input_hash=input_hash, retrieval_date=retrieval_date, licence_read_date=licence_read_date, synthetic=synthetic,
    )


def verify_stamp(provenance: Provenance) -> bool:
    """True when the stamp matches the other provenance fields."""
    return provenance.stamp == compute_stamp(
        adapter=provenance.adapter, adapter_version=provenance.adapter_version, model_id=provenance.model_id, model_revision=provenance.model_revision,
        licence_class=provenance.licence_class.value, registry_digest=provenance.registry_digest, input_hash=provenance.input_hash,
        retrieval_date=provenance.retrieval_date, licence_read_date=provenance.licence_read_date, synthetic=provenance.synthetic,
    )


class RequestEnvelope(StrictModel):
    """A prepared request. It holds a credential reference (kind and provider), never a key."""

    envelope_version: Literal[1] = 1
    kind: Literal["request"] = "request"
    model_id: Token
    adapter: Token
    route: Token
    model_revision: ShortText
    licence_class: LicenceClass
    platform_class: PlatformLetter
    retrieval_date: IsoDate
    call_mode: CallMode
    payload: Dict[str, Any]
    input_hash: Sha256Prefixed
    credential_ref: CredentialRef
    provenance: Provenance
    taint: Tuple[Token, ...] = ()
    unverified_keys: Tuple[ShortText, ...] = ()
    synthetic: bool = False

    _revision = field_validator("model_revision")(_check_revision)
    _payload = field_validator("payload")(_check_payload)

    @model_validator(mode="after")
    def _consistent(self) -> "RequestEnvelope":
        if self.input_hash != compute_input_hash(self.model_id, self.route, self.payload):
            raise ValueError("input_hash does not match the payload")
        p = self.provenance
        if (p.model_id, p.model_revision, p.licence_class, p.input_hash, p.retrieval_date, p.synthetic) != (
            self.model_id, self.model_revision, self.licence_class, self.input_hash, self.retrieval_date, self.synthetic,
        ):
            raise ValueError("provenance disagrees with the envelope")
        if not verify_stamp(p):
            raise ValueError("the provenance stamp does not match its fields")
        return self


class ResponseEnvelope(StrictModel):
    """The outcome of a call: a parsed result (`OK`) or one of the three abstentions, each with the terms it was made under."""

    envelope_version: Literal[1] = 1
    kind: Literal["response"] = "response"
    status: ResponseStatus
    model_id: Token
    adapter: Token
    model_revision: ShortText
    licence_class: LicenceClass
    platform_class: PlatformLetter
    retrieval_date: IsoDate
    call_mode: CallMode
    input_hash: Sha256Prefixed
    provenance: Provenance
    result: Optional[Dict[str, Any]] = None
    reason_code: Optional[ReasonCode] = None
    reason: Optional[Text] = None
    reason_tags: Tuple[ShortText, ...] = ()
    resolves_with: Tuple[ResolveAction, ...] = ()
    labels: Tuple[ShortText, ...] = ()
    taint: Tuple[Token, ...] = ()
    obligations: Tuple[Text, ...] = ()
    unverified_keys: Tuple[ShortText, ...] = ()
    synthetic: bool = False

    _revision = field_validator("model_revision")(_check_revision)

    @model_validator(mode="after")
    def _consistent(self) -> "ResponseEnvelope":
        if self.status == ResponseStatus.OK:
            if self.result is None or self.reason_code is not None or self.resolves_with:
                raise ValueError("an OK response carries a result and no reason code")
            _check_payload(self.result)
        else:
            if self.result is not None or self.reason_code is None or not self.reason:
                raise ValueError("an abstention carries a reason code and a reason, and no result")
            expected = {
                ResponseStatus.NEEDS_USER_KEY: {ReasonCode.BYOK_MISSING},
                ResponseStatus.ABSTAINED_MODEL_UNAVAILABLE: {ReasonCode.MODEL_UNAVAILABLE},
            }.get(self.status)
            if expected is not None and self.reason_code not in expected:
                raise ValueError("the reason code does not fit the abstention status")
            if self.status == ResponseStatus.BLOCKED_BY_LICENCE and self.reason_code in (ReasonCode.OK, ReasonCode.MODEL_UNAVAILABLE):
                raise ValueError("a licence block needs a licence or terms reason code")
        p = self.provenance
        if (p.model_id, p.model_revision, p.licence_class, p.input_hash, p.retrieval_date, p.synthetic) != (
            self.model_id, self.model_revision, self.licence_class, self.input_hash, self.retrieval_date, self.synthetic,
        ):
            raise ValueError("provenance disagrees with the envelope")
        if not verify_stamp(p):
            raise ValueError("the provenance stamp does not match its fields")
        return self

    @property
    def is_abstention(self) -> bool:
        return self.status in ABSTENTION_STATUSES


def status_for_decision(decision: Decision) -> ResponseStatus:
    """The abstention a non-allow gate decision becomes: NEEDS_USER_KEY when the end user's own key is the only thing missing, else BLOCKED_BY_LICENCE."""
    if decision.verdict == Verdict.ALLOW:
        raise ValueError("an allow decision is not an abstention")
    codes = {outcome.reason_code for outcome in decision.outcomes}
    if codes == {ReasonCode.BYOK_MISSING}:
        return ResponseStatus.NEEDS_USER_KEY
    return ResponseStatus.BLOCKED_BY_LICENCE


class StageMapping(StrictModel):
    """How a response maps onto IMP01's stage statuses and records (see PATCH_NOTES: `model_unavailable` is a proposed new abstention reason)."""

    stage_status: Literal["SUCCEEDED", "DENIED", "ABSTAINED"]
    denial_code: Optional[str] = None
    denial_kind: Optional[Literal["sl06", "other"]] = None
    abstention_reason: Optional[str] = None
    resolves_with: Tuple[ResolveAction, ...] = ()
    basis: ShortText


def stage_mapping(response: ResponseEnvelope) -> StageMapping:
    """OK is SUCCEEDED. A licence block or a missing user key is DENIED (SL06 4.6: refused before the call, not a failure). An unavailable model is
    ABSTAINED with the proposed reason `model_unavailable` (SL06 4.6 says ABSTAINED with zero charge; SF6 4.1(5) says FAILED for infrastructure, which
    stays an open decision for the integration agent)."""
    if response.status == ResponseStatus.OK:
        return StageMapping(stage_status="SUCCEEDED", basis="the call returned a parsed result")
    if response.status == ResponseStatus.ABSTAINED_MODEL_UNAVAILABLE:
        return StageMapping(
            stage_status="ABSTAINED", abstention_reason="model_unavailable", resolves_with=response.resolves_with,
            basis="SL06 section 4.6: a model that cannot be reached abstains and is not charged; SF6 4.1(5) would say FAILED (infrastructure)",
        )
    code = (response.reason_code or ReasonCode.LICENCE_FORBIDS).value
    return StageMapping(
        stage_status="DENIED", denial_code=code, denial_kind="sl06" if code in {c.value for c in SL06_REASON_CODES} else "other",
        resolves_with=response.resolves_with, basis="A10 section 2.3: DENIED means a licence or quota refused the call before it was made",
    )


def to_denial(response: ResponseEnvelope):
    """An IMP01 `Denial` for a DENIED response. Raises `ValueError` for any other status."""
    from genoarch_schema.runs import Denial

    mapping = stage_mapping(response)
    if mapping.stage_status != "DENIED" or mapping.denial_code is None:
        raise ValueError("only a licence block or a missing key maps to a denial")
    detail = " ".join((response.reason or mapping.denial_code).split())[:300]
    return Denial(code=mapping.denial_code, detail=detail, resolves_with=[item.to_schema() for item in response.resolves_with])


__all__ = [
    "ENVELOPE_VERSION", "Provenance", "RequestEnvelope", "ResponseEnvelope", "StageMapping", "compute_input_hash", "compute_stamp", "make_provenance",
    "stage_mapping", "status_for_decision", "to_denial", "verify_stamp",
]

