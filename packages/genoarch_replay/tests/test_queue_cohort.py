"""SX2-03, SX2-04 and SX2-05: the cohort queue, the credit book and the views (acceptance tests B14 to B21 of the SX2 reference model, run on the real code)."""
from __future__ import annotations

import csv
import io

import pytest
from genoarch_dag import GateDecision, derive_seed
from genoarch_replay import (
    CohortLedger,
    CohortQueue,
    CohortTableRefused,
    InsufficientCredits,
    QueueError,
    SB13CohortRow,
    StageOutcome,
    StaleClaim,
    check_cohort_invariants,
    cohort_of,
    cohort_rows_csv,
    drive,
    ledger_view,
    lint_columns,
    progress,
)
from genoarch_replay.admission import cohort_id_of
from genoarch_replay.catalogue import SYNTHETIC_CATALOGUE
from genoarch_replay.ledger import hold_digest, release_digest, settle_digest
from genoarch_replay.queue import INSUFFICIENT, Claim
from genoarch_replay.synthetic import SYNTHETIC_ROOT_SEED, WORKED_EXAMPLE_PLANTED, PlantedExecutor, synthetic_manifest

from ._helpers import SYNTHETIC_LABEL, header_lines, read_csv_rows


def make_queue(n=50, available=20000, **kw):
    manifest = synthetic_manifest(n, ceiling=3000 if n == 50 else None)
    queue = CohortQueue(manifest, SYNTHETIC_CATALOGUE, CohortLedger(available), root_seed=SYNTHETIC_ROOT_SEED, **kw)
    return queue, PlantedExecutor(SYNTHETIC_CATALOGUE, WORKED_EXAMPLE_PLANTED if n >= 41 else None)


def test_b14_the_worked_example_a_worker_dies_at_case_20_and_the_cohort_resumes_without_a_double_charge():
    queue, executor = make_queue()
    first = drive(queue, executor, workers=1, kill_at=(20, "expression_evidence"), stop_when_killed=True)
    assert first["killed"] and first["stopped_at_kill"]
    at_kill = queue.counts()
    assert (at_kill["queued"], at_kill["running"], at_kill["complete"]) == (30, 1, 19)  # SX2 section 1: 19 complete, 1 running, 30 queued
    assert queue.status() == "RUNNING" and queue.ledger.held_total == 59 - 9  # case 20 holds 59 and has settled its first three stages of three credits
    assert queue.ledger.settled_total == 19 * 59 - 4 + 9  # case 7 abstained once (six of ten credits used on one stage)
    finished = drive(queue, executor, workers=1, start_tick=first["tick"])
    assert finished["killed"] and queue.status() == "COMPLETE" and queue.counts()["complete"] == 50
    assert queue.ledger.settled_total == 2923 == 2950 - 3 * 4 - 15  # three abstentions at four credits unused, one skipped stage of fifteen
    assert sum(r.amount for r in queue.ledger.rows if r.kind == "release") == 2950 and queue.ledger.held_total == 0
    assert queue.ledger.available_now == 20000 - 2923
    assert len(executor.calls) == 400 and len({(c, s) for c, s, _ in executor.calls}) == 400  # each stage ran once; the killed claim never reached the executor
    assert set(check_cohort_invariants(queue).values()) == {True}


def test_b15_after_the_kill_no_finished_case_is_touched_and_case_20_reclaims_only_its_stage():
    queue, executor = make_queue()
    drive(queue, executor, workers=1, kill_at=(20, "expression_evidence"))
    kill_seq = next(e["seq"] for e in queue.events if e["e"] == "worker_killed")
    after = [e for e in queue.events if e["seq"] > kill_seq and e["e"] in ("claim", "stage_done", "case_started")]
    early = {queue.case(i).ref for i in range(1, 20)}
    assert not any(e["c"] in early for e in after)
    reclaim = [e for e in after if e["c"] == queue.case(20).ref and e["e"] == "claim"]
    assert reclaim[0]["s"] == "expression_evidence" and reclaim[0]["a"] == 2
    assert not any(e["s"] in ("variant_consequence", "variant_frequency", "clinical_assertion") for e in reclaim)


