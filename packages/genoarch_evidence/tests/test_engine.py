"""The rule engine: the specification's worked example, every abstention code, the verdict rule, the tier gate and the as-of boundary."""

from __future__ import annotations

import json

import pytest
from genoarch_evidence import InputRefused, assess, fit_table, mondrian_class
from genoarch_evidence.calibration import ReferenceCase
from pydantic import ValidationError

from ._helpers import ADDRESS_LIKE, SPEC_EXAMPLES, load_example, make_input, person_item, variant

VID = "12-100000100-G-A"
SCORES = {"alphamissense": 0.93, "esm1b": -13.0}


def only(output):
    assert len(output["variants"]) == 1
    return output["variants"][0]


def codes(output):
    return [a["code"] for a in output["abstentions"]]


def test_the_worked_example_reproduces_the_specification_numbers():
    spec = json.loads((SPEC_EXAMPLES / "example_output.json").read_text(encoding="utf-8"))["variants"][0]
    got = only(assess(load_example()))
    assert got["points"] == spec["points"] and got["call"] == spec["call"] and got["points_to"] == spec["points_to"]
    assert got["probability"]["p_bayes"] == spec["probability"]["p_bayes"] and got["probability"]["p_insilico_only"] == spec["probability"]["p_insilico_only"]
    assert got["probability"]["prior_sensitivity"] == spec["probability"]["prior_sensitivity"] and got["probability"]["p_calibrated"] is None
    assert [(e["code"], e["strength"], e["points"], e["status"]) for e in got["evidence"]] == [
        (e["code"], e["strength"], e["points"], e["status"]) for e in spec["evidence"]
    ]
    assert got["evidence"][1]["detail"]["primary"] == spec["evidence"][1]["detail"]["primary"]
    assert got["evidence"][1]["detail"]["concordance"] == spec["evidence"][1]["detail"]["concordance"]
    assert got["constraint"] == spec["constraint"]


def test_the_spec_example_input_runs_after_the_scores_are_moved_onto_the_variant():
    spec = json.loads((SPEC_EXAMPLES / "example_input.json").read_text(encoding="utf-8"))
    scores = spec["params"].pop("fixture_scores")
    spec = {k: v for k, v in spec.items() if not k.startswith("_")}
    spec["variants"][0]["scores"] = scores
    out = assess(spec)
    assert out["verdict"] == "complete" and only(out)["points"]["total"] == 3


def test_output_carries_the_notice_and_a_short_notice_in_every_message():
    out = assess(load_example())
    assert out["notice"].startswith("Research use only.")
    assert only(out)["user_message"].startswith("Research triage only (not a clinical classification).")


def test_no_evidence_withholds_the_tier_and_says_it_is_not_a_vus_result():
    out = assess(make_input([variant(freq=None, scores={})]))
    v = only(out)
    assert v["call"] == {"points_tier": None, "tier": None, "status": "withheld"} and v["probability"]["p_bayes"] is None
    assert "NO_EVIDENCE" in codes(out) and out["verdict"] == "abstained"
    assert next(a for a in out["abstentions"] if a["code"] == "NO_EVIDENCE")["message"].endswith("This is not a VUS result.")


def test_a_person_entered_item_resolves_no_evidence():
    out = assess(make_input([variant(freq=None, scores={})], user_evidence=[person_item("PS3")]))
    v = only(out)
    assert "NO_EVIDENCE" not in codes(out) and v["points"]["total"] == 4 and v["call"]["tier"] == "VUS"


def test_a_stand_alone_frequency_flag_alone_is_enough_for_a_tier_decision():
    freq = {"dataset": "gnomad_r4", "state": "COMMON", "pm2_eligible": False, "ba1_candidate": True, "bs1_candidate": False}
    v = only(assess(make_input([variant(freq=freq, scores={})])))
    assert v["points"]["total"] == -8 and v["call"]["points_tier"] == "B" and v["call"]["status"] == "withheld"  # B needs a validated threshold


def test_firm_tiers_are_withheld_without_a_calibration_table_and_the_message_says_so():
    ev = [person_item("PS2"), person_item("PS3"), person_item("PS4", as_of="2026-01-16")]
    ev[1]["citation"], ev[2]["citation"] = "pmid:2222222", "pmid:3333333"
    out = assess(make_input(user_evidence=ev))
    v = only(out)
    assert v["points"]["total"] == 15 and v["call"] == {"points_tier": "P", "tier": None, "status": "withheld"}
    gate = next(a for a in out["abstentions"] if a["code"] == "CALIBRATION_GATE")
    assert "have not met the validation target (lower bound not available, target 0.99, 0 reference variants)" in gate["message"]
    assert out["verdict"] == "partial" or out["verdict"] == "abstained"


