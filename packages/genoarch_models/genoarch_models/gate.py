"""The operator and licence gate: `can_call(model_id, operator_profile, end_user_context)`.

The gate answers one question: may the platform, with this operator profile, call this model for this end user in this way? The answer is a `Decision`
with a verdict, a reason code, a one-line reason and typed `resolves_with` actions.

How the verdict is formed
-------------------------
Every rule an entry lists (`models.json`), plus the scope guard, is evaluated on its own and gives zero or more outcomes. The verdict is the **most
restrictive outcome of all rules** (deny > needs_human > conditional > allow), not the first one that matches. That choice makes the gate monotone by
construction: tightening the operator profile can only move a single outcome towards deny, never away from it, so it can never turn a deny into an
allow (tests/test_gate_properties.py checks this with hypothesis).

* `allow` - nothing stands in the way; `obligations` lists what must still be shown or kept (notices, taint tags).
* `conditional` - the end user (or the platform's own flow) can fix it: add their own key, attest an organisation type, accept passed-on terms.
* `needs_human` - a person must act first: read terms that no file could read, accept a Hub gate, decide an indemnity position. Never an allow.
* `deny` - barred for this profile, mode or use. `terminal` is true when no listed action could change that.

The mapping is `SL06 section 4.9` for the non-commercial rules (operator not commercial, billing off, attested academic, nonprofit or government
organisation, funding not purchased, the user's own key and an acceptance row); the other rules come from the registry rows cited there.

Limits: the gate sees only what the caller declares. It cannot detect a clinical framing, a cached copy or a downstream step the caller leaves out
of the context, and it cannot check that a person really read terms or accepted a gate: `terms_reviewed`, `gates_accepted` and `decisions` are
owner-set facts (SL06 section 4.9: changed by the owner in an interactive session, with a decision id).
"""
from __future__ import annotations

import re
from typing import Callable, Dict, FrozenSet, List, Optional, Tuple

from pydantic import Field, field_serializer

from ._base import ShortText, StrictModel, Text
from .registry import EvidenceRef, ModelEntry, Registry, RuleSpec, get_registry
from .vocab import (
    NC_QUALIFYING_ORG_TYPES,
    ActionName,
    Actor,
    CallMode,
    CredentialKind,
    Funding,
    MayCall,
    OperatorKind,
    OrgType,
    ReasonCode,
    RuleCode,
    Verdict,
)

_TOKEN = re.compile(r"^[a-z][a-z0-9_]{1,47}$")
BASELINE = "baseline"
# Order in which equally restrictive outcomes are reported. Earlier means the reason code is reported first.
RULE_PRIORITY: Tuple[str, ...] = (
    RuleCode.BLOCKED_AS_BACKEND.value,
    RuleCode.HAND_OFF_ONLY.value,
    RuleCode.NC_ORG_ONLY.value,
    RuleCode.HAI_DEF_FLOW_DOWN.value,  # before the general scope guard: the specific reason (medical-device framing) is reported first
    RuleCode.NO_CLINICAL.value,
    RuleCode.NO_ML_TRAINING_ON_OUTPUT.value,
    RuleCode.NO_CACHE_OUTPUT.value,
    RuleCode.NO_DOCKING_FEED.value,
    RuleCode.PAID_TIER_REQUIRED.value,
    RuleCode.BYOK_REQUIRED.value,
    RuleCode.PER_USER_TERMS.value,
    RuleCode.GATE_OWNER_ACCEPT.value,
    RuleCode.TERMS_REVIEW.value,
    BASELINE,
)

_KIND_RANK = {
    OperatorKind.NON_COMMERCIAL_INDIVIDUAL: 0,
    OperatorKind.NON_COMMERCIAL_ORG: 0,
    OperatorKind.COMMERCIAL: 1,
}


