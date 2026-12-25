"""F1c: consent lifecycle events and their propagation (SX1 section 2 `ConsentEvent` and `Receipt`, section 4 F1c; tasks SX1-07, SX1-09, SX1-10).

One call, `ConsentCase.apply(event, actor, now=...)`, takes one consent event. The order is the specification's: the actor (a signed-in human at aal2 with
the admin capability; only the expiry timer may act as the system), then replay by `event_id` (a replay does nothing), the event kind, the record version.
A pass writes one new version of the case governance record (built on `genoarch_gov.seal`, checked with `genoarch_gov.check_amendment` and the chain
verifier, so the shipped record model and its invariants decide what a valid version is), writes one `consent.event` audit row and one `consent.propagate`
row per artefact that the matrix acts on, and returns one receipt per artefact plus one for the record. If the audit chain cannot take the rows the event
is not applied (fail closed). Nothing is deleted here: a purge is queued with a due date seven days out and carried out by SF2's sweep; a sent export
cannot be recalled, so it is marked `consent_void` with `recipient_notice_due`, and the researcher's own state `user_says_withdrawn` is never written by
the platform (SX1 conflicts table, OD-144 a).

The notice that a person receives is labelled automated and holds counts and a closed kind label, never an identifier. Texts are proposals pending counsel
(OD-013). Everything in this module is research-use-only plumbing and gives no legal advice.
"""

from __future__ import annotations

import copy
import re
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

import genoarch_gov as gov
from genoarch_gov.chain import ChainBroken, GovernanceLog
from genoarch_schema import GovernanceRecord, sha256_hex
from pydantic import BaseModel, ConfigDict

from .audit import AuditLog, AuditUnavailable
from .matrix import (
    ARTEFACT_KINDS,
    EVENT_KINDS,
    FORBIDDEN_STATES,
    MATRIX,
    NEW_STATE,
    PURGE_DAYS,
    SCOPE_NAMES,
    Artefact,
    matrix_for,
)
from .texts import KIND_LABELS, f1c_text

TIME_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
TRI_VALUES = ("yes", "no", "unknown", "not_applicable")
_TOKEN = re.compile(r"[A-Za-z0-9_.:\-]{1,64}")
SYSTEM_EVENT_KINDS = frozenset({"expired"})  # the only kind the timer may send


def parse_time(text: str) -> datetime:
    """A UTC time written YYYY-MM-DDTHH:MM:SSZ; raises ValueError for anything else."""
    return datetime.strptime(text, TIME_FORMAT).replace(tzinfo=timezone.utc)


def format_time(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).strftime(TIME_FORMAT)


class ConsentEvent(BaseModel):
    """One consent change (SX1 section 2). `scope_removed`, `recontact` and `relative_ref` are used only by the kinds that need them."""

    model_config = ConfigDict(frozen=True, extra="forbid", hide_input_in_errors=True)

    event_id: str
    kind: str
    record_version: int
    effective_at: str
    scope_removed: Tuple[str, ...] = ()
    recontact: Optional[str] = None
    relative_ref: Optional[str] = None


def parse_event(raw: Any) -> Optional[ConsentEvent]:
    """The event as a `ConsentEvent`, or None when it is malformed or of an unknown kind (the caller answers `CE_KIND`). Free text cannot pass: every
    field is closed or a short token."""
    if isinstance(raw, ConsentEvent):
        raw = raw.model_dump()
    if not isinstance(raw, Mapping):
        return None
    allowed = {"event_id", "kind", "record_version", "effective_at", "scope_removed", "recontact", "relative_ref"}
    if set(raw) - allowed:
        return None
    event_id, kind, version, effective = raw.get("event_id"), raw.get("kind"), raw.get("record_version"), raw.get("effective_at")
    if not isinstance(event_id, str) or _TOKEN.fullmatch(event_id) is None or kind not in EVENT_KINDS:
        return None
    if isinstance(version, bool) or not isinstance(version, int) or version < 1 or not isinstance(effective, str):
        return None
    try:
        parse_time(effective)
    except ValueError:
        return None
    scope = raw.get("scope_removed", [])
    recontact, ref = raw.get("recontact"), raw.get("relative_ref")
    if not isinstance(scope, (list, tuple)) or any(s not in SCOPE_NAMES for s in scope) or len(set(scope)) != len(scope):
        return None
    if kind == "scope_changed" and not scope:  # a scope change that removes nothing is not a change (UNVERIFIED pick; CE_KIND reused)
        return None
    if kind != "scope_changed" and scope:
        return None
    if kind == "recontact_changed" and recontact not in TRI_VALUES:
        return None
    if kind != "recontact_changed" and recontact is not None:
        return None
    if kind == "relative_withdrawn" and (not isinstance(ref, str) or _TOKEN.fullmatch(ref) is None):
        return None
    if kind != "relative_withdrawn" and ref is not None:
        return None
    return ConsentEvent(
        event_id=event_id, kind=kind, record_version=version, effective_at=effective, scope_removed=tuple(scope), recontact=recontact, relative_ref=ref
    )


