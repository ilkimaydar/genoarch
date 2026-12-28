"""The owner decisions D-SF1-1 to D-SF1-8 as named constants: each holds the spec's recommended default, says who reads it, and a changed value is a
visible change to the profile or to decisions.py, never a literal hidden in a rule."""

from __future__ import annotations

from pathlib import Path

import genoarch_gov as gov
import pytest
from genoarch_gov import decisions

from ._helpers import NOW, TEST_KEY_PLACEHOLDER, load_example, mutate, with_duo

LIBRARY = Path(__file__).resolve().parent.parent / "genoarch_gov"
BY_ID = {item.decision_id: item for item in gov.ALL_DECISIONS}


def test_there_are_eight_decisions_numbered_in_order():
    assert [item.decision_id for item in gov.ALL_DECISIONS] == ["D-SF1-%d" % n for n in range(1, 9)]
    assert (gov.D_SF1_1, gov.D_SF1_2, gov.D_SF1_3, gov.D_SF1_4, gov.D_SF1_5, gov.D_SF1_6, gov.D_SF1_7, gov.D_SF1_8) == gov.ALL_DECISIONS


@pytest.mark.parametrize("decision_id", sorted(BY_ID))
def test_each_decision_is_undecided_has_options_and_names_its_recommended_option_and_its_reader(decision_id):
    item = BY_ID[decision_id]
    assert item.status == decisions.STATUS_NOT_DECIDED == "RECOMMENDED_DEFAULT_OWNER_HAS_NOT_DECIDED"
    assert len(item.options) >= 3 and item.recommended in item.option_keys() and item.topic and item.consumer
    assert len(set(item.option_keys())) == len(item.options)


@pytest.mark.parametrize(
    "decision_id,recommended",
    [
        ("D-SF1-1", "a"),
        ("D-SF1-2", "a"),
        ("D-SF1-3", "never"),
        ("D-SF1-4", "c0_c1"),
        ("D-SF1-5", "researcher_alone"),
        ("D-SF1-6", "refuse"),
        ("D-SF1-7", "us_only"),
        ("D-SF1-8", "cc_by_after_review"),
    ],
)
def test_the_recommended_option_is_the_one_the_spec_recommends(decision_id, recommended):
    assert BY_ID[decision_id].recommended == recommended


def test_the_values_are_the_recommended_defaults():
    assert gov.D_SF1_1.value == decisions.OperatorStatus("non_commercial_org", False)
    assert gov.D_SF1_2.value == "a" and gov.D_SF1_3.value == "never_until_protocol_approved" and gov.D_SF1_4.value == frozenset({"C0", "C1"})
    assert gov.D_SF1_5.value == "researcher_interactive_session" and gov.D_SF1_6.value == "refuse_hosted_local_only_no_hosted_generative_models"
    assert gov.D_SF1_7.value == frozenset({"US"}) and gov.D_SF1_8.value == "cc_by_4_0_after_review"


def test_the_deployment_profile_reads_the_constants_for_its_defaults():
    profile = gov.DeploymentProfile()
    assert profile.server_side_classes == gov.D_SF1_4.value and profile.retention_model == gov.D_SF1_2.value
    assert profile.operator_submission_use == gov.D_SF1_3.value
    default = gov.default_operator_profile("usr_synth00001", "2026-12-01T09:00:00Z")
    assert (default.operator_profile, default.charged) == tuple(gov.D_SF1_1.value)


def test_the_decisions_the_gate_does_not_read_say_so_in_their_consumer_text():
    for decision_id in ("D-SF1-5", "D-SF1-7", "D-SF1-8"):
        assert BY_ID[decision_id].consumer.startswith("none in this package")
    for decision_id in ("D-SF1-1", "D-SF1-2", "D-SF1-3", "D-SF1-4", "D-SF1-6"):
        assert not BY_ID[decision_id].consumer.startswith("none")


def test_the_table_has_one_plain_row_per_decision_and_serialises_to_json():
    import json

    rows = gov.decision_table()
    assert [row["decision_id"] for row in rows] == [item.decision_id for item in gov.ALL_DECISIONS]
    assert json.loads(json.dumps(rows)) == rows
    assert rows[3]["value"] == ["C0", "C1"] and rows[0]["value"] == {"operator_profile": "non_commercial_org", "charged": False}
    assert {row["status"] for row in rows} == {"RECOMMENDED_DEFAULT_OWNER_HAS_NOT_DECIDED"}
    assert gov.decision_table() == rows


def test_the_literal_default_values_appear_in_decisions_py_and_nowhere_else_in_the_library():
    for literal in ("never_until_protocol_approved", "researcher_interactive_session", "cc_by_4_0_after_review", "refuse_hosted_local_only"):
        owners = sorted(p.name for p in LIBRARY.glob("*.py") if literal in p.read_text(encoding="utf-8"))
        assert owners == ["decisions.py"], (literal, owners)


# ---- what the gate does with them ----------------------------------------------------------------------------------------------------------


def test_d_sf1_2_option_c_is_not_implemented_and_is_refused_instead_of_being_read_as_a():
    assert decisions.RETENTION_MODELS_IMPLEMENTED == ("a", "b")
    with pytest.raises(gov.ProfileError):
        gov.DeploymentProfile(retention_model="c")
    assert gov.check(load_example("cgr_c1_deidentified"), "persistence", {"where": "server"}, {"retention_model": "c"}, now=NOW).code is not None


