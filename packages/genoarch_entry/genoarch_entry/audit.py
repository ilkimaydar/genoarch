"""The audit registry with the SX1 additions, and a small hash-chained audit log that fails closed (SX1 section 4 F1c; task SX1-01 registry additions, SX1-07).

The 28 base names and their 11 classes were read from the SF2 draft SQL (`sf2_governance.draft.sql`, table `gov.audit_action`) in this session. SX1 adds
five names, the class `guard` and two detail keys on `run.start` (the specification's conflicts table, row "SF2 audit registry"): 33 names and 12 classes
in all. The detail keys of each action are closed and every detail value is a short token, so an audit row cannot hold free text, an address or a case
content.

Integration shim: SF2's `gov.audit_append` (a Postgres function) has no package yet. `AuditLog` mimics its checks (registered action, registered detail
keys, token values, string values only) with two deliberate differences, both listed in the report: the token pattern here has no `@` or `+` and is never
empty (the SQL allows them), and the row hash is the SHA-256 of canonical JSON, not the SQL's own text form, so the two chains are not byte-compatible.
The log never reads a clock: the caller passes `at`.
"""

from __future__ import annotations

import re
from typing import Any, Dict, FrozenSet, List, Mapping, Optional, Protocol, Sequence, Tuple

from genoarch_schema import canonical_json, sha256_hex

ACTOR_TYPES = ("user", "system", "operator", "worker")
OUTCOMES = ("allowed", "denied", "error")
TOKEN = re.compile(r"[A-Za-z0-9_.:\-]{1,64}")
GENESIS_TEXT = "udp-audit-genesis-v1"  # the seed of the SQL head row; here it only seeds the first prev_hash
GENESIS_HASH = sha256_hex(GENESIS_TEXT)

SF2_ACTIONS: Mapping[str, Tuple[str, FrozenSet[str]]] = {
    "auth.login": ("auth", frozenset({"aal"})),
    "auth.denied": ("auth", frozenset({"reason"})),
    "case.create": ("content_access", frozenset()),
    "case.view": ("content_access", frozenset()),
    "case.delete": ("content_access", frozenset()),
    "case.purge": ("retention", frozenset({"receipt", "policy"})),
    "grant.create": ("share", frozenset({"flags", "expires_days"})),
    "grant.revoke": ("share", frozenset()),
    "grant.denied": ("share", frozenset({"reason"})),
    "run.start": ("content_access", frozenset({"tier"})),
    "export.create": ("export", frozenset({"kind", "profile"})),
    "export.denied": ("export", frozenset({"kind", "reason"})),
    "consent.attest": ("consent", frozenset({"scope", "basis", "version"})),
    "consent.revoke": ("consent", frozenset({"scope"})),
    "signoff.record": ("signoff", frozenset({"subject", "decision"})),
    "key.store": ("key", frozenset({"provider", "key_id"})),
    "key.use": ("key", frozenset({"provider", "key_id", "purpose"})),
    "key.revoke": ("key", frozenset({"provider", "key_id"})),
    "key.use_denied": ("key", frozenset({"provider", "reason"})),
    "operator.break_glass_open": ("admin", frozenset({"reason_code", "ticket"})),
    "operator.break_glass_close": ("admin", frozenset({"ticket"})),
    "policy.change": ("admin", frozenset({"policy", "version"})),
    "role.change": ("admin", frozenset({"role"})),
    "retention.sweep": ("retention", frozenset({"purged", "policy"})),
    "approval.record": ("approval", frozenset({"dataset", "status"})),
    "audit.anchor": ("system", frozenset({"anchored_seq", "channel"})),
    "audit.verify": ("system", frozenset({"result", "checked"})),
    "audit.read": ("system", frozenset({"scope"})),
}
SX1_ADDITIONS: Mapping[str, Tuple[str, FrozenSet[str]]] = {
    "consent.event": ("consent", frozenset({"kind", "version"})),
    "consent.propagate": ("consent", frozenset({"kind", "artefact", "result"})),
    "scope_guard.deny": ("guard", frozenset({"stage", "rule", "target", "library"})),
    "lint.refuse": ("guard", frozenset({"stage", "rule", "target", "library"})),
    "scope_guard.reinstate": ("admin", frozenset()),
}
RUN_START_EXTRA_KEYS = frozenset({"policy", "spec"})


def registry() -> Dict[str, Tuple[str, FrozenSet[str]]]:
    """The full registry: 33 action names in 12 classes, each with its closed set of detail keys."""
    reg = dict(SF2_ACTIONS)
    reg.update(SX1_ADDITIONS)
    cls, keys = reg["run.start"]
    reg["run.start"] = (cls, keys | RUN_START_EXTRA_KEYS)
    return reg


class AuditUnavailable(RuntimeError):
    """The audit chain could not take the rows. The event that needed them is not applied (fail closed, SX1 section 7)."""