def test_strong_evidence_in_both_directions_is_a_conflict_not_a_sum():
    ev = [person_item("PS3"), person_item("BS2")]
    ev[1]["citation"] = "pmid:2222222"
    out = assess(make_input(user_evidence=ev))
    v = only(out)
    assert v["call"]["tier"] is None and "CRITERIA_CONFLICT" in codes(out)
    assert next(a for a in out["abstentions"] if a["code"] == "CRITERIA_CONFLICT")["resolves_with"] == [{"action": "ask_reviewer"}]


def test_discordant_predictors_set_computational_evidence_to_zero_and_the_run_is_partial():
    out = assess(make_input([variant(scores={"alphamissense": 0.93, "esm1b": 0.0})]))
    assert "PREDICTOR_DISCORDANT" in codes(out) and out["verdict"] == "partial"
    assert only(out)["points"]["total"] == 1 and "PP3/BP4" in only(out)["criteria_evaluated"]


def test_a_licence_refused_primary_predictor_is_a_partial_abstention():
    out = assess(make_input([variant(scores={"revel": 0.95})], params={"primary_predictor": "revel", "second_predictor": None}))
    assert "LICENCE_DENIED" in codes(out) and out["licence"]["denied"] == [{"id": "revel", "reason": "MODE_FORBIDS"}] and out["verdict"] == "partial"
    assert (
        next(a for a in out["abstentions"] if a["code"] == "LICENCE_DENIED")["message"]
        == "REVEL was not used: its licence allows non-commercial use only and this run is open_only."
    )
    ok = assess(make_input([variant(scores={"revel": 0.95})], params={"primary_predictor": "revel", "second_predictor": None, "licence_mode": "academic_nc"}))
    assert only(ok)["evidence"][-1]["code"] == "PP3" and only(ok)["evidence"][-1]["points"] == 4 and ok["licence"]["used"] == ["revel"]


def test_a_denied_second_predictor_is_listed_but_not_an_abstention():
    out = assess(make_input([variant(scores={"alphamissense": 0.93, "revel": 0.95})], params={"second_predictor": "revel"}))
    assert out["licence"]["denied"] == [{"id": "revel", "reason": "MODE_FORBIDS"}] and "LICENCE_DENIED" not in codes(out) and out["verdict"] == "complete"
    assert only(out)["points"]["total"] == 3 and only(out)["evidence"][-1]["detail"]["rule"] == "primary predictor alone"


def test_a_missing_primary_score_abstains_for_the_computational_part_only():
    out = assess(make_input([variant(scores={})]))
    assert codes(out) == ["PREDICTOR_NOT_SUPPLIED"] and only(out)["points"]["total"] == 1 and out["verdict"] == "partial"


@pytest.mark.parametrize("consequence", ["inframe_deletion", "5_prime_UTR_variant", "something_new_variant"])
def test_routes_without_computational_evidence_say_so(consequence):
    out = assess(make_input([variant(consequence=consequence, scores={"alphamissense": 0.99})]))
    assert "NO_PREDICTOR_IN_DOMAIN" in codes(out) and all(e["code"] not in ("PP3", "BP4") for e in only(out)["evidence"])
    assert "computational evidence (PP3/BP4) was not used" in out["abstentions"][0]["message"]


def test_in_frame_indels_get_pm4_or_bp3_only_with_the_repeat_annotation():
    pm4 = only(assess(make_input([variant(consequence="inframe_deletion", in_repeat_region=False)])))
    bp3 = only(assess(make_input([variant(consequence="inframe_insertion", in_repeat_region=True)])))
    unknown = only(assess(make_input([variant(consequence="inframe_deletion")])))
    assert [(e["code"], e["points"]) for e in pm4["evidence"]] == [("PM2", 1), ("PM4", 2)] and [(e["code"], e["points"]) for e in bp3["evidence"]] == [
        ("PM2", 1),
        ("BP3", -1),
    ]
    assert "PM4/BP3" in [n["code"] for n in unknown["not_evaluated"]]


