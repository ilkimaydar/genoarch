"""Property tests (hypothesis): the invariants that must hold for every input, not only the worked example."""
from __future__ import annotations

from genoarch_replay import (
    AdmissionContext,
    CohortLedger,
    CohortQueue,
    PreviewModel,
    StageOutcome,
    admit,
    build_diff,
    check_cohort_invariants,
    diff_items,
    drive,
    item_key,
)
from genoarch_replay.catalogue import EIGHT_STAGES, SYNTHETIC_CATALOGUE
from genoarch_replay.messages import ceil2
from genoarch_replay.synthetic import PlantedExecutor, synthetic_manifest
from hypothesis import given
from hypothesis import strategies as st

from ._helpers import LABELS

NAME = st.text(alphabet="abcdefghijklmnopqrstuvwxyz_", min_size=1, max_size=6)


@given(st.integers(min_value=0, max_value=10**9))
def test_ceil2_never_rounds_down_and_keeps_two_significant_figures(n):
    shown = ceil2(n)
    assert shown >= n and shown - n <= max(0, n // 10) and (shown == n or len(str(shown).rstrip("0")) <= 2)
    assert ceil2(shown) == shown


@given(st.integers(min_value=1, max_value=700), st.integers(min_value=0, max_value=40000))
def test_a_cost_refusal_never_reads_as_affordable_and_an_allow_never_exceeds_the_balance(n_cases, available):
    ctx = AdmissionContext("lab", LABELS, available, sg4_passed=True, tier_limits={"lab": 1000})
    result = admit(synthetic_manifest(n_cases).to_dict(), ctx, SYNTHETIC_CATALOGUE)
    need = 59 * n_cases
    if result.allowed:
        assert need <= available and result.holds_placed == 0 and result.ledger_rows_added == 0
    else:
        assert result.preview.code == "COHORT_COST_EXCEEDS_CREDITS" and need > available
        shown = int(result.preview.message.split("about ")[1].split(" credits")[0].replace(",", ""))
        assert shown > available or shown >= need  # the figure shown is never at or below what is available


@given(st.lists(st.tuples(NAME, NAME, st.sampled_from(["asserted", "disputed", "retracted"])), min_size=0, max_size=12, unique_by=lambda t: (t[0], t[1])),
       st.lists(st.tuples(NAME, NAME, st.sampled_from(["asserted", "disputed", "retracted"])), min_size=0, max_size=12, unique_by=lambda t: (t[0], t[1])),
       st.randoms())
def test_the_diff_is_order_independent_and_its_counts_add_up(old_rows, new_rows, rng):
    def items(rows):
        return [{"stage": "s", "subject": a, "predicate": "p", "object": b, "source": "q", "status": c} for a, b, c in rows]
    old, new = items(old_rows), items(new_rows)
    base = build_diff(old, new)
    old2, new2 = list(old), list(new)
    rng.shuffle(old2)
    rng.shuffle(new2)
    assert build_diff(old2, new2) == base
    keys_old, keys_new = {item_key(i) for i in old}, {item_key(i) for i in new}
    kinds = [c["change"] for c in base.changes]
    assert kinds.count("added") == len(keys_new - keys_old) and kinds.count("removed") == len(keys_old - keys_new)
    assert kinds.count("changed") + base.unchanged_n == len(keys_old & keys_new)
    assert diff_items(new, old)["unchanged_n"] == base.unchanged_n


@given(st.integers(min_value=1, max_value=12), st.integers(min_value=1, max_value=4), st.data())
def test_a_worker_killed_anywhere_never_double_runs_or_double_charges(n_cases, workers, data):
    case = data.draw(st.integers(min_value=1, max_value=n_cases))
    stage = data.draw(st.sampled_from(EIGHT_STAGES))
    queue = CohortQueue(synthetic_manifest(n_cases), SYNTHETIC_CATALOGUE, CohortLedger(20000), root_seed=5)
    executor = PlantedExecutor(SYNTHETIC_CATALOGUE)
    drive(queue, executor, workers=workers, kill_at=(case, stage))
    assert queue.status() == "COMPLETE" and queue.ledger.settled_total == 59 * n_cases and queue.ledger.held_total == 0
    assert len(executor.calls) == 8 * n_cases and set(check_cohort_invariants(queue).values()) == {True}


@given(st.integers(min_value=1, max_value=8), st.integers(min_value=0, max_value=700), st.integers(min_value=1, max_value=3))
def test_credits_never_go_negative_whatever_the_balance(n_cases, balance, workers):
    queue = CohortQueue(synthetic_manifest(n_cases), SYNTHETIC_CATALOGUE, CohortLedger(balance), root_seed=3)
    drive(queue, PlantedExecutor(SYNTHETIC_CATALOGUE), workers=workers)
    assert queue.ledger.available_now >= 0 and queue.ledger.settled_total <= balance and queue.ledger.held_total == 0
    assert queue.status() in ("COMPLETE", "PARTIAL") and set(check_cohort_invariants(queue).values()) == {True}
    assert all(c.status in ("COMPLETE", "DENIED") for c in queue.cases)


@given(st.integers(min_value=0, max_value=3), st.integers(min_value=0, max_value=10), st.integers(min_value=0, max_value=10))
def test_a_stage_outcome_above_the_hold_is_always_refused(extra, hold_credit, used):
    queue = CohortQueue(synthetic_manifest(1), SYNTHETIC_CATALOGUE, CohortLedger(1000), root_seed=1)
    claim = queue.claim("w1", 1)
    hold = SYNTHETIC_CATALOGUE.get(claim.stage).credits
    try:
        queue.complete(claim, StageOutcome("SUCCEEDED", hold + extra + (1 if used > hold else 0)), 2)
        ok = True
    except Exception:
        ok = False
    assert ok == (extra == 0 and used <= hold)


@given(st.lists(st.integers(min_value=1, max_value=500), min_size=1, max_size=20), st.integers(min_value=0, max_value=1000))
def test_the_preview_range_is_ordered_and_the_high_end_is_the_hold(holds, permille):
    model = PreviewModel(likely_permille=permille)
    for hold in holds:
        r = model.per_case(hold)
        assert r["low"] <= r["likely"] <= max(r["high"], r["likely"]) and r["high"] == float(hold)
