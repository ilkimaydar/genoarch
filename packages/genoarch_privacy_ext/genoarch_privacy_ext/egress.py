"""`egress_send`: the one choke point every outward payload passes (SF3 section 4.6, task F3-10).

The order is the specification's: F1's gate first (ceiling, `processors_allowed`, `generative_model_use`), then the provider terms table, then S02's
consent ledger, then F3's `assess`; only after all four does the injected transport see a body. By step (section 4.6): E1 a region or a gene symbol only; E2
variant strings only, no HPO terms, text, sex or age; E3 the scored view only. Text is a separate kind and is refused unless the owner turns it on
(D-SF3-1, recommended default A: text never leaves the browser, so `TEXT_TO_SERVER_DEFAULT` is False; every result carries the DEFAULT_ASSUMED label).

Every refusal ends with "Nothing was sent off your device." (F3's own codes) or keeps the gate's own `GOV_` code and message (F1's refusals stay out of F3's
counts, SF3 section 5). A `generalise` verdict is not an abstention: the payload may leave only when the caller says the user accepted the diff
(`accept_diff=True`), and then the body is the view at the level that cleared the limit (`propose_generalisation`), not the view as entered.

The transport is injected. The default one refuses; nothing here opens a connection. A trace callback receives codes and counts, never case content.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable, Mapping, Optional, Protocol, Union

import genoarch_gov as gov
from genoarch_privacy import PrivacyReport, PrivacyRequest, apply_fields, assess
from genoarch_privacy.assess import AssessContext
from genoarch_privacy.constants import SUFFIX
from genoarch_privacy.corpus import CorpusIndex
from genoarch_privacy.fields import GENE_SYMBOL, HGVS_VALUE, plan_fields
from genoarch_privacy.messages import blocked
from pydantic import ValidationError

from ._common import TEXT_TO_SERVER_DEFAULT, assumption_stamp
from .ladder import propose_generalisation
from .terms import DEFAULT_TERMS, ProviderTerms, terms_for

KINDS = ("gene", "region", "variants", "scored_view", "text", "export")
STEP_OF_KIND = {"gene": "E1", "region": "E1", "variants": "E2", "scored_view": "E3", "text": "E3", "export": "E3"}
PAYLOADS_OF_KIND = {"variants": ("variants",), "scored_view": ("hpo", "hpo+gene"), "text": ("text",), "export": ("export",)}
CASE_DERIVED = ("variants", "scored_view", "text", "export")
REGION = re.compile(r"^(?:chr)?(?:[1-9]|1[0-9]|2[0-2]|X|Y|M|MT):[0-9]{1,10}-[0-9]{1,10}$")
GATE_CODE_PREFIX = "GOV_"


class EgressRefused(Exception):
    """The default transport refuses every send."""


class Sender(Protocol):
    def send(self, request: Mapping[str, Any]) -> Any: ...


class RefusingSender:
    """The default transport: it refuses. With GENOARCH_ALLOW_NETWORK=1 it still has nothing to send with (no live transport exists in this package)."""

    def send(self, request: Mapping[str, Any]) -> Any:
        if os.environ.get("GENOARCH_ALLOW_NETWORK") != "1":
            raise EgressRefused("no transport is configured; set GENOARCH_ALLOW_NETWORK=1 and inject one to send")
        raise NotImplementedError("this package has no live transport; inject one")


class RecordingSender:
    """A test transport: keeps every request it was given (a deep copy through JSON-like types) and answers `{"ok": true}`."""

    def __init__(self) -> None:
        self.requests: list[dict[str, Any]] = []

    def send(self, request: Mapping[str, Any]) -> Any:
        self.requests.append(dict(request))
        return {"ok": True}


@dataclass(frozen=True)
class GateDecision:
    allowed: bool
    code: Optional[str]
    message: str
    resolves_with: tuple[str, ...] = ()


class GovRecordGate:
    """F1's gate for one record, through `genoarch_gov.check`. The record, the profile and the clock are injected; nothing is read from the environment."""

    def __init__(self, record: Mapping[str, Any], *, now: datetime, profile: Any = None) -> None:
        self._record, self._now, self._profile = record, now, profile

    def __call__(self, step: str, service: Optional[str], model_kind: Optional[str] = None) -> GateDecision:
        ctx: dict[str, Any] = {"level": step}
        if service is not None:
            ctx["processor"] = service
        checks = [("egress", ctx)] + ([("model_call", {"kind": model_kind})] if model_kind else [])
        for action, context in checks:
            decision = gov.check(self._record, action, context, self._profile, now=self._now)
            if decision.verdict.value not in ("allow", "allow_with_conditions"):
                code = decision.code.value if decision.code is not None else None
                return GateDecision(False, code, decision.message, (decision.resolves_with,) if decision.resolves_with else ())
        return GateDecision(True, None, "allowed")