def test_the_replacement_worker_takes_the_same_stage_with_the_same_seed():
    queue, executor = make_queue()
    drive(queue, executor, workers=4, kill_at=(20, "expression_evidence"))
    claims = [e for e in queue.events if e["e"] == "claim" and e["c"] == queue.case(20).ref and e["s"] == "expression_evidence"]
    assert [c["a"] for c in claims] == [1, 2] and claims[0]["sd"] == claims[1]["sd"] and claims[0]["w"] != claims[1]["w"]
    run_id = queue.case(20).run_id
    assert claims[0]["sd"] == format(derive_seed(SYNTHETIC_ROOT_SEED, run_id, "expression_evidence", "g0"), "016x")[:8]
    lifecycle = [e["e"] for e in queue.events if e["e"] in ("worker_killed", "lease_expired", "worker_started")]
    assert lifecycle == ["worker_killed", "lease_expired", "worker_started"]


def test_b19_four_workers_one_killed_every_invariant_holds_and_the_total_is_the_same():
    queue, executor = make_queue()
    first = drive(queue, executor, workers=4, kill_at=(20, "expression_evidence"), stop_when_killed=True)
    assert queue.counts()["running"] == 4 and queue.counts()["queued"] == 30  # four children are mid-flight when the worker dies
    drive(queue, executor, workers=4, start_tick=first["tick"])
    assert queue.status() == "COMPLETE" and queue.ledger.settled_total == 2923 and len(executor.calls) == 400
    assert set(check_cohort_invariants(queue).values()) == {True} and queue.next_worker - 1 == 5  # four workers and one replacement


def test_b20_a_naive_restart_is_caught_as_a_duplicate_completion_and_a_duplicate_charge():
    queue, executor = make_queue(10)
    drive(queue, executor, workers=2)
    assert set(check_cohort_invariants(queue).values()) == {True}
    queue.case(3).status, queue.case(3).stage_pos = "QUEUED", 0  # the mistake a restart without keys would make: rerun the case from its first stage
    drive(queue, executor, workers=2, start_tick=1000)
    again = check_cohort_invariants(queue)
    assert again["every_stage_completed_once"] is False  # caught as a duplicate completion
    assert queue.ledger.settled_total == 59 * 10 and again["every_charged_stage_settled_once"] is True  # the settle digests held, so nothing was charged twice
    assert queue.ledger.hold(queue.case(3).ref, 59, "a-fresh-digest-instead-of-the-case-digest")  # a restart that mints fresh keys would hold twice
    assert check_cohort_invariants(queue)["one_hold_per_started_case"] is False


def test_b17_credits_run_out_part_way_then_a_top_up_and_resume_finish_the_cohort():
    queue, executor = make_queue(50, available=1000)
    drive(queue, executor, workers=4)
    assert queue.status() == "PARTIAL"
    counts = queue.counts()
    assert counts["complete"] + counts["denied"] == 50 and counts["denied"] > 0 and counts["failed"] == 0
    assert {c.denied_code for c in queue.cases if c.status == "DENIED"} == {INSUFFICIENT}
    done_before = len(executor.calls)
    assert queue.ledger.held_total == 0 and queue.ledger.settled_total <= 1000
    queue.ledger.top_up(5000)
    assert queue.resume(now=999) == counts["denied"]
    drive(queue, executor, workers=4, start_tick=1000)
    assert queue.status() == "COMPLETE" and len(executor.calls) == 400 and len(executor.calls) > done_before
    assert queue.ledger.settled_total == 2923 and set(check_cohort_invariants(queue).values()) == {True}


