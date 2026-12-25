"""SF6 4.1 claim table with leases (task F6-01): `claim` once, lease of timeout plus 60 seconds, reaper, fencing token, cancel.

A model of A10's design in memory: rows, a claim function that takes only READY rows and skips rows another worker holds (the `FOR UPDATE SKIP LOCKED`
behaviour, here
under one lock), leases judged on the table's own clock (so a late or dropped tick delays work but cannot duplicate it), a reaper that returns an expired
stage to READY
with the same attempt group and seed, and a fencing token so a worker that lost its lease cannot settle the stage a second time (AT-1, AT-2). Every move is
checked
against `genoarch_dag.ALLOWED_TRANSITIONS`, so this table cannot invent a transition the state machine does not have. It runs no stage and writes no Postgres
row.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import Any, Optional

from genoarch_dag import ALLOWED_TRANSITIONS, IllegalTransition, StageStatus, derive_seed, idempotency_key

LEASE_EXTRA_S = 60.0
TERMINAL = frozenset(
    {StageStatus.SUCCEEDED, StageStatus.ABSTAINED, StageStatus.FAILED, StageStatus.SKIPPED, StageStatus.BLOCKED, StageStatus.DENIED, StageStatus.CANCELLED}
)


class LeaseLost(RuntimeError):
    """The worker no longer holds the lease (it expired and the stage was returned, or another worker claimed it)."""


class AlreadyTerminal(RuntimeError):
    """The stage already ended; a second settlement is refused."""


@dataclass
class Row:
    row_id: int
    run_id: str
    stage: str
    attempt_group: str
    timeout_s: float
    seed: int
    max_attempts: int
    status: StageStatus = StageStatus.READY
    attempt: int = 0
    worker: Optional[str] = None
    lease_until: Optional[float] = None
    token: int = 0
    failure: Optional[str] = None
    credits_settled: int = 0
    history: list[str] = field(default_factory=lambda: ["READY"])


@dataclass(frozen=True)
class Claim:
    """What a worker receives: the row, the attempt number, the seed (the same for every attempt of the group), the lease end and the fencing token."""

    row_id: int
    run_id: str
    stage: str
    attempt_group: str
    attempt: int
    seed: int
    lease_until: float
    token: int
    idempotency_key: str


class ClaimTable:
    """Thread-safe table of stage rows for the runs of one platform instance."""

    def __init__(self, clock: Any) -> None:
        self._clock = clock
        self._lock = threading.Lock()
        self._rows: list[Row] = []

    def add(self, run_id: str, stage: str, *, timeout_s: float, root_seed: int, attempt_group: str = "g1", max_attempts: int = 3) -> int:
        """Add a READY row; returns its id."""
        with self._lock:
            row = Row(len(self._rows), run_id, stage, attempt_group, float(timeout_s), derive_seed(root_seed, run_id, stage, attempt_group), max_attempts)
            self._rows.append(row)
            return row.row_id

    def _move(self, row: Row, new: StageStatus) -> None:
        if new not in ALLOWED_TRANSITIONS[row.status]:
            raise IllegalTransition(f"{row.status.value} to {new.value}")
        row.status = new
        row.history.append(new.value)

    def claim(self, worker: str, limit: int = 1) -> list[Claim]:
        """Take up to `limit` READY rows in insertion order. A row held by another worker is skipped, never waited for."""
        out: list[Claim] = []
        with self._lock:
            now = float(self._clock.now())
            for row in self._rows:
                if len(out) >= limit:
                    break
                if row.status is not StageStatus.READY:
                    continue
                self._move(row, StageStatus.RUNNING)
                row.attempt += 1
                row.token += 1
                row.worker = worker
                row.lease_until = now + row.timeout_s + LEASE_EXTRA_S
                out.append(
                    Claim(
                        row.row_id,
                        row.run_id,
                        row.stage,
                        row.attempt_group,
                        row.attempt,
                        row.seed,
                        row.lease_until,
                        row.token,
                        idempotency_key(f"{row.run_id}:{row.stage}", row.attempt_group),
                    )
                )
        return out

    def _holder(self, row_id: int, token: int, allowed: tuple[StageStatus, ...]) -> Row:
        row = self._rows[row_id]
        if row.status in TERMINAL:
            raise AlreadyTerminal(f"{row.stage} already {row.status.value}")
        if row.token != token or row.status not in allowed:
            raise LeaseLost(f"{row.stage}: the lease is no longer held")
        return row

    def heartbeat(self, row_id: int, token: int) -> float:
        """Extend the lease of a RUNNING row to now plus timeout plus 60 seconds."""
        with self._lock:
            row = self._holder(row_id, token, (StageStatus.RUNNING,))
            row.lease_until = float(self._clock.now()) + row.timeout_s + LEASE_EXTRA_S
            return row.lease_until

    def complete(self, row_id: int, token: int, status: StageStatus, *, credits_used: int = 0, failure: Optional[str] = None) -> Row:
        """Settle a row once. SUCCEEDED, ABSTAINED or FAILED from RUNNING; a CANCELLING row may still finish SUCCEEDED or ABSTAINED (the result is kept)."""
        if status not in (StageStatus.SUCCEEDED, StageStatus.ABSTAINED, StageStatus.FAILED):
            raise ValueError("a worker settles a row as SUCCEEDED, ABSTAINED or FAILED")
        with self._lock:
            row = self._holder(row_id, token, (StageStatus.RUNNING, StageStatus.CANCELLING))
            self._move(row, status)
            row.lease_until = None
            row.worker = None
            row.failure = failure
            row.credits_settled = 0 if status is StageStatus.FAILED else credits_used
            return row

    def reap(self) -> list[tuple[int, str]]:
        """Return expired leases: READY again (same attempt group and seed) while attempts remain, else FAILED (infrastructure). Returns (row id, action)."""
        done: list[tuple[int, str]] = []
        with self._lock:
            now = float(self._clock.now())
            for row in self._rows:
                if row.status is StageStatus.RUNNING and row.lease_until is not None and row.lease_until < now:
                    row.lease_until, row.worker = None, None
                    if row.attempt < row.max_attempts:
                        self._move(row, StageStatus.READY)
                        done.append((row.row_id, "ready_again"))
                    else:
                        self._move(row, StageStatus.FAILED)
                        row.failure = "infrastructure"
                        done.append((row.row_id, "failed_infrastructure"))
        return done

    def cancel(self, run_id: str) -> dict[str, int]:
        """Cancel a run: READY rows become CANCELLED, RUNNING rows CANCELLING (the worker may still finish; the result is kept). Finished rows are kept as
        they are."""
        counts = {"cancelled": 0, "cancelling": 0, "kept": 0}
        with self._lock:
            for row in self._rows:
                if row.run_id != run_id:
                    continue
                if row.status is StageStatus.READY:
                    self._move(row, StageStatus.CANCELLED)
                    counts["cancelled"] += 1
                elif row.status is StageStatus.RUNNING:
                    self._move(row, StageStatus.CANCELLING)
                    counts["cancelling"] += 1
                else:
                    counts["kept"] += 1
        return counts

    def finish_cancel(self, row_id: int) -> None:
        """A CANCELLING row whose worker stopped becomes CANCELLED and its lease is released."""
        with self._lock:
            row = self._rows[row_id]
            if row.status is StageStatus.CANCELLING:
                self._move(row, StageStatus.CANCELLED)
                row.lease_until, row.worker = None, None

    def rows(self) -> list[Row]:
        with self._lock:
            return list(self._rows)

    def invariants(self) -> list[str]:
        """Breaches of the AT-1 properties: a RUNNING row without a lease, a finished row that still holds a lease or a worker, and an illegal history step."""
        found: list[str] = []
        with self._lock:
            for row in self._rows:
                if row.status is StageStatus.RUNNING and (row.lease_until is None or row.worker is None):
                    found.append(f"{row.stage}: RUNNING without a lease")
                if row.status in TERMINAL and (row.lease_until is not None or row.worker is not None):
                    found.append(f"{row.stage}: finished but a lease is still held")
                if row.history.count("SUCCEEDED") + row.history.count("ABSTAINED") > 1:
                    found.append(f"{row.stage}: settled twice")
                for before, after in zip(row.history, row.history[1:]):
                    if StageStatus(after) not in ALLOWED_TRANSITIONS[StageStatus(before)]:
                        found.append(f"{row.stage}: illegal step {before} to {after}")
        return found
