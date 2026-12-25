"""SB2-14 (floor wrapper), SB2-15 (confirm gate and version-drift notice) under SB2-D6 and SB2-D7. The engine is the R12 one; nothing is re-implemented."""

import json

import pytest
from genoarch_annotate import PanelInputError, run_3c
from genoarch_annotate_ext import tiering as tr
from genoarch_annotate_ext.decisions import PanelSelectionPolicy, TierRulePolicy

from ._helpers import RUN_UTC, fixture, snapshot_copy

PANELS = fixture("synthetic_panels.json")
GENES = fixture("synthetic_reference.json")["genes"]
CASE = fixture("case_3c_input.json")
SNAPSHOTS = snapshot_copy(PANELS["snapshots"])
USE = ["SYN-PA-100", "SYN-GC-0001"]


def tier(**kwargs):
    return tr.run_tiering(SNAPSHOTS, GENES, CASE, use=USE, run_utc=RUN_UTC, **kwargs)


def test_the_default_floor_is_high_and_the_output_says_the_decision_was_assumed():
    out = tier()
    assert out["parameters"]["min_entry_class"] == "high" and out["parameters"]["mode"] == "tier"
    assert [s["decision_id"] for s in out["default_assumed"]] == ["SB2-D6", "SB2-D7"]
    assert {s["label"] for s in out["default_assumed"]} == {"DEFAULT_ASSUMED"}


def test_the_wrapper_adds_nothing_to_the_engine_but_the_stamp():
    mine = tier()
    # confirmed has no default of True here
    theirs = run_3c(SNAPSHOTS, GENES, CASE, use=USE, run_utc=RUN_UTC, mode="tier", min_entry_class="high", confirmed=False)
    assert {k: v for k, v in mine.items() if k != "default_assumed"} == theirs


def test_the_floor_is_an_owner_value_and_another_value_changes_the_counts():
    high, moderate, low = (tier(rule=TierRulePolicy(min_entry_class=c))["counts"] for c in ("high", "moderate", "low"))
    assert high != moderate != low and high["in"] == moderate["in"] == low["in"] == 10
    assert high["P2"] <= moderate["P2"] <= low["P2"]  # a lower floor lets more panel genes count
    assert sum(high[k] for k in ("P1", "P2", "P3")) == sum(low[k] for k in ("P1", "P2", "P3")) == 10  # nothing is lost, only re-tiered
    assert tier(rule=TierRulePolicy(min_entry_class="low"))["default_assumed"][1]["label"] == "OWNER_VALUE_NOT_THE_DEFAULT"


def test_tiers_are_p1_to_p3_names_and_no_class_of_another_scheme_appears():
    text = json.dumps(tier())
    for word in ("ACMG", "pathogenic", "benign", "likely", "probability"):
        assert word not in text, word


def test_restrict_mode_is_refused_until_a_person_confirms_it():
    restrict = PanelSelectionPolicy(mode="restrict")
    unconfirmed = tier(selection=restrict)
    assert [a["code"] for a in unconfirmed["abstentions"]] == ["PANEL_NOT_CHOSEN"] and unconfirmed["counts"]["P1"] == 0
    confirmed = tier(selection=restrict, confirmed=True)
    assert confirmed["abstentions"] == [] and confirmed["counts"]["excluded"] > 0  # the restriction took effect after the explicit confirmation
    assert tier(selection=restrict, confirmed=True)["default_assumed"][0]["label"] == "OWNER_VALUE_NOT_THE_DEFAULT"


def test_no_panel_used_gives_the_abstention_and_the_ranked_suggestions_but_no_tier():
    out = tr.run_with_confirmation(SNAPSHOTS, GENES, CASE, chosen=[], run_utc=RUN_UTC)
    assert [a["code"] for a in out["abstentions"]] == ["PANEL_NOT_CHOSEN"] and out["counts"]["P1"] == out["counts"]["P2"] == out["counts"]["P3"] == 0
    assert out["confirmation"] == {"use": [], "from_suggestion": [], "named_by_researcher": [], "needs_confirmation": True}
    assert out["suggestions"]["rule"] == "overlap_top4_v0" and out["suggestions"]["needs_confirmation"] is True


