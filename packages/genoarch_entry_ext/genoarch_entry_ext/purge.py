"""The deletion sweep behind the 7-day purge window of F1c (task SX1-09, the part R12 left to SF2).

DEFAULT_ASSUMED SX1-09/counsel. The specification flags SX1-09 ``counsel`` and gives no decision id; the window (7 days) and the words "including backups
(SF1)" are SX1 section 4 F1c, taken as they stand. This is not a legal reading, and the purge windows are the specification's, not a legal conclusion.

``genoarch_entry.ConsentCase`` queues each artefact for deletion with a due time and flags an overdue one. It does not delete: SX1 section 9 says "purge uses
SF2's nightly sweep", and no SF2 package exists. ``PurgeBook`` is that sweep as a pure model. It reads the queue from the case's public ``artefacts``, asks an
injected store to delete each queued artefact (the store is a protocol: this package opens no database), and writes what happened:

* a deleted artefact (primary and, when ``include_backups`` is on, backups) gets a receipt (action ``purged``, outcome ``done``) and one ``case.purge`` row;
* an artefact that is not yet deleted before its due time stays queued (``pending``), with no row;
* an artefact still queued after its due time gets a receipt with outcome ``error``, one ``consent.propagate`` row with outcome ``error`` and an alert token,
  and the governance status of the case is not touched (SX1 section 7: "status stays revoked");
* one ``retention.sweep`` row closes each sweep.

A second sweep does not delete or write again for an artefact that is already done.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Dict, List, Mapping, Optional, Protocol, Set, Tuple

from genoarch_entry.consent import ConsentCase, Receipt, parse_time
from genoarch_entry.matrix import PURGE_DAYS
from genoarch_schema import sha256_hex

from .decisions import label
from .registry import UnifiedAuditLog

INCLUDE_BACKUPS = True  # SX1 section 4 F1c: "within 7 days including backups (SF1)"
POLICY = "consent_%dd" % PURGE_DAYS
_TOKEN = re.compile(r"[A-Za-z0-9_.:\-]{1,64}")


@dataclass(frozen=True)
class StoreResult:
    """What a store reports for one artefact: whether the primary copy and the backups are gone."""

    primary_deleted: bool
    backups_deleted: bool


class ArtefactStore(Protocol):
    """The deletion side of storage, injected by the caller (SF2's nightly sweep in production)."""

    def purge(self, artefact_id: str, *, include_backups: bool) -> StoreResult:  # pragma: no cover - protocol
        ...


@dataclass(frozen=True)
class SweepReport:
    """One sweep: ids by outcome, the receipts written, alert tokens, the unchanged governance status and the label."""

    purged: Tuple[str, ...]
    pending: Tuple[str, ...]
    overdue: Tuple[str, ...]
    receipts: Tuple[Receipt, ...]
    alerts: Tuple[str, ...]
    status: str
    labels: Tuple[str, ...]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "purged": list(self.purged),
            "pending": list(self.pending),
            "overdue": list(self.overdue),
            "receipts": [r.model_dump() for r in self.receipts],
            "alerts": list(self.alerts),
            "status": self.status,
            "labels": list(self.labels),
        }


def _receipt_id(event_id: str, artefact_id: str, suffix: str) -> str:
    text = "rc_%s_%s_%s" % (event_id, artefact_id, suffix)
    return text if _TOKEN.fullmatch(text) else "rc_" + sha256_hex(text)[:32]


class PurgeBook:
    """The sweep over one ``ConsentCase``. Keeps which artefacts are done; the case itself is only read."""

    def __init__(
        self,
        case: ConsentCase,
        store: ArtefactStore,
        log: UnifiedAuditLog,
        *,
        event_kinds: Optional[Mapping[str, str]] = None,
        include_backups: bool = INCLUDE_BACKUPS,
    ) -> None:
        self._case = case
        self._store = store
        self._log = log
        self._kinds = dict(event_kinds or {})
        self._include_backups = include_backups
        self._done: Set[str] = set()

    def queued(self) -> List[str]:
        """Ids of the artefacts queued for deletion and not yet done."""
        return [a.id for a in self._case.artefacts if a.state == "purge_queued" and a.id not in self._done]

    def sweep(self, now: str) -> SweepReport:
        """Run one sweep at ``now`` (passed in; no clock is read). Raises ValueError for a time that is not ``YYYY-MM-DDTHH:MM:SSZ``."""
        moment = parse_time(now)
        purged: List[str] = []
        pending: List[str] = []
        overdue: List[str] = []
        receipts: List[Receipt] = []
        alerts: List[str] = []
        case_id = self._case.head.case_id
        for art in self._case.artefacts:
            if art.state != "purge_queued" or art.id in self._done:
                continue
            event_id = art.purge_event_id or "none"
            ref = sha256_hex("artefact:" + art.id)
            try:
                result = self._store.purge(art.id, include_backups=self._include_backups)
                gone = bool(result.primary_deleted and (result.backups_deleted or not self._include_backups))
            except Exception:  # noqa: BLE001 - a store that fails leaves the artefact queued; the window decides what that means
                gone = False
            if gone:
                rid = _receipt_id(event_id, art.id, "swept")
                seq = self._log.append("case.purge", at=now, actor_type="system", case_id=case_id, object_id=art.id, receipt=rid, policy=POLICY)
                receipts.append(
                    Receipt(receipt_id=rid, event_id=event_id, artefact_kind=art.kind, artefact_ref=ref, action="purged", outcome="done", audit_seq=seq)
                )
                self._done.add(art.id)
                purged.append(art.id)
            elif art.purge_due is not None and parse_time(art.purge_due) < moment:
                rid = _receipt_id(event_id, art.id, "overdue")
                seq = self._log.append(
                    "consent.propagate",
                    at=now,
                    actor_type="system",
                    case_id=case_id,
                    object_id=art.id,
                    outcome="error",
                    kind=self._kinds.get(event_id, "unknown"),
                    artefact=art.kind,
                    result="purge_overdue",
                )
                receipts.append(
                    Receipt(receipt_id=rid, event_id=event_id, artefact_kind=art.kind, artefact_ref=ref, action="purged", outcome="error", audit_seq=seq)
                )
                overdue.append(art.id)
                alerts.append("purge_overdue:" + art.id)
            else:
                pending.append(art.id)
        self._log.append("retention.sweep", at=now, actor_type="system", case_id=case_id, purged=str(len(purged)), policy=POLICY)
        return SweepReport(tuple(purged), tuple(pending), tuple(overdue), tuple(receipts), tuple(alerts), self._case.head.status, (label("SX1-09/counsel"),))
