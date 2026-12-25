"""`gov.check(record, action, ctx, profile)`: the case-governance gate (SF1 sections 2, 4 and 5; backlog task 3).

The record says what the researcher permits. The deployment profile says what the deployment offers. The gate enforces the intersection and
fails closed:

* a record that is missing, does not load, breaks an invariant, does not match its hash, is not active, is outside its ethics window or has an
  inactive controlled-access approval is denied, whatever the action;
* an action, level, model kind, purpose, licence class or class code the gate does not define is denied (or, for a DUO term, sent to a human);
* any exception inside the gate is caught and returned as a denial, never as an allow.

Order of checks (the reference gate's order): profile and clock, record load and hash, status, ethics window, access register, action, context,
then the rules of the action. Time is compared in UTC. Nothing here reads the network, the environment or the wall clock unless the caller
passes no `now`; then `system_clock()` supplies it.

Actions: egress, persistence, model_call, purpose, licence_use, export (SF1 section 2) and class_change (also routed by the reference gate).
The reference gate's names `persist` and `model_invoke` are not accepted: the task names are `persistence` and `model_call`.

Deviations from the reference gate (each one stricter, each tested): a purpose must be one of five named platform uses (the reference accepted any
`platform_uses` key); an export at sharing level 0 is refused (level 0 is no sharing); an unknown DUO term or release is sent to a human but
cannot hide a deny; a missing or unknown context value is refused instead of raising; a record that breaks an invariant is refused at load
(the reference gate never validated), so the reference's check F05 (the consent rule on a record the schema forbids) is answered earlier.
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any, Optional

from genoarch_schema.governance import GovCode, GovernanceRecord

from . import duo
from .clock import aware_utc, system_clock
from .contracts import (
    CLASS_LEVELS,
    EGRESS_LEVELS,
    LICENCE_CLASSES,
    MODEL_KINDS,
    MODEL_USE_LEVELS,
    PURPOSES,
    Action,
    Context,
    ContextError,
    Decision,
    DeploymentProfile,
    ProfileError,
    Verdict,
    make_allow,
    make_deny,
    make_human,
)
from .decisions import RETENTION_MODEL_B_MAX_DAYS
from .loader import load_record


def _parse_action(action: Any) -> Optional[Action]:
    if isinstance(action, Action):
        return action
    if isinstance(action, str):
        try:
            return Action(action)
        except ValueError:
            return None
    return None


def _preflight(rec: GovernanceRecord, now: datetime) -> Optional[Decision]:
    if rec.status != "active":
        return make_deny(GovCode.GOV_NOT_ACTIVE, "record status is " + rec.status)
    today = now.date()
    basis = rec.legal_basis
    if basis.valid_from and today < date.fromisoformat(basis.valid_from):
        return make_deny(GovCode.GOV_NOT_YET_VALID, "ethics determination or consent window has not started")
    if basis.valid_to and today > date.fromisoformat(basis.valid_to):
        return make_deny(GovCode.GOV_EXPIRED, "ethics determination or consent window has ended")
    for item in rec.access_register:
        if item.status != "active" or not (date.fromisoformat(item.valid_from) <= today <= date.fromisoformat(item.valid_to)):
            return make_deny(GovCode.GOV_ACCESS_EXPIRED, "a controlled-access approval is not active today")
    return None


def _structural(reason: str) -> Decision:
    return make_deny(GovCode.GOV_UNKNOWN_ACTION, reason)


# ---- handlers: (record, context, now, profile, commercial_or_charging) -> Decision --------------------------------------------------


def _egress(rec: GovernanceRecord, ctx: Context, now: datetime, profile: DeploymentProfile, commercial: bool) -> Decision:
    level = ctx.level
    if level is None:
        return _structural("the request names no egress level")
    if level not in EGRESS_LEVELS:
        return make_deny(GovCode.GOV_EGRESS_CEILING, "the requested egress level is not one the gate knows, so it counts as above the ceiling")
    if EGRESS_LEVELS[level] > EGRESS_LEVELS[rec.egress_ceiling]:
        return make_deny(GovCode.GOV_EGRESS_CEILING, level + " is above the ceiling " + rec.egress_ceiling)
    if rec.controlled_access and level != "E0":
        return make_deny(GovCode.GOV_CONTROLLED_ACCESS, "controlled-access data stay local")
    if level == "E0":
        return make_allow()
    if level == "E3" and not profile.e3_enabled:
        return make_deny(GovCode.GOV_DEPLOYMENT_OFF, "this deployment has E3 switched off")
    if EGRESS_LEVELS[level] >= 2 and rec.data_class not in profile.server_side_classes:
        return make_deny(GovCode.GOV_DEPLOYMENT_OFF, "this deployment does not process data of class " + rec.data_class + " beyond the device")
    if EGRESS_LEVELS[level] >= 2 and ctx.processor not in rec.processors_allowed:
        return make_deny(GovCode.GOV_PROCESSOR_NOT_LISTED, "processor is not on the case allow-list")
    return duo.evaluate(rec, "research", ctx, now.date(), commercial)


def _combine(extra: tuple[str, ...], outcome: Decision) -> Decision:
    """Keep a deny or needs_human as it is; otherwise allow with the extra conditions first, then the outcome's own."""
    if outcome.verdict in (Verdict.DENY, Verdict.NEEDS_HUMAN):
        return outcome
    return make_allow(extra + outcome.conditions)


