"""Replay checker: re-run a stored run record's stages on their recorded inputs and say what held (SF6 sections 4.5 and 6, acceptance test AT-7).

``replay(run_record, knowledge_asof, ...)`` replays a past run on its own pins. It never picks a different date: choosing another
as-of date is a new run whose pins F5 resolves, so a date that differs from the record is refused (``ReplayError``).

Per stage, by the determinism class that the record carries:

* ``exact``: the stage is executed again, in isolation, on the stored inputs it consumed and its recorded seed; the output hash must be
  identical (``identical``) or the stage is a ``mismatch``.
* ``tolerance``: identical hash is ``identical``; otherwise outputs are compared number by number against the declared bound
  (``within_tolerance`` or ``mismatch``). Structure, strings, booleans and integers must still match exactly.
* ``replay_stored_output``: not executed. The stored output is re-read, its hash re-checked, and the verdict says so (``stored_output_reread``).

Anything that makes a re-run meaningless is reported instead of guessed: a missing or unretained pin, a stage version or container digest
that changed, a seed that no longer follows its derivation rule, tampered parameters or inputs, stored inputs that are gone. Stages that
produced no output (failed, denied, skipped, blocked, cancelled, propagated abstention) are ``not_replayed``.

Replay calls neither the governance gate nor the ledger: it is the determinism checker (F6-10), not the replay executor (F6-11).
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Mapping

from .clock import Clock, FakeClock
from .enums import DeterminismClass, Verdict
from .errors import BlobCorrupt, BlobMissing, ReplayError
from .hashing import Hasher, PlainHasher, derive_seed, normalise
from .records import ResourcePin, StageContext, StageResult
from .registry import StageRegistry, StageSpec
from .runner import check_result
from .store import BlobStore

_PROBLEM_VERDICTS = (Verdict.MISMATCH, Verdict.REPLAY_IMPOSSIBLE)


@dataclass(frozen=True)
class StageReplay:
    """Replay outcome of one stage."""

    stage: str
    status: str
    determinism_class: str
    verdict: Verdict
    detail: str
    old_output_hash: str | None = None
    new_output_hash: str | None = None
    max_rel_diff: float | None = None
    max_abs_diff: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "stage": self.stage, "status": self.status, "determinism_class": self.determinism_class, "verdict": self.verdict.value, "detail": self.detail,
            "old_output_hash": self.old_output_hash, "new_output_hash": self.new_output_hash, "max_rel_diff": self.max_rel_diff,
            "max_abs_diff": self.max_abs_diff,
        }


@dataclass(frozen=True)
class ReplayReport:
    """Verdicts for every stage of one run."""

    run_id: str
    knowledge_asof: str | None
    hash_scheme: str
    stages: tuple[StageReplay, ...]

    @property
    def ok(self) -> bool:
        """True when no stage is a mismatch or impossible to replay."""
        return not any(s.verdict in _PROBLEM_VERDICTS for s in self.stages)

    def counts(self) -> dict[str, int]:
        """Number of stages per verdict."""
        out: dict[str, int] = {}
        for item in self.stages:
            out[item.verdict.value] = out.get(item.verdict.value, 0) + 1
        return dict(sorted(out.items()))

    def verdict_of(self, stage: str) -> Verdict:
        """The verdict for ``stage``; KeyError if the run has no such stage."""
        for item in self.stages:
            if item.stage == stage:
                return item.verdict
        raise KeyError(stage)

    def to_dict(self) -> dict[str, Any]:
        return {"run_id": self.run_id, "knowledge_asof": self.knowledge_asof, "hash_scheme": self.hash_scheme, "ok": self.ok,
                "counts": self.counts(), "stages": [s.to_dict() for s in self.stages]}


def compare_numbers(old: Any, new: Any, rel: float, abs_tol: float, path: str = "$") -> tuple[bool, float, float, str]:
    """Compare two JSON values; numbers may differ within the bound, everything else must be equal.

    Returns (ok, largest relative difference, largest absolute difference, first problem). A number pair counts when at least one is a float.
    """
    if isinstance(old, bool) or isinstance(new, bool) or old is None or new is None or isinstance(old, str) or isinstance(new, str):
        same = old == new and type(old) is type(new)
        return same, 0.0, 0.0, "" if same else f"{path} differs"
    if isinstance(old, (int, float)) and isinstance(new, (int, float)):
        if isinstance(old, int) and isinstance(new, int):
            return old == new, 0.0, 0.0, "" if old == new else f"{path} integers differ"
        diff = abs(float(old) - float(new))
        scale = max(abs(float(old)), abs(float(new)))
        rel_diff = diff / scale if scale > 0 else 0.0
        ok = math.isclose(float(old), float(new), rel_tol=rel, abs_tol=abs_tol)
        return ok, rel_diff, diff, "" if ok else f"{path} differs by {rel_diff:.3g} relative, outside the bound"
    if isinstance(old, list) and isinstance(new, list):
        if len(old) != len(new):
            return False, 0.0, 0.0, f"{path} has a different length"
        worst_rel = worst_abs = 0.0
        for i, (a, b) in enumerate(zip(old, new)):
            ok, r, d, why = compare_numbers(a, b, rel, abs_tol, f"{path}[{i}]")
            worst_rel, worst_abs = max(worst_rel, r), max(worst_abs, d)
            if not ok:
                return False, worst_rel, worst_abs, why
        return True, worst_rel, worst_abs, ""
    if isinstance(old, dict) and isinstance(new, dict):
        if set(old) != set(new):
            return False, 0.0, 0.0, f"{path} has different keys"
        worst_rel = worst_abs = 0.0
        for key in sorted(old):
            ok, r, d, why = compare_numbers(old[key], new[key], rel, abs_tol, f"{path}.{key}")
            worst_rel, worst_abs = max(worst_rel, r), max(worst_abs, d)
            if not ok:
                return False, worst_rel, worst_abs, why
        return True, worst_rel, worst_abs, ""
    return False, 0.0, 0.0, f"{path} has a different type"


class _Replayer:
    """Holds what every stage check needs."""

    def __init__(self, record: Mapping[str, Any], registry: StageRegistry, blobs: BlobStore, case_inputs: Mapping[str, Any] | None,
                 hasher: Hasher, clock: Clock) -> None:
        self.record, self.registry, self.blobs, self.hasher, self.clock = record, registry, blobs, hasher, clock
        self.request: Mapping[str, Any] = record["request"]
        self.pins = {p["resource"]: p for p in record.get("resource_pins", [])}
        self.case_values: dict[str, Any] = {}
        self.bad_case: dict[str, str] = {}
        for artifact, digest in self.request.get("case_input_hashes", {}).items():
            if case_inputs is None or artifact not in case_inputs:
                self.bad_case[artifact] = "was not supplied again"
                continue
            value = normalise(case_inputs[artifact])
            if hasher.digest(value) == digest:
                self.case_values[artifact] = value
            else:
                self.bad_case[artifact] = "does not match the recorded digest"

    def stage(self, sr: Mapping[str, Any]) -> StageReplay:
        name, status, cls = sr["stage"], sr["status"], sr["determinism_class"]
        old = sr.get("output_hash")

        def done(verdict: Verdict, detail: str, new: str | None = None, rel: float | None = None, abs_diff: float | None = None) -> StageReplay:
            return StageReplay(name, status, cls, verdict, detail, old, new, rel, abs_diff)

        if status not in ("SUCCEEDED", "ABSTAINED"):
            return done(Verdict.NOT_REPLAYED, f"status {status}: no output was produced")
        if old is None:
            return done(Verdict.NOT_REPLAYED, "propagated abstention: nothing ran, nothing to replay")
        if name not in self.registry:
            return done(Verdict.REPLAY_IMPOSSIBLE, "the stage is not in the registry")
        spec = self.registry.get(name)
        impossible = self._impossible(spec, sr)
        if impossible:
            return done(Verdict.REPLAY_IMPOSSIBLE, impossible)
        drift = self._drift(spec, sr)
        if drift:
            return done(Verdict.MISMATCH, drift)
        if cls == DeterminismClass.REPLAY_STORED_OUTPUT.value:
            return self._reread(sr, done)
        return self._rerun(spec, sr, done)

    def _impossible(self, spec: StageSpec, sr: Mapping[str, Any]) -> str:
        if spec.version != sr["version"]:
            return f"stage version is {spec.version}, the record has {sr['version']}"
        if self.request.get("knowledge_asof") is not None:
            for resource in sr.get("resources", []):
                pin = self.pins.get(resource)
                if pin is None:
                    return f"no pin was recorded for resource {resource!r}"
                if not pin.get("artifact_retained"):
                    return f"the artifact behind the pin of {resource!r} was not retained"
        return ""

    def _drift(self, spec: StageSpec, sr: Mapping[str, Any]) -> str:
        if spec.determinism_class.value != sr["determinism_class"]:
            return f"determinism class is now {spec.determinism_class.value}, the record has {sr['determinism_class']}"
        if spec.container != sr.get("container"):
            return "container digest differs from the recorded one"
        if spec.uses_seed:
            expected = derive_seed(self.request["root_seed"], self.record["run_id"], spec.name, sr["attempt_group"])
            if sr.get("seed") != expected:
                return "recorded seed does not follow the derivation rule (seed changed)"
        elif sr.get("seed") is not None:
            return "a seed is recorded for a stage that declares none"
        return ""

    def _reread(self, sr: Mapping[str, Any], done: Any) -> StageReplay:
        try:
            self.blobs.get(sr["output_hash"])
        except BlobMissing:
            return done(Verdict.REPLAY_IMPOSSIBLE, "the stored output is not retained")
        except BlobCorrupt:
            return done(Verdict.MISMATCH, "the stored output no longer hashes to its recorded name")
        source = sr.get("replay_source") or "stored output"
        return done(Verdict.STORED_OUTPUT_REREAD, f"not re-executed: stored output ({source}) re-read and its hash verified", sr["output_hash"])

    def _inputs(self, sr: Mapping[str, Any]) -> tuple[dict[str, Any], str]:
        values: dict[str, Any] = {}
        for item in sr.get("inputs", []):
            artifact = item["artifact"]
            if item["from"] == "case":
                if artifact in self.bad_case:
                    return {}, f"case input {artifact!r} {self.bad_case[artifact]}"
                values[artifact] = self.case_values[artifact]
                continue
            try:
                values[artifact] = self.blobs.get(item["hash"])
            except (BlobMissing, BlobCorrupt):
                return {}, f"stored input {artifact!r} is missing or corrupt"
        return values, ""

    def _rerun(self, spec: StageSpec, sr: Mapping[str, Any], done: Any) -> StageReplay:
        values, problem = self._inputs(sr)
        if problem:
            return done(Verdict.REPLAY_IMPOSSIBLE, problem)
        params = normalise(dict(self.request.get("profile", {}).get("params", {}).get(spec.name, {})))
        expected_input = self.hasher.digest({"artifacts": {i["artifact"]: i["hash"] for i in sr.get("inputs", [])}, "params": params})
        if expected_input != sr.get("input_hash"):
            return done(Verdict.MISMATCH, "recorded input hash does not match the recorded inputs and parameters (tampered or changed)")
        pins = {r: ResourcePin.from_dict(self.pins[r]) for r in spec.resources if r in self.pins}
        ctx = StageContext(run_id=self.record["run_id"], stage=spec.name, version=spec.version, attempt=1, attempt_group=sr["attempt_group"],
                           seed=sr.get("seed"), params=params, inputs=values, resources=pins, idempotency_key=sr.get("idempotency_key") or "",
                           knowledge_asof=self.request.get("knowledge_asof"), clock=self.clock, cancel_requested=lambda: False)
        try:
            raw = spec.fn(ctx)
        except Exception as exc:  # re-execution failed: report the exception class only
            return done(Verdict.MISMATCH, f"re-execution raised {type(exc).__name__}")
        checked = check_result(spec, raw)
        if not isinstance(checked, StageResult):
            return done(Verdict.MISMATCH, f"re-execution returned an unusable result ({checked})")
        payload = checked.abstention.to_dict() if checked.abstention is not None else dict(checked.outputs or {})
        new = self.hasher.digest(payload)
        if new == sr["output_hash"]:
            return done(Verdict.IDENTICAL, "output hash identical", new, 0.0, 0.0)
        if spec.determinism_class is not DeterminismClass.TOLERANCE:
            return done(Verdict.MISMATCH, "output hash differs and the stage is declared exact", new)
        try:
            stored = self.blobs.get(sr["output_hash"])
        except (BlobMissing, BlobCorrupt):
            return done(Verdict.REPLAY_IMPOSSIBLE, "the stored output needed for the tolerance comparison is missing or corrupt", new)
        bound = spec.tolerance or {}
        ok, rel, diff, why = compare_numbers(stored, payload, bound.get("rel", 0.0), bound.get("abs", 0.0))
        if ok:
            return done(Verdict.WITHIN_TOLERANCE, f"numbers differ by at most {rel:.3g} relative, inside the declared bound {bound}", new, rel, diff)
        return done(Verdict.MISMATCH, f"outside the declared bound {bound}: {why}", new, rel, diff)


def replay(run_record: Mapping[str, Any], knowledge_asof: str | None, *, registry: StageRegistry, blobs: BlobStore,
           case_inputs: Mapping[str, Any] | None = None, hasher: Hasher | None = None, clock: Clock | None = None) -> ReplayReport:
    """Replay a stored run record (``RunRecord.to_dict()`` or its JSON form) and report a verdict per stage.

    ``knowledge_asof`` must equal the record's own date (None for a record without one). ``case_inputs`` are the case artifacts again; they are
    checked against the recorded digests. ``hasher`` must use the record's hash scheme (a keyed scheme needs the same key). Replayed outputs are
    hashed but never written to ``blobs``.
    """
    recorded = run_record["request"].get("knowledge_asof")
    if knowledge_asof != recorded:
        raise ReplayError(f"a replay uses the record's own date ({recorded!r}); another date is a new run whose pins F5 resolves")
    the_hasher = hasher or PlainHasher()
    if the_hasher.scheme != run_record.get("hash_scheme"):
        raise ReplayError(f"the record was hashed with {run_record.get('hash_scheme')!r} but the replay hasher is {the_hasher.scheme!r}")
    worker = _Replayer(run_record, registry, blobs, case_inputs, the_hasher, clock or FakeClock())
    return ReplayReport(run_record["run_id"], recorded, the_hasher.scheme, tuple(worker.stage(sr) for sr in run_record["stage_runs"]))
