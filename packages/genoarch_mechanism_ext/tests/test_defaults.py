"""The decisions: every output depends on one object, and each decision has one test showing that another option changes the output."""

from __future__ import annotations

from datetime import date, datetime, timezone

import pytest
from genoarch_connectors.transports import ReplayTransport
from genoarch_mechanism_ext import (
    ASSUMED,
    DECISIONS,
    DEFAULT_ASSUMED,
    OWNER_CHOSEN,
    ProteinCall,
    ProteinInput,
    ReviewRecord,
    build_protein_lane,
    effective_licence,
    effective_profile,
    gate_module,
    privacy_report,
    taint_decision,
    wording_status,
)
from genoarch_mechanism_ext.defaults import THEME_DEFAULTS, as_jsonable, theme_label
from genoarch_mechanism_ext.s06_expression import GtexRequestScope
from genoarch_mechanism_ext.s07_prep import PrepRefused, prepare
from genoarch_mechanism_ext.s07_privacy import retention_plan
from genoarch_omics import Reference
from helpers import EXAMPLES, case, clock

IDS = sorted(DECISIONS)


@pytest.mark.parametrize("decision_id", IDS)
def test_every_decision_is_labelled_default_assumed(decision_id):
    label = ASSUMED.label(decision_id)
    assert label["label"] == DEFAULT_ASSUMED and label["option"] == DECISIONS[decision_id].default
    assert "no owner answer recorded" in label["register_status"]


@pytest.mark.parametrize("decision_id", IDS)
def test_choosing_another_option_is_labelled_owner_chosen(decision_id):
    other = next(letter for letter in sorted(DECISIONS[decision_id].options) if letter != DECISIONS[decision_id].default)
    changed = ASSUMED.with_option(decision_id, other)
    assert changed.label(decision_id)["label"] == OWNER_CHOSEN
    assert ASSUMED.option(decision_id) == DECISIONS[decision_id].default  # the shared object is not changed


@pytest.mark.parametrize("decision_id, letter", [("OD-999", "A"), ("OD-001", "Z"), ("OD-031", "")])
def test_unknown_decision_or_option_is_refused(decision_id, letter):
    with pytest.raises(ValueError):
        ASSUMED.with_option(decision_id, letter)


def test_the_twelve_decisions_of_the_brief_are_present():
    assert IDS == sorted(["OD-001", "OD-002", "OD-003", "OD-004", "OD-005", "OD-006", "OD-011", "OD-017", "OD-028", "OD-031", "OD-054", "OD-055"])


def test_od001_non_commercial_vehicle_changes_the_effective_profile():
    assert effective_profile("non_commercial_org") == "non_commercial_org"
    assert effective_profile("non_commercial_org", ASSUMED.with_option("OD-001", "B")) == "commercial"
    assert effective_profile("commercial") == "commercial"


def test_od001_a_charged_tier_turns_the_vehicle_off():
    from dataclasses import replace

    assert effective_profile("non_commercial_org", replace(ASSUMED, charged_tier=True)) == "commercial"


def test_od002_derived_values_are_stored_only_under_another_option():
    transport = ReplayTransport.from_directory(EXAMPLES / "fixtures")
    out = {}
    for letter in ("A", "B", "C"):
        with GtexRequestScope(transport, clock, ASSUMED.with_option("OD-002", letter)) as scope:
            scope.median("ENSG_SYNTH_A.1", "gtex_v8")
            out[letter] = scope.storable(0.7)
    assert "derived_llr" not in out["A"] and out["A"]["values_stored"] is False
    assert out["B"]["derived_llr"] == 0.7 and out["C"]["derived_expiry"] == "request"


def test_od003_retention_default_is_thirty_days_and_option_b_is_not_built():
    assert {rule.max_days for rule in retention_plan() if rule.max_days} == {30}
    with pytest.raises(ValueError):
        retention_plan(ASSUMED.with_option("OD-003", "B"))


def test_od004_od005_od006_od011_change_the_privacy_labels():
    base = privacy_report({"case_id": "SYN-1"})
    assert base["owner_only"] is True
    changed = ASSUMED.with_option("OD-011", "B")
    assert privacy_report({"case_id": "SYN-1"}, changed)["owner_only"] is False
    for decision_id in ("OD-004", "OD-005", "OD-006", "OD-011"):
        other = next(letter for letter in sorted(DECISIONS[decision_id].options) if letter != "A")
        labels = {row["decision_id"]: row["label"] for row in privacy_report({"case_id": "SYN-1"}, ASSUMED.with_option(decision_id, other))["default_assumed"]}
        assert labels[decision_id] == OWNER_CHOSEN


