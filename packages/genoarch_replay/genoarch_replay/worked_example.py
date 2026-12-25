"""The worked example of the SX2 additions, end to end and offline: ``python -m genoarch_replay.worked_example [input.json]``.

It reads the SYNTHETIC input file (``examples/worked_example_input.synthetic.json`` by default), runs one cohort, one sealed run record and one month of
usage, and prints a summary as JSON with sorted keys. ``tests/golden/worked_example.golden.json`` holds the expected bytes. Nothing here is real: the
cases, labels, keys, hashes and credit numbers are invented, the stages are the synthetic catalogue and the toy registry of ``genoarch_replay.synthetic``,
and the executor is a table. It shows how the pieces fit; it is not production wiring and its numbers are not measurements.
"""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from .admission import AdmissionContext, admit
from .catalogue import SYNTHETIC_CATALOGUE
from .cohort_view import check_cohort_invariants, progress
from .diff import build_diff, counts
from .ledger import CohortLedger
from .queue import CohortQueue, drive
from .register import SealRegister
from .replay import ReplayGate, ReplayRequest
from .seal import seal_record
from .synthetic import (
    PlantedExecutor,
    RefusingTransport,
    build_registry,
    run_synthetic,
    synthetic_asof_items,
    synthetic_manifest,
    synthetic_pins,
)
from .usage import Caller, LabelList, UsageEvent, recharge_csv, usage_report
from .verify import verify_record

HEADER = "SYNTHETIC, not a real person"
DEFAULT_INPUT = Path(__file__).resolve().parents[1] / "examples" / "worked_example_input.synthetic.json"


def load_input(path: Path) -> Dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("header") != HEADER:
        raise ValueError(f"the input file must start with the header {HEADER!r}: only synthetic input is accepted")
    return data


def _cohort(spec: Dict[str, Any], refused: Dict[str, Any]) -> Dict[str, Any]:
    labels = tuple(spec["labels"])
    ctx = AdmissionContext(spec["tier"], labels, spec["available_credits"], sg4_passed=spec["sg4_passed"])
    manifest = synthetic_manifest(spec["n_cases"], labels=labels, client_label=spec["client_label"], ceiling=spec["ceiling_credits"])
    admitted = admit(manifest.to_dict(), ctx, SYNTHETIC_CATALOGUE)
    big = admit(synthetic_manifest(refused["n_cases"], labels=labels, client_label=spec["client_label"]).to_dict(), ctx, SYNTHETIC_CATALOGUE)
    planted = {(p["case"], p["stage"]): (p["status"], p["credits"]) for p in spec["planted_outcomes"]}
    queue = CohortQueue(manifest, SYNTHETIC_CATALOGUE, CohortLedger(spec["available_credits"]), root_seed=spec["root_seed"])
    executor = PlantedExecutor(SYNTHETIC_CATALOGUE, planted)
    kill = (spec["kill"]["case"], spec["kill"]["stage"])
    first = drive(queue, executor, workers=spec["workers"], kill_at=kill, stop_when_killed=True)
    at_kill = progress(queue)
    drive(queue, executor, workers=spec["workers"], start_tick=first["tick"])
    final = progress(queue)
    reclaim = [e for e in queue.events if e["e"] == "claim" and e["c"] == queue.case(kill[0]).ref and e["s"] == kill[1]]
    return {
        "admission": {"decision": admitted.preview.decision, "need": admitted.preview.need, "available": admitted.preview.available,
                      "cohort_hash": manifest.cohort_hash, "audit": [e.to_dict() for e in admitted.audit_events], "cohort_created": admitted.cohort_created},
        "refused_400": {"decision": big.preview.decision, "code": big.preview.code, "message": big.preview.message, "holds_placed": big.holds_placed},
        "at_kill": {"counts": at_kill["counts"], "status": at_kill["status"], "held": at_kill["held"], "settled": at_kill["settled"]},
        "attempts_of_killed_stage": [{"attempt": e["a"], "same_seed_as_first": e["sd"] == reclaim[0]["sd"], "worker": e["w"]} for e in reclaim],
        "final": {"counts": final["counts"], "status": final["status"], "settled": final["settled"], "held": final["held"],
                  "executor_calls": len(executor.calls)},
        "invariants": check_cohort_invariants(queue),
        "queue_audit": [e.to_dict() for e in queue.audit_events],
    }, queue


