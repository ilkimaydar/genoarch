"""Cohort queue (SX2-03): child runs, idempotent claims and settles, resume after a dead worker, cancel (SX2 section 4, F6b steps 3 and 4).

A deterministic, single-process model of the scheduler SX2 describes. It has no threads, no wall clock and no network: time is an integer ``now`` that
the caller passes (a tick), a worker is a name, and the stage work is an injected ``StageExecutor``. What it enforces:

* each case is an ordinary child run with its own run id; its governance is re-checked at every claim (a withdrawn case ends as DENIED if it never
  started, PARTIAL if some stages finished) and the others go on (SX2 section 7);
* the hold is placed when a child starts and released when it ends; each stage settles once (OWNER decision SX2-D3 option b, undecided);
* a claim takes a lease; when the lease expires the stage becomes claimable again with the SAME attempt group and the SAME seed (derived with
  ``genoarch_dag.derive_seed``), and a late completion from the dead worker is refused, so no stage completes or settles twice;
* credits running out denies the child with ``insufficient_credits``; the cohort ends PARTIAL and ``resume`` re-queues those children after a top-up;
* ``cancel`` stops new claims, keeps finished stages and releases unused holds; a kill switch (F6-07) stops claims without cancelling.

Not modelled: the shared limiter (F6-04), per-stage quota denial (``quota_exceeded``), real workers, the kill-switch store, and HF or GPU placement.
Events carry hashed references only: case references are keyed, and no event holds a case id, a member id or free text.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Iterable, List, Optional, Protocol, Sequence, Set, Tuple

from genoarch_dag import GateDecision, derive_seed

from .admission import CaseGate, cohort_id_of
from .audit import AuditEvent, make_event
from .canon import digest
from .catalogue import StageCatalogue
from .ledger import CohortLedger, InsufficientCredits, hold_digest, release_digest, settle_digest
from .manifest import CohortManifest

QUEUED, RUNNING, COMPLETE, PARTIAL, FAILED, CANCELLED, DENIED = "QUEUED", "RUNNING", "COMPLETE", "PARTIAL", "FAILED", "CANCELLED", "DENIED"
CASE_STATUSES = (QUEUED, RUNNING, COMPLETE, PARTIAL, FAILED, CANCELLED, DENIED)
COHORT_STATUSES = (RUNNING, COMPLETE, PARTIAL, CANCELLED)  # SX2 section 2, Cohort.status
_TERMINAL = (COMPLETE, PARTIAL, FAILED, CANCELLED, DENIED)
OUTCOME_STATUSES = ("SUCCEEDED", "ABSTAINED", "SKIPPED", "FAILED")
FIRST_ATTEMPT_GROUP = "g0"
INSUFFICIENT = "insufficient_credits"  # SX2 section 7: later cases DENIED insufficient_credits


class QueueError(RuntimeError):
    """A call the queue refuses (a stale claim, an unknown outcome, a resume after cancel)."""


class StaleClaim(QueueError):
    """The lease of this claim is no longer the current one (it expired and the stage was claimed again, or the stage already completed)."""


@dataclass(frozen=True)
class StageOutcome:
    """What an executor reports for one claimed stage: how it ended and the credits actually used (never more than the stage hold)."""

    status: str
    credits: int


@dataclass(frozen=True)
class Claim:
    """One claimed stage of one child run. ``seed`` and ``attempt_group`` are the same on every attempt of this stage."""

    cohort_id: str
    case_index: int
    case_ref: str
    run_id: str
    stage: str
    attempt: int
    attempt_group: str
    seed: int
    worker: str
    claimed_at: int


class StageExecutor(Protocol):
    """Runs one claimed stage and returns its outcome. The production executor would drive one child run of ``genoarch_dag.Runner``; not built here."""

    def __call__(self, claim: Claim) -> StageOutcome:  # pragma: no cover - protocol
        ...


@dataclass
class _Case:
    index: int
    ref: str
    run_id: str
    status: str = QUEUED
    stage_pos: int = 0
    hold: int = 0
    denied_code: Optional[str] = None
    finished_stages: List[str] = field(default_factory=list)
    busy: bool = False


class CohortQueue:
    """The state of one admitted cohort. Build it from a validated manifest; it never admits or creates anything itself."""

    def __init__(self, manifest: CohortManifest, catalogue: StageCatalogue, ledger: CohortLedger, *, root_seed: int, case_gate: Optional[CaseGate] = None,
                 lease_ticks: int = 2, kill_switch: Optional[Callable[[], bool]] = None) -> None:
        if isinstance(lease_ticks, bool) or not isinstance(lease_ticks, int) or lease_ticks < 1:
            raise ValueError("lease_ticks is a positive integer")
        self.manifest, self.catalogue, self.ledger = manifest, catalogue, ledger
        self.cohort_id = cohort_id_of(manifest)
        self.root_seed, self.lease_ticks = root_seed, lease_ticks
        self._gate, self._kill_switch = case_gate, kill_switch
        self.stages: Tuple[str, ...] = manifest.stages
        self.hold_per_case = catalogue.hold_per_case(self.stages)
        self._cases = [_Case(i + 1, ref, "run_" + digest({"cohort": self.cohort_id, "case": ref})[:16]) for i, ref in enumerate(manifest.case_refs)]
        self._leases: Dict[Tuple[int, str], Claim] = {}
        self._done: Set[Tuple[int, str]] = set()
        self._attempts: Dict[Tuple[int, str], int] = {}
        self._cancelled = False
        self.alive_workers: List[str] = []  # worker pool of ``drive``; kept here so a second call continues the same pool
        self.next_worker = 1
        self.events: List[Dict[str, Any]] = []
        self.audit_events: List[AuditEvent] = []  # SX2 audit events written by the queue: cohort.cancel, cohort.resume (G01, G02: tokens only)
        self.note("admitted", 0, n=len(self._cases))

    # ----- bookkeeping -----

    def note(self, kind: str, now: int, **fields: Any) -> None:
        """Append one event (a plain dict with a sequence number, the tick and a kind). Case references only, never a case id."""
        event = {"seq": len(self.events) + 1, "t": now, "e": kind}
        event.update(fields)
        self.events.append(event)

    def case(self, index: int) -> _Case:
        """The internal state of case ``index`` (1-based); for tests and the view module."""
        return self._cases[index - 1]

    @property
    def cases(self) -> Sequence[_Case]:
        return tuple(self._cases)

    @property
    def cancelled(self) -> bool:
        return self._cancelled

    def finished(self) -> bool:
        """True when every child is in a terminal status."""
        return all(c.status in _TERMINAL for c in self._cases)

    def counts(self) -> Dict[str, int]:
        """Children per status, with the seven keys of SX2 section 2 (lower case)."""
        out = {s.lower(): 0 for s in CASE_STATUSES}
        for c in self._cases:
            out[c.status.lower()] += 1
        return out

    def status(self) -> str:
        """The cohort status: RUNNING while any child is queued or running; then CANCELLED if cancelled, COMPLETE if all complete, else PARTIAL."""
        if any(c.status in (QUEUED, RUNNING) for c in self._cases):
            return RUNNING
        if self._cancelled:
            return CANCELLED
        return COMPLETE if all(c.status == COMPLETE for c in self._cases) else PARTIAL

    # ----- claim, complete, expire -----

    def claim(self, worker: str, now: int, *, exclude: Iterable[int] = ()) -> Optional[Claim]:
        """Give ``worker`` the next stage that may run, or None. One stage per child at a time. Governance is re-checked here, credits held at start."""
        if self._cancelled or (self._kill_switch is not None and self._kill_switch()):
            return None
        skip = set(exclude)
        for case in self._cases:
            if case.status in _TERMINAL or case.busy or case.index in skip:
                continue
            if not self._admit_child(case, now):
                continue
            stage = self.stages[case.stage_pos]
            key = (case.index, stage)
            self._attempts[key] = self._attempts.get(key, 0) + 1
            attempt = self._attempts[key]
            claim = Claim(self.cohort_id, case.index, case.ref, case.run_id, stage, attempt, FIRST_ATTEMPT_GROUP,
                          derive_seed(self.root_seed, case.run_id, stage, FIRST_ATTEMPT_GROUP), worker, now)
            self._leases[key] = claim
            case.busy = True
            self.note("claim", now, c=case.ref, s=stage, a=attempt, w=worker, sd=format(claim.seed, "016x")[:8])
            return claim
        return None

    def _admit_child(self, case: _Case, now: int) -> bool:
        """Re-check governance for this claim and, for a child that has not started, place its hold. False when the child ends here instead."""
        if self._gate is not None:
            try:
                decision = self._gate(case.ref)
            except Exception:  # fail closed on any error inside the injected gate
                decision = GateDecision.deny("GOV_GATE_ERROR")
            if not isinstance(decision, GateDecision) or not decision.allowed:
                code = decision.code if isinstance(decision, GateDecision) and decision.code else "GOV_GATE_ERROR"
                self._end_child(case, now, DENIED if not case.finished_stages else PARTIAL, code)
                return False
        if case.status == QUEUED:
            try:
                self.ledger.hold(case.ref, self.hold_per_case, hold_digest(self.cohort_id, case.ref))
            except InsufficientCredits:
                self._end_child(case, now, DENIED, INSUFFICIENT)
                return False
            case.status, case.hold = RUNNING, self.hold_per_case
            self.note("case_started", now, c=case.ref)
        return True

    def complete(self, claim: Claim, outcome: StageOutcome, now: int) -> None:
        """Record the end of a claimed stage: settle its credits once and move the child on. Raises StaleClaim when the lease is no longer this claim's."""
        key = (claim.case_index, claim.stage)
        if self._leases.get(key) != claim:
            raise StaleClaim(f"the lease of {claim.stage} for case {claim.case_index} is not this claim's")
        if outcome.status not in OUTCOME_STATUSES:
            raise QueueError(f"outcome status must be one of {OUTCOMES_TEXT}")
        hold = self.catalogue.get(claim.stage).credits
        if isinstance(outcome.credits, bool) or not isinstance(outcome.credits, int) or not 0 <= outcome.credits <= hold:
            raise QueueError("credits used are between zero and the stage hold")
        if outcome.status in ("SKIPPED", "FAILED") and outcome.credits:
            raise QueueError("a skipped or failed stage uses no credits (a failure is refunded in full)")
        case = self._cases[claim.case_index - 1]
        del self._leases[key]
        case.busy = False
        self._done.add(key)
        self.note("stage_done", now, c=case.ref, s=claim.stage, a=claim.attempt, st=outcome.status, cr=outcome.credits)
        if outcome.credits:
            self.ledger.settle(case.ref, claim.stage, outcome.credits, settle_digest(self.cohort_id, case.ref, claim.stage, claim.attempt_group))
        if outcome.status == "FAILED":
            ended = FAILED if not case.finished_stages else PARTIAL
            self._end_child(case, now, ended, None)
            return
        case.finished_stages.append(claim.stage)
        case.stage_pos += 1
        if case.stage_pos >= len(self.stages):
            self._end_child(case, now, COMPLETE, None)
        elif self._cancelled:
            self._end_child(case, now, CANCELLED, None)

    def expire_leases(self, now: int) -> List[Claim]:
        """Return to the queue every stage whose lease is ``lease_ticks`` old or older. The same attempt group and seed apply on the next claim."""
        expired = [c for c in self._leases.values() if now - c.claimed_at >= self.lease_ticks]
        for claim in sorted(expired, key=lambda c: (c.case_index, c.stage)):
            del self._leases[(claim.case_index, claim.stage)]
            case = self._cases[claim.case_index - 1]
            case.busy = False
            self.note("lease_expired", now, c=claim.case_ref, s=claim.stage, a=claim.attempt, w=claim.worker)
            if self._cancelled and case.status == RUNNING:
                self._end_child(case, now, CANCELLED, None)
        return expired

    def _end_child(self, case: _Case, now: int, status: str, code: Optional[str]) -> None:
        """Close a child run: release its hold if one is open, set the terminal status and log it."""
        if case.hold:
            self.ledger.release(case.ref, case.hold, release_digest(self.cohort_id, case.ref))
            case.hold = 0
        case.status, case.denied_code = status, code
        self.note("case_done", now, c=case.ref, st=status, **({"code": code} if code else {}))

    # ----- cancel and resume -----

    def cancel(self, now: int = 0) -> None:
        """Stop new claims. Queued children are CANCELLED; a child with no stage in flight is CANCELLED and its hold released; finished stages are kept."""
        if self._cancelled:
            return
        self._cancelled = True
        self.audit_events.append(make_event("cohort.cancel", "allowed"))
        self.note("cancel_requested", now)
        for case in self._cases:
            if case.status == QUEUED or (case.status == RUNNING and not case.busy):
                self._end_child(case, now, CANCELLED, None)

    def resume(self, now: int = 0) -> int:
        """Re-queue children that were denied for ``insufficient_credits`` (call after ``ledger.top_up``). Returns how many.

        A cancelled cohort cannot resume.
        """
        if self._cancelled:
            raise QueueError("a cancelled cohort cannot be resumed")
        count = 0
        for case in self._cases:
            if case.status == DENIED and case.denied_code == INSUFFICIENT:
                case.status, case.denied_code = QUEUED, None
                count += 1
        if count:
            self.audit_events.append(make_event("cohort.resume", "allowed", why="requeue_denied", n=count))
            self.note("resumed", now, n=count)
        return count

    # ----- views -----

    def case_runs(self) -> List[Dict[str, str]]:
        """``Cohort.case_runs`` of SX2 section 2: the case reference and run id of every child."""
        return [{"case_ref": c.ref, "run_id": c.run_id} for c in self._cases]