def test_pvs1_needs_every_condition():
    ctx = {"GENE_B": {"mechanism": "LoF"}}
    full = only(assess(make_input([variant(consequence="stop_gained", lof="HC", nmd=True)], gene_context=ctx)))
    assert ("PVS1", 8) in [(e["code"], e["points"]) for e in full["evidence"]] and full["points"]["total"] == 9 and full["call"]["points_tier"] == "LP"
    for kwargs, context in (
        ({"lof": "LC", "nmd": True}, ctx),
        ({"lof": "HC", "nmd": False}, ctx),
        ({"lof": "HC", "nmd": True}, {"GENE_B": {"mechanism": "unknown"}}),
        ({"lof": "HC", "nmd": True}, {"GENE_B": {"mechanism": "LoF", "pvs1_allowed": False}}),
        ({}, ctx),
    ):
        v = only(assess(make_input([variant(consequence="stop_gained", **kwargs)], gene_context=context)))
        assert "PVS1" not in [e["code"] for e in v["evidence"]] and "PVS1" in [n["code"] for n in v["not_evaluated"]]


def test_unresolved_frequency_is_never_read_as_rare():
    freq = {"dataset": "gnomad_r4", "state": "UNRESOLVED_ANCESTRY", "pm2_eligible": False, "ba1_candidate": False, "bs1_candidate": False}
    v = only(assess(make_input([variant(freq=freq)])))
    assert "PM2" not in [e["code"] for e in v["evidence"]] and "PM2" in [n["code"] for n in v["not_evaluated"]]
    with pytest.raises(ValidationError):
        assess(make_input([variant(freq={"state": "UNRESOLVED_SPARSE", "pm2_eligible": True})]))
    with pytest.raises(ValidationError):
        assess(make_input([variant(freq={"state": "RARE_RESOLVED", "pm2_eligible": True, "ba1_candidate": True})]))


def test_gof_and_dn_mechanisms_cap_pp3_at_supporting_with_a_banner():
    v = only(assess(make_input([variant(scores={"alphamissense": 0.995})], gene_context={"GENE_B": {"mechanism": "GoF"}}, params={"second_predictor": None})))
    pp3 = next(e for e in v["evidence"] if e["code"] == "PP3")
    assert (
        pp3["points"] == 1
        and pp3["detail"]["cap"] == "mechanism"
        and v["banners"] == ["The gene mechanism is GoF, so computational evidence for the pathogenic direction was capped at Supporting."]
    )
    assert (
        next(
            e for e in only(assess(make_input([variant(scores={"alphamissense": 0.995})], params={"second_predictor": None})))["evidence"] if e["code"] == "PP3"
        )["points"]
        == 4
    )


def test_pp3_and_pm1_together_stop_at_strong():
    ev = [person_item("PM1", strength="moderate")]
    v = only(assess(make_input([variant(scores={"alphamissense": 0.995})], user_evidence=ev, params={"second_predictor": None})))
    assert sorted((e["code"], e["points"]) for e in v["evidence"]) == [("PM1", 2), ("PM2", 1), ("PP3", 2)] and v["banners"] == [
        "PP3 and PM1 together were capped at Strong (4 points)."
    ]


def test_a_score_outside_the_range_of_its_predictor_or_not_a_number_is_refused_as_input():
    for bad in (
        {"alphamissense": 93},
        {"alphamissense": -0.01},
        {"revel": 1.5},
        {"spliceai": 1.2},
        {"alphamissense": True},
        {"alphamissense": "0.9"},
        {"esm1b": None},
    ):
        with pytest.raises(ValidationError):
            assess(make_input([variant(scores=bad)]))
    for good in ({"alphamissense": 0.0}, {"alphamissense": 1}, {"spliceai": 1.0}, {"esm1b": -30.0}, {"bayesdel": -0.4}):
        assess(make_input([variant(scores=good)], params={"licence_mode": "academic_nc"}))


def test_the_joint_pp3_pm1_cap_applies_to_missense_changes_only():
    ev = [person_item("PM1", strength="strong")]
    params = {"second_predictor": None, "licence_mode": "academic_nc"}
    splice = only(assess(make_input([variant(consequence="synonymous_variant", scores={"spliceai": 0.5})], user_evidence=ev, params=params)))
    assert sorted((e["code"], e["points"]) for e in splice["evidence"]) == [("PM1", 4), ("PM2", 1), ("PP3", 1)] and splice["banners"] == []
    missense = only(assess(make_input([variant(scores={"alphamissense": 0.995})], user_evidence=ev, params=params)))
    assert sorted((e["code"], e["points"]) for e in missense["evidence"]) == [("PM1", 4), ("PM2", 1)] and len(missense["banners"]) == 1


def test_a_spec_id_shows_a_banner_and_changes_no_threshold():
    out = assess(make_input(params={"spec_id": "SYN-SPEC-1"}))
    assert (
        out["ruleset"]["spec"] == "SYN-SPEC-1"
        and out["banners"][-1].startswith("A gene-specific specification was named")
        and only(out)["points"]["total"] == 3
    )