def test_b18_governance_is_rechecked_at_every_claim_a_withdrawn_case_ends_partial_with_its_code():
    state = {"deny": set()}
    queue, executor = make_queue(10, case_gate=lambda ref: GateDecision.deny("GOV_WITHDRAWN") if ref in state["deny"] else GateDecision.allow())
    target = queue.case(5).ref
    inner = executor

    def executor_with_withdrawal(claim):
        outcome = inner(claim)
        if claim.case_index == 5 and claim.stage == "variant_frequency":
            state["deny"].add(target)
        return outcome
    drive(queue, executor_with_withdrawal, workers=2)
    case = queue.case(5)
    assert case.status == "PARTIAL" and case.denied_code == "GOV_WITHDRAWN" and case.finished_stages == ["variant_consequence", "variant_frequency"]
    assert queue.status() == "PARTIAL" and queue.ledger.held_total == 0 and queue.ledger.settled_total == 59 * 9 + 6
    assert set(check_cohort_invariants(queue).values()) == {True}


def test_a_case_denied_before_any_stage_is_denied_not_partial_and_a_raising_gate_fails_closed():
    queue, executor = make_queue(3, case_gate=lambda ref: GateDecision.deny("GOV_X"))
    drive(queue, executor, workers=1)
    assert [c.status for c in queue.cases] == ["DENIED"] * 3 and queue.ledger.rows == [] and executor.calls == []

    def boom(ref):
        raise RuntimeError("synthetic")
    queue, executor = make_queue(2, case_gate=boom)
    drive(queue, executor, workers=1)
    assert {c.denied_code for c in queue.cases} == {"GOV_GATE_ERROR"} and queue.status() == "PARTIAL"


def test_b19_cancel_keeps_finished_stages_releases_holds_and_cannot_be_resumed():
    queue, executor = make_queue(4)
    first = queue.claim("w1", 1)
    second = queue.claim("w2", 1)
    assert (first.case_index, second.case_index) == (1, 2) and queue.ledger.held_total == 118
    queue.cancel(2)
    assert queue.counts()["cancelled"] == 2 and queue.claim("w1", 3) is None  # the two queued cases ended at once, and nothing new is claimed
    queue.complete(first, executor(first), 3)  # an in-flight stage may finish and is charged
    assert queue.case(1).status == "CANCELLED" and queue.case(1).finished_stages == ["variant_consequence"]
    queue.expire_leases(4)  # the other lease runs out: its child ends too
    assert queue.status() == "CANCELLED" and queue.ledger.held_total == 0 and queue.ledger.settled_total == 3
    assert set(check_cohort_invariants(queue).values()) == {True}
    with pytest.raises(QueueError, match="cancelled"):
        queue.resume()
    queue.cancel(5)  # a second cancel changes nothing
    assert len([e for e in queue.events if e["e"] == "cancel_requested"]) == 1


def test_b20_the_kill_switch_stops_claims_without_touching_what_is_running():
    state = {"on": False}
    queue, executor = make_queue(3, kill_switch=lambda: state["on"])
    claim = queue.claim("w1", 1)
    state["on"] = True
    assert queue.claim("w2", 1) is None
    queue.complete(claim, executor(claim), 2)
    assert queue.case(1).finished_stages == ["variant_consequence"] and queue.status() == "RUNNING"
    state["on"] = False
    assert queue.claim("w2", 3) is not None


def test_stale_and_bad_completions_are_refused_and_change_nothing():
    queue, executor = make_queue(2)
    claim = queue.claim("w1", 1)
    queue.expire_leases(3)  # lease_ticks is 2
    again = queue.claim("w2", 3)
    assert (again.attempt, again.seed, again.attempt_group) == (2, claim.seed, claim.attempt_group)
    before = (queue.ledger.settled_total, len(queue.events))
    with pytest.raises(StaleClaim):
        queue.complete(claim, executor(claim), 4)
    assert (queue.ledger.settled_total, len(queue.events)) == before
    with pytest.raises(QueueError, match="outcome status"):
        queue.complete(again, StageOutcome("DONE", 1), 4)
    with pytest.raises(QueueError, match="between zero and the stage hold"):
        queue.complete(again, StageOutcome("SUCCEEDED", 4), 4)
    with pytest.raises(QueueError, match="between zero and the stage hold"):
        queue.complete(again, StageOutcome("SUCCEEDED", True), 4)
    with pytest.raises(QueueError, match="uses no credits"):
        queue.complete(again, StageOutcome("FAILED", 1), 4)
    queue.complete(again, StageOutcome("SUCCEEDED", 3), 4)
    with pytest.raises(StaleClaim):
        queue.complete(again, StageOutcome("SUCCEEDED", 3), 5)  # a second completion of the same claim
    forged = Claim(*(again.__dict__[k] if k != "worker" else "wX" for k in Claim.__dataclass_fields__))
    with pytest.raises(StaleClaim):
        queue.complete(forged, StageOutcome("SUCCEEDED", 3), 5)


