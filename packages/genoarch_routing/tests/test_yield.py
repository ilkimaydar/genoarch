"""Step 8f: yield counts from a researcher-entered ledger (SB7 section 4 8f; checks F1 to F7; tasks SB7-10 to SB7-12)."""

from __future__ import annotations

import hashlib
import re

import pytest
from genoarch_routing import Ledger, RoutingError, run_yield, strip_label, tally, verify_hash
from genoarch_routing.yield_tracking import LABEL, bounds, cell, current_entries, render_csv

from ._helpers import SB7, load, make_ledger

CLOSED = {"case_type": ["a", "b"], "client_label": ["c1"], "route": ["r1", "r2"]}
SNAP = {"case_type": "a", "client_label": "c1"}


def fixture_ledger():
    return make_ledger(load(SB7, "8f_ledger.synthetic.json"))


def entry(entry_id, case_ref, month, outcome, route=None, supersedes=None, snapshot=SNAP, **extra):
    return dict(
        {"entry_id": entry_id, "case_ref": case_ref, "month": month, "outcome": outcome, "route": route, "supersedes": supersedes, "snapshot": snapshot},
        **extra,
    )


# ---- F1: the counts equal the hand-worked fixture
def test_f1_counts_equal_the_hand_worked_fixture():
    expected = load(SB7, "8f_expected_counts.synthetic.json")
    counts = tally(fixture_ledger())
    for key in ("overall", "case_type", "client_label", "route_solved", "stalled_at"):
        assert counts[key] == expected[key], key


# ---- F2: not reported is a separate bucket; one entry moves exactly one case out of it
def test_f2_entering_one_outcome_moves_exactly_one_case_out_of_not_reported():
    ledger = fixture_ledger()
    before = tally(ledger)["overall"]
    assert before["not_reported"] == 5 and before["unsolved"] == 6
    ledger.add_entry(entry("en_x", "cr_10", "2026-12", "UNSOLVED", snapshot={"case_type": "trio_exome", "client_label": "client_A"}))
    assert tally(ledger)["overall"] == {"solved": 5, "unsolved": 7, "in_progress": 3, "other_final": 1, "not_reported": 4}


def test_unknown_progress_and_no_entry_both_count_as_not_reported_never_as_unsolved():
    ledger = Ledger(CLOSED)
    ledger.register_case("cr_a1", "a", "c1")
    ledger.register_case("cr_a2", "a", "c1")
    ledger.add_entry(entry("en_1", "cr_a1", "2026-01", "UNKNOWN_PROGRESS"))
    assert tally(ledger)["overall"] == {"solved": 0, "unsolved": 0, "in_progress": 0, "other_final": 0, "not_reported": 2}


# ---- F3: the CSV is counts only, and cells 1 to 4 print "<5"
def test_f3_the_csv_has_the_fixture_cells_and_no_case_reference_or_date():
    result = run_yield(fixture_ledger())
    text = result["csv"]
    want = {tuple(r.split(",")[:2]): r.split(",")[2:] for r in (SB7 / "8f_counts.synthetic.csv").read_text(encoding="utf-8").splitlines()[1:]}
    got = {tuple(r.split(",")[:2]): r.split(",")[2:] for r in text.splitlines()[1:]}
    assert got == want
    assert text.splitlines()[0] == (SB7 / "8f_counts.synthetic.csv").read_text(encoding="utf-8").splitlines()[0]
    assert "cr_" not in text and "case_ref" not in text and not re.search(r"\d{4}-\d{2}", text) and "<5" in text
    assert result["output"]["csv"]["suppressed_cells"] == 22
    assert result["output"]["csv"]["sha256"] == "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


def test_the_csv_differs_from_the_fixture_only_in_the_order_of_the_route_rows():
    mine = run_yield(fixture_ledger())["csv"].splitlines()
    theirs = (SB7 / "8f_counts.synthetic.csv").read_text(encoding="utf-8").splitlines()
    assert sorted(mine) == sorted(theirs) and mine[:6] == theirs[:6]  # header and the case type and client rows are in the same order
    assert [row.split(",")[1] for row in mine if row.startswith("route,")] == ["step_4", "step_5", "8a", "8c"]  # the closed-list order


@pytest.mark.parametrize("value, shown", [(0, "0"), (1, "<5"), (4, "<5"), (5, "5"), (6, "6"), (120, "120")])
def test_cell_suppression_boundaries(value, shown):
    assert cell(value) == shown