class AuditRowRefused(ValueError):
    """A row broke a registry rule. The message names the rule and never repeats the value."""


class AuditSink(Protocol):
    """Where committed rows go. `write` takes a whole batch or raises `AuditUnavailable`, so a batch is all or nothing."""

    def write(self, rows: Sequence[Mapping[str, Any]]) -> None: ...


class MemorySink:
    """An in-memory sink for tests and the worked example."""

    def __init__(self) -> None:
        self.rows: List[Dict[str, Any]] = []

    def write(self, rows: Sequence[Mapping[str, Any]]) -> None:
        self.rows.extend(dict(r) for r in rows)


class UnavailableSink:
    """A sink that is down: every write raises. Used to prove that an event is not applied when the audit chain is unavailable."""

    def write(self, rows: Sequence[Mapping[str, Any]]) -> None:
        raise AuditUnavailable("the audit chain is unavailable")


def _row_hash(prev_hash: str, row: Mapping[str, Any]) -> str:
    return sha256_hex(canonical_json({"prev_hash": prev_hash, "row": dict(row)}))


class AuditBatch:
    """Rows staged for one event. Nothing is written until `AuditLog.commit`; the sequence numbers are known at once, so a receipt can name its row."""

    def __init__(self, reg: Mapping[str, Tuple[str, FrozenSet[str]]], first_seq: int, at: str) -> None:
        self._reg = reg
        self._first = first_seq
        self._at = at
        self.rows: List[Dict[str, Any]] = []

    def append(
        self, action: str, *, actor_type: str, case_id: Optional[str] = None, object_id: Optional[str] = None, outcome: str = "allowed", **detail: str
    ) -> int:
        """Check one row against the registry and stage it; return its sequence number. Raises `AuditRowRefused` on any rule."""
        if actor_type not in ACTOR_TYPES:
            raise AuditRowRefused("actor_type is not registered")
        if outcome not in OUTCOMES:
            raise AuditRowRefused("outcome is not registered")
        if action not in self._reg:
            raise AuditRowRefused("action is not registered")
        allowed = self._reg[action][1]
        for key, value in detail.items():
            if key not in allowed:
                raise AuditRowRefused("detail key is not registered for this action")
            if not isinstance(value, str) or TOKEN.fullmatch(value) is None:
                raise AuditRowRefused("detail value is not a short token")
        for field in (case_id, object_id):
            if field is not None and TOKEN.fullmatch(field) is None:
                raise AuditRowRefused("case_id or object_id is not a short token")
        seq = self._first + len(self.rows)
        self.rows.append(
            {
                "seq": seq,
                "at": self._at,
                "actor_type": actor_type,
                "action": action,
                "case_id": case_id,
                "object_id": object_id,
                "outcome": outcome,
                "detail": dict(detail),
            }
        )
        return seq


class AuditLog:
    """An append-only, hash-chained log over an injected sink. Rows are staged in a batch and committed together or not at all."""

    def __init__(self, sink: Optional[AuditSink] = None) -> None:
        self._sink: AuditSink = sink if sink is not None else MemorySink()
        self._reg = registry()
        self._rows: List[Dict[str, Any]] = []
        self._head = GENESIS_HASH

    @property
    def rows(self) -> Tuple[Dict[str, Any], ...]:
        return tuple(self._rows)

    @property
    def head_hash(self) -> str:
        return self._head

    def batch(self, at: str) -> AuditBatch:
        return AuditBatch(self._reg, len(self._rows) + 1, at)

    def commit(self, batch: AuditBatch) -> None:
        """Chain the staged rows and hand them to the sink. If the sink raises, the log is unchanged and the error is `AuditUnavailable`."""
        prev = self._head
        chained: List[Dict[str, Any]] = []
        for row in batch.rows:
            row_hash = _row_hash(prev, row)
            chained.append(dict(row, prev_hash=prev, row_hash=row_hash))
            prev = row_hash
        try:
            self._sink.write(chained)
        except AuditUnavailable:
            raise
        except Exception as exc:  # noqa: BLE001 - any sink failure is an unavailable chain
            raise AuditUnavailable("the audit chain could not take the rows") from exc
        self._rows.extend(chained)
        self._head = prev


def verify_rows(rows: Sequence[Mapping[str, Any]]) -> List[str]:
    """Problem tokens for a stored chain: `bad_seq`, `bad_link` or `bad_hash`, with the row position; an empty list means the chain holds."""
    problems: List[str] = []
    prev = GENESIS_HASH
    for index, row in enumerate(rows):
        body = {k: v for k, v in row.items() if k not in ("prev_hash", "row_hash")}
        if row.get("seq") != index + 1:
            problems.append("bad_seq:%d" % index)
        if row.get("prev_hash") != prev:
            problems.append("bad_link:%d" % index)
        if row.get("row_hash") != _row_hash(str(row.get("prev_hash")), body):
            problems.append("bad_hash:%d" % index)
        prev = str(row.get("row_hash"))
    return problems
