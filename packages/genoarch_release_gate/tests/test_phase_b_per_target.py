"""PB-S12 is a per-target gate (VER20-15): SL10 section 5 names the "S12 target gate (300 compounds, 50 actives, 50 inactives)" and S12 applies it to each
target's own ChEMBL group. The readiness table used to compare the corpus totals, so 20 targets with 20 compounds each met it. Every record is SYNTHETIC."""

from __future__ import annotations

import pytest
from genoarch_release_gate import PHASE_B_ROWS, EventRecord, LabelSource, build_corpus, readiness

ROW = {r.row_id: r for r in PHASE_B_ROWS}["PB-S12"]
LICENCES = {"SRC-A": LabelSource(source_id="SRC-A", name="fixture source", licence_class="OPEN_CC0")}


def group(target, actives, inactives, prefix=None):
    """SYNTHETIC events of one target: `actives` positive labels and `inactives` negative ones, all labelled after the as-of date."""
    prefix = prefix or str(target)
    return [
        EventRecord(
            event_id=f"{prefix}-{i:04d}",
            row_id="PB-S12",
            unit_id=f"{prefix}-C{i:04d}",
            output_frozen_asof="2018-12-31",
            label_observed=i < actives,
            label_evidence_date="2019-02-01",
            label_source="SRC-A",
            target_id=target,
        )
        for i in range(actives + inactives)
    ]


def status(records):
    result = readiness(ROW, build_corpus(records).rows[0], LICENCES, ["SRC-A"])
    return result.count_status, result.notes


def test_twenty_targets_with_twenty_compounds_each_do_not_meet_the_target_gate():
    records = [r for n in range(20) for r in group(f"T{n:02d}", 10, 10)]
    corpus = build_corpus(records).rows[0]
    assert (corpus.observable, corpus.positives, corpus.negatives) == (400, 200, 200)  # the totals alone pass 300, 50 and 50
    state, notes = status(records)
    assert state == "STRATA_BELOW_MINIMUM" and notes == ("20 of 20 target group(s) are under the per-target gate: 300 compounds, 50 actives, 50 inactives",)


@pytest.mark.parametrize(
    ("actives", "inactives", "expected"),
    [(150, 150, "MEETS_MINIMUM"), (50, 250, "MEETS_MINIMUM"), (250, 50, "MEETS_MINIMUM"), (49, 251, "BELOW_MINIMUM"), (251, 49, "BELOW_MINIMUM")],
)
def test_one_target_needs_all_three_minimums_at_once_and_the_limits_are_inclusive(actives, inactives, expected):
    assert status(group("T01", actives, inactives))[0] == expected  # one target: the totals are the target's counts, so the plain minimum decides


def test_one_compound_short_of_the_compound_minimum_is_below():
    assert status(group("T01", 150, 149))[0] == "BELOW_MINIMUM"  # the totals are under 300, so the plain minimum already refuses
    two = group("T01", 150, 150) + group("T02", 100, 100)
    assert status(two)[0] == "STRATA_BELOW_MINIMUM"  # the totals pass, the second target does not


def test_a_target_group_that_meets_the_gate_beside_one_that_does_not_is_still_below():
    state, notes = status(group("T01", 150, 150) + group("T02", 60, 60))
    assert state == "STRATA_BELOW_MINIMUM" and notes == ("1 of 2 target group(s) are under the per-target gate: 300 compounds, 50 actives, 50 inactives",)
    assert status(group("T01", 150, 150) + group("T02", 160, 160))[0] == "MEETS_MINIMUM"


def test_no_target_recorded_cannot_be_assessed_and_the_notes_never_repeat_a_target_id():
    unlabelled = [r.model_copy(update={"target_id": None}) for r in group("T01", 150, 150)]
    state, notes = status(unlabelled)
    assert state == "STRATA_UNSET" and notes == ("no target is recorded on the events, so the per-target gate cannot be assessed",)
    secret_name = "TARGET-NAME-CANARY"
    _, short_notes = status(group(secret_name, 10, 10) + group("T02", 150, 150))
    assert all(secret_name not in note for note in short_notes)


def test_events_with_no_target_beside_targeted_ones_cannot_be_assessed_and_do_not_hide_behind_a_passing_group():
    untargeted = [r.model_copy(update={"target_id": None}) for r in group("X", 150, 150, prefix="U")]
    records = group("T01", 150, 150) + untargeted
    assert build_corpus(records).rows[0].observable == 600
    state, notes = status(records)
    assert state == "STRATA_UNSET" and notes == ("some events record no target, so the per-target gate cannot be assessed",)
    one_left_out = group("T01", 150, 150) + untargeted[:1]
    assert status(one_left_out)[0] == "STRATA_UNSET"  # a single event without a target is enough: it belongs to some target group nobody can see
    assert status(group("T01", 150, 150))[0] == "MEETS_MINIMUM"


def test_other_rows_do_not_read_a_target_and_the_flag_is_only_on_the_three_s12_minimums():
    flagged = {(r.row_id, m.unit_label) for r in PHASE_B_ROWS for m in r.minimums if m.per_target}
    assert flagged == {("PB-S12", "compounds"), ("PB-S12", "actives"), ("PB-S12", "inactives")}