class OperatorProfile(StrictModel):
    """Who runs the platform and what its owner has personally done (SL06 section 4.9 `operator_profile` and `billing_enabled`).

    `gates_accepted`, `terms_reviewed` and `decisions` are set by a person, never by code: a model id in `gates_accepted` means the owner accepted that
    model's gate in their own account; in `terms_reviewed` that a person read the full terms and recorded it; `decisions` holds owner-decision tokens
    (for example `od_039_hai_def_terms_and_indemnity`). More of any of them loosens the gate; fewer tightens it.
    """

    kind: OperatorKind
    billing_enabled: bool = False
    gates_accepted: FrozenSet[str] = frozenset()
    terms_reviewed: FrozenSet[str] = frozenset()
    decisions: FrozenSet[str] = frozenset()
    gemini_paid_tier: bool = False

    @field_serializer("gates_accepted", "terms_reviewed", "decisions")
    def _sorted(self, value: FrozenSet[str]) -> List[str]:
        return sorted(value)

    def at_least_as_tight_as(self, other: "OperatorProfile") -> bool:
        """True when this profile is the same as `other` or stricter in every respect the gate reads."""
        return (
            _KIND_RANK[self.kind] >= _KIND_RANK[other.kind]
            and (self.billing_enabled or not other.billing_enabled)
            and self.gates_accepted <= other.gates_accepted
            and self.terms_reviewed <= other.terms_reviewed
            and self.decisions <= other.decisions
            and (other.gemini_paid_tier or not self.gemini_paid_tier)
        )


class EndUserContext(StrictModel):
    """What the caller declares about this request. Unknown (`None`) is treated as the unsafe answer wherever it matters."""

    call_mode: CallMode = CallMode.PLATFORM_CALL
    org_type_attested: OrgType = OrgType.NONE
    funding: Funding = Funding.FREE
    credential: CredentialKind = CredentialKind.NONE
    accepted_terms: FrozenSet[str] = frozenset()
    patient_derived_input: Optional[bool] = None
    clinical_framing: bool = False
    train_ml_on_output: bool = False
    cache_output: bool = False
    downstream_steps: Tuple[str, ...] = ()
    eea_ch_uk: Optional[bool] = None

    @field_serializer("accepted_terms")
    def _sorted(self, value: FrozenSet[str]) -> List[str]:
        return sorted(value)


class ResolveAction(StrictModel):
    """One typed action that would resolve an outcome. `to_schema()` gives the IMP01 `ResolveWith` (which has no `actor` or `target`)."""

    action: ActionName
    provider: Optional[str] = Field(default=None, pattern=r"^[a-z][a-z0-9_]{1,31}$")
    target: Optional[str] = Field(default=None, pattern=r"^[A-Za-z0-9_.:-]{1,64}$")
    actor: Actor

    def to_schema(self):
        from genoarch_schema import ResolveWith

        return ResolveWith(action=self.action.value, provider=self.provider)


class RuleOutcome(StrictModel):
    rule: str
    verdict: Verdict
    reason_code: ReasonCode
    tag: ShortText
    text: Text
    resolves_with: Tuple[ResolveAction, ...] = ()
    terminal: bool = False
    obligations: Tuple[Text, ...] = ()
    taint: Tuple[str, ...] = ()


class Decision(StrictModel):
    model_id: str
    call_mode: CallMode
    verdict: Verdict
    reason_code: ReasonCode
    reason: Text
    reason_tags: Tuple[ShortText, ...] = ()
    resolves_with: Tuple[ResolveAction, ...] = ()
    terminal: bool = False
    obligations: Tuple[Text, ...] = ()
    taint: Tuple[str, ...] = ()
    licence_class: str
    platform_class: str
    outcomes: Tuple[RuleOutcome, ...] = ()
    evidence: Tuple[EvidenceRef, ...] = ()

    @property
    def allowed(self) -> bool:
        return self.verdict == Verdict.ALLOW

    @property
    def restrictiveness(self) -> int:
        return self.verdict.rank


def _safe_id(model_id: object) -> str:
    """An id that is safe to put in a message: a registry-style token, else a fixed placeholder (an arbitrary string could be anything)."""
    return model_id if isinstance(model_id, str) and _TOKEN.fullmatch(model_id) else "<invalid_id>"


