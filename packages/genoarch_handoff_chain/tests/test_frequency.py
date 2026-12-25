"""A22 (S03 to S04): the three frequency flags, COMMON variants, the S04 input. Decision TH18 is DEFAULT_ASSUMED; another value must change the output."""
from __future__ import annotations

import copy

import pytest
from genoarch_evidence import assess
from genoarch_handoff_chain import FrequencyFlagPolicy, HandoffRefused, build_s04_input, frequency_flags, s04_variants
from handoff_chain_helpers import load

COMMON_ID, RARE_A, RARE_B, UNRESOLVED = "2-200000200-G-A", "3-300000300-T-C", "3-300000900-G-A", "7-100000100-C-T"


def s03():
    return load("s03_output.synthetic.json")


def by_id(variants):
    return {v["id"]: v for v in variants}


def test_each_state_gets_its_flags_and_only_one_of_ba1_and_bs1():
    flags = {v["id"]: frequency_flags(v) for v in s03()["variants"]}
    assert flags[COMMON_ID] == {"state": "COMMON", "pm2_eligible": False, "ba1_candidate": False, "bs1_candidate": True}
    assert flags[RARE_A]["pm2_eligible"] is True and not flags[RARE_A]["ba1_candidate"] and not flags[RARE_A]["bs1_candidate"]
    assert flags[UNRESOLVED] == {"state": "UNRESOLVED_ANCESTRY", "pm2_eligible": False, "ba1_candidate": False, "bs1_candidate": False}
    assert all(not (f["ba1_candidate"] and f["bs1_candidate"]) for f in flags.values())


def test_round_trip_s03_to_s04_keeps_common_variants_and_the_engine_reads_the_flags():
    chosen = s04_variants(s03())
    assert [v["id"] for v in chosen.variants] == [COMMON_ID, RARE_A, RARE_B, UNRESOLVED] and chosen.withheld == ()
    assert chosen.notes == ("COMMON_VARIANT_KEPT_FOR_S04",)
    s04_input, _ = build_s04_input(s03(), case_id="case_abcdefgh", build="GRCh38")
    out = by_id(assess(s04_input)["variants"])
    codes = {vid: [e["code"] for e in v["evidence"]] for vid, v in out.items()}
    assert codes[COMMON_ID] == ["BS1"] and codes[RARE_A] == ["PM2"] and codes[UNRESOLVED] == []


def test_the_policy_is_a_setting_and_another_value_changes_the_output():
    ba1 = frequency_flags(by_id(s03()["variants"])[COMMON_ID], FrequencyFlagPolicy(common_candidate="ba1"))
    assert ba1["ba1_candidate"] is True and ba1["bs1_candidate"] is False
    none = frequency_flags(by_id(s03()["variants"])[COMMON_ID], FrequencyFlagPolicy(common_candidate="none"))
    assert none["ba1_candidate"] is False and none["bs1_candidate"] is False
    kept = s04_variants(s03(), policy=FrequencyFlagPolicy(include_common=False))
    assert [v["id"] for v in kept.variants] == [RARE_A, RARE_B, UNRESOLVED]
    assert kept.withheld == ((COMMON_ID, "common_in_patient_group"),)
    out = by_id(assess(build_s04_input(s03(), case_id="case_abcdefgh", build="GRCh38", policy=FrequencyFlagPolicy(common_candidate="ba1"))[0])["variants"])
    assert [e["code"] for e in out[COMMON_ID]["evidence"]] == ["BA1"]


def test_a_stand_alone_floor_makes_a_higher_lower_bound_a_ba1_candidate():
    variant = copy.deepcopy(by_id(s03()["variants"])[COMMON_ID])
    variant["freq"]["groups"] = {"g1": {"ac": 900, "an": 10000, "lb95": 0.08, "ub95": 0.1}}
    assert frequency_flags(variant, FrequencyFlagPolicy(ba1_floor_lb95=0.05))["ba1_candidate"] is True
    assert frequency_flags(variant, FrequencyFlagPolicy(ba1_floor_lb95=0.5))["bs1_candidate"] is True
    assert frequency_flags(variant)["bs1_candidate"] is True  # no floor is invented


def test_missing_frequency_data_is_never_read_as_rare():
    variant = {k: v for k, v in by_id(s03()["variants"])[RARE_A].items() if k != "freq"}
    assert frequency_flags(variant) is None
    record = s04_variants({"variants": [variant]}).variants[0]
    assert record["freq"] is None


