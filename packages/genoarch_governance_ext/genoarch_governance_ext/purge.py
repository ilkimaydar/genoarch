"""Purge a case from every store, with a receipt and a tombstone (SF1 backlog tasks 9 and 12; SF2 sections 2, 4.3 and 7).

The stores are objects the caller passes (`delete_case`, `count_case`); this module deletes nothing by itself and knows no database. The order is:
the audit row first (no audit row, no purge), then every store, then a check that every store is empty, then the receipt. If any store fails or still
holds rows there is no receipt, the case is marked pending (its content is denied) and a retry is idempotent: it reuses the receipt id and the audit row
and adds up the counts. Deleted content stays in backups until the window ends (7 days, SF1 section 4; SF2 section 4.3 gives provider-specific windows).

Names of the stores: the nouns of SF2 section 4.3 (runs, stages, provenance, grants, share links, caches, storage objects, mirrored exports); the token
spelling of share_link, storage_object and mirrored_export is mine (UNVERIFIED).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Optional, Protocol, Sequence

import genoarch_gov as gov
from genoarch_schema.canonical import sha256_hex

from .audit import AuditSink
from .constants import BACKUP_WINDOW_DAYS, POLICY_VERSION

PURGE_STORE_NAMES = ("case_record", "run", "stage_run", "prov_event", "case_grant", "share_link", "api_cache", "storage_object", "mirrored_export")
REASON_CODES = ("retention_expired", "withdrawn", "account_deleted", "manual_purge")


class CaseStore(Protocol):
    """One place that can hold case content."""

    name: str

    def delete_case(self, case_id: str) -> int: ...

    def count_case(self, case_id: str) -> int: ...


class MemoryStore:
    """A store for tests and the worked example: a count of rows per case."""

    def __init__(self, name: str, rows: Optional[dict[str, int]] = None) -> None:
        self.name = name
        self.rows = dict(rows or {})
        self.fail = False

    def delete_case(self, case_id: str) -> int:
        if self.fail:
            raise RuntimeError("store unavailable")
        return self.rows.pop(case_id, 0)

    def count_case(self, case_id: str) -> int:
        return self.rows.get(case_id, 0)


@dataclass(frozen=True)
class PurgeReceipt:
    """SF2 section 2: receipt id, case id, time, rows removed per store, policy version, audit sequence number."""

    receipt_id: str
    case_id: str
    purged_at: str
    row_counts: dict[str, int]
    policy_version: str
    audit_seq: int


@dataclass(frozen=True)
class Tombstone:
    """What remains after a purge: ids, a reason code, the last governance hash and a digest. No content (SF1 section 7)."""

    case_id: str
    governance_hash: Optional[str]
    purged_at: str
    receipt_id: str
    reason_code: str
    policy_version: str
    backup_clear_by: str
    tombstone_digest: str

    def replay_possible(self) -> tuple[bool, str]:
        """An as-of replay of a purged case cannot run: SF1 section 6, by design, reported as such."""
        return False, "replay is impossible by design: only a tombstone and hashes remain"


@dataclass
class PurgeState:
    """Progress of one purge across retries."""

    case_id: str
    receipt_id: str
    counts: dict[str, int] = field(default_factory=dict)
    audit_seq: Optional[int] = None
    failed: tuple[str, ...] = ()


@dataclass(frozen=True)
class PurgeOutcome:
    """`purged` (receipt and tombstone), `pending` (some store failed, no receipt) or `refused` (nothing was done)."""

    status: str
    code: Optional[str]
    receipt: Optional[PurgeReceipt]
    tombstone: Optional[Tombstone]
    state: Optional[PurgeState]
    reason: str = ""


def make_tombstone(case_id: str, governance_hash: Optional[str], purged_at: datetime, receipt_id: str, reason_code: str, policy_version: str) -> Tombstone:
    """The tombstone with its digest (a SHA-256 over the canonical form of the other fields)."""
    if reason_code not in REASON_CODES:
        raise ValueError("reason_code is not one of the closed values")
    when = gov.aware_utc(purged_at)
    body = {
        "backup_clear_by": (when + timedelta(days=BACKUP_WINDOW_DAYS)).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "case_id": case_id,
        "governance_hash": governance_hash,
        "policy_version": policy_version,
        "purged_at": when.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "reason_code": reason_code,
        "receipt_id": receipt_id,
    }
    return Tombstone(tombstone_digest=sha256_hex(body), **body)


def purge_case(
    case_id: str,
    stores: Sequence[CaseStore],
    *,
    now: datetime,
    audit: AuditSink,
    request_id: str,
    receipt_id: str,
    actor_type: str = "system",
    actor_id: Optional[str] = None,
    reason_code: str = "retention_expired",
    governance_hash: Optional[str] = None,
    policy_version: str = POLICY_VERSION,
    state: Optional[PurgeState] = None,
    required: Sequence[str] = PURGE_STORE_NAMES,
) -> PurgeOutcome:
    """Purge one case. See the module text for the order and the retry rule."""
    missing = sorted(set(required) - {store.name for store in stores})
    if missing:
        return PurgeOutcome("refused", "not_permitted", None, None, state, "a store is missing from the purge: " + ", ".join(missing))
    if reason_code not in REASON_CODES:
        return PurgeOutcome("refused", "not_permitted", None, None, state, "reason_code is not one of the closed values")
    try:
        moment = gov.aware_utc(now)
    except ValueError:
        return PurgeOutcome("refused", "not_permitted", None, None, state, "the time is not timezone-aware")
    progress = state or PurgeState(case_id, receipt_id)
    if progress.case_id != case_id or progress.receipt_id != receipt_id:
        return PurgeOutcome("refused", "not_permitted", None, None, state, "the state belongs to another purge")
    if progress.audit_seq is None:
        try:
            progress.audit_seq = audit.append(
                actor_type=actor_type, actor_id=actor_id, action="case.purge", object_type="case", object_id=case_id, case_id=case_id,
                outcome="allowed", request_id=request_id, detail={"receipt": receipt_id, "policy": policy_version},
            )  # fmt: skip
        except Exception:  # noqa: BLE001 - no audit row, no purge
            return PurgeOutcome("refused", "audit_unavailable", None, None, progress, "the record of the purge could not be written, so nothing was deleted")
    failed: list[str] = []
    for store in stores:
        try:
            progress.counts[store.name] = progress.counts.get(store.name, 0) + store.delete_case(case_id)
            if store.count_case(case_id) != 0:
                failed.append(store.name)
        except Exception:  # noqa: BLE001 - any store failure leaves the case pending
            failed.append(store.name)
    progress.failed = tuple(sorted(failed))
    if failed:
        return PurgeOutcome("pending", "case_purged", None, None, progress, "some stores still hold content; no receipt was issued")
    receipt = PurgeReceipt(
        receipt_id,
        case_id,
        moment.strftime("%Y-%m-%dT%H:%M:%SZ"),
        {name: progress.counts[name] for name in sorted(progress.counts)},
        policy_version,
        progress.audit_seq,
    )
    tombstone = make_tombstone(case_id, governance_hash, moment, receipt_id, reason_code, policy_version)
    return PurgeOutcome("purged", None, receipt, tombstone, progress)


def content_denied(outcome: Optional[PurgeOutcome]) -> Optional[str]:
    """The code to return for a request for the content of a case whose purge is pending or done (SF2 section 7: the case is marked pending, content denied).

    A pending case answers `no_grant`: a missing and a forbidden case return the same text. A finished purge answers `case_purged`.
    """
    if outcome is None:
        return None
    if outcome.status == "pending":
        return "no_grant"
    if outcome.status == "purged":
        return "case_purged"
    return None


def run_sweep(
    due_timers: Sequence[Any],
    stores_for: Any,
    *,
    now: datetime,
    audit: AuditSink,
    request_ids: Any,
    receipt_ids: Any,
) -> list[PurgeOutcome]:
    """Purge each due timer (from `retention.sweep_plan`) and write one `retention.sweep` row at the end. `stores_for(case_id)` gives the stores of a case."""
    outcomes = [
        purge_case(
            timer.case_id, stores_for(timer.case_id), now=now, audit=audit, request_id=request_ids(), receipt_id=receipt_ids(),
            reason_code="retention_expired", governance_hash=timer.governance_hash, policy_version=timer.policy_version,
        )
        for timer in due_timers
    ]  # fmt: skip
    purged = sum(1 for outcome in outcomes if outcome.status == "purged")
    try:
        audit.append(
            actor_type="system", actor_id=None, action="retention.sweep", object_type="retention", object_id=None, case_id=None, outcome="allowed",
            request_id=request_ids(), detail={"purged": str(purged), "policy": POLICY_VERSION},
        )  # fmt: skip
    except Exception:  # noqa: BLE001 - the sweep row is a summary; the purges already carry their own rows
        pass
    return outcomes