class Ledger(Protocol):
    def record(self, entry: Mapping[str, Any]) -> None: ...


@dataclass
class EgressLedger:
    """S02's consent ledger (S02 section 4.2: host, endpoint, variant count, rarity breakdown, never genotype-level). It holds counts and names, no
    case content."""

    entries: list[dict[str, Any]] = field(default_factory=list)

    def record(self, entry: Mapping[str, Any]) -> None:
        self.entries.append(dict(entry))

    def to_s02_egress(self) -> Any:
        """The `egress` block of the S02 report (`genoarch_variants.models.Egress`): `requests` and `ledger`."""
        from genoarch_variants.models import Egress

        return Egress(requests=len(self.entries), ledger=list(self.entries))


@dataclass(frozen=True)
class EgressDeps:
    """Everything `egress_send` is given. `allow_text_to_server` is the D-SF3-1 switch; `agreements` names services whose terms bar personal data but
    for which the
    caller records that the needed agreement is on file (the platform cannot check it)."""

    gate: Callable[..., GateDecision]
    corpus: Optional[CorpusIndex] = None
    context: Optional[AssessContext] = None
    sender: Sender = field(default_factory=RefusingSender)
    ledger: Optional[Ledger] = None
    terms: Mapping[str, ProviderTerms] = field(default_factory=lambda: DEFAULT_TERMS)
    allow_text_to_server: bool = TEXT_TO_SERVER_DEFAULT
    agreements: frozenset = frozenset()
    trace: Optional[Callable[[dict[str, Any]], None]] = None


@dataclass(frozen=True)
class EgressResult:
    decision: str  # sent | refused | needs_acceptance
    stage: str  # request | kind | policy | gate | terms | shape | ledger | assess | accept | transport | sent
    code: Optional[str]
    message: str
    resolves_with: tuple[str, ...] = ()
    report: Optional[PrivacyReport] = None
    ledger_entry: Optional[dict[str, Any]] = None
    body: Optional[Any] = None  # the body that was sent; case-derived, for the caller's device only
    assumed: dict[str, Any] = field(default_factory=lambda: assumption_stamp("D-SF3-1"))

    @property
    def sent(self) -> bool:
        return self.decision == "sent"


def _emit(deps: EgressDeps, result: EgressResult, kind: str, step: str, service: Optional[str]) -> EgressResult:
    if deps.trace is not None:
        deps.trace({"decision": result.decision, "stage": result.stage, "code": result.code, "kind": kind, "step": step, "service": service})
    return result


def _refuse(
    stage: str,
    reason: str,
    deps: EgressDeps,
    kind: str,
    step: str,
    service: Optional[str],
    *,
    resolves: tuple[str, ...] = (),
    report: Optional[PrivacyReport] = None,
    ledger_entry: Optional[dict[str, Any]] = None,
) -> EgressResult:
    result = EgressResult("refused", stage, "PRIV_BLOCKED", blocked(reason), resolves or ("keep this case on the device",), report, ledger_entry)
    return _emit(deps, result, kind, step, service)


def _scored_body(request: PrivacyRequest, corpus: Optional[CorpusIndex]) -> tuple[Optional[dict[str, Any]], Optional[str]]:
    """The scored view at the level that clears the limit (`propose_generalisation`), or the reason it cannot be built."""
    plan = plan_fields(request.fields, request.dest.payload)
    if not plan.view.terms and not plan.view.genes:
        return None, "the scored view is empty, so there is nothing to score"
    if corpus is None:
        return None, "no reference set is loaded, so the view cannot be scored"
    proposal = propose_generalisation(corpus, plan.view, request.gov.reid_tau)
    view = proposal.released
    if view is None:
        return None, "no ladder level clears the limit"
    body: dict[str, Any] = {"level": view.level, "terms": list(view.terms), "genes": list(view.genes), "sex": view.sex}
    if view.n_terms is not None:
        body["n_terms"] = view.n_terms
    return body, None


def _case_body(req: PrivacyRequest, kind: str, report: PrivacyReport, deps: EgressDeps) -> tuple[Optional[dict[str, Any]], Optional[str]]:
    if kind == "text":
        return {"kind": kind, "texts": [{"id": t.text_id, "text": t.text} for t in report.redacted]}, None
    if kind == "variants":
        cleaned = apply_fields(req.fields, "variants")
        strings = [v["hgvs"] for v in cleaned.get("variants", []) if isinstance(v.get("hgvs"), str) and HGVS_VALUE.match(v["hgvs"])]
        return ({"kind": kind, "variants": strings}, None) if strings else (None, "a variants payload holds variant strings, and none was found")
    if kind == "export":
        return {"kind": kind, "fields": apply_fields(req.fields, "export")}, None
    body, problem = _scored_body(req, deps.corpus)
    return ({"kind": kind, **body}, None) if body is not None else (None, problem)