class Actor(BaseModel):
    """Who sent the event. `type` is `human_session`, `service` or `system`; `aal` is the authenticator assurance level of the session; `caps` its
    capabilities."""

    model_config = ConfigDict(frozen=True, extra="forbid", hide_input_in_errors=True)

    type: str
    aal: int = 0
    caps: Tuple[str, ...] = ()


def parse_actor(raw: Any) -> Actor:
    if isinstance(raw, Actor):
        return raw
    if not isinstance(raw, Mapping):
        return Actor(type="service")
    aal = raw.get("aal", 0)
    caps = raw.get("caps", [])
    kind = raw.get("type")
    return Actor(
        type=kind if isinstance(kind, str) else "service",
        aal=aal if isinstance(aal, int) and not isinstance(aal, bool) else 0,
        caps=tuple(c for c in caps if isinstance(c, str)) if isinstance(caps, (list, tuple)) else (),
    )


def human_gate(actor: Actor, *, system_ok: bool = False) -> Optional[str]:
    """A refusal code or None. Binding changes need a signed-in human session at aal2 with the admin capability; only the expiry timer may act as the system."""
    if actor.type == "system" and system_ok:
        return None
    if actor.type != "human_session":
        return "needs_human_session"
    if actor.aal < 2:
        return "needs_mfa"
    if "admin" not in actor.caps:
        return "not_permitted"
    return None


class Receipt(BaseModel):
    """One receipt for one artefact (or for the record itself, artefact kind `cgr`): what was done, its outcome and the audit row that says so."""

    model_config = ConfigDict(frozen=True, extra="forbid", hide_input_in_errors=True)

    receipt_id: str
    event_id: str
    artefact_kind: str
    artefact_ref: str
    action: str
    outcome: str
    audit_seq: int


class ConsentResult(BaseModel):
    """The answer to one event: applied (`ok`), replayed (`code` IDEMPOTENT) or refused (a code and its fixed text). A refused event changed nothing."""

    model_config = ConfigDict(frozen=True, extra="forbid", hide_input_in_errors=True)

    ok: bool
    code: Optional[str] = None
    text: Optional[str] = None
    replayed: bool = False
    record_version: Optional[int] = None
    receipts: Tuple[Receipt, ...] = ()
    notice: Optional[str] = None
    alerts: Tuple[str, ...] = ()


def build_notice(kind: str, when: str, n_acted: int, n_sent: int) -> str:
    """The automated, content-free notice: counts and a closed kind label (SX1 section 4 F1c). `when` is a date, not a time."""
    label = KIND_LABELS.get(kind) if isinstance(kind, str) else None
    if label is None:
        raise KeyError("the notice kind is not a consent event kind")  # fixed text: the caller's value is not repeated (VER15-26)
    text = f1c_text("NOTICE", kind_label=label, date=when, n_acted=n_acted)
    if n_sent:
        text += " " + f1c_text("NOTICE_SENT", n_sent=n_sent)
    return text


def asof_replay(record: GovernanceRecord) -> str:
    """After a withdrawal only a tombstone and hashes remain, so an as-of replay is impossible by design (SF5 via SX1 section 6)."""
    return "replay_impossible" if record.status == "revoked" else "possible"


def _actor_type(actor: Actor) -> str:
    return {"human_session": "user", "system": "system"}.get(actor.type, "worker")


def _ref(label: str) -> str:
    return sha256_hex(label)