OUTCOMES_TEXT = ", ".join(OUTCOME_STATUSES)


def drive(queue: CohortQueue, executor: StageExecutor, *, workers: int = 1, kill_at: Optional[Tuple[int, str]] = None, stop_when_killed: bool = False,
          start_tick: int = 0, max_ticks: int = 100_000) -> Dict[str, Any]:
    """Run the queue to its end with ``workers`` workers, one stage per worker per tick and one stage per child per tick.

    ``kill_at=(case_index, stage)`` kills the worker that claims that stage the first time: it never completes it, its lease expires after
    ``queue.lease_ticks`` ticks, and a replacement worker takes over the same stage with the same seed (the SX2 worked example kills case 20 at its
    fourth stage). With ``stop_when_killed`` the call returns right after the kill so a caller can read the counts at that moment, then calls again
    with ``start_tick`` and the same queue to resume. Returns ``{"tick", "killed", "stopped_at_kill", "workers_started"}``; the worker pool lives on
    the queue, so a second call continues it.
    """
    if workers < 1:
        raise ValueError("workers is at least 1")
    if not queue.alive_workers and queue.next_worker == 1:
        queue.alive_workers = [f"w{i}" for i in range(1, workers + 1)]
        queue.next_worker = workers + 1
    killed = any(e["e"] == "worker_killed" for e in queue.events)
    tick = start_tick
    for _ in range(max_ticks):
        if queue.finished():
            return {"tick": tick, "killed": killed, "stopped_at_kill": False, "workers_started": queue.next_worker - 1}
        tick += 1
        for _claim in queue.expire_leases(tick):
            name = f"w{queue.next_worker}"
            queue.next_worker += 1
            queue.alive_workers.append(name)
            queue.audit_events.append(make_event("cohort.resume", "allowed", why="lease_expired"))  # the SX2 fixture's second event of this kind
            queue.note("worker_started", tick, w=name, why="resume")
        busy: Set[int] = set()
        for worker in list(queue.alive_workers):
            claim = queue.claim(worker, tick, exclude=busy)
            if claim is None:
                continue
            busy.add(claim.case_index)
            if kill_at is not None and not killed and (claim.case_index, claim.stage) == kill_at:
                killed = True
                queue.alive_workers.remove(worker)
                queue.note("worker_killed", tick, w=worker)
                if stop_when_killed:
                    return {"tick": tick, "killed": True, "stopped_at_kill": True, "workers_started": queue.next_worker - 1}
                continue
            queue.complete(claim, executor(claim), tick)
    raise QueueError("the queue did not finish within max_ticks")