def _action(action: ActionName, actor: Actor, provider: Optional[str] = None, target: Optional[str] = None) -> ResolveAction:
    return ResolveAction(action=action, provider=provider, target=target, actor=actor)


def _outcome(
    rule: str,
    verdict: Verdict,
    code: ReasonCode,
    tag: str,
    text: str,
    resolves: Tuple[ResolveAction, ...] = (),
    *,
    terminal: Optional[bool] = None,
    taint: Tuple[str, ...] = (),
    obligations: Tuple[str, ...] = (),
) -> RuleOutcome:
    # A deny with no way out is terminal; any other verdict is never terminal.
    is_terminal = (verdict == Verdict.DENY and not resolves) if terminal is None else terminal
    return RuleOutcome(
        rule=rule, verdict=verdict, reason_code=code, tag=tag, text=text, resolves_with=resolves, terminal=is_terminal, taint=taint, obligations=obligations
    )


Evaluator = Callable[[ModelEntry, RuleSpec, OperatorProfile, EndUserContext], List[RuleOutcome]]


def _step_in_family(step: str, families: List[str]) -> bool:
    """`12` covers `12`, `12a` and `12b`, but not `120` or `1`."""
    for family in families:
        if step == family or (step.startswith(family) and len(step) == len(family) + 1 and step[-1].isalpha()):
            return True
    return False


def _blocked_as_backend(entry: ModelEntry, spec: RuleSpec, op: OperatorProfile, ctx: EndUserContext) -> List[RuleOutcome]:
    rule = RuleCode.BLOCKED_AS_BACKEND.value
    if ctx.call_mode != CallMode.OWNER_OWN_USE:
        return [_outcome(rule, Verdict.DENY, ReasonCode.LICENCE_FORBIDS, f"licence_forbids:{entry.id}:BACKEND",
                         f"{entry.name} may not be used as a backend for other people: {spec.text}")]
    policy = spec.params.get("owner_own_use", "needs_human")
    if policy == "allow_without_patient_data":
        if ctx.patient_derived_input is False:
            return []
        return [_outcome(rule, Verdict.DENY, ReasonCode.PATIENT_DATA_BARRED, f"patient_data_barred:{entry.id}",
                         f"{entry.name} may be used by the owner for development only, with no patient-derived input.")]
    return [_outcome(rule, Verdict.NEEDS_HUMAN, ReasonCode.OWNER_DECISION_REQUIRED, f"owner_decision_required:{entry.id}:OWN_USE",
                     f"Own use of {entry.name} outside the platform needs a person's decision: {spec.text}",
                     (_action(ActionName.OWNER_DECIDE, Actor.OWNER, target=entry.id),))]


def _hand_off_only(entry: ModelEntry, spec: RuleSpec, op: OperatorProfile, ctx: EndUserContext) -> List[RuleOutcome]:
    if ctx.call_mode != CallMode.PLATFORM_CALL:
        return []
    return [_outcome(RuleCode.HAND_OFF_ONLY.value, Verdict.DENY, ReasonCode.HAND_OFF_ONLY, f"hand_off_only:{entry.id}",
                     f"{entry.name} has no API: the platform may prepare an input and link out, and never runs a job or accepts a result.",
                     (_action(ActionName.USE_HAND_OFF, Actor.PLATFORM, target=entry.id),))]