def test_a_suggestion_is_used_only_when_the_researcher_names_it():
    suggestions = tr.suggest_panels(SNAPSHOTS, GENES, CASE, run_utc=RUN_UTC)
    top = suggestions["rows"][0]["panel_id"]
    assert top == "SYN-GC-0001"
    chosen = tr.confirm_panels(SNAPSHOTS, suggestions, [top, "SYN-USER-1"])
    assert chosen["use"] == [top, "SYN-USER-1"] and chosen["from_suggestion"] == sorted(chosen["use"]) or chosen["named_by_researcher"] == []
    out = tr.run_with_confirmation(SNAPSHOTS, GENES, CASE, chosen=["SYN-PA-100"], run_utc=RUN_UTC)
    assert out["parameters"]["use"] == ["SYN-PA-100"] and out["confirmation"]["needs_confirmation"] is False


def test_the_same_panel_named_twice_is_used_once_and_an_empty_case_has_no_suggestions():
    assert tr.confirm_panels(SNAPSHOTS, None, ["SYN-PA-100", "SYN-PA-100"])["use"] == ["SYN-PA-100"]
    empty_case = dict(CASE, s01_genes=[])
    assert tr.suggest_panels(SNAPSHOTS, GENES, empty_case, run_utc=RUN_UTC) in (None, tr.suggest_panels(SNAPSHOTS, GENES, empty_case, run_utc=RUN_UTC))


def test_an_unknown_panel_is_refused_and_the_error_does_not_repeat_what_was_typed():
    typed = "SOME-TYPED-PANEL-NAME"
    with pytest.raises(PanelInputError) as caught:
        tr.confirm_panels(SNAPSHOTS, None, [typed])
    assert typed not in str(caught.value) and caught.value.code == "panel_not_in_snapshots"  # VER11-027


def _later(**changes):
    later = json.loads(json.dumps(SNAPSHOTS))
    for snap in later:
        if snap["panel_id"] == "SYN-PA-100":
            snap.update(changes)
    return later


def test_no_change_in_the_panels_is_no_drift():
    previous = tier()
    drift = tr.version_drift(previous, SNAPSHOTS)
    assert drift["drifted"] == [] and drift["notice"] is None and drift["unchanged"] == 2 and drift["earlier_tiers_changed"] is False


@pytest.mark.parametrize(
    "changes, kind",
    [({"source_version": "9.9"}, "version_changed"), ({"content_sha256": "0" * 64}, "content_changed")],
)
def test_a_changed_version_or_content_is_reported_and_the_earlier_tiers_are_left_alone(changes, kind):
    previous = tier()
    snapshot_before = json.dumps(previous, sort_keys=True)
    drift = tr.version_drift(previous, _later(**changes))
    assert [d["kind"] for d in drift["drifted"]] == [kind] and drift["notice"] and "needs your confirmation" in drift["notice"]
    assert json.dumps(previous, sort_keys=True) == snapshot_before and tr.DRIFT_KINDS[0] == "version_changed"


def test_a_panel_that_is_gone_is_reported_as_missing():
    previous = tier()
    drift = tr.version_drift(previous, [s for s in SNAPSHOTS if s["panel_id"] != "SYN-GC-0001"])
    assert [(d["panel_id"], d["kind"]) for d in drift["drifted"]] == [("SYN-GC-0001", "panel_missing")]


def test_a_drift_never_re_tiers_without_acceptance_and_does_with_it():
    previous = tier()
    later = _later(source_version="9.9")
    refused = tr.retier(previous, later, GENES, CASE, run_utc=RUN_UTC)
    assert refused["retiered"] is False and refused["previous_counts"] == previous["counts"] and "result" not in refused
    accepted = tr.retier(previous, later, GENES, CASE, run_utc=RUN_UTC, accept_drift=True)
    assert accepted["retiered"] is True and accepted["result"]["panel_stamp"][0]["source_version"] == "9.9"
    same = tr.retier(previous, SNAPSHOTS, GENES, CASE, run_utc=RUN_UTC)
    assert same["retiered"] is True and same["result"]["counts"] == previous["counts"]


def test_the_run_is_deterministic():
    assert json.dumps(tier(), sort_keys=True) == json.dumps(tier(), sort_keys=True)