def _persistence(rec: GovernanceRecord, ctx: Context, now: datetime, profile: DeploymentProfile, commercial: bool) -> Decision:
    if ctx.where == "local":
        return make_allow()  # a sealed local bundle is not server persistence; any other value of `where` counts as the server
    retention = rec.retention
    if retention.retention_class == "R0":
        return make_deny(GovCode.GOV_RETENTION, "R0: nothing may be stored on the server")
    if rec.data_class not in profile.server_side_classes:
        return make_deny(GovCode.GOV_RETENTION, "this deployment does not store data of class " + rec.data_class + " on the server")
    cap = retention.purge_after_days
    if profile.retention_model == "b":
        cap = min(cap, RETENTION_MODEL_B_MAX_DAYS)
    if ctx.tier_cap_days is not None:
        cap = min(cap, ctx.tier_cap_days)
    if cap <= 0:
        return make_deny(GovCode.GOV_RETENTION, "the effective retention is zero days, so nothing may be stored on the server")
    ttl = ctx.ttl_days if ctx.ttl_days is not None else cap
    if ttl > cap:
        return make_deny(GovCode.GOV_RETENTION, "requested %d days, allowed %d" % (ttl, cap))
    return _combine(("purge_after_days=%d" % cap, "audit_rows_hold_no_case_content"), duo.evaluate(rec, "research", ctx, now.date(), commercial))


def _model_call(rec: GovernanceRecord, ctx: Context, now: datetime, profile: DeploymentProfile, commercial: bool) -> Decision:
    kind = ctx.kind
    if kind is None:
        return _structural("the request names no model kind")
    if kind not in MODEL_KINDS:
        return make_deny(GovCode.GOV_MODEL_BLOCKED, "the model kind is not one the gate knows, so it is not enabled for this case")
    if MODEL_KINDS[kind] > MODEL_USE_LEVELS[rec.generative_model_use]:
        return make_deny(GovCode.GOV_MODEL_BLOCKED, kind + " model use is not enabled for this case")
    if MODEL_KINDS[kind] >= 2:
        if not profile.e3_enabled:
            return make_deny(GovCode.GOV_DEPLOYMENT_OFF, "hosted models count as E3 and this deployment has E3 switched off")
        if rec.data_class not in profile.server_side_classes:
            return make_deny(GovCode.GOV_DEPLOYMENT_OFF, "this deployment does not process data of class " + rec.data_class + " beyond the device")
    if rec.controlled_access:
        if kind != "local_only":
            return make_deny(GovCode.GOV_CONTROLLED_ACCESS, "no hosted or third-party generative models on controlled-access data")
        if any(item.ai_use != "permitted" for item in rec.access_register):
            return make_human(GovCode.GOV_AI_USE, "a data access approval does not state that AI use is permitted")
    return duo.evaluate(rec, "research", ctx, now.date(), commercial)