def _nc_org_only(entry: ModelEntry, spec: RuleSpec, op: OperatorProfile, ctx: EndUserContext) -> List[RuleOutcome]:
    rule = RuleCode.NC_ORG_ONLY.value
    out: List[RuleOutcome] = []
    if op.kind == OperatorKind.COMMERCIAL:
        out.append(_outcome(rule, Verdict.DENY, ReasonCode.LICENCE_FORBIDS, f"licence_forbids:{entry.id}:NC",
                            f"{entry.name} is for non-commercial organisations only and the operator profile is commercial."))
    if op.billing_enabled:
        out.append(_outcome(rule, Verdict.DENY, ReasonCode.LICENCE_FORBIDS, f"licence_forbids:{entry.id}:BILLING",
                            f"{entry.name} is for non-commercial use only and billing is switched on (SL06 section 4.9)."))
    if ctx.funding == Funding.PURCHASED:
        out.append(_outcome(rule, Verdict.DENY, ReasonCode.LICENCE_FORBIDS, f"licence_forbids:{entry.id}:PURCHASED",
                            f"{entry.name} is for non-commercial use only and this run is paid for with purchased credits."))
    if ctx.org_type_attested == OrgType.COMMERCIAL:
        out.append(_outcome(rule, Verdict.DENY, ReasonCode.LICENCE_FORBIDS, f"licence_forbids:{entry.id}:USER_ORG",
                            f"{entry.name} is for non-commercial organisations only and the user attests a commercial organisation."))
    elif ctx.org_type_attested not in NC_QUALIFYING_ORG_TYPES:
        out.append(_outcome(rule, Verdict.CONDITIONAL, ReasonCode.NC_ATTESTATION_REQUIRED, f"nc_attestation_required:{entry.id}",
                            f"{entry.name} needs the user to attest an academic, nonprofit or government organisation.",
                            (_action(ActionName.ATTEST_ORG_TYPE, Actor.USER, target=entry.id),)))
    return out


def _byok_required(entry: ModelEntry, spec: RuleSpec, op: OperatorProfile, ctx: EndUserContext) -> List[RuleOutcome]:
    if ctx.call_mode != CallMode.PLATFORM_CALL or ctx.credential == CredentialKind.SESSION_USER_KEY:
        return []
    provider = str(spec.params.get("provider", entry.id))
    add_key = (_action(ActionName.ADD_BYOK_KEY, Actor.USER, provider=provider if re.match(r"^[a-z][a-z0-9_]{1,31}$", provider) else None, target=entry.id),)
    rule = RuleCode.BYOK_REQUIRED.value
    if ctx.credential == CredentialKind.PLATFORM_HELD:
        return [_outcome(rule, Verdict.DENY, ReasonCode.LICENCE_FORBIDS, f"licence_forbids:{entry.id}:NO_HOST",
                         f"{entry.name} must use the end user's own key, never a key the platform holds.", add_key)]
    return [_outcome(rule, Verdict.CONDITIONAL, ReasonCode.BYOK_MISSING, f"byok_missing:{entry.id}",
                     f"{entry.name} needs the end user's own key for this call.", add_key)]


def _per_user_terms(entry: ModelEntry, spec: RuleSpec, op: OperatorProfile, ctx: EndUserContext) -> List[RuleOutcome]:
    if ctx.call_mode == CallMode.OWNER_OWN_USE:
        return []
    terms = str(spec.params.get("terms", entry.id))
    if terms in ctx.accepted_terms:
        return []
    return [_outcome(RuleCode.PER_USER_TERMS.value, Verdict.CONDITIONAL, ReasonCode.TERMS_REQUIRED, f"terms_required:{entry.id}:{terms}",
                     f"{entry.name} needs the end user to accept the passed-on terms ({terms}) first.",
                     (_action(ActionName.ACCEPT_TERMS, Actor.USER, target=terms if _TOKEN.fullmatch(terms) else None),))]


def _gate_owner_accept(entry: ModelEntry, spec: RuleSpec, op: OperatorProfile, ctx: EndUserContext) -> List[RuleOutcome]:
    if ctx.call_mode == CallMode.HAND_OFF or entry.id in op.gates_accepted:
        return []
    return [_outcome(RuleCode.GATE_OWNER_ACCEPT.value, Verdict.NEEDS_HUMAN, ReasonCode.GATE_NOT_ACCEPTED, f"gate_not_accepted:{entry.id}",
                     f"{entry.name} sits behind a gate that the owner must accept personally in their own account.",
                     (_action(ActionName.OWNER_ACCEPT_GATE, Actor.OWNER, target=entry.id),))]