def test_as_of_before_the_table_withholds_pp3_and_names_the_table_date():
    out = assess(make_input(as_of="2024-01-04"))
    assert "ASOF_BEFORE_TABLE" in codes(out) and only(out)["points"]["total"] == 1
    assert "(the earliest table here is dated 2025-06-30)" in out["abstentions"][0]["message"]
    after = assess(make_input(as_of="2025-06-30"))
    assert "ASOF_BEFORE_TABLE" not in codes(after)


def test_a_dated_run_refuses_a_predictor_with_no_known_date():
    out = assess(make_input(as_of="2026-01-01", params={"second_predictor": None, "licence_mode": "academic_nc"}))
    assert "ASOF_NO_VERSION" not in codes(out)  # alphamissense v1 is dated and allowed in academic_nc
    out2 = assess(make_input(as_of="2026-01-01", params={"primary_predictor": "esm1b", "second_predictor": None}))
    assert "ASOF_NO_VERSION" in codes(out2) and only(out2)["points"]["total"] == 1


def test_reserved_and_unknown_rulesets_are_refused():
    for name, code in (
        ("acmg2015_combining", "RULESET_NOT_AVAILABLE"),
        ("svc_v4", "RULESET_NOT_AVAILABLE"),
        ("nothing@1", "RULESET_UNKNOWN"),
        ("tavtigian2020_points@2", "RULESET_UNKNOWN"),
    ):
        with pytest.raises(InputRefused) as caught:
            assess(make_input(params={"ruleset": name}))
        assert caught.value.code == code


def test_a_predictor_without_a_calibration_table_is_refused_at_the_door():
    with pytest.raises(ValidationError):
        assess(make_input(params={"primary_predictor": "cadd"}))


def test_a_malformed_input_is_a_validation_error_and_unknown_fields_are_refused():
    for bad in ({"extra_field": 1}, {"case_id": ADDRESS_LIKE}, {"as_of": "2026-13-01"}):
        with pytest.raises(ValidationError):
            assess(make_input(**bad))
    with pytest.raises(ValidationError):
        assess({**make_input(), "variants": []})
    dup = variant()
    with pytest.raises(ValidationError):
        assess(make_input([dup, dup]))


def test_the_verdict_rule():
    complete = assess(load_example())
    assert complete["verdict"] == "complete"
    assert assess(make_input([variant(freq=None, scores={})]))["verdict"] == "abstained"
    mixed = assess(make_input([variant(), variant("12-100000200-G-A", freq=None, scores={})]))
    assert mixed["verdict"] == "partial" and [v["call"]["status"] for v in mixed["variants"]] == ["issued", "withheld"]


def _reference_cases(klass, n_path=300, n_ben=300):
    return [ReferenceCase(8, True, klass)] * n_path + [ReferenceCase(-8, False, klass)] * n_ben


def test_a_validated_threshold_lets_a_firm_tier_through_and_the_gate_message_uses_the_numbers():
    klass = mondrian_class("missense", "unknown", "alphamissense+esm1b")
    table = fit_table(_reference_cases(klass) + _reference_cases(mondrian_class("missense", "unknown", "none")), table_id="SYN-TABLE", asof="2026-12-25")
    ev = [person_item("PS3"), person_item("PS4", as_of="2026-01-16")]
    ev[1]["citation"] = "pmid:2222222"
    v = only(assess(make_input(user_evidence=ev), calibration=table))
    assert v["points"]["total"] == 11 and v["call"]["points_tier"] == "P" and v["call"]["status"] == "withheld"  # the table only validated 8 points and up
    eight = [person_item("PS3"), person_item("PM3", strength="strong", citation="pmid:2222222")]
    low = only(assess(make_input([variant(freq=None, scores={})], user_evidence=eight), calibration=table))
    assert low["points"]["total"] == 8 and low["call"]["tier"] == "LP" and low["call"]["status"] == "issued"
    assert (
        low["probability"]["p_calibrated"]["n"] == 300
        and low["probability"]["p_calibrated"]["value"] == 1.0
        and low["probability"]["calibration_status"] == "fitted"
    )
    nine = only(assess(make_input([variant(scores={})], user_evidence=eight), calibration=table))
    assert (
        nine["points"]["total"] == 9 and nine["call"]["tier"] == "LP" and nine["probability"]["p_calibrated"] is None
    )  # 9 points lies outside the reference range
    out = assess(make_input([variant(scores={})], user_evidence=eight), calibration=table)
    assert out["risk_ledger"]["guarantee"] == "gate" and out["risk_ledger"]["n_cal"] == 1200 and out["risk_ledger"]["calibration_asof"] == "2026-12-25"
