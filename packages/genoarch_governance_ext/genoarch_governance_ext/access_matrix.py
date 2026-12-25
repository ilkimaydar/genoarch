"""The reference access matrix (SF2 acceptance test AT-1): who may do what, in every context, checked two ways.

A port of the rule evaluator and the independent oracle that SF2 ships as `sf2_access_matrix.py` with `access_actions.synthetic.csv` (14 actions,
11 synthetic principals, 32 contexts: 4,928 cells). Agreement between the two encodings shows they are consistent with each other; it does NOT show the
policy is the right one (that needs the owner and a security reviewer) and it is not a test of production code (the production port is SF2 task 3,
LIVE_SERVICE, not built). Every principal here is synthetic.
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass
from typing import Optional

from .audit import ACTION_REGISTRY, Authorise, ObjectRef, Principal

FLAGS = ("see", "run", "export", "share", "review", "admin")

# action, needs, aal2, human_session, audit_on_allow, audit_on_deny, note (the 14 rows of access_actions.synthetic.csv; the notes are shortened)
ACCESS_ACTIONS: tuple[dict[str, str], ...] = tuple(
    dict(zip(("action", "needs", "aal2", "human_session", "audit_on_allow", "audit_on_deny", "note"), row))
    for row in (
        ("see_case_content", "cap:see", "no", "no", "case.view", "auth.denied", "content class D1/D2 only; D0 never stored"),
        ("run_stage", "cap:run", "no", "no", "run.start", "auth.denied", "runs with the initiator's own keys; no credential pooling"),
        ("export_bundle", "cap:export", "no", "no", "export.create", "export.denied", "audit event written before release; manifest carries audit_seq"),
        ("grant_basic", "cap:share", "no", "no", "grant.create", "grant.denied", "every grant needs share; flags a subset of the grantor's; no self-grant"),
        ("grant_privileged", "cap:admin", "yes", "no", "grant.create", "grant.denied", "in addition to grant_basic when the flags include review or admin"),
        ("record_signoff", "cap:review", "yes", "yes", "signoff.record", "auth.denied", "human session only; never an API session"),
        ("attest_consent", "cap:admin", "yes", "yes", "consent.attest", "auth.denied", "human session only; append-only"),
        ("read_case_audit", "cap:admin|platform:auditor", "no", "no", "audit.read", "auth.denied", "events only; never case content"),
        ("read_audit_all", "platform:auditor", "yes", "no", "audit.read", "auth.denied", "pseudonymous ids only"),
        ("delete_case", "cap:admin", "yes", "yes", "case.delete", "auth.denied", "executes through the purge function; receipt returned"),
        ("manage_own_key", "own_key", "no", "no", "key.store", "key.use_denied", "store, rotate, revoke; use is inside run_stage, with the initiator's key"),
        ("use_other_key", "never", "no", "no", "key.use", "key.use_denied", "always denied; no pooling or sharing of keys"),
        ("operator_read_content", "platform:operator+break_glass", "yes", "yes", "case.view", "auth.denied", "time-boxed; owner notified; logged as operator"),
        ("change_policy", "platform:operator", "yes", "yes", "policy.change", "auth.denied", "version bump recorded"),
    )
)  # fmt: skip
_BY_NAME = {row["action"]: row for row in ACCESS_ACTIONS}
CASE_ACTIONS = tuple(row["action"] for row in ACCESS_ACTIONS)

# principal name -> (case capabilities, platform roles, authenticated)
PRINCIPALS: dict[str, tuple[frozenset, frozenset, bool]] = {
    "owner": (frozenset(FLAGS), frozenset(), True),
    "sharer": (frozenset({"see", "run", "share"}), frozenset(), True),
    "analyst": (frozenset({"see", "run"}), frozenset(), True),
    "viewer": (frozenset({"see"}), frozenset(), True),
    "reviewer": (frozenset({"see", "review"}), frozenset(), True),
    "exporter": (frozenset({"see", "export"}), frozenset(), True),
    "auditor": (frozenset(), frozenset({"auditor"}), True),
    "operator": (frozenset(), frozenset({"operator"}), True),
    "stranger": (frozenset(), frozenset(), True),
    "anonymous": (frozenset(), frozenset(), False),
    "worker_no_initiator": (frozenset(), frozenset(), False),
}
CONTEXT_AXES = ([2, 1], [True, False], [False, True], [False, True], [False, True])  # aal, human session, expired grant, break-glass open, case purged
CASE_HOLDERS = frozenset({"owner", "sharer", "analyst", "viewer", "reviewer", "exporter"})


@dataclass(frozen=True)
class Context:
    """The facts a decision depends on besides who and what."""

    aal: int = 2
    human: bool = True
    expired: bool = False
    break_glass: bool = False
    purged: bool = False
    own_key: bool = True


def decide(principal: str, action: str, ctx: Context = Context()) -> tuple[bool, str]:
    """The rule evaluator: read the action's `needs`, `aal2` and `human_session` cells. Returns (allowed, code); a code is the reference's own word.

    A principal or an action that the tables do not hold is a denial with the code `unknown_principal` or `unknown_action` (the principal is checked first); the
    word itself is never repeated (VER19-012).
    """
    if not isinstance(principal, str) or principal not in PRINCIPALS:
        return False, "unknown_principal"
    if not isinstance(action, str) or action not in _BY_NAME:
        return False, "unknown_action"
    caps, roles, authenticated = PRINCIPALS[principal]
    row = _BY_NAME[action]
    if not authenticated:
        return False, "unauthenticated"
    if ctx.purged:
        return False, "case_purged"
    if ctx.expired:
        caps = frozenset()  # an expired grant carries no capability
    need = row["needs"]
    if need == "never":
        return False, "not_permitted"
    satisfied = False
    for alternative in need.split("|"):
        parts = []
        for term in alternative.split("+"):
            kind, _, value = term.partition(":")
            if kind == "cap":
                parts.append(value in caps)
            elif kind == "platform":
                parts.append(value in roles)
            elif term == "break_glass":
                parts.append(ctx.break_glass)
            elif term == "own_key":
                parts.append(ctx.own_key)
            else:
                parts.append(False)  # a term the evaluator does not know never grants
        satisfied = satisfied or all(parts)
    if not satisfied:
        return False, ("no_break_glass" if "break_glass" in need and "operator" in roles else "no_grant")
    if row["aal2"] == "yes" and ctx.aal < 2:
        return False, "needs_mfa"
    if row["human_session"] == "yes" and not ctx.human:
        return False, "needs_human_session"
    return True, "ok"


def grant_allowed(principal: str, flags: frozenset, ctx: Context = Context()) -> bool:
    """May `principal` grant exactly `flags`? Two table rows plus the subset rule (a grant never exceeds the grantor's own flags)."""
    if principal not in PRINCIPALS:
        return False
    caps = PRINCIPALS[principal][0]
    if not decide(principal, "grant_basic", ctx)[0] or not flags <= caps:
        return False
    if flags & {"review", "admin"}:
        return decide(principal, "grant_privileged", ctx)[0]
    return True


_ORACLE_WHO: dict[str, frozenset] = {  # in the normal context: aal2, human session, live grant, break-glass closed
    "see_case_content": CASE_HOLDERS,
    "run_stage": frozenset({"owner", "sharer", "analyst"}),
    "export_bundle": frozenset({"owner", "exporter"}),
    "grant_basic": frozenset({"owner", "sharer"}),
    "grant_privileged": frozenset({"owner"}),
    "record_signoff": frozenset({"owner", "reviewer"}),
    "attest_consent": frozenset({"owner"}),
    "read_case_audit": frozenset({"owner", "auditor"}),
    "read_audit_all": frozenset({"auditor"}),
    "delete_case": frozenset({"owner"}),
    "manage_own_key": frozenset({"owner", "sharer", "analyst", "viewer", "reviewer", "exporter", "auditor", "operator", "stranger"}),
    "use_other_key": frozenset(),
    "operator_read_content": frozenset(),
    "change_policy": frozenset({"operator"}),
}


def oracle(principal: str, action: str, ctx: Context) -> bool:
    """The hand-written table: the second, independent encoding the evaluator is compared with."""
    if ctx.purged or principal in ("anonymous", "worker_no_initiator"):
        return False
    who = set(_ORACLE_WHO[action])
    if action == "operator_read_content":
        who = {"operator"} if ctx.break_glass else set()
    if ctx.expired:
        who -= set() if action == "manage_own_key" else CASE_HOLDERS
    if principal not in who:
        return False
    row = _BY_NAME[action]
    return not ((row["aal2"] == "yes" and ctx.aal < 2) or (row["human_session"] == "yes" and not ctx.human))


def contexts() -> list[Context]:
    """The 32 contexts of the sweep: aal x human session x expired x break-glass x purged."""
    return [Context(aal=a, human=h, expired=e, break_glass=b, purged=p) for a, h, e, b, p in itertools.product(*CONTEXT_AXES)]


def sweep() -> tuple[int, list[tuple[str, str, Context]]]:
    """Every (principal, action, context) cell decided both ways. Returns the cell count and the cells where the two disagree."""
    cells, mismatches = 0, []
    for principal, action, ctx in itertools.product(PRINCIPALS, CASE_ACTIONS, contexts()):
        cells += 1
        if decide(principal, action, ctx)[0] != oracle(principal, action, ctx):
            mismatches.append((principal, action, ctx))
    return cells, mismatches


def escalation_disagreements() -> tuple[int, int]:
    """The no-escalation property over every (principal, flag subset): (pairs checked, disagreements with the independent formula)."""
    pairs = bad = 0
    for principal, (caps, _roles, authenticated) in PRINCIPALS.items():
        for k in range(len(FLAGS) + 1):
            for subset in itertools.combinations(FLAGS, k):
                flags = frozenset(subset)
                want = authenticated and "share" in caps and flags <= caps and (not (flags & {"review", "admin"}) or "admin" in caps)
                pairs += 1
                bad += grant_allowed(principal, flags) != want
    return pairs, bad


def invariants() -> dict[str, bool]:
    """The six named invariants of the reference (SF2 AT-1 'invariants pass')."""
    ctxs = contexts()
    return {
        "an auditor never reads case content": all(not decide("auditor", "see_case_content", c)[0] for c in ctxs),
        "an operator never reads content without break-glass": all(
            not decide("operator", "operator_read_content", Context(c.aal, c.human, c.expired, False, c.purged))[0] for c in ctxs
        ),
        "sign-off, consent and deletion never come from a non-human session": all(
            not decide(p, a, Context(c.aal, False, c.expired, c.break_glass, c.purged))[0]
            for p in PRINCIPALS
            for a in ("record_signoff", "attest_consent", "delete_case")
            for c in ctxs
        ),
        "an anonymous caller is denied everywhere": all(not decide("anonymous", a, c)[0] for a in CASE_ACTIONS for c in ctxs),
        "nobody can use another user's key": all(not decide(p, "use_other_key", c)[0] for p in PRINCIPALS for c in ctxs),
        "a purged case denies everything": all(
            not decide(p, a, Context(c.aal, c.human, c.expired, c.break_glass, True))[0] for p in PRINCIPALS for a in CASE_ACTIONS for c in ctxs
        ),
    }


def audit_names_missing() -> list[str]:
    """Audit event names the matrix uses that the registry does not hold (should be empty)."""
    used = {row[col] for row in ACCESS_ACTIONS for col in ("audit_on_allow", "audit_on_deny")}
    return sorted(used - set(ACTION_REGISTRY))


def refine_code(principal: str, action: str, code: str) -> str:
    """Turn the reference's generic `no_grant` into the more specific SF2 codes where the principal holds `see` (SF2 section 5) and map `unauthenticated`.

    `unauthenticated` is not in SF2 section 2's code list; it becomes `no_grant`, whose text is the same for a missing and a forbidden case.
    """
    caps = PRINCIPALS[principal][0] if principal in PRINCIPALS else frozenset()
    if code == "unauthenticated":
        return "no_grant"
    if code == "no_grant" and "see" in caps:
        if action == "export_bundle":
            return "no_export_right"
        if action == "grant_basic":
            return "no_share_right"
        if action == "grant_privileged":
            return "escalation"
    return code


def reference_authorise(principal_name: str, ctx: Optional[Context] = None) -> Authorise:
    """An `Authorise` callable for the audit wrapper that evaluates the reference matrix for a fixed synthetic principal and context."""
    context = ctx or Context()

    def authorise(_principal: Principal, action: str, _obj: ObjectRef) -> tuple[bool, str]:
        allowed, code = decide(principal_name, action, context)
        return allowed, refine_code(principal_name, action, code)

    return authorise
