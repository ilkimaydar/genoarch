"""In-process runner: state machine, attempts, retries, credits, governance, abstention propagation, cancellation, provenance events.

One ``Runner`` holds the registry, the clock, the governance gate and the stores; ``Runner.run`` executes one ``RunRequest`` and returns a
``RunRecord``. Stages run one at a time in plan order. The rules (SF6 sections 2, 4.1, 4.5, 5, 7 and ``wes_to_platform_states.csv``):

* Before a stage starts, upstream results decide it: an ABSTAINED upstream makes it ABSTAINED (``upstream_abstained``, nothing runs, nothing is
  charged); otherwise a FAILED, DENIED or BLOCKED upstream makes it BLOCKED; otherwise a SKIPPED one makes it SKIPPED.
* Pins (when ``knowledge_asof`` is set) and the governance gate can DENY a stage before any credit is reserved. A reservation above the ceiling
  is DENIED ``insufficient_credits``.
* Each try reserves ``estimated_credits``. Success and abstention settle the measured use; every failed try refunds in full.
* Failures: ``infrastructure`` retries with backoff in the same attempt group (``Retry-After`` honoured); ``preempted`` is requeued without
  consuming an attempt, at most ``max_preemptions`` times; ``stage_error`` and ``timeout`` retry only when the stage is declared idempotent.
  A result that arrives after the lease (timeout plus 60 s) is discarded as an infrastructure failure.
* Cancel is polled between stages and tries. A stage that sees it stops with ``StageCancelled`` (CANCELLING then CANCELLED); a cancel that races a
  completed stage keeps the result.

Time comes only from the injected clock. Provenance events go to an injected sink; a sink that raises stops the run (fail closed).
"""
from __future__ import annotations

import copy
from dataclasses import dataclass
from typing import Any, Callable, Mapping, Protocol, Sequence

from .backoff import BackoffPolicy
from .clock import Clock, iso_utc
from .enums import AbstentionReason, AsofMode, AttemptStatus, FailureClass, RunStatus, SkipCode, StageStatus
from .errors import BlobCorrupt, BlobMissing, InsufficientCredits, StageCancelled, StageFailure
from .gate import GATE_ERROR_CODE, GateDecision, GateRequest, GovernanceGate, normalise_decision
from .hashing import Hasher, PlainHasher, derive_seed, idempotency_key, normalise, sha256_hex
from .ledger import CreditLedger
from .planner import Plan
from .planner import plan as make_plan
from .records import (
    Abstention,
    AttemptRecord,
    Denial,
    Failure,
    ResourcePin,
    RunRecord,
    RunRequest,
    Skip,
    StageContext,
    StageResult,
    StageRun,
)
from .registry import StageRegistry, StageSpec
from .store import BlobStore, CacheEntry, MemoryBlobStore, ResultCache, cache_key

LEASE_MARGIN_S = 60  # A10 section 2.4: lease_until = now + timeout_s + 60 s
ASOF_DENIAL = "ASOF_NO_SNAPSHOT"  # SF6 section 6
INSUFFICIENT_CREDITS = "insufficient_credits"  # SL06 reason, SF6 section 4.1 (2)
EMITTED_EVENT_KINDS: tuple[str, ...] = (
    "run_started", "run_cancel_requested", "run_finished", "stage_started", "stage_succeeded", "stage_abstained", "stage_failed", "stage_skipped",
    "stage_denied", "stage_blocked", "stage_attempt_failed", "stage_preempted", "stage_cancelling", "stage_cancelled", "resource_called", "cache_hit",
    "credits_reserved", "credits_settled", "credits_refunded",
)  # a subset of the event kinds of A10 section 5 and SF6 sections 2 and 4.1; ``genoarch_prov`` accepts all of them
_TERMINAL_OK = (StageStatus.SUCCEEDED, StageStatus.ABSTAINED)
_BAD_UPSTREAM = (StageStatus.FAILED, StageStatus.DENIED, StageStatus.BLOCKED)


