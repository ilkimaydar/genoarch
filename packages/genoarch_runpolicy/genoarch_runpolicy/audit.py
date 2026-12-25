"""Integration shim: the SF2 audit registry and a small in-memory audit log.

INTEGRATION SHIM. SF2's `gov.audit_append` (a Postgres chain with a closed registry of action names and detail keys) has no package yet. This module
holds just enough of it for the three rows of this package: the 28 action names and their detail keys (read from `sf2_governance.draft.sql`, table
`gov.audit_action`, this session), the SX1 additions of section 4 and the conflicts table (`consent.event`, `consent.propagate`, `lint.refuse`,
`scope_guard.deny`, `scope_guard.reinstate`, class `guard`, and the `run.start` keys `policy` and `spec`), and the one SX2 action that F6d writes
(`local.export`, keys `files` and `level`). Replace it with the real audit module when it exists; the row shape (plain dictionaries) is the one the
SX1 reference model uses.

Rules kept from the SQL: an unregistered action or detail key is refused, and a detail value is a short token (letters, digits and `_ . : -`, 1 to 64
characters), so an audit row cannot carry free text, a case identifier or a destination address.
"""
import re
from datetime import datetime, timezone
from typing import Any, Dict, FrozenSet, List, Mapping, Optional, Tuple

TOKEN = re.compile(r"^[A-Za-z0-9_.:\-]{1,64}$")
_AT = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
ACTOR_TYPES = ("user", "system", "operator", "worker")
OUTCOMES = ("allowed", "denied", "error")

SF2_ACTIONS: Dict[str, Tuple[str, FrozenSet[str]]] = {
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

SX1_ADDITIONS: Dict[str, Tuple[str, FrozenSet[str]]] = {
    "consent.event": ("consent", frozenset({"kind", "version"})),
    "consent.propagate": ("consent", frozenset({"kind", "artefact", "result"})),
    "scope_guard.deny": ("guard", frozenset({"stage", "rule", "target", "library"})),
    "lint.refuse": ("guard", frozenset({"stage", "rule", "target", "library"})),
    "scope_guard.reinstate": ("guard", frozenset()),  # class guard for all three guard events: a reading of the SX1 conflicts table (UNVERIFIED)
}
RUN_START_EXTRA = frozenset({"policy", "spec"})
SX2_ADDITIONS: Dict[str, Tuple[str, FrozenSet[str]]] = {"local.export": ("export", frozenset({"files", "level"}))}  # class: this package's pick (UNVERIFIED)


def registry() -> Dict[str, Tuple[str, FrozenSet[str]]]:
    """The registry this shim enforces: SF2's 28 actions, the SX1 additions, `run.start` with its two new keys, and `local.export`."""
    reg = dict(SF2_ACTIONS)
    reg.update(SX1_ADDITIONS)
    reg.update(SX2_ADDITIONS)
    cls, keys = reg["run.start"]
    reg["run.start"] = (cls, keys | RUN_START_EXTRA)
    return reg


def parse_utc(text: str) -> datetime:
    """Parse `YYYY-MM-DDTHH:MM:SSZ` as a UTC time; anything else raises ValueError."""
    if not isinstance(text, str) or not _AT.match(text):
        raise ValueError("a time is written YYYY-MM-DDTHH:MM:SSZ")
    return datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def format_utc(moment: datetime) -> str:
    """Write a time as `YYYY-MM-DDTHH:MM:SSZ` (UTC)."""
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class AuditLog:
    """Append-only list of audit rows (plain dictionaries). The caller passes the time of every row: this class never reads a clock."""

    def __init__(self) -> None:
        self._registry = registry()
        self._rows: List[Dict[str, Any]] = []

    @property
    def rows(self) -> Tuple[Dict[str, Any], ...]:
        """The rows written so far, in order."""
        return tuple(self._rows)

    def append(
        self,
        action: str,
        *,
        at: str,
        actor_type: str = "system",
        case_id: Optional[str] = None,
        object_id: Optional[str] = None,
        outcome: str = "allowed",
        **detail: str,
    ) -> int:
        """Write one row and return its `seq`. An unknown action, an unregistered detail key or a value that is not a short token raises ValueError."""
        if actor_type not in ACTOR_TYPES:
            raise ValueError("unknown actor_type")
        if outcome not in OUTCOMES:
            raise ValueError("unknown outcome")
        if action not in self._registry:
            raise ValueError("unregistered action")
        parse_utc(at)
        for name, value in (("case_id", case_id), ("object_id", object_id)):
            if value is not None and not TOKEN.match(str(value)):
                raise ValueError(f"{name} is not a short token")
        allowed = self._registry[action][1]
        for key, value in detail.items():
            if key not in allowed:
                raise ValueError(f"detail key {key} is not registered for {action}")
            if not isinstance(value, str) or not TOKEN.match(value):
                raise ValueError(f"detail value for {key} is not a short token")
        row = {
            "seq": len(self._rows) + 1,
            "at": at,
            "actor_type": actor_type,
            "action": action,
            "case_id": case_id,
            "object_id": object_id,
            "outcome": outcome,
            "detail": dict(detail),
        }
        self._rows.append(row)
        return row["seq"]


def detail_keys(action: str) -> FrozenSet[str]:
    """The registered detail keys of `action` (empty for an unknown action)."""
    return registry().get(action, ("", frozenset()))[1]


def rows_of(source: Any) -> Tuple[Mapping[str, Any], ...]:
    """Accept an `AuditLog` or any sequence of row dictionaries."""
    return source.rows if isinstance(source, AuditLog) else tuple(source)