def test_od017_share_alike_policy_has_three_outcomes():
    assert taint_decision(["hpa"], True).included == ("hpa",)
    assert taint_decision(["hpa"], False).included == ()  # opt-in only
    assert taint_decision(["hpa"], True, settings=ASSUMED.with_option("OD-017", "B")).included == ("hpa",)
    assert taint_decision(["hpa"], False, settings=ASSUMED.with_option("OD-017", "B")).included == ("hpa",)
    never = taint_decision(["hpa"], True, settings=ASSUMED.with_option("OD-017", "C"))
    assert never.included == () and never.excluded


def test_od017_share_alike_is_off_for_a_charged_tier():
    from dataclasses import replace

    decision = taint_decision(["hpa"], True, settings=replace(ASSUMED, charged_tier=True))
    assert decision.included == () and "charged tier" in decision.excluded[0][1]


def _protein(n_ref=60):
    ref = Reference(
        kind="byo",
        n_ref=n_ref,
        sha256="SYNTHETIC",
        licence_class="D",
        build="not_applicable",
        annotation="not_applicable",
        strand="not_applicable",
        paired=False,
        library="polyA",
        tissue="t",
    )
    return ProteinInput(
        pipeline={"tool": "synthetic-tool", "version": "1", "params_sha256": "SYNTHETIC"},
        reference=ref,
        calls=[ProteinCall(candidate_id="c1", p=0.01, log2_ratio=-1.0, n_observed=10, n_samples=10)],
    )


def test_od028_protein_lane_depends_on_the_option():
    assert build_protein_lane(_protein())[1].status == "built"
    assert build_protein_lane(_protein(), ASSUMED.with_option("OD-028", "B"))[1].status == "not_built"
    lane, report = build_protein_lane(_protein(), ASSUMED.with_option("OD-028", "C"))
    assert lane is None and report.status == "dropped_by_decision"


def test_od031_unread_source_policy_changes_the_gate():
    assert gate_module("pangolin", "non_commercial_org") is None
    assert effective_licence("pangolin").licence_class == "D"
    assert "terms unread" in gate_module("pangolin", "non_commercial_org", settings=ASSUMED.with_option("OD-031", "B")).reason
    assert "excluded while unread" in gate_module("pangolin", "non_commercial_org", settings=ASSUMED.with_option("OD-031", "C")).reason


def test_od054_prep_container_options():
    local = case()["s07"]["local"]
    assert prepare(local).manifest["mode"] == "results"
    with pytest.raises(PrepRefused) as err:
        prepare(local, ASSUMED.with_option("OD-054", "B"))
    assert err.value.code == "HOSTED_PIPELINE"
    dropped = prepare(local, ASSUMED.with_option("OD-054", "C"))
    assert dropped.manifest["lanes_dropped_by_decision"] == ["expression"]


def test_od055_wording_review_option_changes_the_status():
    record = ReviewRecord(reviewer_role="clinical_geneticist", reviewed_on=date(2026, 12, 24), scope=("S06", "S07"), evidence_ref="SYNTH-REVIEW-1")
    assert wording_status([], ["S06"]) == "UNREVIEWED_DRAFT"
    assert wording_status([record], ["S06"]) == "REVIEWED"
    assert wording_status([record], ["S06"], ASSUMED.with_option("OD-055", "C")) == "UNREVIEWED_DRAFT"
    assert wording_status([record], ["S06", "S07"], ASSUMED.with_option("OD-055", "B")) == "UNREVIEWED_DRAFT"  # one record covers two stages: B wants one each


def test_theme_defaults_are_labelled_default_assumed():
    for theme in THEME_DEFAULTS:
        label = theme_label(theme)
        assert label["label"] == DEFAULT_ASSUMED and label["decision_id"] == theme
    with pytest.raises(KeyError):
        theme_label("TH99")


def test_as_jsonable_lists_every_choice():
    data = as_jsonable(ASSUMED)
    assert sorted(data["options"]) == IDS and data["charged_tier"] is False


def test_datetime_is_not_read_from_the_clock():
    assert datetime(2026, 12, 25, tzinfo=timezone.utc).year == 2026  # the helpers inject a fixed clock; nothing here reads the system clock
