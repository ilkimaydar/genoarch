"""One audit registry and one audit sink for SX1 and SX2 (task SX1-01, the SF2 registry additions; VER15-17 to VER15-20; IFC04 theme TH25 option a).

DEFAULT_ASSUMED TH25(a). Three packages each hold their own stand-in for the SF2 audit writer: ``genoarch_entry`` (33 actions: SF2's 28 plus the five SX1
additions), ``genoarch_runpolicy`` (34: those plus ``local.export``) and ``genoarch_replay`` (7 more SX2 actions). None of the names is a ``genoarch_prov``
event kind (VER15-17 to 19). The default IFC04 recommends keeps audit rows out of the provenance chain, so replay stays byte-stable; this module is the
one mapping table for that default: every action, its class, its detail keys, the package that defines it and the provenance event kind it maps to
(``None`` for every row: audit actions never enter the chain). A test runs once per row.

The merged registry has 41 actions. The two sources agree on every shared action except one class: ``scope_guard.reinstate`` is class ``admin`` in
``genoarch_entry`` and ``guard`` in ``genoarch_runpolicy``; the SX1 conflicts table names the class ``guard`` for the guard events, so ``guard`` is used and
the difference is listed in ``CONFLICTS``. The per-action detail keys of the seven SX2 actions are read from the calls in ``genoarch_replay`` and from the
SX2 fixture ``audit_events.synthetic.jsonl`` (the specification lists 12 keys and no per-action split); their classes are this package's picks (UNVERIFIED).

``UnifiedAuditLog`` writes rows through the chain of ``genoarch_entry.AuditLog`` with this registry, so ``genoarch_entry.verify_rows`` verifies them, and
``genoarch_runpolicy.review_state`` and ``settings_tried`` read them.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, FrozenSet, List, Mapping, Optional, Sequence, Tuple

from genoarch_entry import audit as entry_audit
from genoarch_prov import EVENT_KINDS as PROV_EVENT_KINDS
from genoarch_replay.audit import ACTIONS as REPLAY_ACTIONS
from genoarch_replay.audit import AuditEvent
from genoarch_runpolicy import audit as runpolicy_audit

from .decisions import label

# Detail keys per SX2 action: what genoarch_replay passes to make_event, joined with the SX2 fixture. UNVERIFIED as the owner's list.
REPLAY_KEYS: Dict[str, FrozenSet[str]] = {
    "cohort.create": frozenset({"code", "stage", "n", "tier"}),
    "cohort.resume": frozenset({"why", "n"}),
    "cohort.cancel": frozenset(),
    "record.verify": frozenset({"n_stage", "result"}),
    "replay.start": frozenset({"code", "n"}),
    "usage.export": frozenset({"period", "rows"}),
    "advisory.publish": frozenset({"token"}),
}
# Classes of the SX2 actions: this package's picks from SF2's existing class names (UNVERIFIED; the SX2 specification names none).
REPLAY_CLASSES: Dict[str, str] = {
    "cohort.create": "content_access",
    "cohort.resume": "content_access",
    "cohort.cancel": "content_access",
    "record.verify": "content_access",
    "replay.start": "content_access",
    "usage.export": "export",
    "advisory.publish": "admin",
}
GUARD_CLASS = "guard"  # SX1 conflicts table: the class of the guard events


@dataclass(frozen=True)
class ActionRow:
    """One row of the mapping table."""

    action: str
    cls: str
    detail_keys: Tuple[str, ...]
    defined_in: Tuple[str, ...]
    chain_event_kind: Optional[str]


CONFLICTS: Tuple[Dict[str, str], ...] = (
    {
        "action": "scope_guard.reinstate",
        "genoarch_entry": "admin",
        "genoarch_runpolicy": "guard",
        "chosen": GUARD_CLASS,
        "basis": "SX1 section 'Conflicts with neighbouring specifications', audit registry row: class guard",
    },
)


def unified_registry() -> Dict[str, Tuple[str, FrozenSet[str]]]:
    """The merged registry: action to (class, detail keys). 41 actions."""
    reg: Dict[str, Tuple[str, FrozenSet[str]]] = dict(runpolicy_audit.registry())
    for action, (cls, keys) in entry_audit.registry().items():
        if action not in reg:
            reg[action] = (cls, keys)
    cls, keys = reg["scope_guard.reinstate"]
    reg["scope_guard.reinstate"] = (GUARD_CLASS, keys)
    for action in REPLAY_ACTIONS:
        reg[action] = (REPLAY_CLASSES[action], REPLAY_KEYS[action])
    return reg


def mapping_table() -> Tuple[ActionRow, ...]:
    """The one mapping table: a row per action, sorted by action name. ``chain_event_kind`` is None everywhere (TH25 option a)."""
    in_entry = entry_audit.registry()
    in_policy = runpolicy_audit.registry()
    rows: List[ActionRow] = []
    for action, (cls, keys) in sorted(unified_registry().items()):
        sources = (("genoarch_entry", in_entry), ("genoarch_runpolicy", in_policy), ("genoarch_replay", dict.fromkeys(REPLAY_ACTIONS)))
        where = tuple(n for n, r in sources if action in r)
        rows.append(ActionRow(action, cls, tuple(sorted(keys)), where, None))
    return tuple(rows)


def check_mapping_table(table: Optional[Sequence[ActionRow]] = None) -> List[str]:
    """Problems with the table: a chain event kind that is not a real ``genoarch_prov`` kind, or an action nobody defines. An empty list means it holds."""
    problems: List[str] = []
    for row in table if table is not None else mapping_table():
        if row.chain_event_kind is not None and row.chain_event_kind not in PROV_EVENT_KINDS:
            problems.append("not_a_prov_kind:" + row.action)
        if not row.defined_in:
            problems.append("no_definer:" + row.action)
    return problems


class UnifiedAuditLog:
    """A hash-chained audit log over the merged registry. It never reads a clock: the caller passes the time of every row (``YYYY-MM-DDTHH:MM:SSZ``)."""

    def __init__(self, sink: Optional[entry_audit.AuditSink] = None) -> None:
        self._log = entry_audit.AuditLog(sink)
        self._reg = unified_registry()

    @property
    def rows(self) -> Tuple[Dict[str, Any], ...]:
        return self._log.rows

    @property
    def head_hash(self) -> str:
        return self._log.head_hash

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
        """Write one row and return its ``seq``. An unregistered action or detail key, or a value that is not a short token, raises ``AuditRowRefused``."""
        runpolicy_audit.parse_utc(at)
        batch = entry_audit.AuditBatch(self._reg, len(self._log.rows) + 1, at)
        seq = batch.append(action, actor_type=actor_type, case_id=case_id, object_id=object_id, outcome=outcome, **detail)
        self._log.commit(batch)
        return seq

    def append_event(self, event: AuditEvent, *, at: str, actor_type: str = "system", case_id: Optional[str] = None, object_id: Optional[str] = None) -> int:
        """Write a ``genoarch_replay`` audit event (it carries no time or actor, so the caller passes them)."""
        return self.append(event.action, at=at, actor_type=actor_type, case_id=case_id, object_id=object_id, outcome=event.outcome, **dict(event.detail))

    def adopt(self, rows: Sequence[Mapping[str, Any]]) -> Tuple[int, ...]:
        """Re-write rows made by another writer (``genoarch_entry``, ``genoarch_runpolicy``) into this chain, checking each against the merged registry."""
        seqs = []
        for row in rows:
            seqs.append(
                self.append(
                    str(row["action"]),
                    at=str(row["at"]),
                    actor_type=str(row.get("actor_type", "system")),
                    case_id=row.get("case_id"),
                    object_id=row.get("object_id"),
                    outcome=str(row.get("outcome", "allowed")),
                    **dict(row.get("detail", {})),
                )
            )
        return tuple(seqs)

    def verify(self) -> List[str]:
        """Problem tokens of the chain (``bad_seq``, ``bad_link``, ``bad_hash`` with a position); empty when it holds."""
        return entry_audit.verify_rows(self.rows)


def labels() -> List[str]:
    """The label this module's output carries."""
    return [label("TH25")]
