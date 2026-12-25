"""The audit chain and the T1 audit wrapper (SF2 backlog task 5; SF2 sections 2, 4.2, 5 and 7).

Offline and in memory: this is the reference form of `gov.audit_event` / `gov.audit_append` from `sf2_governance.draft.sql`, ported to Python so the
wrapper's rules can be tested without a database. It is not the production table and it is not on Supabase (LIVE_SERVICE, SF2 task 2).

Interface decision IFC04 theme TH25 (default option a): the audit sink stays outside the provenance chain of `genoarch_prov`, so audit actions never
enter that chain and replay stays byte-stable. This module therefore does not import `genoarch_prov` or `genoarch_dag`.

What it keeps: ids, action names, short tokens and hashes; never content. `detail` takes registered keys with short token values only, so free text,
phenotype terms and genotypes cannot enter, and a refusal message never echoes the offending value.

Honest limits, as SF2 section 4.2 states them: a hash chain detects, it does not prevent; whoever can rewrite the whole chain and recompute every hash is
caught only by an anchor held elsewhere; an action that is never logged leaves no row (the route-inventory test is the only control for that).
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable, Iterable, Mapping, Optional, Protocol

SEP = "\x1f"
GENESIS = hashlib.sha256(b"udp-audit-genesis-v1").digest()
FORMAT_TAG = "udp-audit-v1"
ACTOR_TYPES = ("user", "system", "operator", "worker")
OUTCOMES = ("allowed", "denied", "error")
_DETAIL_VALUE = re.compile(r"^[A-Za-z0-9_.:@+-]{0,64}\Z")
_REQUEST_ID = re.compile(r"^[A-Za-z0-9_.:-]{1,64}\Z")
_OBJECT_ID = re.compile(r"^[A-Za-z0-9_.:-]{0,64}\Z")
_ACTOR_OR_CASE = re.compile(r"^[A-Za-z0-9_.:-]{1,64}\Z")  # the SQL draft types these as uuid; a token also fits the platform ids usr_ and case_ (IFC04 TH02)
_OBJECT_TYPE = re.compile(r"^[a-z][a-z_]{0,31}\Z")

# action -> (class, registered detail keys). 28 actions in 11 classes, from the INSERT of gov.audit_action in sf2_governance.draft.sql.
ACTION_REGISTRY: dict[str, tuple[str, tuple[str, ...]]] = {
    "auth.login": ("auth", ("aal",)),
    "auth.denied": ("auth", ("reason",)),
    "case.create": ("content_access", ()),
    "case.view": ("content_access", ()),
    "case.delete": ("content_access", ()),
    "case.purge": ("retention", ("receipt", "policy")),
    "grant.create": ("share", ("flags", "expires_days")),
    "grant.revoke": ("share", ()),
    "grant.denied": ("share", ("reason",)),
    "run.start": ("content_access", ("tier",)),
    "export.create": ("export", ("kind", "profile")),
    "export.denied": ("export", ("kind", "reason")),
    "consent.attest": ("consent", ("scope", "basis", "version")),
    "consent.revoke": ("consent", ("scope",)),
    "signoff.record": ("signoff", ("subject", "decision")),
    "key.store": ("key", ("provider", "key_id")),
    "key.use": ("key", ("provider", "key_id", "purpose")),
    "key.revoke": ("key", ("provider", "key_id")),
    "key.use_denied": ("key", ("provider", "reason")),
    "operator.break_glass_open": ("admin", ("reason_code", "ticket")),
    "operator.break_glass_close": ("admin", ("ticket",)),
    "policy.change": ("admin", ("policy", "version")),
    "role.change": ("admin", ("role",)),
    "retention.sweep": ("retention", ("purged", "policy")),
    "approval.record": ("approval", ("dataset", "status")),
    "audit.anchor": ("system", ("anchored_seq", "channel")),
    "audit.verify": ("system", ("result", "checked")),
    "audit.read": ("system", ("scope",)),
}
ACTION_CLASSES = tuple(sorted({cls for cls, _ in ACTION_REGISTRY.values()}))

# SF2 section 2 `code` list and the exact messages of section 5 (a missing and a forbidden case return the same text).
CODES = (
    "ok", "no_grant", "no_export_right", "no_share_right", "escalation", "self_grant", "needs_mfa", "needs_human_session", "no_break_glass",
    "approval_required", "case_purged", "audit_unavailable", "not_permitted",
)  # fmt: skip
MESSAGES: dict[str, str] = {
    "ok": "",
    "no_grant": "This case is not available to you.",
    "no_export_right": "You can view this case but not export it. Ask its owner for export rights.",
    "no_share_right": "You cannot grant rights you do not hold yourself.",
    "self_grant": "You cannot grant rights you do not hold yourself.",
    "escalation": "You cannot grant rights you do not hold yourself.",
    "needs_mfa": "This action needs a second sign-in factor. Verify it and try again.",
    "needs_human_session": "This action must be done by you in a signed-in browser session, not by a script or key.",
    "audit_unavailable": "The record of this action could not be written, so the action was not done. Nothing changed. Try again later.",
    "case_purged": "This case was deleted. Receipt number shown; the content cannot be recovered.",
    "approval_required": "This data needs a recorded access approval. None is recorded for you, so this step did not run.",
    "no_break_glass": "Operator access to case content needs an open, time-limited, logged emergency window. None is open.",
    "not_permitted": "This action is not permitted.",
}


def message_for(code: str) -> str:
    """The SF2 section 5 text for a code; an unknown code gets the `not_permitted` text (fail closed)."""
    return MESSAGES.get(code, MESSAGES["not_permitted"])


class AuditRefused(ValueError):
    """An append was refused because of its shape. The message names the field, never the value."""


class AuditUnavailable(RuntimeError):
    """The audit sink cannot be written (used by tests to model a database that is down)."""


def utc_text(moment: datetime) -> str:
    """`YYYY-MM-DDTHH:MM:SS.ffffffZ` in UTC; a time without a zone is refused."""
    if not isinstance(moment, datetime) or moment.tzinfo is None or moment.utcoffset() is None:
        raise AuditRefused("the audit time must be a timezone-aware datetime")
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def canonical_row(row: Mapping[str, Any]) -> str:
    """The text a row hash covers: fixed field order, UTC time, detail as sorted `k=v` pairs joined by `&` (ASCII keys: code-point order is the C collation)."""
    detail = row["detail"]
    pairs = "&".join("%s=%s" % (key, detail[key]) for key in sorted(detail))
    return SEP.join(
        [
            FORMAT_TAG, str(row["seq"]), row["at"], row["actor_type"], row.get("actor_id") or "", row["action"], row["object_type"],
            row.get("object_id") or "", row.get("case_id") or "", row["outcome"], row["request_id"], pairs,
        ]
    )  # fmt: skip


def row_hash(prev: bytes, row: Mapping[str, Any]) -> bytes:
    """SHA-256 over the previous hash and the canonical text."""
    return hashlib.sha256(prev + canonical_row(row).encode("utf-8")).digest()


class AuditSink(Protocol):
    """What the wrapper and the purge need from an audit store."""

    def append(self, *, actor_type: str, actor_id: Optional[str], action: str, object_type: str, object_id: Optional[str], case_id: Optional[str],
               outcome: str, request_id: str, detail: Optional[Mapping[str, str]] = None) -> int: ...  # fmt: skip


class AuditChain:
    """An in-memory append-only chain. Rows are plain dicts with hex hashes, so they can be exported and verified by `verify_rows`."""

    def __init__(self, clock: Callable[[], datetime]) -> None:
        self._clock = clock
        self._rows: list[dict[str, Any]] = []
        self.available = True  # a test sets it False to model a database that is down

    def __len__(self) -> int:
        return len(self._rows)

    @property
    def head(self) -> tuple[int, str]:
        """The sequence number and hash of the last row (0 and the genesis hash for an empty chain)."""
        if not self._rows:
            return 0, GENESIS.hex()
        return self._rows[-1]["seq"], self._rows[-1]["row_hash"]

    def append(self, *, actor_type: str, actor_id: Optional[str], action: str, object_type: str, object_id: Optional[str] = None,
               case_id: Optional[str] = None, outcome: str, request_id: str, detail: Optional[Mapping[str, str]] = None) -> int:  # fmt: skip
        """Check the shape like `gov.audit_append`, assign the next sequence number, chain the hash. Returns the sequence number."""
        if not self.available:
            raise AuditUnavailable("the audit chain is not available")
        entry = registry_entry(action)
        detail = dict(detail or {})
        for key, value in detail.items():
            if key not in entry[1]:
                raise AuditRefused("a detail key is not registered for this action")
            if not isinstance(value, str) or not _DETAIL_VALUE.match(value):
                raise AuditRefused("a detail value is not a short token")
        if actor_type not in ACTOR_TYPES or outcome not in OUTCOMES:
            raise AuditRefused("actor_type or outcome is not one of the closed values")
        if not isinstance(request_id, str) or not _REQUEST_ID.match(request_id):
            raise AuditRefused("request_id is not a short token")
        if not isinstance(object_type, str) or not _OBJECT_TYPE.match(object_type):
            raise AuditRefused("object_type is not a short lower-case token")
        if object_id is not None and (not isinstance(object_id, str) or not _OBJECT_ID.match(object_id)):
            raise AuditRefused("object_id is not a short token")
        for name, value in (("actor_id", actor_id), ("case_id", case_id)):
            if value is not None and (not isinstance(value, str) or not _ACTOR_OR_CASE.match(value)):
                raise AuditRefused(name + " is not a short token")
        seq, prev_hex = self.head
        row = {
            "seq": seq + 1, "at": utc_text(self._clock()), "actor_type": actor_type, "actor_id": actor_id, "action": action, "object_type": object_type,
            "object_id": object_id, "case_id": case_id, "outcome": outcome, "request_id": request_id, "detail": detail, "prev_hash": prev_hex,
        }  # fmt: skip
        row["row_hash"] = row_hash(bytes.fromhex(prev_hex), row).hex()
        self._rows.append(row)
        return row["seq"]

    def rows(self, *, case_id: Optional[str] = None) -> list[dict[str, Any]]:
        """Copies of the rows, all or those of one case ("owners see their cases' events", SF2 section 4.2)."""
        return [{**r, "detail": dict(r["detail"])} for r in self._rows if case_id is None or r["case_id"] == case_id]

    def verify(self, anchors: Iterable[Mapping[str, Any]] = ()) -> list[tuple[int, str, str]]:
        """`verify_rows` over this chain."""
        return verify_rows(self.rows(), anchors)


def registry_entry(action: str) -> tuple[str, tuple[str, ...]]:
    """The class and detail keys of an action; an unknown action is refused."""
    if not isinstance(action, str) or action not in ACTION_REGISTRY:
        raise AuditRefused("unknown audit action")
    return ACTION_REGISTRY[action]


def verify_rows(rows: Iterable[Mapping[str, Any]], anchors: Iterable[Mapping[str, Any]] = ()) -> list[tuple[int, str, str]]:
    """Recompute the chain from exported rows and compare with external anchors `{seq, head_hash}`. An empty list means chain and anchors agree.

    Findings are `(seq, check, message)` with check one of sequence, link, content, anchor. It does not repair anything and does not prove the
    rows are the ones that were first written: only an anchor taken earlier and kept elsewhere can show that.
    """
    findings: list[tuple[int, str, str]] = []
    prev_hash, prev_seq = GENESIS, 0
    by_seq: dict[int, str] = {}
    for row in rows:
        seq = int(row["seq"])
        if seq != prev_seq + 1:
            findings.append((seq, "sequence", "gap or reorder"))
        if bytes.fromhex(row["prev_hash"]) != prev_hash:
            findings.append((seq, "link", "prev_hash differs from the previous row_hash"))
        if row_hash(bytes.fromhex(row["prev_hash"]), row).hex() != row["row_hash"]:
            findings.append((seq, "content", "row_hash differs from the content"))
        prev_hash, prev_seq = bytes.fromhex(row["row_hash"]), seq
        by_seq[seq] = row["row_hash"]
    for anchor in anchors:
        if anchor["seq"] > prev_seq:
            findings.append((anchor["seq"], "anchor", "the log ends before the anchored row: tail removed"))
        elif by_seq.get(anchor["seq"]) != anchor["head_hash"]:
            findings.append((anchor["seq"], "anchor", "the head hash at the anchored row differs from the external copy"))
    return findings


# ---- the T1 wrapper -------------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Principal:
    """SF2 section 2: who asks. `session` is human or service; a worker acts as its `initiator`."""

    account_id: str
    platform_role: str = "researcher"
    aal: int = 1
    session: str = "human"
    initiator: Optional[str] = None


@dataclass(frozen=True)
class ObjectRef:
    """What the action is about: a short object type, an optional object id and an optional case id."""

    object_type: str
    object_id: Optional[str] = None
    case_id: Optional[str] = None


@dataclass(frozen=True)
class RouteSpec:
    """One protected (or public) route: the access-matrix action it enforces and the audit events it writes."""

    route_id: str
    access_action: str
    audit_on_allow: str
    audit_on_deny: str
    protected: bool = True
    pass_audit_seq: bool = False


@dataclass(frozen=True)
class CallResult:
    """What a wrapped call returns. `audit_seq` is None only when no row was written."""

    allow: bool
    code: str
    audit_seq: Optional[int]
    value: Any
    message: str
    request_id: str
    audit_degraded: bool = False


class UnknownRoute(LookupError):
    """A call named a route that was never registered: the route inventory is incomplete (SF2 AT-2)."""


class RouteInventory:
    """The list of routes the wrapper protects. A route missing here is a route that logs nothing: `gaps` lists them (SF2 AT-2, control for "never logged")."""

    def __init__(self) -> None:
        self._routes: dict[str, RouteSpec] = {}

    def register(self, spec: RouteSpec) -> RouteSpec:
        """Add a route; the audit actions must exist in the registry, and a route id is registered once."""
        registry_entry(spec.audit_on_allow)
        registry_entry(spec.audit_on_deny)
        if spec.route_id in self._routes:
            raise ValueError("route already registered")
        self._routes[spec.route_id] = spec
        return spec

    def get(self, route_id: str) -> RouteSpec:
        if route_id not in self._routes:
            raise UnknownRoute("route is not registered")
        return self._routes[route_id]

    def route_ids(self) -> tuple[str, ...]:
        return tuple(sorted(self._routes))

    def specs(self) -> tuple[RouteSpec, ...]:
        return tuple(self._routes[r] for r in sorted(self._routes))

    def gaps(self, existing_routes: Iterable[str]) -> list[str]:
        """Routes that exist (for example in a web framework's table) and are not registered here, sorted."""
        return sorted(set(existing_routes) - set(self._routes))


Authorise = Callable[[Principal, str, ObjectRef], tuple[bool, str]]


@dataclass
class AuditWrapper:
    """Wrap protected actions: decide, write the audit row, and only then run the action (SF2 section 4.2: no audit row, no action).

    * every call writes exactly one row, allowed or denied, before the action runs (the row's sequence number can go into the export manifest);
    * if the row cannot be written the protected action is refused with `audit_unavailable` and nothing runs; a public route continues and the
      result says `audit_degraded` (SF2 section 7: public and synthetic reads continue);
    * if the authorise step raises, the call is a denial with outcome `error`; it never becomes an allow;
    * the request id comes from an injected factory, never from the clock or a random source.
    """

    chain: AuditSink
    authorise: Authorise
    inventory: RouteInventory
    request_ids: Callable[[], str]

    def call(self, route_id: str, principal: Principal, obj: ObjectRef, action: Callable[..., Any], *args: Any,
             detail: Optional[Mapping[str, str]] = None, **kwargs: Any) -> CallResult:  # fmt: skip
        spec = self.inventory.get(route_id)
        request_id = self.request_ids()
        outcome = None
        try:
            allow, code = self.authorise(principal, spec.access_action, obj)
        except Exception:  # noqa: BLE001 - an authorisation failure is a denial, never an allow
            allow, code, outcome = False, "not_permitted", "error"
        if code not in CODES:
            allow, code = False, "not_permitted"
        allow = bool(allow) and code == "ok"
        event = spec.audit_on_allow if allow else spec.audit_on_deny
        keys = registry_entry(event)[1]
        event_detail = dict(detail or {}) if allow else {}
        if not allow and "reason" in keys:
            event_detail["reason"] = code
        if not allow and detail:
            event_detail.update({k: v for k, v in detail.items() if k in keys and k != "reason"})
        actor_type = "worker" if principal.session == "service" and principal.initiator else ("operator" if principal.platform_role == "operator" else "user")
        degraded = False
        seq: Optional[int]
        try:
            seq = self.chain.append(
                actor_type=actor_type, actor_id=principal.account_id, action=event, object_type=obj.object_type, object_id=obj.object_id,
                case_id=obj.case_id, outcome=outcome or ("allowed" if allow else "denied"), request_id=request_id, detail=event_detail,
            )  # fmt: skip
        except Exception:  # noqa: BLE001 - AuditUnavailable, AuditRefused or anything else: the record could not be written
            seq = None
            if spec.protected:
                return CallResult(False, "audit_unavailable", None, None, message_for("audit_unavailable"), request_id)
            degraded = True
        if not allow:
            return CallResult(False, code, seq, None, message_for(code), request_id, degraded)
        if spec.pass_audit_seq:
            kwargs["audit_seq"] = seq
        return CallResult(True, "ok", seq, action(*args, **kwargs), "", request_id, degraded)


def counter_request_ids(prefix: str = "req") -> Callable[[], str]:
    """A deterministic request-id factory `req-1`, `req-2`, ... for tests and the worked example."""
    state = {"n": 0}

    def make() -> str:
        state["n"] += 1
        return "%s-%d" % (prefix, state["n"])

    return make