def egress_send(
    request: Union[PrivacyRequest, Mapping[str, Any]],
    *,
    kind: str,
    deps: EgressDeps,
    lookup: Optional[str] = None,
    host: Optional[str] = None,
    endpoint: Optional[str] = None,
    rarity_breakdown: Optional[Mapping[str, int]] = None,
    accept_diff: bool = False,
) -> EgressResult:
    """Run the choke point for one outward payload. `lookup` is the gene symbol or region of an E1 call; `host`, `endpoint` and `rarity_breakdown` fill the
    ledger entry of an E2 call (without a rarity breakdown every variant counts as rare, SF3 section 4.4). Returns a result; a refusal never raises."""
    step = STEP_OF_KIND.get(kind, "E3")
    if kind not in KINDS:
        return _refuse("kind", "the payload kind is not one of " + ", ".join(KINDS), deps, kind, step, None)
    try:
        req = request if isinstance(request, PrivacyRequest) else PrivacyRequest.model_validate(request)
    except ValidationError:
        return _refuse("request", "the request is not valid", deps, kind, step, None)
    service = req.dest.service
    if req.dest.step != step or (kind in PAYLOADS_OF_KIND and req.dest.payload not in PAYLOADS_OF_KIND[kind]):
        reason = f"a {kind} payload goes to step {step} with its own payload label, not to {req.dest.step} as {req.dest.payload}"
        return _refuse("kind", reason, deps, kind, step, service)
    if kind == "text" and not deps.allow_text_to_server:
        return _refuse("policy", "text stays on this device (D-SF3-1, option A)", deps, kind, step, service)

    entry = terms_for(service, deps.terms)
    gate = deps.gate(step, service, "third_party_hosted" if entry is not None and entry.kind == "model" else None)
    if not gate.allowed:
        return _emit(deps, EgressResult("refused", "gate", gate.code, gate.message, gate.resolves_with), kind, step, service)
    if entry is None:
        return _refuse(
            "terms", "the destination is not in the provider terms table", deps, kind, step, service, resolves=("counsel review of the provider terms",)
        )
    if kind in CASE_DERIVED and entry.bars_personal_data and service not in deps.agreements:
        return _refuse("terms", "provider terms bar personal data", deps, kind, step, service, resolves=("counsel review of the provider terms",))
    if kind == "variants" and (deps.ledger is None or not host or not endpoint):
        return _refuse("ledger", "an E2 call needs a consent ledger entry with a host and an endpoint", deps, kind, step, service)

    report: Optional[PrivacyReport] = None
    body: Optional[dict[str, Any]]
    if kind in ("gene", "region"):
        pattern = GENE_SYMBOL if kind == "gene" else REGION
        if not isinstance(lookup, str) or not pattern.match(lookup):
            return _refuse("shape", f"a {kind} lookup is a bare {kind} and nothing else", deps, kind, step, service)
        body = {"kind": kind, "lookup": lookup}
    else:
        report = assess(req, corpus=deps.corpus, context=deps.context)
        if report.verdict == "abstain" and report.abstain is not None:
            result = EgressResult("refused", "assess", report.abstain.code, report.abstain.message, tuple(report.abstain.resolves_with), report)
            return _emit(deps, result, kind, step, service)
        if report.verdict == "generalise" and not accept_diff:
            message = "The payload may go after the listed changes, once you accept them." + SUFFIX
            return _emit(deps, EgressResult("needs_acceptance", "accept", None, message, (), report), kind, step, service)
        body, problem = _case_body(req, kind, report, deps)
        if body is None:
            return _refuse("shape", str(problem), deps, kind, step, service, report=report)

    ledger_entry: Optional[dict[str, Any]] = None
    if kind == "variants" and deps.ledger is not None and body is not None:
        count = len(body["variants"])
        ledger_entry = {
            "host": host,
            "endpoint": endpoint,
            "variant_count": count,
            "rarity_breakdown": dict(sorted((rarity_breakdown or {"rare": count}).items())),
        }
        deps.ledger.record(ledger_entry)
    try:
        deps.sender.send({"service": service, "step": step, "kind": kind, "body": body})
    except (EgressRefused, NotImplementedError, OSError) as error:
        reason = "the transport did not send (" + type(error).__name__ + ")"
        return _refuse("transport", reason, deps, kind, step, service, report=report, ledger_entry=ledger_entry)
    return _emit(deps, EgressResult("sent", "sent", None, "sent", (), report, ledger_entry, body), kind, step, service)