def test_a_failed_stage_ends_the_child_and_costs_nothing():
    queue, executor = make_queue(2)
    claim = queue.claim("w1", 1)
    queue.complete(claim, StageOutcome("FAILED", 0), 2)
    assert queue.case(1).status == "FAILED" and queue.ledger.held_total == 0 and queue.ledger.settled_total == 0
    second = queue.claim("w1", 3)  # case 2 goes on
    queue.complete(second, executor(second), 4)
    third = queue.claim("w1", 5)
    queue.complete(third, StageOutcome("FAILED", 0), 6)
    assert queue.case(2).status == "PARTIAL" and queue.status() == "PARTIAL"


def test_lease_ticks_and_worker_counts_must_be_valid():
    manifest = synthetic_manifest(2)
    for bad in (0, -1, True, 1.5):
        with pytest.raises(ValueError):
            CohortQueue(manifest, SYNTHETIC_CATALOGUE, CohortLedger(100), root_seed=1, lease_ticks=bad)
    queue = CohortQueue(manifest, SYNTHETIC_CATALOGUE, CohortLedger(100), root_seed=1)
    with pytest.raises(ValueError):
        drive(queue, PlantedExecutor(SYNTHETIC_CATALOGUE), workers=0)


def test_the_queue_gives_up_after_max_ticks_instead_of_looping():
    queue, _ = make_queue(2)
    never = lambda claim: StageOutcome("SUCCEEDED", 3)  # noqa: E731 - a one-line executor
    queue.ledger = CohortLedger(0)  # nothing can be held, so every child is denied at once: the loop ends
    assert drive(queue, never, workers=1)["tick"] >= 1 and queue.status() == "PARTIAL"
    stuck, executor = make_queue(2)
    with pytest.raises(QueueError, match="did not finish"):
        drive(stuck, executor, workers=1, max_ticks=3)


def test_the_cohort_ledger_is_idempotent_and_never_overdraws():
    ledger = CohortLedger(100)
    assert ledger.hold("case_aaaaaaaaaaaa", 60, "d1") and not ledger.hold("case_aaaaaaaaaaaa", 60, "d1") and len(ledger.rows) == 1
    with pytest.raises(InsufficientCredits) as err:
        ledger.hold("case_bbbbbbbbbbbb", 60, "d2")
    assert (err.value.wanted, err.value.available) == (60, 40) and len(ledger.rows) == 1
    assert ledger.settle("case_aaaaaaaaaaaa", "variant_frequency", 10, "d3") and not ledger.settle("case_aaaaaaaaaaaa", "variant_frequency", 10, "d3")
    with pytest.raises(ValueError):
        ledger.settle("case_aaaaaaaaaaaa", "variant_frequency", 51, "d4")
    assert ledger.release("case_aaaaaaaaaaaa", 60, "d5") and not ledger.release("case_aaaaaaaaaaaa", 60, "d5")
    assert (ledger.settled_total, ledger.held_total, ledger.available_now) == (10, 0, 90)
    assert [r.amount for r in ledger.rows] == [-60, -10, 60] and sum(r.amount for r in ledger.rows) == -10
    ledger.top_up(5)
    assert ledger.available_now == 95
    for bad in (0, -1, True):
        with pytest.raises(ValueError):
            ledger.top_up(bad)
    for bad in (-1, True, 1.5):
        with pytest.raises(ValueError):
            CohortLedger(bad)


