"""Replay gate for a sealed run record (SX2-09; SX2 section 2 ``ReplayRequest`` and ``ReplayResult``, section 4 F6c step 3, section 5).

What it decides, in this order, before any stage starts:

1. the request must name this record (``record_hash``) and one of the three input origins (``synthetic``, ``public``, ``substitute``);
2. a case-derived run is refused with ``REPLAY_CASE_UNAVAILABLE`` unless a ``substitute`` input is given; a refusal charges 0, starts nothing and uses
   none of the day's replays;
3. the reviewer's daily replay count (``REPLAY_QUOTA``; five a day under the recommended, undecided OWNER decision SX2-D4); it is checked here and used
   only when a replay actually starts, so a refusal at any step uses none of the day's count;
4. another policy (``policy_ref``) brings its own as-of date: the injected resolver may refuse with an F5 code (``ASOF_NO_SNAPSHOT``,
   ``REPLAY_IMPOSSIBLE``), which passes through with its own text; otherwise the differing pins are listed first.

What it runs: on the record's own pins it calls ``genoarch_dag.replay`` (the determinism checker) and maps its six verdicts onto SX2's six outcomes
(identical, within_tolerance, stored_output_reread, differs, cannot_replay, not_comparable_input_differs). A stage that produced no output has nothing to
replay and is reported ``cannot_replay`` with the detail from the checker (SX2's list has no value for it; UNVERIFIED). A stored-output stage is re-read
from the blob store and never calls a service: the registry that the caller passes holds whatever transport the stage was built with, and a replay does not
use it. A keyed run (hash scheme HMAC) cannot be recomputed without the account's key: its stages are ``not_comparable_input_differs``.
With a substitute input only run-to-run determinism can be examined (when the caller supplies a runner) and every stage is
``not_comparable_input_differs``; the report says so and never claims reproduction. Every report ends with the footer of SX2 section 5.

Not built: credit charging for a replay (SL06 owns the ledger; ``credits_charged`` is 0 here and is not a statement about a charge), the reviewer's grants
and the donation hook (SX2-11), and re-execution under another as-of date unless the caller injects ``rerun`` (the pin store of F5 is not wired in).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Mapping, Optional, Protocol, Tuple

from genoarch_dag import ReplayError, StageRegistry, Verdict
from genoarch_dag import replay as dag_replay
from genoarch_dag.hashing import Hasher

from .audit import AuditEvent, make_event
from .decisions import REPLAYS_PER_DAY
from .diff import diff_inputs, inputs_of
from .messages import FOOTER, render
from .seal import SealError, read_seal

INPUT_ORIGINS = ("synthetic", "public", "substitute")
OUTCOMES = ("identical", "within_tolerance", "stored_output_reread", "differs", "cannot_replay", "not_comparable_input_differs")
_VERDICT_TO_OUTCOME = {
    Verdict.IDENTICAL: "identical", Verdict.WITHIN_TOLERANCE: "within_tolerance", Verdict.STORED_OUTPUT_REREAD: "stored_output_reread",
    Verdict.MISMATCH: "differs", Verdict.REPLAY_IMPOSSIBLE: "cannot_replay", Verdict.NOT_REPLAYED: "cannot_replay",
}
RESET_TEXT = "00:00 UTC"  # the reference model's reset time for the daily count


class ReplayRequestError(ValueError):
    """A request that is malformed or names another record (a caller bug, not a refusal)."""


@dataclass(frozen=True)
class ReplayRequest:
    """SX2 section 2 ``ReplayRequest``: the record hash, where the input comes from, an optional input reference and an optional policy reference."""

    record_hash: str
    input_origin: str
    input_ref: Optional[str] = None
    policy_ref: Optional[str] = None


@dataclass(frozen=True)
class Refusal:
    """``refused: {code, message}``: nothing was started and nothing was charged."""

    code: str
    message: str

    def to_dict(self) -> Dict[str, str]:
        return {"code": self.code, "message": self.message}


@dataclass(frozen=True)
class StageOutcomeReport:
    """One stage of a replay: its outcome, the tolerance bound that applies, and the checker's detail."""

    stage: str
    outcome: str
    bound: Optional[Mapping[str, float]] = None
    detail: str = ""
    max_rel_diff: Optional[float] = None
    run_to_run: Optional[str] = None
    code: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {"stage": self.stage, "outcome": self.outcome}
        if self.bound is not None:
            out["bound"] = dict(self.bound)
        if self.max_rel_diff is not None:
            out["max_rel_diff"] = self.max_rel_diff
        if self.run_to_run is not None:
            out["run_to_run"] = self.run_to_run
        if self.code is not None:
            out["code"] = self.code
        if self.detail:
            out["detail"] = self.detail
        return out