def _terms_review(entry: ModelEntry, spec: RuleSpec, op: OperatorProfile, ctx: EndUserContext) -> List[RuleOutcome]:
    if entry.id in op.terms_reviewed:
        return []
    if ctx.call_mode == CallMode.HAND_OFF and not spec.params.get("applies_to_hand_off"):
        return []
    return [_outcome(RuleCode.TERMS_REVIEW.value, Verdict.NEEDS_HUMAN, ReasonCode.TERMS_UNREAD, f"terms_unread:{entry.id}",
                     f"The terms of {entry.name} could not be read in full: {spec.text}",
                     (_action(ActionName.OWNER_REVIEW_TERMS, Actor.OWNER, target=entry.id),))]


def _hai_def(entry: ModelEntry, spec: RuleSpec, op: OperatorProfile, ctx: EndUserContext) -> List[RuleOutcome]:
    rule = RuleCode.HAI_DEF_FLOW_DOWN.value
    out: List[RuleOutcome] = []
    decision = str(spec.params.get("decision", "hai_def_decision"))
    if ctx.call_mode == CallMode.PLATFORM_CALL and decision not in op.decisions:
        text = f"Serving {entry.name} to other users is Distribution under the HAI-DEF terms: the owner must accept them and decide the indemnity first."
        target = decision if _TOKEN.fullmatch(decision) else None
        out.append(_outcome(rule, Verdict.NEEDS_HUMAN, ReasonCode.OWNER_DECISION_REQUIRED, f"owner_decision_required:{entry.id}:{decision}", text,
                            (_action(ActionName.OWNER_DECIDE, Actor.OWNER, target=target),)))
    if ctx.clinical_framing:
        text = f"The HAI-DEF terms bar uses that could make Google a medical-device manufacturer; {entry.name} output is research prioritisation only."
        out.append(_outcome(rule, Verdict.DENY, ReasonCode.MEDICAL_DEVICE_FRAMING_BARRED, f"medical_device_framing_barred:{entry.id}", text))
    return out


def _no_clinical(entry: ModelEntry, spec: Optional[RuleSpec], op: OperatorProfile, ctx: EndUserContext) -> List[RuleOutcome]:
    if not ctx.clinical_framing:
        return []
    return [_outcome(RuleCode.NO_CLINICAL.value, Verdict.DENY, ReasonCode.CLINICAL_FRAMING_BARRED, f"clinical_framing_barred:{entry.id}",
                     f"The platform is research use only: output of {entry.name} is never framed as diagnosis, patient care or a clinical decision.")]


def _no_ml_training(entry: ModelEntry, spec: RuleSpec, op: OperatorProfile, ctx: EndUserContext) -> List[RuleOutcome]:
    if not ctx.train_ml_on_output:
        return []
    return [_outcome(RuleCode.NO_ML_TRAINING_ON_OUTPUT.value, Verdict.DENY, ReasonCode.ML_TRAINING_ON_OUTPUT_BARRED, f"ml_training_on_output_barred:{entry.id}",
                     f"Output of {entry.name} must not be used to train ML models.")]


def _no_cache(entry: ModelEntry, spec: RuleSpec, op: OperatorProfile, ctx: EndUserContext) -> List[RuleOutcome]:
    if not ctx.cache_output:
        return []
    return [_outcome(RuleCode.NO_CACHE_OUTPUT.value, Verdict.DENY, ReasonCode.OUTPUT_NOT_CACHEABLE, f"output_not_cacheable:{entry.id}",
                     f"Output of {entry.name} is never cached or re-served (OD-022 default a: results are not accepted).")]


def _no_docking(entry: ModelEntry, spec: RuleSpec, op: OperatorProfile, ctx: EndUserContext) -> List[RuleOutcome]:
    blocked = [str(item) for item in spec.params.get("blocked_steps", [])]
    hit = [step for step in ctx.downstream_steps if _step_in_family(step, blocked)]
    if not hit:
        return []
    return [_outcome(RuleCode.NO_DOCKING_FEED.value, Verdict.DENY, ReasonCode.DOWNSTREAM_USE_BARRED, f"downstream_use_barred:{entry.id}",
                     f"Output of {entry.name} may not feed docking or screening steps (fail closed: the server terms are unread, DS02 C13).",
                     taint=("no_docking_screening",))]


