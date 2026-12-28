"""F1c: the event-by-artefact matrix has no empty cell, and CI catches a missing handler (acceptance F1C-5.06, F1C-5.07)."""

from __future__ import annotations

import copy

import pytest
from genoarch_entry import ARTEFACT_KINDS, EVENT_KINDS, MATRIX, Artefact, matrix_for, matrix_gaps
from genoarch_entry.consent import matrix_row_counts
from genoarch_entry.matrix import ACTIONS, NEW_STATE, SCOPE_NAMES, SCOPE_RULES


def test_every_event_kind_has_an_action_for_every_artefact_kind():
    assert matrix_gaps() == []
    assert len(EVENT_KINDS) == 5 and len(ARTEFACT_KINDS) == 8
    for kind in EVENT_KINDS:
        assert set(matrix_for(kind, ["sharing"] if kind == "scope_changed" else [])) == set(ARTEFACT_KINDS)


def test_ci_catches_a_missing_handler():
    short = {k: dict(v) for k, v in MATRIX.items()}
    del short["withdrawn"]["signoff"]
    assert matrix_gaps(short) == [("withdrawn", "signoff")]


def test_a_cell_with_an_action_outside_the_closed_list_counts_as_a_gap():
    odd = {k: dict(v) for k, v in MATRIX.items()}
    odd["expired"]["grant"] = "deleted"
    assert matrix_gaps(odd) == [("expired", "grant")]
    assert matrix_gaps({}) == [(e, a) for e in EVENT_KINDS for a in ARTEFACT_KINDS]


def test_a_scope_rule_that_names_an_unknown_artefact_kind_is_a_gap(monkeypatch):
    bad = copy.deepcopy({k: dict(v) for k, v in SCOPE_RULES.items()})
    bad["sharing"]["export_unsent"] = "blocked"
    monkeypatch.setattr("genoarch_entry.matrix.SCOPE_RULES", bad)
    assert ("scope_changed", "export_unsent") in matrix_gaps()


def test_every_scope_name_has_a_rule_even_when_the_rule_is_to_act_on_nothing():
    assert set(SCOPE_RULES) == set(SCOPE_NAMES)
    assert SCOPE_RULES["ancestry_stratification"] == {} and SCOPE_RULES["method_development"] == {} and SCOPE_RULES["drug_development_research"] == {}


def test_the_scope_rows_follow_the_scope_removed():
    assert {k: v for k, v in matrix_for("scope_changed", ["reanalysis_watch"]).items() if v != "none"} == {"watch": "stopped"}
    assert {k: v for k, v in matrix_for("scope_changed", ["sharing"]).items() if v != "none"} == {"export_prepared": "blocked", "export_sent": "marked"}
    both = {k: v for k, v in matrix_for("scope_changed", ["sharing", "reanalysis_watch"]).items() if v != "none"}
    assert both == {"watch": "stopped", "export_prepared": "blocked", "export_sent": "marked"}
    assert all(v == "none" for v in matrix_for("scope_changed", []).values())


def test_a_sent_export_is_marked_never_purged_in_every_row():
    assert all(MATRIX[kind]["export_sent"] in ("marked", "none") for kind in EVENT_KINDS)
    assert "user_says_withdrawn" not in NEW_STATE.values()


def test_how_many_artefact_kinds_each_event_acts_on():
    assert matrix_row_counts() == {"withdrawn": 8, "scope_changed": 0, "recontact_changed": 0, "expired": 3, "relative_withdrawn": 1}


def test_an_unknown_event_kind_gives_an_empty_row_so_every_cell_reads_as_a_gap():
    assert matrix_for("deceased") == {}


def test_every_action_has_a_resulting_state_except_none_and_marked_keeps_the_researchers_state():
    assert set(ACTIONS) - set(NEW_STATE) == {"none"}


@pytest.mark.parametrize(
    "raw",
    [
        {"id": "a b", "kind": "grant", "state": "live"},
        {"id": "a", "kind": "", "state": "live"},
        {"id": "a", "kind": "grant", "state": "x" * 65},
        {"id": "a", "kind": "grant", "state": "live", "flags": ["see all"]},
        {"id": "a", "kind": "grant", "state": "live", "relative_ref": "m 3"},
    ],
)
def test_an_artefact_with_a_value_that_is_not_a_short_token_is_refused(raw):
    with pytest.raises(ValueError):
        Artefact(raw)


def test_an_artefact_round_trips_through_its_dictionary_form():
    raw = {
        "id": "art_1",
        "kind": "grant",
        "state": "live",
        "flags": ["see", "run"],
        "relative_ref": "m3",
        "consent_void": True,
        "purge_due": "2026-12-30T12:00:00Z",
    }
    assert Artefact(raw).to_dict() == {**raw, "consent_void": True}
    assert Artefact(raw).copy().to_dict() == Artefact(raw).to_dict()