def _purpose(rec: GovernanceRecord, ctx: Context, now: datetime, profile: DeploymentProfile, commercial: bool) -> Decision:
    name = ctx.purpose
    if name is None:
        return _structural("the request names no purpose")
    if name not in PURPOSES:
        return make_deny(GovCode.GOV_USE_NOT_PERMITTED, "the purpose is not one of the platform purposes, so it is not enabled for this case")
    if not getattr(rec.platform_uses, name):
        return make_deny(GovCode.GOV_USE_NOT_PERMITTED, name + " is not enabled for this case")
    if name == "method_development" and rec.data_class != "C0":
        if profile.operator_submission_use in ("never", "aggregate_counts_only"):
            return make_deny(GovCode.GOV_USE_NOT_PERMITTED, "this deployment does not use non-public case data for method development")
        if rec.platform_uses.operator_protocol_ref is None:
            return make_deny(GovCode.GOV_USE_NOT_PERMITTED, "method development on a non-public case needs the operator protocol reference")
    return duo.evaluate(rec, name, ctx, now.date(), commercial)


def _licence_use(rec: GovernanceRecord, ctx: Context, now: datetime, profile: DeploymentProfile, commercial: bool) -> Decision:
    cls = ctx.licence_class
    if cls is None:
        return _structural("the request names no licence class")
    if ctx.noncommercial_only and commercial:
        return make_deny(GovCode.GOV_LICENCE_NONCOMMERCIAL, "resource bars commercial use and the operator is commercial or charging")
    if cls not in LICENCE_CLASSES:
        return make_deny(GovCode.GOV_LICENCE_UNKNOWN, "unknown licence class")
    if cls == "A":
        return make_allow()
    if cls == "B":
        return make_allow(("attribution_string_required",))
    if cls == "C":
        if rec.licence.class_c_evidence != "included_by_researcher":
            return make_deny(GovCode.GOV_LICENCE_CLASS_C, "share-alike evidence is not opted in for this case")
        return make_allow(("licence_taint:share_alike",))
    if rec.licence.licence_mode == "open_only":
        return make_deny(GovCode.GOV_LICENCE_MODE, "class D needs licence mode academic_nc or byo")
    if not ctx.human_accepted_terms:
        return make_human(GovCode.GOV_LICENCE_ACCEPTANCE, "a human must record acceptance of the resource terms")
    return make_allow(("request_scoped_only", "never_persist"))


def _live_attestation(rec: GovernanceRecord, scopes: set[str], now: datetime) -> bool:
    for item in rec.attestations:
        if item.scope not in scopes or item.revoked_at is not None:
            continue
        if item.expires_at is not None and datetime.strptime(item.expires_at, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc) <= now:
            continue
        return True
    return False


def _export(rec: GovernanceRecord, ctx: Context, now: datetime, profile: DeploymentProfile, commercial: bool) -> Decision:
    level = ctx.sharing_level
    if level is None:
        return _structural("the request names no sharing level")
    if rec.controlled_access:
        return make_deny(GovCode.GOV_CONTROLLED_ACCESS, "controlled-access data are never exported")
    if level == 0:
        return make_deny(GovCode.GOV_SHARING_LEVEL, "sharing level 0 means nothing may be shared, so there is no export at that level")
    if level > rec.platform_uses.sharing_level:
        return make_deny(GovCode.GOV_SHARING_LEVEL, "requested sharing level is above the case setting")
    needed = {"level1_terms", "level2_phenotype_variant"} if level == 1 else {"level2_phenotype_variant"}
    if not _live_attestation(rec, needed, now):
        return make_deny(GovCode.GOV_ATTESTATION_REQUIRED, "no live human attestation for this sharing level")
    if rec.data_class != "C0" and rec.legal_basis.consent_elements.data_sharing != "yes":
        return make_deny(GovCode.GOV_CONSENT, "consent element or ethics decision does not permit onward sharing")
    return duo.evaluate(rec, "research", ctx, now.date(), commercial)