def expiry_event(record: GovernanceRecord, now: str) -> Optional[ConsentEvent]:
    """The `expired` event the timer sends when the record's ethics window has ended (`legal_basis.valid_to` before today), else None.

    The event id is derived from the governance id and the version, so a timer that fires twice sends the same event and the second is a replay.
    """
    valid_to = record.legal_basis.valid_to
    if record.status != "active" or valid_to is None:
        return None
    if date.fromisoformat(valid_to) >= parse_time(now).date():
        return None
    event_id = "ce_exp_" + sha256_hex("%s:%d" % (record.governance_id, record.record_version))[:16]
    return ConsentEvent(event_id=event_id, kind="expired", record_version=record.record_version, effective_at=now)


class ConsentCase:
    """One case's consent state: its governance chain, its artefacts, its audit log and the receipts it has issued.

    Everything is built on copies and swapped in only after the audit chain has taken the rows, so a refused or failed event leaves no trace in the state.
    """

    def __init__(
        self,
        chain: Iterable[Mapping[str, Any]],
        artefacts: Iterable[Mapping[str, Any]],
        *,
        audit: Optional[AuditLog] = None,
        matrix: Mapping[str, Mapping[str, str]] = MATRIX,
    ) -> None:
        self._chain: List[Dict[str, Any]] = [copy.deepcopy(dict(r)) for r in chain]
        self._log = GovernanceLog.from_records(self._chain)  # raises ChainBroken unless the whole chain verifies
        self._artefacts: List[Artefact] = [Artefact(a) for a in artefacts]
        self.audit = audit if audit is not None else AuditLog()
        self._matrix = matrix
        self._seen: Dict[str, Tuple[str, Tuple[Receipt, ...]]] = {}
        self._event_kinds: Dict[str, str] = {}
        self.receipts: List[Receipt] = []
        self.notices: List[str] = []

    # ---- reads ----------------------------------------------------------------------------------------------------------------
    @property
    def head(self) -> GovernanceRecord:
        record = self._log.head(self._log.governance_ids()[0])
        assert record is not None
        return record

    @property
    def versions(self) -> Tuple[GovernanceRecord, ...]:
        return self._log.chain(self._log.governance_ids()[0])

    @property
    def artefacts(self) -> Tuple[Artefact, ...]:
        return tuple(a.copy() for a in self._artefacts)

    def use_decision(self, use: str, now: str) -> Tuple[str, Optional[str]]:
        """What the governance gate says about a use of this case now: `run`, `export` or `reanalysis_watch`. Returns (verdict, denial code or None)."""
        moment = parse_time(now)
        if use == "run":
            decision = gov.check(self.head, "purpose", {"purpose": "research"}, now=moment)
        elif use == "export":
            decision = gov.check(self.head, "export", {"sharing_level": 1}, now=moment)
        elif use == "reanalysis_watch":
            decision = gov.check(self.head, "purpose", {"purpose": "reanalysis_watch"}, now=moment)
        else:
            raise ValueError("use must be run, export or reanalysis_watch")
        code = decision.code.value if decision.code is not None else None
        return decision.verdict.value, code

    # ---- the event ------------------------------------------------------------------------------------------------------------
    def _refuse(self, code: str, *, audit_row: Optional[Tuple[Actor, str]] = None, now: str) -> ConsentResult:
        alerts: Tuple[str, ...] = ()
        if audit_row is not None:
            actor, reason = audit_row
            batch = self.audit.batch(now)
            batch.append("auth.denied", actor_type=_actor_type(actor), case_id=self.head.case_id, outcome="denied", reason=reason)
            try:
                self.audit.commit(batch)
            except AuditUnavailable:
                alerts = ("audit_unavailable",)
        return ConsentResult(ok=False, code=code, text=f1c_text(code), alerts=alerts)

    def apply(self, raw_event: Any, raw_actor: Any, *, now: str) -> ConsentResult:
        """Apply one consent event, or refuse it. `now` is an injected UTC time (YYYY-MM-DDTHH:MM:SSZ): this module never reads a clock."""
        actor = parse_actor(raw_actor)
        raw_kind = raw_event.get("kind") if isinstance(raw_event, Mapping) else getattr(raw_event, "kind", None)
        gate = human_gate(actor, system_ok=raw_kind in SYSTEM_EVENT_KINDS)
        if gate is not None:
            return self._refuse(gate, audit_row=(actor, gate), now=now)
        event = parse_event(raw_event)
        if event is None:
            return self._refuse("CE_KIND", now=now)
        digest = sha256_hex(event.model_dump_json())
        if event.event_id in self._seen:
            if self._seen[event.event_id][0] != digest:  # the same id with other content is not a replay (UNVERIFIED pick; CE_KIND reused)
                return self._refuse("CE_KIND", now=now)
            return ConsentResult(ok=True, code="IDEMPOTENT", replayed=True, record_version=self.head.record_version, receipts=self._seen[event.event_id][1])
        head = self.head
        if event.record_version != head.record_version:
            return self._refuse("CE_VERSION", now=now)
        try:
            new_body = self._next_body(head, event)
            candidate = GovernanceLog.from_records(self._chain + [new_body])
            decision = gov.check_amendment(head, new_body, now=parse_time(event.effective_at))
        except (ChainBroken, ValueError, TypeError) as exc:
            raise ConsentRecordError("the new record version is not valid: " + type(exc).__name__) from exc
        if not decision.allowed:
            code = decision.code.value if decision.code is not None else "GOV_NOT_ACTIVE"
            return ConsentResult(ok=False, code=code, text=f1c_text(code))
        new_head = candidate.head(head.governance_id)
        assert new_head is not None

        plan = matrix_for(event.kind, event.scope_removed, self._matrix)
        artefacts = [a.copy() for a in self._artefacts]
        batch = self.audit.batch(now)
        batch.append(
            "consent.event",
            actor_type=_actor_type(actor),
            case_id=head.case_id,
            object_id=event.event_id,
            kind=event.kind,
            version=str(new_head.record_version),
        )
        receipts: List[Receipt] = [
            Receipt(
                receipt_id="rc_%s_cgr" % event.event_id,
                event_id=event.event_id,
                artefact_kind="cgr",
                artefact_ref=_ref("cgr:%s:%d" % (new_head.governance_id, new_head.record_version)),
                action="marked",
                outcome="done",
                audit_seq=batch.rows[0]["seq"],
            )
        ]
        alerts: List[str] = []
        due = format_time(parse_time(event.effective_at) + timedelta(days=PURGE_DAYS))
        for art in artefacts:
            action = plan.get(art.kind) if art.kind in ARTEFACT_KINDS else None
            if action is None:  # no handler for this artefact kind: the event still applies, the artefact is blocked and an alert is raised (SX1 section 7)
                art.state = "blocked"
                alerts.append("no_handler:" + art.kind)
                seq = batch.append(
                    "consent.propagate",
                    actor_type="system",
                    case_id=head.case_id,
                    object_id=art.id,
                    outcome="error",
                    kind=event.kind,
                    artefact=art.kind,
                    result="no_handler",
                )
                receipts.append(
                    Receipt(
                        receipt_id="rc_%s_%s" % (event.event_id, art.id),
                        event_id=event.event_id,
                        artefact_kind=art.kind,
                        artefact_ref=_ref("artefact:" + art.id),
                        action="blocked",
                        outcome="error",
                        audit_seq=seq,
                    )
                )
                continue
            if action == "none":
                continue
            if event.kind == "relative_withdrawn" and art.kind == "relative_linked" and art.relative_ref != event.relative_ref:
                continue
            self._act(art, action, event, due)
            seq = batch.append(
                "consent.propagate", actor_type="system", case_id=head.case_id, object_id=art.id, kind=event.kind, artefact=art.kind, result="done"
            )
            receipts.append(
                Receipt(
                    receipt_id="rc_%s_%s" % (event.event_id, art.id),
                    event_id=event.event_id,
                    artefact_kind=art.kind,
                    artefact_ref=_ref("artefact:" + art.id),
                    action=action,
                    outcome="done",
                    audit_seq=seq,
                )
            )
        try:
            self.audit.commit(batch)
        except AuditUnavailable:  # fail closed: nothing below has run, so the state is untouched
            return ConsentResult(ok=False, code="audit_unavailable", text=f1c_text("audit_unavailable"), alerts=("audit_unavailable",))
        self._chain.append(new_body)
        self._log = candidate
        self._artefacts = artefacts
        self._event_kinds[event.event_id] = event.kind
        acted = [r for r in receipts if r.artefact_kind != "cgr"]
        notice = build_notice(event.kind, parse_time(now).date().isoformat(), len(acted), sum(1 for r in acted if r.artefact_kind == "export_sent"))
        self._seen[event.event_id] = (digest, tuple(receipts))
        self.receipts.extend(receipts)
        self.notices.append(notice)
        return ConsentResult(ok=True, record_version=new_head.record_version, receipts=tuple(receipts), notice=notice, alerts=tuple(alerts))

    def _next_body(self, head: GovernanceRecord, event: ConsentEvent) -> Dict[str, Any]:
        """The next version of the record as sealed data: the old version with the one change, its version raised, linked to the old entry hash."""
        body = gov.record_data(head)
        body["record_version"] = head.record_version + 1
        body["created_at"] = event.effective_at
        body["audit"] = {"prev_hash": head.audit.entry_hash, "entry_hash": "0" * 64}
        if event.kind == "withdrawn":
            body["status"] = "revoked"
        elif event.kind == "expired":
            body["status"] = "expired"
        elif event.kind == "scope_changed":
            for scope in event.scope_removed:
                if scope == "sharing":
                    body["platform_uses"]["sharing_level"] = 0
                else:
                    body["platform_uses"][scope] = False
        elif event.kind == "recontact_changed":
            body["legal_basis"]["consent_elements"]["recontact_for_matching"] = event.recontact
        return gov.seal(body)

    def _act(self, art: Artefact, action: str, event: ConsentEvent, due: str) -> None:
        if action == "marked":  # a sent export: the state is the researcher's own statement and stays as it is
            art.consent_void = True
            art.recipient_notice_due = True
            return
        new_state = NEW_STATE[action]
        if new_state in FORBIDDEN_STATES:
            raise ConsentRecordError("the platform never writes a researcher-owned state")
        art.state = new_state
        if action == "purged":
            art.purge_due = due
            art.purge_event_id = event.event_id
        if action == "suspended":  # a suspended grant keeps view access only
            art.flags = [f for f in art.flags if f == "see"]

    # ---- the purge window -----------------------------------------------------------------------------------------------------
    def overdue_purges(self, now: str) -> List[str]:
        """Ids of artefacts still queued for deletion after their due time (SX1 section 7: receipt outcome `error`, SF2 alert, the status stays as it is)."""
        moment = parse_time(now)
        return [a.id for a in self._artefacts if a.state == "purge_queued" and a.purge_due is not None and parse_time(a.purge_due) < moment]

    def flag_overdue_purges(self, now: str) -> Tuple[Receipt, ...]:
        """Write one `error` receipt and one audit row for each overdue purge, and return the receipts. The governance status is not touched."""
        overdue = self.overdue_purges(now)
        if not overdue:
            return ()
        batch = self.audit.batch(now)
        issued: List[Receipt] = []
        for art in self._artefacts:
            if art.id not in overdue:
                continue
            kind = self._event_kinds.get(art.purge_event_id or "", "withdrawn")
            seq = batch.append(
                "consent.propagate",
                actor_type="system",
                case_id=self.head.case_id,
                object_id=art.id,
                outcome="error",
                kind=kind,
                artefact=art.kind,
                result="purge_overdue",
            )
            issued.append(
                Receipt(
                    receipt_id="rc_%s_%s_overdue" % (art.purge_event_id, art.id),
                    event_id=art.purge_event_id or "none",
                    artefact_kind=art.kind,
                    artefact_ref=_ref("artefact:" + art.id),
                    action="purged",
                    outcome="error",
                    audit_seq=seq,
                )
            )
        self.audit.commit(batch)
        self.receipts.extend(issued)
        return tuple(issued)

    def run_expiry_timer(self, now: str) -> ConsentResult:
        """What the expiry timer does: send the `expired` event as the system actor when the ethics window has ended. Returns a refusal result with code
        `not_due` otherwise."""
        event = expiry_event(self.head, now)
        if event is None:
            return ConsentResult(ok=False, code="not_due")
        return self.apply(event, Actor(type="system"), now=now)


class ConsentRecordError(RuntimeError):
    """The next record version could not be built or verified. The state is unchanged. This is a platform fault, not a refusal of a person's request."""


def matrix_row_counts(matrix: Mapping[str, Mapping[str, str]] = MATRIX) -> Dict[str, int]:
    """How many artefact kinds each event kind acts on (cells other than `none`); used by the README and the tests."""
    return {kind: sum(1 for a in ARTEFACT_KINDS if matrix.get(kind, {}).get(a, "none") != "none") for kind in EVENT_KINDS}


def event_kinds() -> Sequence[str]:
    return EVENT_KINDS