def check_result(spec: StageSpec, raw: Any) -> StageResult | str:
    """Return a StageResult with normalised outputs, or a failure code saying why the return value is unusable (shared with replay)."""
    result = raw if isinstance(raw, StageResult) else None
    if result is None and isinstance(raw, Mapping):
        result = StageResult(outputs=raw)
    if result is None:
        return "bad_output_type"
    if result.abstention is not None or result.outputs is None:
        return result
    if set(result.outputs) != set(spec.produces):
        return "bad_output_keys"
    try:
        outputs = normalise(dict(result.outputs))
    except (TypeError, ValueError):
        return "bad_output_value"
    return StageResult(outputs=outputs, credits_used=result.credits_used)


class CancelToken:
    """A cancel request that the runner polls; set it from another thread, a stage function or a test."""

    def __init__(self) -> None:
        self.is_set = False
        self.reason: str | None = None

    def cancel(self, reason: str = "user") -> None:
        """Request cancellation; the first reason is kept."""
        if not self.is_set:
            self.is_set, self.reason = True, reason


class EventSink(Protocol):
    """Receives provenance events; ``genoarch_prov.ProvenanceLog.append`` has exactly this shape."""

    def __call__(self, kind: str, *, run_id: str, at: str, stage: str | None = None, activity: str | None = None,
                 agent: Mapping[str, Any] | None = None, used: Sequence[Any] | None = None, generated: Sequence[Any] | None = None,
                 params_hash: str | None = None, output_hash: str | None = None, duration_ms: int | None = None,
                 detail: Mapping[str, Any] | None = None) -> Any:
        """Record one event."""


class Runner:
    """Executes run requests against a registry. Reusable: the blob store and result cache are shared by every run of one Runner."""

    def __init__(self, registry: StageRegistry, *, clock: Clock, gate: GovernanceGate, sleeper: Callable[[float], None] | None = None,
                 backoff: BackoffPolicy | None = None, hasher: Hasher | None = None, blobs: BlobStore | None = None,
                 cache: ResultCache | None = None, use_cache: bool = True, sink: EventSink | None = None, max_preemptions: int = 3,
                 environment: Mapping[str, Any] | None = None) -> None:
        if isinstance(max_preemptions, bool) or not isinstance(max_preemptions, int) or max_preemptions < 0:
            raise ValueError("max_preemptions must be a non-negative integer")
        self.registry, self.clock, self.gate = registry, clock, gate
        self.sleeper = sleeper or clock.sleep
        self.backoff = backoff or BackoffPolicy()
        self.hasher: Hasher = hasher or PlainHasher()
        store_hasher = getattr(blobs, "hasher", None)
        if store_hasher is not None and store_hasher.scheme != self.hasher.scheme:
            raise ValueError("the blob store and the runner must use the same hash scheme")
        self.blobs: BlobStore = blobs if blobs is not None else MemoryBlobStore(self.hasher)
        self.cache = cache if cache is not None else ResultCache()
        self.use_cache, self.sink, self.max_preemptions = use_cache, sink, max_preemptions
        self.environment = dict(environment or {})

    def run(self, request: RunRequest, *, case_inputs: Mapping[str, Any] | None = None, pins: Sequence[ResourcePin] = (),
            cancel: CancelToken | None = None) -> RunRecord:
        """Plan and execute ``request``. ``case_inputs`` maps artifact names to values; only their digests enter the record.

        Planning errors (unknown stage, cycle, artifact conflict) are raised before anything runs or is logged.
        """
        return _Run(self, request, case_inputs or {}, tuple(pins), cancel or CancelToken()).execute()


@dataclass
class _Counters:
    """Tries so far in one attempt group: ``consumed`` attempts (a preempted try is not one), every ``tries``, and ``preemptions``."""

    consumed: int = 0
    tries: int = 0
    preemptions: int = 0