def test_ledger_digests_are_stable_distinct_and_named_digest_not_key():
    a = hold_digest("coh_1", "case_aaaaaaaaaaaa")
    assert a == hold_digest("coh_1", "case_aaaaaaaaaaaa") and a != release_digest("coh_1", "case_aaaaaaaaaaaa")
    assert a != hold_digest("coh_2", "case_aaaaaaaaaaaa")
    assert settle_digest("coh_1", "case_aaaaaaaaaaaa", "s", "g0") != settle_digest("coh_1", "case_aaaaaaaaaaaa", "s", "g1")
    row = CohortLedger(10)
    row.hold("case_aaaaaaaaaaaa", 5, a)
    assert sorted(row.to_dicts()[0]) == ["amount", "case_ref", "idem_digest", "kind", "seq", "stage"]


def test_views_progress_ledger_and_cohort_shape():
    queue, executor = make_queue(5)
    assert cohort_id_of(queue.manifest) == queue.cohort_id and queue.cohort_id == "coh_" + queue.manifest.cohort_hash[:8]
    drive(queue, executor, workers=2)
    cohort = cohort_of(queue)
    assert cohort.status == "COMPLETE" and cohort.settled == 59 * 5 and cohort.counts["complete"] == 5
    assert list(cohort.to_dict()) == ["cohort_id", "status", "case_runs", "settled", "counts"] and len(cohort.case_runs) == 5
    assert all(r["run_id"].startswith("run_") and r["case_ref"].startswith("case_") for r in cohort.case_runs)
    p = progress(queue)
    assert (p["done"], p["total"], p["settled"], p["held"]) == (5, 5, 295, 0)
    view = ledger_view(queue)
    assert view["settled"] == 295 and view["held"] == 0 and len(view["rows"]) == len(queue.ledger.rows)
    text = repr(view) + repr(queue.events)
    assert "SYN-CASE" not in text  # case references only, never a case id


def test_the_cohort_rows_table_is_byte_equal_to_the_sx2_fixture_and_linted():
    rows = read_csv_rows("f6b_cohort_table.synthetic.csv")
    shim = [SB13CohortRow(r["case_ref"], r["gene"], r["s09_decision"], r["carrier_band"], int(r["n_elements_cited"]), int(r["n_elements_open"])) for r in rows]
    text = cohort_rows_csv(shim, header_comment=SYNTHETIC_LABEL)
    assert text == (FIXTURE_PATH.read_text(encoding="utf-8")) and header_lines("f6b_cohort_table.synthetic.csv")[0] == "# " + SYNTHETIC_LABEL
    header_row = list(csv.reader(io.StringIO(text.split("\n", 2)[2])))[0]
    assert header_row == ["case_ref", "gene", "s09_decision", "carrier_band", "n_elements_cited", "n_elements_open"]
    assert lint_columns(["case_ref", "gene"]) == [] and lint_columns(["variant_key", "Rank", "genotype", "s09_score", "diagnosis", "sample_id"]) == [
        "variant_key", "Rank", "genotype", "s09_score", "diagnosis", "sample_id"]


def test_cohort_rows_refuses_an_unkeyed_reference_bad_counts_and_guards_formulas():
    ok = SB13CohortRow("case_aaaaaaaaaaaa", "SYN_GENE_A", "proceed_with_flags", "cluster", 1, 2)
    for bad in (SB13CohortRow("SYN-CASE-0001", "g", "d", "b", 1, 1), SB13CohortRow("case_aaaaaaaaaaaa", "g", "d", "b", -1, 1),
                SB13CohortRow("case_aaaaaaaaaaaa", "g", "d", "b", 1, True), SB13CohortRow("case_aaaaaaaaaaaa", "g", "d", "b", 1.0, 1)):
        with pytest.raises(CohortTableRefused):
            cohort_rows_csv([ok, bad])
    guarded = cohort_rows_csv([SB13CohortRow("case_aaaaaaaaaaaa", "=SUM(A1)", "+d", "-b", 0, 0)])
    assert "'=SUM(A1),'+d,'-b" in guarded and guarded.splitlines()[0].startswith("# level 1")


FIXTURE_PATH = __import__("pathlib").Path(__file__).resolve().parent / "fixtures" / "f6b_cohort_table.synthetic.csv"