def _paid_tier(entry: ModelEntry, spec: RuleSpec, op: OperatorProfile, ctx: EndUserContext) -> List[RuleOutcome]:
    needs_paid = ctx.patient_derived_input is not False or ctx.eea_ch_uk is not False
    if not needs_paid or op.gemini_paid_tier:
        return []
    return [_outcome(RuleCode.PAID_TIER_REQUIRED.value, Verdict.DENY, ReasonCode.PAID_TIER_REQUIRED, f"paid_tier_required:{entry.id}",
                     f"{entry.name}: patient-derived text, or users in the EEA, Switzerland or the UK, need the paid tier; the operator profile has it off.",
                     (_action(ActionName.OWNER_ENABLE_PAID_TIER, Actor.OWNER, target=entry.id),))]


_EVALUATORS: Dict[RuleCode, Evaluator] = {
    RuleCode.BLOCKED_AS_BACKEND: _blocked_as_backend,
    RuleCode.HAND_OFF_ONLY: _hand_off_only,
    RuleCode.NC_ORG_ONLY: _nc_org_only,
    RuleCode.BYOK_REQUIRED: _byok_required,
    RuleCode.PER_USER_TERMS: _per_user_terms,
    RuleCode.GATE_OWNER_ACCEPT: _gate_owner_accept,
    RuleCode.TERMS_REVIEW: _terms_review,
    RuleCode.HAI_DEF_FLOW_DOWN: _hai_def,
    RuleCode.NO_CLINICAL: _no_clinical,  # type: ignore[dict-item]
    RuleCode.NO_ML_TRAINING_ON_OUTPUT: _no_ml_training,
    RuleCode.NO_CACHE_OUTPUT: _no_cache,
    RuleCode.NO_DOCKING_FEED: _no_docking,
    RuleCode.PAID_TIER_REQUIRED: _paid_tier,
}


def _baseline(entry: ModelEntry, op: OperatorProfile, ctx: EndUserContext) -> List[RuleOutcome]:
    """Checks that hold whatever rules the entry lists: fail closed when the registry's own answer is not a clean yes."""
    out: List[RuleOutcome] = []
    value = entry.may_call.value
    if value == MayCall.UNVERIFIED and entry.id not in op.terms_reviewed:
        out.append(_outcome(BASELINE, Verdict.NEEDS_HUMAN, ReasonCode.TERMS_UNREAD, f"terms_unread:{entry.id}",
                            f"Whether the platform may call {entry.name} for end users is UNVERIFIED: a person must read the terms.",
                            (_action(ActionName.OWNER_REVIEW_TERMS, Actor.OWNER, target=entry.id),)))
    if value == MayCall.NO and ctx.call_mode == CallMode.PLATFORM_CALL:
        # An entry with a hand-off rule has one way out of this deny: stop calling and hand the user an input to run themselves.
        way_out = (_action(ActionName.USE_HAND_OFF, Actor.PLATFORM, target=entry.id),) if entry.has_rule(RuleCode.HAND_OFF_ONLY) else ()
        out.append(_outcome(BASELINE, Verdict.DENY, ReasonCode.LICENCE_FORBIDS, f"licence_forbids:{entry.id}:NOT_CALLABLE",
                            f"The registry records that a hosted platform may not call {entry.name} for end users.", way_out))
    return out


