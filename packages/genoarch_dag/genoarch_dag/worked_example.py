"""Worked example (SYNTHETIC): six toy stages that reproduce the shape of the SF6 worked example, then replay.

Everything here is invented: the case, the stages, the resources, the pins and the container digests (hashes of labelled strings). No real
patient data, no network, no wall clock (a ``FakeClock`` stands in, so every duration is 0 ms and every timestamp is fixed).

The run ends PARTIAL, as in SF6 section 2: four stages SUCCEEDED (one only after a refunded infrastructure failure that reused the same
seed), one ABSTAINED (``no_evidence_found``), one DENIED (``insufficient_credits``). Replay then shows exact stages hash-identical, a
float-order difference caught as tolerance, a stored-output stage re-read and labelled, and a seed changed by one caught.

Toy stages avoid libm functions and ``random.randrange`` and never call the built-in ``sum`` on floats (3.12 changed its algorithm), so the
numbers are the same on every IEEE-754 machine and Python version this package supports (UNVERIFIED beyond the versions tested).

Run:  python3 -m genoarch_dag.worked_example [--out DIR]
Add ``packages/genoarch_prov`` to PYTHONPATH to also write the provenance log and the Provenance Run Crate.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
import platform
import random
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Mapping

from .clock import FakeClock
from .enums import AsofMode, Placement, RunStatus, StageStatus, Verdict
from .errors import InfrastructureError
from .gate import allow_all_gate
from .hashing import canonical_json
from .records import ResourcePin, RunRequest, StageContext, StageResult
from .registry import StageRegistry
from .replay import ReplayReport, replay
from .runner import Runner
from .store import MemoryBlobStore

SYNTHETIC_LABEL = "SYNTHETIC EXAMPLE run record. Invented case and resources; no real data."
ROOT_SEED = 20261223
CASE_REF = "SYN-0001"
GOVERNANCE_ID = "SYN-GOV-0001"
KNOWLEDGE_ASOF = "2026-11-30"
CEILING_CREDITS = 30
N_VALUES = 20000
EXPECTED_ORDER = ("toy_live_fetch", "toy_lookup_release", "toy_permutation_null", "toy_float_reduce_fsum", "toy_float_reduce_naive", "toy_gpu_predict")
CASE_INPUTS: dict[str, Any] = {"case_summary": {"label": "SYN-0001 synthetic case summary", "n_features": 12}}
PROFILE_PARAMS: dict[str, dict[str, Any]] = {"toy_permutation_null": {"n_perm": N_VALUES, "observed": 7.9}}
FIXED_ENVIRONMENT: dict[str, Any] = {"platform": "synthetic-platform", "python": "synthetic-python"}


def _digest(label: str) -> str:
    return hashlib.sha256(label.encode("utf-8")).hexdigest()


def _container(stage: str) -> str:
    return "sha256:" + _digest(f"synthetic-container:{stage}")


def _scale(k: int) -> float:
    """10**k as an exact double for k in -3..3 (no libm)."""
    return float(10**k) if k >= 0 else 1.0 / float(10 ** (-k))


def _values(seed: int, n: int) -> list[float]:
    """n doubles spanning six orders of magnitude, so that the order of addition changes the last digits."""
    rng = random.Random(seed)
    out: list[float] = []
    for _ in range(n):
        k = int(rng.random() * 7) - 3
        out.append(rng.random() * _scale(k))
    return out


def build_registry(*, reverse_sum: bool = False) -> StageRegistry:
    """The six toy stages. ``reverse_sum=True`` adds the numbers in the opposite order (same declarations, different float rounding)."""
    reg = StageRegistry()
    live_calls = {"n": 0}

    @reg.stage("toy_permutation_null", "1.0.0", requires=["case_summary"], produces=["null_summary"], determinism_class="exact",
               placement=Placement.T1_API, uses_seed=True, estimated_credits=1, unit="permutation", container=_container("toy_permutation_null"))
    def permutation_null(ctx: StageContext) -> StageResult:
        rng = random.Random(ctx.seed)
        n_perm, observed, width = int(ctx.params["n_perm"]), float(ctx.params["observed"]), int(ctx.inputs["case_summary"]["n_features"])
        hits = 0
        for _ in range(n_perm):
            total = 0.0
            for _ in range(width):
                total += rng.random()
            if total >= observed:
                hits += 1
        return StageResult.ok({"null_summary": {"hits": hits, "n_perm": n_perm, "p_fraction": f"{hits + 1}/{n_perm + 1}"}})

    @reg.stage("toy_float_reduce_naive", "1.0.0", requires=["null_summary"], produces=["naive_total"], determinism_class="tolerance",
               tolerance={"rel": 1e-12}, placement=Placement.T3_JOB, uses_seed=True, estimated_credits=2, unit="reduction",
               container=_container("toy_float_reduce_naive"))
    def float_reduce_naive(ctx: StageContext) -> StageResult:
        values = _values(ctx.seed or 0, int(ctx.inputs["null_summary"]["n_perm"]))
        if reverse_sum:
            values.reverse()
        total = 0.0
        for x in values:
            total += x
        return StageResult.ok({"naive_total": {"n": len(values), "sum": total}}, credits_used=1)

    @reg.stage("toy_float_reduce_fsum", "1.0.0", requires=["null_summary"], produces=["fsum_total"], determinism_class="exact",
               placement=Placement.T3_JOB, uses_seed=True, estimated_credits=2, unit="reduction", container=_container("toy_float_reduce_fsum"))
    def float_reduce_fsum(ctx: StageContext) -> StageResult:
        values = _values(ctx.seed or 0, int(ctx.inputs["null_summary"]["n_perm"]))
        if reverse_sum:
            values.reverse()
        return StageResult.ok({"fsum_total": {"n": len(values), "sum": math.fsum(values)}}, credits_used=1)

    @reg.stage("toy_lookup_release", "1.0.0", requires=["case_summary"], produces=["release_hit"], determinism_class="exact",
               placement=Placement.T1_API, resources=["synthetic_release_db"], estimated_credits=1, unit="record", container=_container("toy_lookup_release"))
    def lookup_release(ctx: StageContext) -> StageResult:
        return StageResult.abstain("no_evidence_found", detail="the synthetic release holds no entry for this case",
                                   next_action="try a later release of the synthetic database", credits_used=1)

    @reg.stage("toy_live_fetch", "1.0.0", produces=["live_record"], determinism_class="replay_stored_output", replay_source="retained_response_bytes",
               placement=Placement.T1_API, resources=["synthetic_live_api_cached"], uses_seed=True, estimated_credits=1, unit="record",
               container=_container("toy_live_fetch"))
    def live_fetch(ctx: StageContext) -> StageResult:
        live_calls["n"] += 1
        if live_calls["n"] == 1:
            raise InfrastructureError("synthetic upstream failure", code="upstream_5xx")
        token = int(random.Random(ctx.seed).random() * 1_000_000)
        return StageResult.ok({"live_record": {"payload_id": token, "source": "synthetic_live_api_cached"}})

    @reg.stage("toy_gpu_predict", "1.0.0", requires=["naive_total"], produces=["prediction"], determinism_class="replay_stored_output",
               placement=Placement.T2_GPU, resources=["synthetic_model_revision"], estimated_credits=40, unit="case",
               container=_container("toy_gpu_predict"))
    def gpu_predict(ctx: StageContext) -> StageResult:
        return StageResult.ok({"prediction": {"score": 0.5}})

    return reg


def synthetic_pins() -> tuple[ResourcePin, ...]:
    """Six pins in the mix that the SF6 synthetic record shows: four exact, one approximate, one refused."""
    def pin(resource: str, kind: str, mode: AsofMode, retained: bool) -> ResourcePin:
        return ResourcePin(resource, kind, mode, retained, pin=f"synthetic-{resource}", url=f"https://example.invalid/udp-synthetic/{resource}",
                           retrieved="2026-12-23", sha256=_digest(f"SYNTHETIC:{resource}") if retained else None, licence_class="B" if retained else None)
    return (
        pin("synthetic_release_db", "release_tag", AsofMode.EXACT, True),
        pin("synthetic_container_image", "image_digest", AsofMode.EXACT, True),
        pin("synthetic_model_revision", "commit_sha", AsofMode.EXACT, True),
        pin("synthetic_dated_archive", "dated_records", AsofMode.APPROXIMATE, True),
        pin("synthetic_live_api_cached", "live_unversioned", AsofMode.EXACT, True),
        pin("synthetic_live_api_expired", "live_unversioned", AsofMode.REFUSED, False),
    )


def synthetic_request() -> RunRequest:
    """The run request of the example."""
    return RunRequest(case_ref=CASE_REF, governance_id=GOVERNANCE_ID, stages=EXPECTED_ORDER, ceiling_credits=CEILING_CREDITS,
                      knowledge_asof=KNOWLEDGE_ASOF, root_seed=ROOT_SEED, profile_name="synthetic-default", profile_params=PROFILE_PARAMS)


@dataclass
class ExampleResult:
    """Everything the example produced, for the CLI, the tests and the crate exporter."""

    registry: StageRegistry
    blobs: MemoryBlobStore
    record_dict: dict[str, Any]
    replay_same: ReplayReport
    replay_reordered: ReplayReport
    replay_seed_changed: ReplayReport
    events: list[dict[str, Any]]


def run_example(*, sink: Callable[..., Any] | None = None, environment: Mapping[str, Any] | None = None) -> ExampleResult:
    """Run the six stages, then replay three ways. Events go to ``sink`` when given, and are always collected in ``events`` as plain dicts."""
    events: list[dict[str, Any]] = []

    def collect(kind: str, **fields: Any) -> None:
        events.append({"kind": kind, **fields})
        if sink is not None:
            sink(kind, **fields)

    blobs = MemoryBlobStore()
    registry = build_registry()
    runner = Runner(registry, clock=FakeClock(), gate=allow_all_gate, blobs=blobs, sink=collect, environment=environment or FIXED_ENVIRONMENT)
    record = runner.run(synthetic_request(), case_inputs=CASE_INPUTS, pins=synthetic_pins())
    record_dict = record.to_dict()
    record_dict["label"] = SYNTHETIC_LABEL
    same = replay(record_dict, KNOWLEDGE_ASOF, registry=build_registry(), blobs=blobs, case_inputs=CASE_INPUTS)
    reordered = replay(record_dict, KNOWLEDGE_ASOF, registry=build_registry(reverse_sum=True), blobs=blobs, case_inputs=CASE_INPUTS)
    changed = copy.deepcopy(record_dict)
    for sr in changed["stage_runs"]:
        if sr["stage"] == "toy_permutation_null":
            sr["seed"] += 1
    seed_changed = replay(changed, KNOWLEDGE_ASOF, registry=build_registry(), blobs=blobs, case_inputs=CASE_INPUTS)
    return ExampleResult(registry, blobs, record_dict, same, reordered, seed_changed, events)


def self_checks(result: ExampleResult) -> list[tuple[str, bool, str]]:
    """Named checks of the SF6 worked-example shape; each is (name, passed, evidence)."""
    rec = result.record_dict
    runs = {s["stage"]: s for s in rec["stage_runs"]}
    live, gpu, lookup = runs["toy_live_fetch"], runs["toy_gpu_predict"], runs["toy_lookup_release"]
    counts: dict[str, int] = {}
    for s in rec["stage_runs"]:
        counts[s["status"]] = counts.get(s["status"], 0) + 1
    ledger = rec["ledger"]
    reordered = next(s for s in result.replay_reordered.stages if s.stage == "toy_float_reduce_naive")
    started = [e["stage"] for e in result.events if e["kind"] == "stage_started"]
    attempts = live["attempts"]
    return [
        ("plan order is deterministic", tuple(rec["plan"]["order"]) == EXPECTED_ORDER, " > ".join(rec["plan"]["order"])),
        ("run status is PARTIAL", rec["status"] == RunStatus.PARTIAL.value, rec["status"]),
        ("four SUCCEEDED, one ABSTAINED, one DENIED", counts == {"SUCCEEDED": 4, "ABSTAINED": 1, "DENIED": 1}, json.dumps(counts, sort_keys=True)),
        ("abstention is no_evidence_found", lookup["status"] == "ABSTAINED" and lookup["abstention"]["reason"] == "no_evidence_found",
         lookup["abstention"]["reason"]),
        ("denial is insufficient_credits and nothing was started", gpu["denial"]["code"] == "insufficient_credits" and not gpu["attempts"]
         and "toy_gpu_predict" not in started, gpu["denial"]["code"]),
        ("infrastructure failure refunded, retried with the same seed and group",
         len(attempts) == 2 and attempts[0]["refunded"] and attempts[0]["failure_class"] == "infrastructure" and attempts[0]["code"] == "upstream_5xx"
         and attempts[1]["status"] == "SUCCEEDED" and attempts[0]["seed"] == attempts[1]["seed"] is not None
         and attempts[0]["attempt_group"] == attempts[1]["attempt_group"], f"seed {attempts[1]['seed']}"),
        ("ledger balances", ledger["held"] == 0 and ledger["spent"] == sum(s["credits"]["settled"] for s in rec["stage_runs"]) and ledger["refunded"] == 1
         and ledger["available"] == ledger["ceiling"] - ledger["spent"], f"spent {ledger['spent']} of {ledger['ceiling']}, refunded {ledger['refunded']}"),
        ("exact stages hash-identical on replay",
         all(result.replay_same.verdict_of(n) is Verdict.IDENTICAL for n in ("toy_permutation_null", "toy_float_reduce_fsum")), "identical"),
        ("float-order difference is caught as tolerance",
         reordered.verdict is Verdict.WITHIN_TOLERANCE and (reordered.max_rel_diff or 0.0) > 0.0 and result.replay_reordered.verdict_of("toy_float_reduce_fsum")
         is Verdict.IDENTICAL, f"relative difference {reordered.max_rel_diff!r} against bound 1e-12"),
        ("stored-output stage is re-read and labelled", result.replay_same.verdict_of("toy_live_fetch") is Verdict.STORED_OUTPUT_REREAD
         and "not re-executed" in next(s for s in result.replay_same.stages if s.stage == "toy_live_fetch").detail, "not re-executed"),
        ("a seed changed by one is caught", result.replay_seed_changed.verdict_of("toy_permutation_null") is Verdict.MISMATCH, "mismatch"),
        ("every stage reached a terminal status", all(StageStatus(s["status"]) in (StageStatus.SUCCEEDED, StageStatus.ABSTAINED, StageStatus.DENIED)
                                                      for s in rec["stage_runs"]), "terminal"),
    ]


def _write_json(path: Path, obj: Any) -> None:
    path.write_text(json.dumps(obj, sort_keys=True, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def provenance_checks(out: Path, environment: Mapping[str, Any]) -> tuple[ExampleResult, list[tuple[str, bool, str]]]:
    """Run the example again with a hash-chained log, export the crate into ``out`` and check both. Needs ``genoarch_prov`` on the path."""
    from genoarch_prov import (  # optional dependency, imported only here
        ProvenanceLog,
        build_run_crate,
        validate_crate_dir,
        validate_run_crate,
        verify_chain,
        write_run_crate,
    )

    log_path = out / "provenance.jsonl"
    log_path.unlink(missing_ok=True)
    log = ProvenanceLog(log_path)
    result = run_example(sink=log.append, environment=environment)
    events = log.events()
    report = verify_chain(log_path, anchor=log.anchor())
    edited = copy.deepcopy(events)
    edited[1]["detail"] = {**edited[1]["detail"], "amount": 99}
    edit_report = verify_chain([canonical_json(e) for e in edited])
    write_run_crate(out, result.record_dict, events=events)
    issues = validate_crate_dir(out)
    crate, sidecar = build_run_crate(result.record_dict, events=events)
    action = next(e for e in crate["@graph"] if e.get("@type") == "CreateAction")
    del action["instrument"]
    broken = validate_run_crate(crate, sidecar)
    checks = [
        ("provenance chain verifies against its anchor", report.ok and report.count == len(events), f"{report.count} events, head {report.head_hash[:12]}"),
        ("an edited provenance event is caught", not edit_report.ok and "HASH_MISMATCH" in edit_report.codes(), ", ".join(edit_report.codes())),
        ("the run crate validates", not issues, f"{len(crate['@graph'])} entities, {len(issues)} issues"),
        ("a crate whose action lacks its instrument is rejected", any(i.code == "ACTION_FIELD_MISSING" for i in broken),
         ", ".join(sorted({i.code for i in broken}))),
    ]
    return result, checks


def main(argv: list[str] | None = None) -> int:
    """Command-line entry: print PASS/FAIL per check and a summary; write files when ``--out`` is given. Exit status 1 if any check fails."""
    parser = argparse.ArgumentParser(prog="python -m genoarch_dag.worked_example", description="SYNTHETIC worked example: six toy stages, run, replay.")
    parser.add_argument("--out", help="directory for run_record.json, the replay reports, provenance.jsonl and the run crate")
    args = parser.parse_args(argv)
    environment = {"platform": platform.system(), "python": platform.python_version()}
    print(SYNTHETIC_LABEL)
    try:
        import genoarch_prov  # noqa: F401, PLC0415 - optional dependency, only probed
        have_prov = True
    except ImportError:
        have_prov = False
    with tempfile.TemporaryDirectory() as tmp:
        workdir = Path(args.out) if args.out else Path(tmp)
        workdir.mkdir(parents=True, exist_ok=True)
        if have_prov:
            result, extra = provenance_checks(workdir, environment)
        else:
            result, extra = run_example(environment=environment), []
            print("SKIP provenance log and run crate: genoarch_prov is not importable (add packages/genoarch_prov to PYTHONPATH)")
        checks = self_checks(result) + extra
        for name, passed, evidence in checks:
            print(f"{'PASS' if passed else 'FAIL'}  {name}  [{evidence}]")
        rec = result.record_dict
        print("SUMMARY " + canonical_json({
            "run_id": rec["run_id"], "status": rec["status"], "stages": {s["stage"]: s["status"] for s in rec["stage_runs"]},
            "replay_same": result.replay_same.counts(), "replay_reordered": result.replay_reordered.counts(),
            "replay_seed_changed": result.replay_seed_changed.counts(), "checks_failed": sum(1 for _, ok, _ in checks if not ok)}))
        if args.out:
            _write_json(workdir / "run_record.json", rec)
            _write_json(workdir / "replay_report.json", result.replay_same.to_dict())
            _write_json(workdir / "replay_report_reordered.json", result.replay_reordered.to_dict())
            _write_json(workdir / "replay_report_seed_changed.json", result.replay_seed_changed.to_dict())
            print(f"wrote files under {workdir}")
    return 0 if all(ok for _, ok, _ in checks) else 1


if __name__ == "__main__":
    sys.exit(main())