def _class_change(rec: GovernanceRecord, ctx: Context, now: datetime, profile: DeploymentProfile, commercial: bool) -> Decision:
    new = ctx.to_class
    if new is None:
        return _structural("the request names no target class")
    if new not in CLASS_LEVELS:
        return _structural("the target class is not one of C0 to C3")
    old = rec.data_class
    if CLASS_LEVELS[new] > CLASS_LEVELS[old]:
        return make_allow(("new_record_version", "limits_tighten_to_" + new))
    if CLASS_LEVELS[new] < CLASS_LEVELS[old] and not ctx.fresh_attestation:
        return make_deny(GovCode.GOV_CLASS_DOWNGRADE, "lowering the data class needs a fresh human attestation")
    return make_allow(("new_record_version", "schema_revalidate"))


_HANDLERS = {
    Action.EGRESS: _egress,
    Action.PERSISTENCE: _persistence,
    Action.MODEL_CALL: _model_call,
    Action.PURPOSE: _purpose,
    Action.LICENCE_USE: _licence_use,
    Action.EXPORT: _export,
    Action.CLASS_CHANGE: _class_change,
}


def _check(record: Any, action: Any, ctx: Any, profile: Any, now: Any) -> Decision:
    act = _parse_action(action)
    try:
        deployment = DeploymentProfile.from_any(profile)
    except ProfileError:
        return make_deny(GovCode.GOV_DEPLOYMENT_OFF, "the deployment profile is not valid, so nothing is treated as enabled").stamped(act, None)
    try:
        moment = aware_utc(now if now is not None else system_clock())
    except ValueError:
        return _structural("the clock value is not a timezone-aware time").stamped(act, None)
    rec, rejection = load_record(record)
    if rec is None:
        code = rejection.code if rejection else GovCode.GOV_NO_RECORD
        reason = rejection.reason if rejection else "no governance record for this case"
        return make_deny(code, reason, rejection.details if rejection else ()).stamped(act, None)
    stamp = rec.audit.entry_hash
    early = _preflight(rec, moment)
    if early is not None:
        return early.stamped(act, stamp)
    if act is None:
        return make_deny(GovCode.GOV_UNKNOWN_ACTION, "action not in the gate table").stamped(None, stamp)
    try:
        context = Context.from_any(ctx)
    except ContextError as exc:
        return make_deny(GovCode.GOV_UNKNOWN_ACTION, "the request context is not valid: " + exc.problem, (exc.field,)).stamped(act, stamp)
    commercial = rec.operator.operator_profile == "commercial" or rec.operator.charged
    if deployment.operator is not None:
        commercial = commercial or deployment.operator.commercial_or_charging
    return _HANDLERS[act](rec, context, moment, deployment, commercial).stamped(act, stamp)


def check(record: Any, action: Any, ctx: Any = None, profile: Any = None, *, now: Optional[datetime] = None) -> Decision:
    """The gate. One call before egress, persistence, a model call, a purpose, a licence use, an export or a class change.

    `record` is a `GovernanceRecord`, its JSON-like mapping, or None. `ctx` is a `Context` or a mapping of the facts the action needs; `profile` is
    a `DeploymentProfile`, a mapping, or None (the public prototype). `now` is a timezone-aware datetime; without it `system_clock()` is read.
    Returns a `Decision` and never raises for bad input: any failure inside the gate is returned as a denial.
    """
    try:
        return _check(record, action, ctx, profile, now)
    except Exception as exc:  # noqa: BLE001 - fail closed: nothing that goes wrong inside the gate may become an allow
        return make_deny(GovCode.GOV_NO_RECORD, "the gate could not evaluate the request (" + type(exc).__name__ + ")")