def _combine(model_id: str, entry: ModelEntry, ctx: EndUserContext, outcomes: List[RuleOutcome]) -> Decision:
    problems = [item for item in outcomes if item.verdict != Verdict.ALLOW]
    order = {name: index for index, name in enumerate(RULE_PRIORITY)}
    problems_sorted = sorted(enumerate(problems), key=lambda pair: (-pair[1].verdict.rank, order.get(pair[1].rule, len(order)), pair[0]))
    ordered = [item for _, item in problems_sorted]
    # A deny with any outcome that no listed action can lift is terminal: it stays a deny whatever anyone does within this call mode, so it lists no
    # actions (listing the other outcomes' actions would promise a way out that does not exist).
    terminal = any(item.terminal for item in ordered if item.verdict == Verdict.DENY)
    resolves: List[ResolveAction] = []
    if not terminal:
        for item in ordered:
            for action in item.resolves_with:
                if action not in resolves:
                    resolves.append(action)
    taint = sorted({tag for item in ordered for tag in item.taint} | set(entry.taint))
    obligations: List[str] = []
    for text in entry.obligations:
        if text not in obligations:
            obligations.append(text)
    if not ordered:
        return Decision(
            model_id=model_id, call_mode=ctx.call_mode, verdict=Verdict.ALLOW, reason_code=ReasonCode.OK,
            reason=f"No rule stands in the way of this use of {entry.name}.", reason_tags=(), resolves_with=(), terminal=False,
            obligations=tuple(obligations), taint=tuple(taint), licence_class=entry.licence.klass.value, platform_class=entry.platform_class,
            outcomes=(), evidence=entry.evidence,
        )
    head = ordered[0]
    basis: List[EvidenceRef] = list(entry.evidence)
    for spec in entry.rules:
        for ref in spec.basis:
            if ref not in basis:
                basis.append(ref)
    tags: List[str] = []
    for item in ordered:
        if item.tag not in tags:
            tags.append(item.tag)
    return Decision(
        model_id=model_id, call_mode=ctx.call_mode, verdict=head.verdict, reason_code=head.reason_code, reason=head.text, reason_tags=tuple(tags),
        resolves_with=tuple(resolves), terminal=terminal,
        obligations=tuple(obligations) if head.verdict != Verdict.DENY else (), taint=tuple(taint), licence_class=entry.licence.klass.value,
        platform_class=entry.platform_class, outcomes=tuple(ordered), evidence=tuple(basis),
    )


def can_call(
    model_id: str,
    operator_profile: OperatorProfile,
    end_user_context: EndUserContext,
    *,
    registry: Optional[Registry] = None,
) -> Decision:
    """Decide whether this operator may call this model in this way. Pure and deterministic; reads the packaged registry unless one is given."""
    reg = registry if registry is not None else get_registry()
    entry = reg.find(model_id) if isinstance(model_id, str) else None
    if entry is None:
        safe = _safe_id(model_id)
        outcome = _outcome(BASELINE, Verdict.DENY, ReasonCode.UNKNOWN_MODEL, f"unknown_model:{safe}",
                           "The model id is not in the registry, so nothing is known about its terms: a model with unknown terms is never allowed.")
        return Decision(
            model_id=safe, call_mode=end_user_context.call_mode, verdict=Verdict.DENY, reason_code=ReasonCode.UNKNOWN_MODEL, reason=outcome.text,
            reason_tags=(outcome.tag,), resolves_with=(), terminal=True, obligations=(), taint=(), licence_class="UNKNOWN", platform_class="U",
            outcomes=(outcome,), evidence=(),
        )
    outcomes: List[RuleOutcome] = []
    listed = {spec.rule for spec in entry.rules}
    for spec in entry.rules:
        evaluator = _EVALUATORS[spec.rule]
        outcomes.extend(evaluator(entry, spec, operator_profile, end_user_context))
    if RuleCode.NO_CLINICAL not in listed:
        outcomes.extend(_no_clinical(entry, None, operator_profile, end_user_context))  # the platform's scope guard applies to every model
    outcomes.extend(_baseline(entry, operator_profile, end_user_context))
    return _combine(entry.id, entry, end_user_context, outcomes)


def can_call_all(operator_profile: OperatorProfile, end_user_context: EndUserContext, *, registry: Optional[Registry] = None) -> Dict[str, Decision]:
    """The decision for every registry entry, keyed by model id in registry order."""
    reg = registry if registry is not None else get_registry()
    return {entry.id: can_call(entry.id, operator_profile, end_user_context, registry=reg) for entry in reg.entries}