def test_when_every_cell_is_suppressed_the_csv_says_so_and_a_zero_is_not_a_suppressed_cell():
    ledger = Ledger(CLOSED)
    for number, outcome in enumerate(("SOLVED", "UNSOLVED", "IN_PROGRESS", "COMPLETED"), start=1):
        ledger.register_case("cr_a" + str(number), "a", "c1")
        ledger.add_entry(entry("en_" + str(number), "cr_a" + str(number), "2026-01", outcome, "r1" if outcome == "SOLVED" else None))
    ledger.register_case("cr_a5", "a", "c1")  # not reported
    text = run_yield(ledger)["csv"]
    assert text.splitlines()[0].startswith("dimension,") and text.splitlines()[1].startswith("# Every cell is suppressed")
    assert "case_type,a,<5,<5,<5,<5,<5" in text and "route,r1,<5,NA,NA,NA,NA" in text
    with_zero = Ledger(CLOSED)
    with_zero.register_case("cr_b1", "a", "c1")
    with_zero.add_entry(entry("en_1", "cr_b1", "2026-01", "SOLVED", "r1"))
    zero_text = run_yield(with_zero)["csv"]
    assert "case_type,a,<5,0,0,0,0" in zero_text and "# Every cell" not in zero_text


# ---- F4: an entry is written to the ledger only
def test_f4_adding_an_entry_changes_the_ledger_and_nothing_else():
    ledger = fixture_ledger()
    registry_before, entries_before = ledger.registry, ledger.entries
    ledger.add_entry(entry("en_y", "cr_11", "2026-12", "SOLVED", "other", snapshot={"case_type": "trio_exome", "client_label": "client_B"}))
    assert ledger.registry == registry_before and ledger.entries[:-1] == entries_before and len(ledger.entries) == len(entries_before) + 1


# ---- F5: as-of replay
def test_f5_as_of_a_month_replays_the_earlier_dashboard():
    expected = load(SB7, "8f_expected_counts.synthetic.json")["as_of_2026-11-30"]
    assert tally(fixture_ledger(), "2026-11")["overall"] == expected
    assert run_yield(fixture_ledger(), as_of="2026-11")["output"]["counts"]["overall"] == expected


def test_a_correction_supersedes_the_entry_it_names_and_the_earlier_view_still_shows_the_old_one():
    ledger = Ledger(CLOSED)
    ledger.register_case("cr_a1", "a", "c1")
    ledger.add_entry(entry("en_1", "cr_a1", "2026-01", "UNSOLVED"))
    ledger.add_entry(entry("en_2", "cr_a1", "2026-03", "SOLVED", "r2", supersedes="en_1"))
    assert tally(ledger)["overall"]["solved"] == 1 and tally(ledger)["overall"]["unsolved"] == 0
    assert tally(ledger, "2026-02")["overall"]["unsolved"] == 1 and tally(ledger, "2026-02")["overall"]["solved"] == 0
    assert tally(ledger)["route_solved"] == {"r2": 1}


def test_current_entries_picks_the_latest_standing_entry_without_a_link():
    entries = [entry("en_1", "cr_a1", "2026-01", "UNSOLVED"), entry("en_2", "cr_a1", "2026-02", "IN_PROGRESS"), entry("en_3", "cr_a2", "2026-05", "SOLVED")]
    assert {ref: e["entry_id"] for ref, e in current_entries(entries).items()} == {"cr_a1": "en_2", "cr_a2": "en_3"}
    assert {ref: e["entry_id"] for ref, e in current_entries(entries, "2026-01").items()} == {"cr_a1": "en_1"}


# ---- F6: a purge removes the registry row, not the count of a solved case
def test_f6_after_a_purge_a_solved_case_still_counts_and_a_not_reported_case_disappears():
    ledger = fixture_ledger()
    ledger.purge_case("cr_01")  # solved
    ledger.purge_case("cr_10")  # not reported
    overall = tally(ledger)["overall"]
    assert overall["solved"] == 5 and overall["not_reported"] == 4
    ledger.purge_case("cr_does_not_exist")  # a second purge is harmless


# ---- F7: the bounds, the label and the stalled stage
def test_f7_bounds_label_and_stalled_stage_agree_with_the_fixture():
    out = run_yield(fixture_ledger())["output"]
    want = load(SB7, "8f_output.synthetic.json")
    assert out["bounds"] == want["bounds"] == {"solved_over_all": 0.25, "solved_over_reported": 0.4167}
    assert out["label"] == want["label"] == LABEL == "Counts entered by researchers. Not a performance estimate."
    assert out["counts"] == want["counts"] and out["stalled_at"] == want["stalled_at"] and out["status"] == "ANSWERED"
    assert out["csv"]["suppressed_cells"] == want["csv"]["suppressed_cells"] and verify_hash(out)