def _usage(queue: CohortQueue, spec: Dict[str, Any], cohort_spec: Dict[str, Any]) -> Dict[str, Any]:
    run_of = {c.ref: c.run_id for c in queue.cases}
    events: List[UsageEvent] = [UsageEvent(spec["event_date"], spec["workspace"], "m1", cohort_spec["client_label"], run_of[e["c"]], e["s"], 1, "p1", e["cr"])
                                for e in queue.events if e["e"] == "stage_done" and e["cr"] > 0]
    labels = {spec["workspace"]: LabelList(spec["workspace"], spec["label_names"])}
    caller = Caller("lab_admin", (spec["workspace"],))
    ledger = {spec["workspace"]: queue.ledger.settled_total}
    report = usage_report(caller, spec["period"], events, labels, ledger_settled=ledger)
    rollup = report.rollups[0]
    text, event = recharge_csv(rollup, ledger_settled=queue.ledger.settled_total)
    member_view = usage_report(Caller("analyst", (spec["workspace"],)), spec["period"], events, labels)
    return {"total": rollup.total, "rows": len(rollup.rows), "stages": [r.stage for r in rollup.rows], "runs_per_row": sorted({r.runs for r in rollup.rows}),
            "ledger_mismatch": list(report.ledger_mismatch), "csv_lines": text.count("\n"), "csv_header_row": text.splitlines()[1],
            "csv_first_row": text.splitlines()[2],
            "audit": event.to_dict(),
            "non_admin": {"code": member_view.refused_code, "message": member_view.message}}


def _run(spec: Dict[str, Any]) -> Dict[str, Any]:
    run = run_synthetic(asof=spec["asof"], pins=synthetic_pins(release=spec["release_pin"]))
    sealed = seal_record(run.record, input_class="synthetic")
    record_hash = sealed["seal"]["record_hash"]
    register = SealRegister()
    register.register(record_hash, spec["issued_on"])
    account = spec["account"]
    clean = verify_record(sealed, register=register, account=account, now_s=1)
    tampered = copy.deepcopy(sealed)
    next(s for s in tampered["stage_runs"] if s["stage"] == "toy_float_sum")["output_hash"] = "0" * 64
    flagged = verify_record(tampered, register=register, account=account, now_s=2)
    forged = copy.deepcopy(sealed)
    forged.pop("seal")
    next(s for s in forged["stage_runs"] if s["stage"] == "toy_float_sum")["output_hash"] = "0" * 64
    forged = seal_record(forged, input_class="synthetic")
    forged_report = verify_record(forged, register=register, account=account, now_s=3)
    transport = RefusingTransport()
    gate = ReplayGate(build_registry(reverse_sum=True, transport=transport), run.blobs)
    result = gate.replay(sealed, ReplayRequest(record_hash, "synthetic"), account=account, day=spec["replay_day"], case_inputs=run.case_inputs)
    rows = {r.stage: r for r in result.stages}
    case_run = seal_record(run.record, input_class="case_derived")
    refused = gate.replay(case_run, ReplayRequest(case_run["seal"]["record_hash"], "synthetic"), account=account, day=spec["replay_day"])
    old, new, planted = synthetic_asof_items()
    diff = build_diff(old, new)
    return {
        "verify_issued": {"verdict": clean.verdict, "flags": list(clean.flags), "issued_on": clean.issued_on, "note": clean.note},
        "verify_tampered": {"verdict": flagged.verdict, "flagged_stages": list(flagged.flagged_stages)},
        "verify_forged": {"verdict": forged_report.verdict, "issued_by_platform": forged_report.issued_by_platform,
                          "flagged_stages": list(forged_report.flagged_stages)},
        "replay": {"outcomes": {name: row.outcome for name, row in rows.items()}, "float_stage_rel_diff": f"{rows['toy_float_sum'].max_rel_diff:.2e}",
                   "float_stage_bound": dict(rows["toy_float_sum"].bound or {}), "service_calls": transport.attempts, "stages_started": result.stages_started,
                   "credits_charged": result.credits_charged, "footer": result.footer},
        "replay_case_derived": {"refused": refused.refused.to_dict() if refused.refused else None, "stages_started": refused.stages_started,
                                "credits_charged": refused.credits_charged, "quota_used": gate.quota.used(account, spec["replay_day"])},
        "diff": {"counts": counts(diff), "planted": planted, "diff_hash": diff.diff_hash},
    }


def run_example(path: Optional[Path] = None) -> Dict[str, Any]:
    """Run the whole example from the input file and return the summary (plain data)."""
    data = load_input(path or DEFAULT_INPUT)
    cohort, queue = _cohort(data["cohort"], data["refused_cohort"])
    return {"header": HEADER, "f6b_cohort": cohort, "f2a_usage": _usage(queue, data["usage"], data["cohort"]), "f6c_run": _run(data["run"])}


def render_summary(summary: Dict[str, Any]) -> str:
    """The summary as it is printed and stored in the golden file: sorted keys, two-space indent, a closing newline."""
    return json.dumps(summary, indent=2, sort_keys=True) + "\n"


def main(argv: Optional[List[str]] = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    path = Path(args[0]) if args else None
    sys.stdout.write(render_summary(run_example(path)))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
