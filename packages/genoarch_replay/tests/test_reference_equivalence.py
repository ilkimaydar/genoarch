"""The package against the SX2 reference model's own outputs (``sx2_checks.py`` and its fixtures): the same scenario must give the same result.

The fixtures are copies of the files in the SX2 example folder, unchanged. Case references differ because this package hashes the case id through
``genoarch_schema.canonical`` (see the README, spec conflicts), so cases are compared by their position, not their reference.
"""
from __future__ import annotations

import csv
import json

from genoarch_replay import (
    CohortLedger,
    CohortQueue,
    ReplayGate,
    ReplayRequest,
    check_cohort_invariants,
    drive,
    seal_record,
)
from genoarch_replay.catalogue import SYNTHETIC_CATALOGUE
from genoarch_replay.synthetic import (
    SYNTHETIC_ROOT_SEED,
    WORKED_EXAMPLE_PLANTED,
    PlantedExecutor,
    RefusingTransport,
    build_registry,
    run_synthetic,
    synthetic_manifest,
)

from ._helpers import FIXTURES, load_json


def killed_run(workers=1):
    queue = CohortQueue(synthetic_manifest(50, ceiling=3000), SYNTHETIC_CATALOGUE, CohortLedger(20000), root_seed=SYNTHETIC_ROOT_SEED)
    drive(queue, PlantedExecutor(SYNTHETIC_CATALOGUE, WORKED_EXAMPLE_PLANTED), workers=workers, kill_at=(20, "expression_evidence"))
    return queue


def test_the_event_stream_equals_the_reference_event_by_event_with_cases_compared_by_position():
    reference = [json.loads(line) for line in (FIXTURES / "f6b_events_kill_at_case_20.synthetic.jsonl").read_text().splitlines()]
    queue = killed_run()
    position = {}
    for event in reference:
        if event["e"] == "case_started" and event["c"] not in position:
            position[event["c"]] = len(position) + 1
    mine_position = {c.ref: c.index for c in queue.cases}

    def shape(event, positions):
        out = {k: v for k, v in event.items() if k not in ("c", "sd", "seq")}
        if "c" in event:
            out["case"] = positions[event["c"]]
        return out
    expected = [shape(e, position) for e in reference if e["e"] != "cohort_complete"]  # the reference closes with one more event than this queue writes
    assert [shape(e, mine_position) for e in queue.events] == expected and len(expected) == 905
    assert reference[-1]["e"] == "cohort_complete" and reference[-1]["n"] == 50


def test_the_ledger_rows_equal_the_reference_rows_kind_for_kind_and_amount_for_amount():
    lines = [ln for ln in (FIXTURES / "f6b_cohort_ledger.synthetic.csv").read_text().splitlines() if not ln.startswith("#")]
    reference = list(csv.DictReader(lines))
    queue = killed_run()
    position = {}
    for row in reference:
        if row["kind"] == "hold" and row["case_ref"] not in position:
            position[row["case_ref"]] = len(position) + 1
    mine_position = {c.ref: c.index for c in queue.cases}
    assert [(r.kind, mine_position[r.case_ref], r.stage, r.amount) for r in queue.ledger.rows] == [
        (r["kind"], position[r["case_ref"]], r["stage"], int(r["amount"])) for r in reference] and len(reference) == 499
    assert sum(r.amount for r in queue.ledger.rows if r.kind == "release") == 2950 and queue.ledger.settled_total == 2923
    assert set(check_cohort_invariants(queue).values()) == {True}


def test_the_replay_outcomes_equal_the_reference_replay_of_the_synthetic_run():
    reference = {s["stage"]: s["outcome"] for s in load_json("f6c_replay_and_diff.synthetic.json")["replay_synthetic"]["stages"]}
    run = run_synthetic()
    sealed = seal_record(run.record, input_class="synthetic")
    gate = ReplayGate(build_registry(reverse_sum=True, transport=RefusingTransport()), run.blobs)
    result = gate.replay(sealed, ReplayRequest(sealed["seal"]["record_hash"], "synthetic"), account="acct-syn-1", day="2026-12-25", case_inputs=run.case_inputs)
    assert {r.stage: r.outcome for r in result.stages} == reference
    assert load_json("f6c_replay_and_diff.synthetic.json")["replay_synthetic"]["footer"] == result.footer


def test_c09_a_seed_changed_by_one_is_reported_as_differs_and_the_other_stages_are_unaffected():
    reference = {s["stage"]: s["outcome"] for s in load_json("f6c_replay_and_diff.synthetic.json")["replay_seed_changed"]["stages"]}
    run = run_synthetic()
    record = json.loads(json.dumps(run.record))
    next(s for s in record["stage_runs"] if s["stage"] == "toy_seeded_pick")["seed"] += 1
    sealed = seal_record(record, input_class="synthetic")
    gate = ReplayGate(build_registry(reverse_sum=True, transport=RefusingTransport()), run.blobs)
    result = gate.replay(sealed, ReplayRequest(sealed["seal"]["record_hash"], "synthetic"), account="acct-syn-1", day="2026-12-25", case_inputs=run.case_inputs)
    outcomes = {r.stage: r.outcome for r in result.stages}
    assert outcomes["toy_seeded_pick"] == "differs" == reference["toy_seeded_pick"]
    assert outcomes["toy_exact_hash"] == reference["toy_exact_hash"] == "identical" and outcomes["toy_pinned_lookup"] == "cannot_replay"
    assert "seed changed" in next(r.detail for r in result.stages if r.stage == "toy_seeded_pick")


def test_the_reference_refusal_and_substitute_reports_use_the_same_words():
    reference = load_json("f6c_replay_and_diff.synthetic.json")
    refused = reference["replay_case_derived_refused"]
    run = run_synthetic()
    sealed = seal_record(run.record, input_class="case_derived")
    gate = ReplayGate(build_registry(transport=RefusingTransport()), run.blobs)
    mine = gate.replay(sealed, ReplayRequest(sealed["seal"]["record_hash"], "synthetic"), account="acct-syn-1", day="2026-12-25")
    expected = (refused["code"], refused["message"], refused["stages_started"], refused["credits_charged"])
    assert (mine.refused.code, mine.refused.message, mine.stages_started, mine.credits_charged) == expected
    substitute = gate.replay(sealed, ReplayRequest(sealed["seal"]["record_hash"], "substitute"), account="acct-syn-1", day="2026-12-25")
    assert substitute.outputs_comparable == reference["replay_case_derived_substitute"]["outputs_comparable"] is False
    assert substitute.determinism_check_only == reference["replay_case_derived_substitute"]["determinism_check_only"] is True
    reference_outcomes = {s["outcome"] for s in reference["replay_case_derived_substitute"]["stages"]}
    assert {r.outcome for r in substitute.stages} == reference_outcomes == {"not_comparable_input_differs"}