def test_a_pinned_common_variant_gets_neither_flag_and_a_withheld_pm2_stays_withheld():
    variant = copy.deepcopy(by_id(s03()["variants"])[COMMON_ID])
    variant["flags"] = ["frequency_conflict"]
    flags = frequency_flags(variant)
    assert not flags["ba1_candidate"] and not flags["bs1_candidate"]
    rare = copy.deepcopy(by_id(s03()["variants"])[RARE_A])
    rare["pm2_eligible"] = False
    assert frequency_flags(rare)["pm2_eligible"] is False


def test_unknown_state_and_unusable_records_are_refused_or_withheld_not_guessed():
    variant = copy.deepcopy(by_id(s03()["variants"])[RARE_A])
    variant["freq"]["state"] = "RARE"
    with pytest.raises(HandoffRefused) as error:
        frequency_flags(variant)
    assert error.value.code == "S03_VARIANT_INVALID"
    junk = {"id": "not a key", "vep": {"gene": "G", "consequence": "missense_variant"}, "freq": None, "fate": {"status": "shortlisted"}}
    no_vep = {"id": RARE_A, "vep": {"gene": "G"}, "fate": {"status": "shortlisted"}}
    other = copy.deepcopy(by_id(s03()["variants"])[RARE_B])
    other["fate"] = {"status": "excluded", "reason_codes": ["low_quality"]}
    result = s04_variants({"variants": [junk, no_vep, other]})
    assert result.variants == () and dict(result.withheld) == {"not a key": "ID_NOT_A_KEY", RARE_A: "VEP_INCOMPLETE", RARE_B: "low_quality"}


def test_an_input_with_nothing_to_pass_on_is_refused():
    with pytest.raises(HandoffRefused) as error:
        build_s04_input({"variants": []}, case_id="case_abcdefgh", build="GRCh38")
    assert error.value.code == "S03_VARIANT_INVALID"


def test_a_record_that_the_s04_model_refuses_gives_a_code_and_kind_only_never_the_value():
    from handoff_chain_helpers import ADDRESS_SHAPED

    with pytest.raises(HandoffRefused) as error:
        build_s04_input(s03(), case_id=ADDRESS_SHAPED, build="GRCh38")
    assert error.value.code == "S04_INPUT_INVALID" and ADDRESS_SHAPED not in str(error.value) and ADDRESS_SHAPED not in repr(error.value.cause)
    with pytest.raises(HandoffRefused) as build:
        build_s04_input(s03(), case_id="case_abcdefgh", build="T2T_CHM13")
    assert build.value.code == "S04_INPUT_INVALID"


def test_the_ba1_floor_is_inclusive_at_the_lower_bound():
    variant = copy.deepcopy(by_id(s03()["variants"])[COMMON_ID])
    variant["freq"]["groups"] = {"g1": {"ac": 900, "an": 10000, "lb95": 0.08, "ub95": 0.1}}
    assert frequency_flags(variant, FrequencyFlagPolicy(ba1_floor_lb95=0.08))["ba1_candidate"] is True
    assert frequency_flags(variant, FrequencyFlagPolicy(ba1_floor_lb95=0.0800001))["ba1_candidate"] is False


def test_a_common_variant_removed_for_another_reason_too_is_withheld_with_that_reason():
    variant = copy.deepcopy(by_id(s03()["variants"])[COMMON_ID])
    variant["fate"] = {"status": "excluded", "reason_codes": ["common_in_patient_group", "low_quality"]}
    result = s04_variants({"variants": [variant]})
    assert result.variants == () and result.withheld == ((COMMON_ID, "common_in_patient_group,low_quality"),)
    variant["fate"] = {"status": "excluded", "reason_codes": ["low_quality"]}
    assert s04_variants({"variants": [variant]}).withheld == ((COMMON_ID, "low_quality"),)


@pytest.mark.parametrize("state", ["COMMON", "UNRESOLVED_ANCESTRY", "UNRESOLVED_SPARSE"])
@pytest.mark.parametrize("variant_flag", [True, None])
def test_pm2_is_only_ever_set_for_rare_resolved_whatever_the_variant_level_flag_says(state, variant_flag):
    """Review VER18-004: with `pm2_eligible` true or absent on the S03 record, a state other than RARE_RESOLVED must still give no PM2 flag."""
    variant = copy.deepcopy(by_id(s03()["variants"])[RARE_A])
    variant["freq"]["state"] = state
    if variant_flag is None:
        variant.pop("pm2_eligible", None)
    else:
        variant["pm2_eligible"] = variant_flag
    assert frequency_flags(variant)["pm2_eligible"] is False
    variant["freq"]["state"] = "RARE_RESOLVED"
    assert frequency_flags(variant)["pm2_eligible"] is True
