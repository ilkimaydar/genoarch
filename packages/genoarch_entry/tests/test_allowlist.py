"""F1b: the allow-list and the gate records (acceptance F1B-2)."""

from __future__ import annotations

import copy

import pytest
from genoarch_entry import AllowList, AllowListError, allowlist_ci, check_question, gates_pass
from genoarch_entry.allowlist import GATE_IDS, NEVER_LISTED

from ._helpers import FIXTURES, LATER_GATES, NOW_GATES, allowlist, load_json, valid_question

RAW = load_json(FIXTURES / "question_allowlist.synthetic.json")


def test_an_outside_user_cannot_request_step_11_while_the_gate_records_read_not_run():
    result = check_question(valid_question(), allowlist(), NOW_GATES, "outside")
    assert not result.ok and result.code == "QS_STAGE_OFF"


def test_an_outside_user_can_request_the_other_steps_while_the_gates_read_not_run():
    q = valid_question()
    q["stages"] = [s for s in q["stages"] if s != "11"]
    assert check_question(q, allowlist(), NOW_GATES, "outside").ok


def test_step_11_is_offered_to_outside_users_once_all_five_gate_records_read_pass():
    assert check_question(valid_question(), allowlist(), LATER_GATES, "outside").ok


@pytest.mark.parametrize("status", ["FAIL", "NOT_RUN", "pass", "PASSED", "", None])
def test_one_gate_record_that_is_not_exactly_pass_withdraws_step_11_again(status):
    gates = dict(LATER_GATES)
    gates["SG-3"] = status
    assert check_question(valid_question(), allowlist(), gates, "outside").code == "QS_STAGE_OFF"


def test_a_gate_record_that_is_missing_counts_as_not_passed():
    gates = dict(LATER_GATES)
    del gates["SG-5"]
    assert check_question(valid_question(), allowlist(), gates, "outside").code == "QS_STAGE_OFF"
    assert not gates_pass(allowlist().stages["11"], {})
    assert gates_pass(allowlist().stages["6"], {})  # a step with no gate needs none


def test_an_owner_may_use_step_11_before_the_gates_pass():
    assert check_question(valid_question(), allowlist(), NOW_GATES, "owner").ok


def test_the_shipped_list_passes_the_ci_rule():
    assert allowlist_ci(allowlist()) == []


def test_ci_catches_a_listed_step_12_and_a_listed_step_13():
    for step in ("12", "13"):
        raw = copy.deepcopy(RAW)
        raw["stages"][step] = {"kind": "envelope", "envelope": "S" + step}
        assert "listed:" + step in allowlist_ci(AllowList.from_mapping(raw))


def test_ci_catches_step_11_without_an_outside_gate_and_with_a_partial_one():
    raw = copy.deepcopy(RAW)
    del raw["stages"]["11"]["outside_requires"]
    assert "S11 has no outside gate" in allowlist_ci(AllowList.from_mapping(raw))
    raw["stages"]["11"]["outside_requires"] = ["SG-1", "SG-2"]
    assert "S11 gate records are not SG-1 to SG-5" in allowlist_ci(AllowList.from_mapping(raw))
    raw = copy.deepcopy(RAW)
    del raw["stages"]["11"]["needs_purpose"]
    assert "S11 does not need the drug_development_research flag" in allowlist_ci(AllowList.from_mapping(raw))


def test_ci_catches_a_never_listed_entry_that_was_removed():
    raw = copy.deepcopy(RAW)
    raw["never_listed"] = ["12", "13"]
    assert "never_listed_missing:10-user-sequence" in allowlist_ci(AllowList.from_mapping(raw))


def test_steps_12_13_and_user_sequences_are_never_listed_and_never_accepted():
    assert set(NEVER_LISTED) == {"10-user-sequence", "12", "13"}
    assert not (set(allowlist().never_listed) & set(allowlist().stages))
    for stage in NEVER_LISTED:
        q = valid_question()
        q["stages"] = [stage]
        for audience in ("owner", "outside"):
            assert check_question(q, allowlist(), LATER_GATES, audience).code == "QS_STAGE_OFF"


def test_a_stage_in_both_the_list_and_never_listed_is_refused_at_validation_as_well():
    raw = copy.deepcopy(RAW)
    raw["stages"]["12"] = {"kind": "envelope", "envelope": "S12"}
    q = valid_question()
    q["stages"] = ["12"]
    assert check_question(q, AllowList.from_mapping(raw), LATER_GATES, "owner").code == "QS_STAGE_OFF"


@pytest.mark.parametrize(
    "mutate",
    [
        lambda r: r.update({"unexpected": 1}),
        lambda r: r.pop("version"),
        lambda r: r.update({"stages": []}),
        lambda r: r["stages"]["6"].update({"kind": "model"}),
        lambda r: r["stages"]["6"].update({"surprise": True}),
        lambda r: r["stages"]["11"].update({"outside_requires": ["SG-9"]}),
        lambda r: r["stages"]["6"].update({"question_capable": "yes"}),
        lambda r: r.update({"never_listed": "12"}),
    ],
)
def test_a_malformed_allow_list_is_refused_when_it_is_loaded(mutate):
    raw = copy.deepcopy(RAW)
    mutate(raw)
    with pytest.raises(AllowListError):
        AllowList.from_mapping(raw)


def test_the_digest_follows_the_content_and_not_the_key_order():
    base = allowlist()
    reordered = AllowList.from_mapping(dict(reversed(list(RAW.items()))))
    assert base.digest == reordered.digest and len(base.digest) == 64
    changed = copy.deepcopy(RAW)
    changed["version"] = "al-2"
    assert AllowList.from_mapping(changed).digest != base.digest
    changed = copy.deepcopy(RAW)
    changed["stages"]["6"]["question_capable"] = False
    assert AllowList.from_mapping(changed).digest != base.digest


def test_the_five_gate_ids_are_the_specified_ones():
    assert GATE_IDS == ("SG-1", "SG-2", "SG-3", "SG-4", "SG-5")