@dataclass(frozen=True)
class ReplayResult:
    """SX2 section 2 ``ReplayResult``: a refusal, or the outputs-comparable flag, the footer and the stages. A refusal has no stages and charges 0."""

    refused: Optional[Refusal]
    outputs_comparable: bool
    footer: str
    stages: Tuple[StageOutcomeReport, ...] = ()
    determinism_check_only: bool = False
    stages_started: int = 0
    credits_charged: int = 0
    pin_changes: Tuple[Mapping[str, Any], ...] = ()
    audit_event: Optional[AuditEvent] = None

    def to_dict(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {"outputs_comparable": self.outputs_comparable, "footer": self.footer, "stages": [s.to_dict() for s in self.stages],
                               "determinism_check_only": self.determinism_check_only, "stages_started": self.stages_started,
                               "credits_charged": self.credits_charged}
        if self.refused is not None:
            out["refused"] = self.refused.to_dict()
        if self.pin_changes:
            out["pin_changes"] = [dict(p) for p in self.pin_changes]
        return out


class ReplayQuota:
    """Replays a reviewer account may start per day; counters are independent per account and per day (OWNER decision SX2-D4, option b, undecided)."""

    def __init__(self, limit: int = REPLAYS_PER_DAY) -> None:
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
            raise ValueError("limit is a positive integer")
        self.limit = limit
        self._used: Dict[Tuple[str, str], int] = {}

    def check(self, account: str, day: str) -> Optional[Refusal]:
        """The REPLAY_QUOTA refusal when ``account`` has used the day's count (``day`` is YYYY-MM-DD), else None. Uses nothing."""
        if self._used.get((account, day), 0) >= self.limit:
            return Refusal("REPLAY_QUOTA", render("REPLAY_QUOTA", limit=self.limit, reset=RESET_TEXT))
        return None

    def take(self, account: str, day: str) -> Optional[Refusal]:
        """Use one replay for ``account`` on ``day``, or return the REPLAY_QUOTA refusal when the day's count is used up."""
        refusal = self.check(account, day)
        if refusal is None:
            self._used[(account, day)] = self._used.get((account, day), 0) + 1
        return refusal

    def used(self, account: str, day: str) -> int:
        return self._used.get((account, day), 0)


@dataclass(frozen=True)
class PolicyResolution:
    """What F5 gives for another policy: its as-of date and its pins (a mapping from resource name to pinned release text) and its hash."""

    asof: Optional[str]
    pins: Mapping[str, str]
    policy_hash: Optional[str] = None


class PolicyResolver(Protocol):
    """Resolves a policy reference to its as-of date and pins.

    An F5 refusal is raised as an exception that has a ``code`` and a readable text; it passes through.
    """

    def __call__(self, policy_ref: str) -> PolicyResolution:  # pragma: no cover - protocol
        ...


Rerun = Callable[[Mapping[str, Any], PolicyResolution], Mapping[str, Any]]
SubstituteRunner = Callable[[], Mapping[str, str]]


@dataclass
class ReplayGate:
    """Holds what a replay needs: the stage registry and blob store of the original run, the quota, and optional resolvers and runners."""

    registry: StageRegistry
    blobs: Any
    quota: ReplayQuota = field(default_factory=ReplayQuota)
    policy_resolver: Optional[PolicyResolver] = None
    hasher: Optional[Hasher] = None
    rerun: Optional[Rerun] = None
    substitute_runner: Optional[SubstituteRunner] = None

    def replay(self, record: Mapping[str, Any], request: ReplayRequest, *, account: str, day: str,
               case_inputs: Optional[Mapping[str, Any]] = None) -> ReplayResult:
        """Replay a sealed record for ``account`` on ``day``. Returns a refusal (nothing started, 0 credits) or the per-stage outcomes."""
        try:
            seal = read_seal(record)
        except SealError as err:
            raise ReplayRequestError(str(err)) from None
        if request.record_hash != seal.record_hash:
            raise ReplayRequestError("the request names another record")
        if request.input_origin not in INPUT_ORIGINS:
            raise ReplayRequestError(f"input_origin must be one of {INPUT_ORIGINS}")
        case_derived = record.get("request", {}).get("input_class") == "case_derived"
        if case_derived and request.input_origin != "substitute":
            return _refuse(Refusal("REPLAY_CASE_UNAVAILABLE", render("REPLAY_CASE_UNAVAILABLE")))
        refusal = self.quota.check(account, day)
        if refusal is not None:
            return _refuse(refusal)
        pin_changes: Tuple[Mapping[str, Any], ...] = ()
        resolution: Optional[PolicyResolution] = None
        if request.policy_ref is not None:
            if self.policy_resolver is None:
                raise ReplayRequestError("a policy reference needs a policy resolver")
            try:
                resolution = self.policy_resolver(request.policy_ref)
            except Exception as err:  # an F5 refusal carries a code and text and passes through unchanged
                code = getattr(err, "code", None)
                if not isinstance(code, str):
                    raise
                return _refuse(Refusal(code, str(err)))
            pin_changes = tuple(diff_inputs({"pins": inputs_of(record)["pins"]}, {"pins": dict(resolution.pins)}))
        other_asof = not case_derived and resolution is not None and resolution.asof != record["request"].get("knowledge_asof")
        if other_asof and self.rerun is None:
            raise ReplayRequestError("another as-of date is a new run; supply a rerun callable (the F5 pin store is not wired in here)")
        self.quota.take(account, day)  # a refusal above used none of the day's count; a replay that starts uses one
        if case_derived:
            return self._substitute(record, pin_changes)
        if other_asof and resolution is not None and self.rerun is not None:
            return self._under_policy(record, resolution, pin_changes, self.rerun)
        return self._on_record_pins(record, case_inputs, pin_changes)

    # ----- paths -----

    def _on_record_pins(self, record: Mapping[str, Any], case_inputs: Optional[Mapping[str, Any]], pin_changes: Tuple[Mapping[str, Any], ...]) -> ReplayResult:
        stages = {s["stage"]: s for s in record["stage_runs"]}
        if self.hasher is None and record.get("hash_scheme") != "sha256":
            rows = tuple(StageOutcomeReport(name, "not_comparable_input_differs", _bound(sr), "keyed digests cannot be recomputed without the account key")
                         for name, sr in stages.items())
            return ReplayResult(None, False, FOOTER, rows, False, 0, 0, pin_changes, make_event("replay.start", "allowed", n=len(rows)))
        try:
            report = dag_replay(record, record["request"].get("knowledge_asof"), registry=self.registry, blobs=self.blobs, case_inputs=case_inputs,
                                hasher=self.hasher)
        except ReplayError as err:
            raise ReplayRequestError(str(err)) from None
        rows_list: List[StageOutcomeReport] = []
        for item in report.stages:
            outcome = _VERDICT_TO_OUTCOME[item.verdict]
            code = "REPLAY_IMPOSSIBLE" if item.verdict is Verdict.REPLAY_IMPOSSIBLE else None
            detail = item.detail
            if code is not None:
                detail = _retired_pin_text(stages[item.stage], record) or detail
            rows_list.append(StageOutcomeReport(item.stage, outcome, _bound(stages[item.stage]), detail, item.max_rel_diff, None, code))
        started = sum(1 for r in rows_list if r.outcome in ("identical", "within_tolerance", "differs"))
        return ReplayResult(None, True, FOOTER, tuple(rows_list), False, started, 0, pin_changes, make_event("replay.start", "allowed", n=len(rows_list)))

    def _substitute(self, record: Mapping[str, Any], pin_changes: Tuple[Mapping[str, Any], ...]) -> ReplayResult:
        """Case-derived record with a substitute input: only run-to-run determinism may be examined; nothing is comparable to the original."""
        first = second = None
        if self.substitute_runner is not None:
            first, second = dict(self.substitute_runner()), dict(self.substitute_runner())
        rows = []
        for stage_run in record["stage_runs"]:
            name = stage_run["stage"]
            if first is None or second is None or name not in first or name not in second:
                run_to_run = "not_examined"
            else:
                run_to_run = "identical" if first[name] == second[name] else "differs"
            rows.append(StageOutcomeReport(name, "not_comparable_input_differs", _bound(stage_run), "substitute input: not comparable to the original run",
                                           None, run_to_run))
        return ReplayResult(None, False, FOOTER, tuple(rows), True, len(rows) if first is not None else 0, 0, pin_changes,
                            make_event("replay.start", "allowed", n=len(rows)))

    def _under_policy(self, record: Mapping[str, Any], resolution: PolicyResolution, pin_changes: Tuple[Mapping[str, Any], ...],
                      rerun: Rerun) -> ReplayResult:
        """Another as-of date is a new run: the caller's ``rerun`` produces it, and each stage is compared with the original by output hash."""
        new = rerun(record, resolution)
        new_stages = {s["stage"]: s for s in new.get("stage_runs", [])}
        rows = []
        for old in record["stage_runs"]:
            name = old["stage"]
            fresh = new_stages.get(name)
            if fresh is None or fresh.get("status") not in ("SUCCEEDED", "ABSTAINED") or fresh.get("output_hash") is None:
                denial = (fresh or {}).get("denial") or {}
                rows.append(StageOutcomeReport(name, "cannot_replay", _bound(old), "the stage produced no output under the other policy", None, None,
                                               denial.get("code")))
            else:
                same = fresh["output_hash"] == old.get("output_hash")
                rows.append(StageOutcomeReport(name, "identical" if same else "differs", _bound(old), "compared by output hash against the original run"))
        return ReplayResult(None, True, FOOTER, tuple(rows), False, len(rows), 0, pin_changes, make_event("replay.start", "allowed", n=len(rows)))


def _retired_pin_text(stage_run: Mapping[str, Any], record: Mapping[str, Any]) -> str:
    """F5's REPLAY_IMPOSSIBLE text (as the SX2 fixture carries it) for the first pin of this stage whose artifact was not retained; empty when none fits."""
    pins = {p.get("resource"): p for p in record.get("resource_pins", [])}
    for resource in stage_run.get("resources", []):
        pin = pins.get(resource)
        if pin is not None and not pin.get("artifact_retained") and pin.get("pin") and pin.get("sha256"):
            return render("REPLAY_IMPOSSIBLE", resource=resource, release=pin["pin"], prefix=str(pin["sha256"])[:12])
    return ""


def _bound(stage_run: Mapping[str, Any]) -> Optional[Mapping[str, float]]:
    value = stage_run.get("tolerance")
    return dict(value) if isinstance(value, Mapping) else None


def _refuse(refusal: Refusal) -> ReplayResult:
    return ReplayResult(refusal, False, FOOTER, (), False, 0, 0, (), make_event("replay.start", "denied", code=refusal.code))
