"""SB9-17: the wording pack that the OD-055 geneticist reads (OWNER OD-055; DEFAULT_ASSUMED, interim label `unreviewed`). The package never records a read."""

from __future__ import annotations

import copy
import json

from genoarch_target.s9c_criteria import CriteriaTable
from genoarch_target_sub_ext.settings import CHOICE_LABEL, DEFAULT_LABEL, DEFAULT_SETTINGS
from genoarch_target_sub_ext.wording_pack import PACK_ROW, REQUIRED_ROLE, build_wording_pack, check_pack, pack_texts, route_report

from ._helpers import FIXTURES, example_doc, load


def _table() -> CriteriaTable:
    return CriteriaTable(**example_doc()["criteria_table_first"])


def _questions():
    return example_doc()["questions"]


def test_the_pack_lists_the_fixed_texts_of_row_9c_and_the_criteria_texts_of_the_table():
    fixed = pack_texts(None)
    assert PACK_ROW == "9c" and REQUIRED_ROLE == "geneticist" and len(fixed) == 7
    assert {"S09C-CLASS_MODE", "S09C-CRITERIA_STALE", "S09C-ASSAY_NEEDED", "S09C-REFUSE-VARIANT_MODE", "S09C-REFUSE-LINT"} <= {i["text_id"] for i in fixed}
    with_table = pack_texts(_table())
    assert len(with_table) == 15 and {i["text_id"] for i in with_table} >= {"SYN-SC1", "SYN-ES3", "SYN-KD2"}
    assert [i["kind"] for i in with_table if i["text_id"] == "SYN-SC3"] == ["criterion_assessor_only"]


def test_every_item_carries_the_guard_verdict_and_an_empty_read_record():
    pack = build_wording_pack(_table(), _questions())
    assert pack["block"] == "wording_pack" and len(pack["items"]) == 15
    for item in pack["items"]:
        assert item["guard_hits"] == [], item["text_id"]
        assert item["read_record"] == {"role": "geneticist", "ref": None, "date": None, "verdict": None}


def test_the_pack_is_unreviewed_under_the_default_and_never_says_approved():
    pack = build_wording_pack(_table(), _questions())
    assert pack["wording_state"] == "unreviewed" and pack["assumptions"][0] == {**pack["assumptions"][0], "decision": "OD-055", "label": DEFAULT_LABEL}
    recorded = build_wording_pack(_table(), _questions(), DEFAULT_SETTINGS.with_values(od_055_review_recorded=True))
    assert recorded["wording_state"] == "review_recorded" and recorded["assumptions"][0]["label"] == CHOICE_LABEL
    assert "approved" not in json.dumps(pack).lower() and "approved" not in json.dumps(recorded).lower()
    assert all(i["read_record"]["verdict"] is None for i in recorded["items"])  # a recorded review in the settings fills no read record


def test_person_questions_get_the_fixed_note_and_disease_questions_do_not():
    assert route_report(_questions()) == {"person_questions": 4, "person_routed": 4, "disease_questions": 2, "disease_intercepted": 0}
    spec_copy = load(FIXTURES / "sb9" / "rt11_questions.synthetic.json")
    assert route_report(spec_copy) == {"person_questions": 10, "person_routed": 10, "disease_questions": 5, "disease_intercepted": 0}
    assert build_wording_pack(None)["routing"] is None


def test_the_machine_pre_check_finds_nothing_in_the_default_pack():
    assert check_pack(build_wording_pack(_table(), _questions())) == []
    assert check_pack(build_wording_pack(None)) == []


def test_the_pre_check_catches_an_eligibility_word_a_guard_hit_incomplete_routing_and_a_claimed_read():
    pack = build_wording_pack(_table(), _questions())
    word = copy.deepcopy(pack)
    word["items"][0]["text"] = "The variant is eligible."
    assert any(problem.startswith("C1") for problem in check_pack(word))
    hit = copy.deepcopy(pack)
    hit["items"][1]["guard_hits"] = ["phrase_family"]
    assert check_pack(hit) == [f"C2: {hit['items'][1]['text_id']} fails the guard"]
    routing = copy.deepcopy(pack)
    routing["routing"]["person_routed"] = 3
    assert check_pack(routing) == ["C3: person-question routing is incomplete or over-eager"]
    over = copy.deepcopy(pack)
    over["routing"]["disease_intercepted"] = 1
    assert check_pack(over) == ["C3: person-question routing is incomplete or over-eager"]
    claimed = copy.deepcopy(pack)
    claimed["items"][2]["read_record"]["verdict"] = "agreed"
    assert check_pack(claimed) == [f"read record of {claimed['items'][2]['text_id']} is filled in by the package"]


def test_a_criterion_text_with_a_phrase_the_guard_refuses_is_flagged_in_the_pack():
    data = copy.deepcopy(example_doc()["criteria_table_first"])
    data["approaches"]["exon_skipping"][0]["text"] = "We recommend this approach for the child."
    pack = build_wording_pack(CriteriaTable(**data), _questions())
    assert [i["text_id"] for i in pack["items"] if i["guard_hits"]] == ["SYN-ES1"]
    assert any(problem.startswith("C2: SYN-ES1") for problem in check_pack(pack))


def test_the_worked_example_pack_has_no_problems():
    assert example_doc()["questions"] and check_pack(build_wording_pack(_table(), _questions())) == []