def test_bounds_by_hand_and_with_empty_denominators():
    assert bounds({"solved": 5, "unsolved": 6, "in_progress": 3, "other_final": 1, "not_reported": 5}) == {
        "solved_over_all": 0.25,
        "solved_over_reported": 0.4167,
    }
    assert bounds({"solved": 0, "unsolved": 0, "in_progress": 2, "other_final": 0, "not_reported": 1}) == {"solved_over_all": 0.0, "solved_over_reported": None}
    assert bounds({"solved": 0, "unsolved": 0, "in_progress": 0, "other_final": 0, "not_reported": 0}) == {
        "solved_over_all": None,
        "solved_over_reported": None,
    }


def test_a_ledger_with_no_outcome_in_view_abstains_instead_of_reporting_zero_solved():
    ledger = Ledger(CLOSED)
    ledger.register_case("cr_a1", "a", "c1")
    out = run_yield(ledger)["output"]
    assert out["status"] == "ABSTAINED" and out["abstention"]["reason"] == "outcome_not_reported" and out["bounds"]["solved_over_all"] == 0.0
    assert tally(fixture_ledger(), "2026-01")["overall"]["not_reported"] == 20
    assert run_yield(fixture_ledger(), as_of="2026-01")["output"]["status"] == "ABSTAINED"


# ---- the closed schema, validation and the file round trip
def test_registry_validation():
    ledger = Ledger(CLOSED)
    for ref in ("case_1", "cr_", "cr_ x", "cr_" + "a" * 40, None):
        with pytest.raises(RoutingError):
            ledger.register_case(ref, "a", "c1")
    with pytest.raises(RoutingError):
        ledger.register_case("cr_ok1", "not_in_list", "c1")
    with pytest.raises(RoutingError):
        ledger.register_case("cr_ok1", "a", "not_in_list")
    ledger.register_case("cr_ok1", "a", "c1")
    with pytest.raises(RoutingError):
        ledger.register_case("cr_ok1", "a", "c1")
    for lists in ({}, {"case_type": ["a"]}, {"case_type": ["a"], "client_label": ["c"], "route": []}):
        with pytest.raises(RoutingError):
            Ledger(lists)


def test_entry_validation_rejects_free_text_unknown_fields_and_dangling_links():
    ledger = Ledger(CLOSED)
    ledger.register_case("cr_a1", "a", "c1")
    good = entry("en_1", "cr_a1", "2026-01", "SOLVED", "r1")
    for bad in (
        dict(good, note="free text is not a field"),
        dict(good, entry_id="x1"),
        dict(good, case_ref="a1"),
        dict(good, month="2026-13"),
        dict(good, month="2026-1"),
        dict(good, outcome="FINISHED"),
        dict(good, gene_status="PROVEN"),
        dict(good, route="elsewhere"),
        dict(good, snapshot={"case_type": "zzz", "client_label": "c1"}),
        dict(good, snapshot=None),
        dict(good, supersedes="en_9"),
    ):
        with pytest.raises(RoutingError):
            ledger.add_entry(bad)
    ledger.add_entry(dict(good, gene_status="CANDIDATE"))
    with pytest.raises(RoutingError):
        ledger.add_entry(good)  # the id is already used
    ledger.register_case("cr_a2", "a", "c1")
    with pytest.raises(RoutingError):
        ledger.add_entry(entry("en_2", "cr_a2", "2026-02", "SOLVED", supersedes="en_1"))  # the link must stay inside one case


def test_the_file_round_trip_is_exact_and_local(tmp_path):
    ledger = fixture_ledger()
    path = tmp_path / "ledger.jsonl"
    ledger.save(path)
    again = Ledger.load(path)
    assert again.dumps() == ledger.dumps() and tally(again) == tally(ledger)
    assert path.read_text(encoding="utf-8").count("\n") == len(ledger.registry) + len(ledger.entries) + 1
    with pytest.raises(RoutingError):
        Ledger.loads("")
    with pytest.raises(RoutingError):
        Ledger.loads('{"closed_lists": ' + str(CLOSED).replace("'", '"') + '}\n{"surprise": 1}\n')


def test_the_output_seals_with_the_package_hash_and_has_no_case_reference():
    out = run_yield(fixture_ledger())["output"]
    assert verify_hash(out) and "cr_" not in str(out)
    body = strip_label(load(SB7, "8f_output.synthetic.json"))
    assert set(body) <= set(out) | {"output_hash"}


def test_render_csv_counts_suppressed_cells_from_the_counts_it_is_given():
    counts = tally(fixture_ledger())
    text, suppressed = render_csv(counts, fixture_ledger().closed_lists)
    assert suppressed == 22 and text.count("\n") == 10