class _Run:
    """State of one execution; created by ``Runner.run``."""

    def __init__(self, runner: Runner, request: RunRequest, case_inputs: Mapping[str, Any], pins: tuple[ResourcePin, ...],
                 cancel: CancelToken) -> None:
        self.runner, self.request, self.pins, self.cancel = runner, request, pins, cancel
        self.registry, self.clock, self.hasher, self.blobs = runner.registry, runner.clock, runner.hasher, runner.blobs
        if len({p.resource for p in pins}) != len(pins):
            raise ValueError("two pins name the same resource")
        self.pin_by_resource = {p.resource: p for p in pins}
        self.values: dict[str, Any] = {k: normalise(v) for k, v in case_inputs.items()}
        self.plan: Plan = make_plan(self.registry, request.stages, self.values.keys())
        self.hashes: dict[str, str] = {k: self.hasher.digest(v) for k, v in sorted(self.values.items())}
        self.request_dict = request.to_dict(self.hashes)
        self.profile_hash = self.hasher.digest(self.request_dict["profile"])
        self.run_id = "run_" + sha256_hex({"request": self.request_dict, "pins": [p.to_dict() for p in pins]})[:12]
        self.ledger = CreditLedger(request.ceiling_credits)
        self.runs: dict[str, StageRun] = {n: self._new_run(n) for n in self.plan.order}
        for item in self.plan.skipped:
            self.runs[item.stage] = self._new_run(item.stage)
        self.cancel_info: dict[str, Any] | None = None

    # ---- small helpers -------------------------------------------------------------------------------------------------------------
    def _new_run(self, name: str) -> StageRun:
        spec = self.registry.get(name)
        return StageRun(stage=name, version=spec.version, determinism_class=spec.determinism_class, placement=spec.placement, unit=spec.unit,
                        resources=spec.resources, container=spec.container, tolerance=dict(spec.tolerance) if spec.tolerance else None,
                        replay_source=spec.replay_source)

    def _now(self) -> str:
        return iso_utc(self.clock.now())

    def _emit(self, kind: str, stage: str | None = None, **fields: Any) -> None:
        if kind not in EMITTED_EVENT_KINDS:
            raise ValueError(f"unknown provenance event kind {kind!r}")
        if self.runner.sink is None:
            return
        if stage is not None:
            spec = self.registry.get(stage)
            fields.setdefault("activity", stage)
            fields.setdefault("agent", {"software": "genoarch_dag", "stage": stage, "version": spec.version, "container": spec.container})
        self.runner.sink(kind, run_id=self.run_id, at=self._now(), stage=stage, **fields)

    def _finish(self, sr: StageRun, status: StageStatus) -> None:
        at = self._now()
        sr.transition(status, at)
        sr.finished_at = at

    def _note_cancel(self) -> None:
        if self.cancel_info is None:
            self.cancel_info = {"requested": True, "reason": self.cancel.reason, "observed_at": self._now()}
            self._emit("run_cancel_requested", detail={"reason": self.cancel.reason})

    # ---- run ----------------------------------------------------------------------------------------------------------------------------
    def execute(self) -> RunRecord:
        started = self._now()
        self._emit("run_started", detail={
            "stages": list(self.plan.order), "skipped": [s.stage for s in self.plan.skipped], "ceiling_credits": self.request.ceiling_credits,
            "knowledge_asof": self.request.knowledge_asof, "hash_scheme": self.hasher.scheme, "profile_hash": self.profile_hash,
            "registry_fingerprint": self.registry.fingerprint(),
        })
        for item in self.plan.skipped:
            self._skip(self.runs[item.stage], item.code, item.reason, item.origin_stage)
        for name in self.plan.order:
            self._stage(name)
        status = self._final_status()
        counts: dict[str, int] = {}
        for sr in self.runs.values():
            counts[sr.status.value] = counts.get(sr.status.value, 0) + 1
        self._emit("run_finished", detail={"status": status.value, "counts": counts, "spent": self.ledger.spent, "refunded": self.ledger.refunded})
        return RunRecord(
            run_id=self.run_id, status=status, request=self.request_dict, stage_runs=list(self.runs.values()), resource_pins=list(self.pins),
            environment=dict(self.runner.environment), plan=self.plan.to_dict(), ledger=self.ledger.snapshot(), hash_scheme=self.hasher.scheme,
            profile_hash=self.profile_hash, started_at=started, finished_at=self._now(), cancel=self.cancel_info,
        )

    def _is_done(self, sr: StageRun) -> bool:
        """True when the stage ended as intended: output written, an abstention (terminal success) or a branch that was not taken."""
        if sr.status in _TERMINAL_OK:
            return True
        if sr.status is StageStatus.SKIPPED and sr.skip is not None:
            if sr.skip.code is SkipCode.BRANCH_NOT_TAKEN:
                return True
            origin = self.runs.get(sr.skip.origin_stage or "")
            return sr.skip.code is SkipCode.UPSTREAM_SKIPPED and origin is not None and origin.skip is not None \
                and origin.skip.code is SkipCode.BRANCH_NOT_TAKEN
        return False

    def _final_status(self) -> RunStatus:
        """COMPLETE when every stage is done; CANCELLED when a cancel took effect; FAILED when nothing finished; else PARTIAL (my pick, UNVERIFIED)."""
        for sr in self.runs.values():
            if sr.status is StageStatus.CANCELLED or (sr.status is StageStatus.SKIPPED and sr.skip is not None and sr.skip.code is SkipCode.CANCELLED):
                return RunStatus.CANCELLED
        if all(self._is_done(sr) for sr in self.runs.values()):
            return RunStatus.COMPLETE
        if any(sr.status in _TERMINAL_OK for sr in self.runs.values()):
            return RunStatus.PARTIAL
        return RunStatus.FAILED

    # ---- terminal outcomes that need no execution ---------------------------------------------------------------------------------------
    def _skip(self, sr: StageRun, code: SkipCode, reason: str, origin: str | None) -> None:
        sr.skip = Skip(code, reason, origin)
        self._finish(sr, StageStatus.SKIPPED)
        self._emit("stage_skipped", sr.stage, detail={"code": code.value, "reason": reason, "origin_stage": origin})

    def _deny(self, sr: StageRun, denial: Denial) -> None:
        sr.denial = denial
        sr.credits_reserved = 0
        self._finish(sr, StageStatus.DENIED)
        self._emit("stage_denied", sr.stage, detail={"code": denial.code})

    def _propagate_abstention(self, sr: StageRun, upstream: list[StageRun]) -> None:
        """Terminal propagation: nothing downstream of an abstention runs (SF6 4.1; V03 and NOV01 treat abstention as terminal)."""
        first = upstream[0]
        cause = first.abstention or Abstention(AbstentionReason.UPSTREAM_ABSTAINED)
        origin_stage = cause.origin_stage or first.stage
        origin_reason = cause.origin_reason or cause.reason
        names = ", ".join(repr(u.stage) for u in upstream)
        sr.abstention = Abstention(
            reason=AbstentionReason.UPSTREAM_ABSTAINED, detail=f"upstream stage {names} abstained ({origin_reason.value} at {origin_stage!r}); nothing was run",
            next_action=cause.next_action, origin_stage=origin_stage, origin_reason=origin_reason, via=cause.via + (first.stage,))
        self._finish(sr, StageStatus.ABSTAINED)
        self._emit("stage_abstained", sr.stage, detail={"reason": sr.abstention.reason.value, "propagated": True, "origin_stage": origin_stage,
                                                         "origin_reason": origin_reason.value, "via": list(sr.abstention.via)})

    # ---- one stage ----------------------------------------------------------------------------------------------------------------------
    def _stage(self, name: str) -> None:
        spec, sr = self.registry.get(name), self.runs[name]
        upstream = [self.runs[p] for p in self.plan.producers_of(name)]
        if self.cancel.is_set:
            self._note_cancel()
            cancelled = [u for u in upstream if u.status is StageStatus.CANCELLED or (u.skip is not None and u.skip.code is SkipCode.CANCELLED)]
            if cancelled:
                first = cancelled[0]
                origin = first.skip.origin_stage if first.skip is not None and first.skip.origin_stage else first.stage
                self._skip(sr, SkipCode.CANCELLED, f"upstream stage {first.stage!r} was cancelled", origin)
            else:
                self._finish(sr, StageStatus.CANCELLED)
                self._emit("stage_cancelled", name, detail={"started": False})
            return
        abstained = [u for u in upstream if u.status is StageStatus.ABSTAINED]
        if abstained:
            self._propagate_abstention(sr, abstained)
            return
        bad = [u for u in upstream if u.status in _BAD_UPSTREAM]
        if bad:
            sr.blocked_by = [{"stage": u.stage, "status": u.status.value, "class": u.failure.failure_class.value if u.failure else
                              (u.denial.code if u.denial else None)} for u in bad]
            self._finish(sr, StageStatus.BLOCKED)
            self._emit("stage_blocked", name, detail={"blocked_by": sr.blocked_by})
            return
        skipped = [u for u in upstream if u.status is StageStatus.SKIPPED]
        if skipped:
            origin = skipped[0].skip.origin_stage if skipped[0].skip and skipped[0].skip.origin_stage else skipped[0].stage
            self._skip(sr, SkipCode.UPSTREAM_SKIPPED, f"upstream stage {skipped[0].stage!r} is skipped", origin)
            return
        edges = self.plan.edges[name]
        for edge in edges:
            if self.values[edge.artifact] is None:
                code = SkipCode.INPUT_UNAVAILABLE if edge.producer is None else SkipCode.BRANCH_NOT_TAKEN
                source = "" if edge.producer is None else f" (producer {edge.producer!r} returned None)"
                self._skip(sr, code, f"required artifact {edge.artifact!r} has no value{source}", name)
                return
        self._ready(spec, sr)

    def _ready(self, spec: StageSpec, sr: StageRun) -> None:
        name = spec.name
        edges = self.plan.edges[name]
        inputs = {e.artifact: copy.deepcopy(self.values[e.artifact]) for e in edges}
        params = normalise(dict(self.request.profile_params.get(name, {})))
        sr.attempt_group = "g1"
        sr.seed = derive_seed(self.request.root_seed, self.run_id, name, sr.attempt_group) if spec.uses_seed else None
        sr.idempotency_key = idempotency_key(f"{self.run_id}:{name}", sr.attempt_group)
        sr.inputs = [{"artifact": e.artifact, "from": e.producer or "case", "hash": self.hashes[e.artifact]} for e in edges]
        sr.input_hash = self.hasher.digest({"artifacts": {e.artifact: self.hashes[e.artifact] for e in edges}, "params": params})
        sr.transition(StageStatus.READY, self._now())
        if self.request.knowledge_asof is not None:
            for resource in spec.resources:
                pin = self.pin_by_resource.get(resource)
                if pin is None or pin.asof_mode is AsofMode.REFUSED:
                    why = "no pin was resolved" if pin is None else "the as-of resolver refused it"
                    self._deny(sr, Denial(ASOF_DENIAL, "choose a knowledge date the resource can serve, or run without a date",
                                          f"resource {resource!r} has no usable snapshot for {self.request.knowledge_asof}: {why}"))
                    return
        decision = self._ask_gate(spec, sr)
        if not decision.allowed:
            self._deny(sr, Denial(str(decision.code), decision.resolves_with, decision.detail))
            return
        if self._try_cache(spec, sr):
            return
        self._attempts(spec, sr, inputs, params)

    def _ask_gate(self, spec: StageSpec, sr: StageRun) -> GateDecision:
        request = GateRequest(self.run_id, spec.name, spec.version, self.request.governance_id, spec.placement, spec.resources,
                              self.request.knowledge_asof, sr.attempt_group or "g1")
        try:
            return normalise_decision(self.runner.gate(request))
        except Exception:  # a gate that cannot answer is a denial, never an allow
            return GateDecision.deny(GATE_ERROR_CODE, "fix the governance gate; it raised while checking this stage", "gate raised an exception")

    # ---- cache ---------------------------------------------------------------------------------------------------------------------------
    def _try_cache(self, spec: StageSpec, sr: StageRun) -> bool:
        if not self.runner.use_cache or sr.input_hash is None:
            return False
        key = cache_key(self.hasher.scheme, spec.name, spec.version, sr.input_hash, sr.seed)
        entry = self.runner.cache.get(key)
        if entry is None:
            return False
        try:  # a cache entry whose blobs are missing or no longer match their names is dropped and the stage runs normally
            self.blobs.get(entry.output_hash)
            loaded = {artifact: self.blobs.get(digest) for artifact, digest in entry.artifact_hashes.items()}
        except (BlobMissing, BlobCorrupt):
            self.runner.cache.drop(key)
            return False
        for artifact, digest in entry.artifact_hashes.items():
            self.values[artifact], self.hashes[artifact] = loaded[artifact], digest
        sr.cache_hit, sr.output_hash = True, entry.output_hash
        sr.started_at = self._now()
        self._finish(sr, StageStatus.SUCCEEDED)
        self._emit("cache_hit", spec.name, output_hash=entry.output_hash, detail={"key": key})
        self._emit("stage_succeeded", spec.name, output_hash=entry.output_hash,
                   generated=[{"artifact": a, "hash": h} for a, h in sorted(entry.artifact_hashes.items())], detail={"cache_hit": True})
        return True

    # ---- attempts --------------------------------------------------------------------------------------------------------------------------
    def _attempts(self, spec: StageSpec, sr: StageRun, inputs: Mapping[str, Any], params: Mapping[str, Any]) -> None:
        name, group, amount = spec.name, sr.attempt_group or "g1", spec.estimated_credits
        used_inputs = [{"artifact": i["artifact"], "hash": i["hash"]} for i in sr.inputs]
        params_hash = self.hasher.digest(dict(params))
        count = _Counters()
        while True:
            if self.cancel.is_set:
                self._note_cancel()
                self._finish(sr, StageStatus.CANCELLED)
                self._emit("stage_cancelled", name, detail={"started": count.tries > 0})
                return
            try:
                hold = self.ledger.reserve(name, amount)
            except InsufficientCredits as exc:
                self._deny(sr, Denial(INSUFFICIENT_CREDITS, "raise the run ceiling or choose cheaper stages; nothing was sent or charged",
                                      f"needs {exc.requested} credits, {self.ledger.available} available under the ceiling of {exc.ceiling}"))
                return
            count.tries += 1
            now = self.clock.now()
            rec = AttemptRecord(attempt=count.consumed + 1, try_no=count.tries, attempt_group=group, status=AttemptStatus.FAILED, seed=sr.seed,
                                credits_held=amount, started_at=iso_utc(now), lease_until=iso_utc(now + spec.timeout_s + LEASE_MARGIN_S))
            sr.attempts.append(rec)
            sr.credits_reserved, sr.credits_settled = amount, 0
            sr.transition(StageStatus.RUNNING, rec.started_at or self._now())
            sr.started_at = sr.started_at or rec.started_at
            self._announce_try(spec, sr, rec, hold, used_inputs, params_hash)
            ctx = StageContext(run_id=self.run_id, stage=name, version=spec.version, attempt=rec.attempt, attempt_group=group, seed=sr.seed,
                               params=copy.deepcopy(dict(params)), inputs=copy.deepcopy(dict(inputs)),
                               resources={r: self.pin_by_resource[r] for r in spec.resources if r in self.pin_by_resource},
                               idempotency_key=sr.idempotency_key or "", knowledge_asof=self.request.knowledge_asof, clock=self.clock,
                               cancel_requested=lambda: self.cancel.is_set)
            t0 = self.clock.now()
            kind, payload = self._classify(spec, self._invoke(spec, ctx), self.clock.now() - t0)
            elapsed_ms = int(round((self.clock.now() - t0) * 1000))
            rec.finished_at = self._now()
            if kind == "result":
                self._accept(spec, sr, rec, hold, payload, elapsed_ms)
                return
            if kind == "cancelled":
                self._cancel_running(sr, rec, hold, min(payload, amount), elapsed_ms)
                return
            if not self._after_failure(spec, sr, rec, hold, payload, count, elapsed_ms):
                return

    def _announce_try(self, spec: StageSpec, sr: StageRun, rec: AttemptRecord, hold: str, used: list[dict[str, Any]], params_hash: str) -> None:
        name = spec.name
        self._emit("credits_reserved", name, detail={"hold": hold, "amount": spec.estimated_credits, "attempt": rec.attempt, "spent": self.ledger.spent,
                                                     "held": self.ledger.held})
        self._emit("stage_started", name, used=used, params_hash=params_hash, detail={
            "attempt": rec.attempt, "try_no": rec.try_no, "attempt_group": rec.attempt_group, "seed": sr.seed, "lease_s": spec.timeout_s + LEASE_MARGIN_S,
            "idempotency_key": sr.idempotency_key})
        for resource in spec.resources:
            pin = self.pin_by_resource.get(resource)
            self._emit("resource_called", name, activity=resource, detail={
                "pin_kind": pin.pin_kind if pin else None, "asof_mode": pin.asof_mode.value if pin else None, "pin": pin.pin if pin else None})

    def _classify(self, spec: StageSpec, outcome: tuple[str, Any], elapsed_s: float) -> tuple[str, Any]:
        """Turn the raw outcome of one call into ``result``, ``cancelled`` or ``failure`` (payload: class, code, Retry-After seconds)."""
        kind, payload = outcome
        if kind == "result":
            if elapsed_s > spec.timeout_s + LEASE_MARGIN_S:
                return "failure", (FailureClass.INFRASTRUCTURE, "lease_expired", None)
            if elapsed_s > spec.timeout_s:
                return "failure", (FailureClass.TIMEOUT, "stage_timeout", None)
            checked = check_result(spec, payload)
            return ("result", checked) if isinstance(checked, StageResult) else ("failure", (FailureClass.STAGE_ERROR, checked, None))
        if kind == "cancelled" and not self.cancel.is_set:
            return "failure", (FailureClass.STAGE_ERROR, "cancelled_without_request", None)
        return kind, payload

    def _cancel_running(self, sr: StageRun, rec: AttemptRecord, hold: str, used: int, elapsed_ms: int) -> None:
        """The stage stopped on request: settle the measured use, CANCELLING then CANCELLED."""
        self._note_cancel()
        self.ledger.settle(hold, used)
        rec.status, rec.credits_used, sr.credits_settled = AttemptStatus.CANCELLED, used, used
        sr.transition(StageStatus.CANCELLING, self._now())
        self._emit("stage_cancelling", sr.stage, detail={"credits_used": used})
        self._finish(sr, StageStatus.CANCELLED)
        self._emit("stage_cancelled", sr.stage, detail={"started": True, "credits_used": used}, duration_ms=elapsed_ms)

    def _after_failure(self, spec: StageSpec, sr: StageRun, rec: AttemptRecord, hold: str, failure: tuple[FailureClass, str, float | None],
                       count: "_Counters", elapsed_ms: int) -> bool:
        """Refund, then decide: return True to try again (after any backoff), False when the stage has reached a terminal status."""
        fclass, code, retry_after = failure
        name = spec.name
        self.ledger.refund(hold, fclass.value)
        rec.refunded, rec.failure_class, rec.code = True, fclass, code
        self._emit("credits_refunded", name, detail={"hold": hold, "amount": spec.estimated_credits, "reason": fclass.value})
        if self.cancel.is_set:
            self._note_cancel()
            rec.status = AttemptStatus.CANCELLED
            sr.transition(StageStatus.CANCELLING, self._now())
            self._emit("stage_cancelling", name, detail={"credits_used": 0})
            self._finish(sr, StageStatus.CANCELLED)
            self._emit("stage_cancelled", name, detail={"started": True, "credits_used": 0})
            return False
        if fclass is FailureClass.PREEMPTED:
            count.preemptions += 1
            rec.status = AttemptStatus.PREEMPTED
            self._emit("stage_preempted", name, detail={"try_no": rec.try_no, "preemptions": count.preemptions}, duration_ms=elapsed_ms)
            if count.preemptions <= self.runner.max_preemptions:
                sr.transition(StageStatus.READY, self._now())
                return True
            self._fail(spec, sr, fclass, "preempted_limit", count.consumed)
            return False
        count.consumed += 1
        retryable = fclass is FailureClass.INFRASTRUCTURE or spec.idempotent
        will_retry = retryable and count.consumed < spec.max_attempts
        if will_retry:
            rec.backoff_s = self.runner.backoff.delay(count.consumed, key=sr.idempotency_key or name, retry_after_s=retry_after)
        self._emit("stage_attempt_failed", name, duration_ms=elapsed_ms, detail={
            "attempt": rec.attempt, "try_no": rec.try_no, "failure_class": fclass.value, "code": code, "retry": will_retry, "backoff_s": rec.backoff_s})
        if not will_retry:
            self._fail(spec, sr, fclass, code, count.consumed)
            return False
        sr.transition(StageStatus.READY, self._now())
        self.runner.sleeper(rec.backoff_s or 0.0)
        return True

    def _fail(self, spec: StageSpec, sr: StageRun, fclass: FailureClass, code: str, attempts: int) -> None:
        # a stage that was preempted past its requeue limit is not retryable (the same rule as IMP01's WES mapping)
        retryable = fclass is FailureClass.INFRASTRUCTURE or (fclass is not FailureClass.PREEMPTED and spec.idempotent)
        sr.failure = Failure(fclass, retryable, code, attempts)
        self._finish(sr, StageStatus.FAILED)
        self._emit("stage_failed", spec.name, detail={"failure_class": fclass.value, "code": code, "attempts": attempts, "retryable": retryable})

    def _invoke(self, spec: StageSpec, ctx: StageContext) -> tuple[str, Any]:
        """Call the stage function and classify what came back: ``result``, ``cancelled`` or ``failure``."""
        try:
            return "result", spec.fn(ctx)
        except StageCancelled as exc:
            return "cancelled", exc.credits_used
        except StageFailure as exc:
            return "failure", (exc.failure_class, exc.code or exc.failure_class.value, getattr(exc, "retry_after_s", None))
        except Exception as exc:  # any other exception from a stage is a stage_error; only its class name is recorded, never its message
            return "failure", (FailureClass.STAGE_ERROR, "unhandled_" + type(exc).__name__, None)

    def _accept(self, spec: StageSpec, sr: StageRun, rec: AttemptRecord, hold: str, result: StageResult, duration_ms: int) -> None:
        """Settle the hold and record a success or an abstention; a cancel that raced the result does not discard it."""
        name, amount = spec.name, spec.estimated_credits
        used = amount if result.credits_used is None else result.credits_used
        rec.credits_overrun = max(0, used - amount)
        used = min(used, amount)
        self.ledger.settle(hold, used)
        rec.credits_used, sr.credits_settled = used, used
        raced = self.cancel.is_set
        if raced:
            self._note_cancel()
            sr.transition(StageStatus.CANCELLING, self._now())
            self._emit("stage_cancelling", name, detail={"result_kept": True})
        self._emit("credits_settled", name, detail={"hold": hold, "used": used, "released": amount - used})
        if result.abstention is not None:
            sr.abstention = result.abstention
            sr.output_hash = self.blobs.put(result.abstention.to_dict())
            rec.status = AttemptStatus.ABSTAINED
            self._finish(sr, StageStatus.ABSTAINED)
            self._emit("stage_abstained", name, output_hash=sr.output_hash, duration_ms=duration_ms, detail={
                "reason": result.abstention.reason.value, "propagated": False, "credits_used": used})
            return
        assert result.outputs is not None
        digests: dict[str, str] = {}
        for artifact in spec.produces:
            digests[artifact] = self.blobs.put(result.outputs[artifact])
            self.values[artifact], self.hashes[artifact] = result.outputs[artifact], digests[artifact]
        sr.output_hash = self.blobs.put(dict(result.outputs))
        if self.runner.use_cache and sr.input_hash is not None:
            self.runner.cache.put(cache_key(self.hasher.scheme, name, spec.version, sr.input_hash, sr.seed), CacheEntry(sr.output_hash, digests))
        rec.status = AttemptStatus.SUCCEEDED
        self._finish(sr, StageStatus.SUCCEEDED)
        self._emit("stage_succeeded", name, output_hash=sr.output_hash, duration_ms=duration_ms, generated=[
            {"artifact": a, "hash": h} for a, h in sorted(digests.items())], detail={"attempts": rec.attempt, "credits_used": used})