def test_d_sf1_2_option_b_caps_server_retention_at_thirty_days():
    rec = load_example("cgr_c0_public_case")  # retention R2, more than 30 days
    assert rec["retention"]["purge_after_days"] > 30
    under_a, under_b = gov.PUBLIC_PROFILE.with_changes(retention_model="a"), gov.PUBLIC_PROFILE.with_changes(retention_model="b")
    assert gov.check(rec, "persistence", {"where": "server", "ttl_days": 31}, under_a, now=NOW).allowed
    over = gov.check(rec, "persistence", {"where": "server", "ttl_days": 31}, under_b, now=NOW)
    assert over.denied and over.code.value == "GOV_RETENTION"
    within = gov.check(rec, "persistence", {"where": "server", "ttl_days": 30}, under_b, now=NOW)
    assert within.allowed and "purge_after_days=30" in within.conditions


@pytest.mark.parametrize(
    "value,allowed", [("never_until_protocol_approved", True), ("per_case_opt_in", True), ("never", False), ("aggregate_counts_only", False)]
)
def test_d_sf1_3_decides_whether_method_development_may_use_a_non_public_case(value, allowed):
    rec = mutate(
        load_example("cgr_c1_institution_hosted"), lambda x: x["platform_uses"].update(method_development=True, operator_protocol_ref="SYNTH-PROTO-0001")
    )
    profile = gov.INSTITUTION_PROFILE.with_changes(operator_submission_use=value)
    decision = gov.check(rec, "purpose", {"purpose": "method_development"}, profile, now=NOW)
    assert decision.allowed == allowed and (allowed or decision.code.value == "GOV_USE_NOT_PERMITTED")


@pytest.mark.parametrize(
    "classes,egress_ok",
    [(frozenset({"C0"}), False), (frozenset({"C0", "C1"}), True), (frozenset({"C0", "C1", "C2", "C3"}), True), (frozenset(), False)],
)
def test_d_sf1_4_decides_which_classes_may_leave_the_device(classes, egress_ok):
    rec = load_example("cgr_c1_institution_hosted")
    profile = gov.INSTITUTION_PROFILE.with_changes(server_side_classes=classes)
    decision = gov.check(rec, "egress", {"level": "E2", "processor": "platform_worker"}, profile, now=NOW)
    assert decision.allowed == egress_ok and (egress_ok or decision.code.value == "GOV_DEPLOYMENT_OFF")


def test_d_sf1_4_also_limits_server_persistence_and_hosted_models():
    rec = load_example("cgr_c1_institution_hosted")
    narrow = gov.INSTITUTION_PROFILE.with_changes(server_side_classes=frozenset({"C0"}))
    persist = gov.check(rec, "persistence", {"where": "server"}, narrow, now=NOW)
    assert persist.denied and persist.code.value == "GOV_RETENTION"
    model = gov.check(rec, "model_call", {"kind": "platform_hosted"}, narrow, now=NOW)
    assert model.denied and model.code.value == "GOV_DEPLOYMENT_OFF"
    assert gov.check(rec, "model_call", {"kind": "platform_hosted"}, gov.INSTITUTION_PROFILE, now=NOW).allowed


def test_d_sf1_6_controlled_access_stays_local_with_a_local_generative_model_only():
    rec = load_example("cgr_controlled_access")
    assert gov.check(rec, "egress", {"level": "E0"}, gov.INSTITUTION_PROFILE, now=NOW).allowed
    for level in ("E1", "E2", "E3"):
        assert gov.check(rec, "egress", {"level": level, "processor": "gnomad"}, gov.INSTITUTION_PROFILE, now=NOW).denied
    for kind in ("platform_hosted", "third_party_hosted"):
        assert gov.check(rec, "model_call", {"kind": kind}, gov.INSTITUTION_PROFILE, now=NOW).denied
    assert gov.check(rec, "export", {"sharing_level": 1}, gov.INSTITUTION_PROFILE, now=NOW).code.value == "GOV_CONTROLLED_ACCESS"


@pytest.mark.parametrize("commercial,charged,denied", [(False, False, False), (True, False, True), (False, True, True), (True, True, True)])
def test_d_sf1_1_operator_status_reaches_the_gate_through_the_verified_profile(commercial, charged, denied):
    rec = with_duo(load_example("cgr_c1_deidentified"), "DUO:0000004", "DUO:0000046")  # NRES with non-commercial use only
    operator = gov.OperatorProfile(
        operator_profile="commercial" if commercial else "non_commercial_org",
        charged=charged,
        profile_version=1,
        signed_by="usr_synth00001",
        signed_at="2026-12-01T09:00:00Z",
    )
    verified = gov.load_verified_operator(gov.sign_operator_profile(operator, TEST_KEY_PLACEHOLDER), TEST_KEY_PLACEHOLDER)
    profile = gov.PUBLIC_PROFILE.with_changes(operator=verified)
    decision = gov.check(rec, "purpose", {"purpose": "research"}, profile, now=NOW)
    assert decision.denied == denied and (not denied or decision.code.value == "GOV_DUO_NONCOMMERCIAL")
