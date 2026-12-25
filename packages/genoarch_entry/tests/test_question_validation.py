"""F1b: the QuestionSpec validator (acceptance F1B-1): the valid question, the limits, fifteen invalid questions with their exact codes, and the order of
the checks."""

from __future__ import annotations

import copy

import pytest
from genoarch_entry import check_question
from genoarch_entry.question import AUDIENCES, REFUSAL_CODES, QuestionSpec
from genoarch_entry.texts import F1B_TEXTS

from ._helpers import NOW_GATES, allowlist, cases, invalid_question, valid_question

INVALID = cases()["invalid"]


def test_the_valid_question_is_accepted_for_an_owner_while_the_gate_records_read_not_run():
    result = check_question(valid_question(), allowlist(), NOW_GATES, "owner")
    assert result.ok and result.code is None and result.text is None
    assert isinstance(result.question, QuestionSpec)
    assert result.question.ids == ("HGNC:900001", "MONDO:9000001")
    assert result.question.stages == ("11", "14", "15", "4c", "6", "9")  # sorted, unique


def test_the_limits_of_fifty_genes_and_ten_diseases_are_accepted():
    q = valid_question()
    q["genes"] = [{"hgnc_id": "HGNC:%d" % (900001 + i)} for i in range(50)]
    q["diseases"] = [{"curie": "MONDO:%07d" % (9000001 + i)} for i in range(10)]
    assert check_question(q, allowlist(), NOW_GATES, "owner").ok


@pytest.mark.parametrize("item", INVALID, ids=[i["id"] for i in INVALID])
def test_each_invalid_question_gets_its_exact_code(item):
    result = check_question(invalid_question(item), allowlist(), NOW_GATES, "owner")
    assert not result.ok and result.question is None
    assert result.code == item["expect"], item["why"]
    assert result.text == F1B_TEXTS[item["expect"]]  # one fixed text per code


def test_fifteen_invalid_cases_are_shipped():
    assert len(INVALID) == 15
    assert {i["expect"] for i in INVALID} <= set(REFUSAL_CODES)
    assert all(code in F1B_TEXTS for code in REFUSAL_CODES)


def test_the_variants_key_is_answered_first_whatever_else_is_wrong_and_wherever_it_stands():
    q = {"notes": "free text", "variants": [{"id": "x"}], "question_id": "bad"}
    assert check_question(q, allowlist(), NOW_GATES, "owner").code == "QS_VARIANT_R1"
    q2 = {"variants": [], "notes": "free text"}
    assert check_question(q2, allowlist(), NOW_GATES, "owner").code == "QS_VARIANT_R1"


def test_identifier_syntax_is_checked_before_size_and_size_before_empty():
    q = valid_question()
    q["genes"] = [{"hgnc_id": "HGNC:%d" % (900001 + i)} for i in range(51)] + [{"hgnc_id": "GENE_A"}]
    assert check_question(q, allowlist(), NOW_GATES, "owner").code == "QS_NOT_ONE_ID"
    q["genes"] = q["genes"][:-1]
    assert check_question(q, allowlist(), NOW_GATES, "owner").code == "QS_TOO_MANY"
    q["genes"], q["diseases"] = [], []
    assert check_question(q, allowlist(), NOW_GATES, "owner").code == "QS_EMPTY"


def test_the_mechanism_list_is_checked_after_empty_and_before_the_allow_list():
    q = valid_question()
    q["mechanism_set"] = ["GoF", "GoF"]
    q["stages"] = ["13"]
    assert check_question(q, allowlist(), NOW_GATES, "owner").code == "QS_FIELD_REFUSED"
    q["mechanism_set"] = ["LoF", "GoF", "DN"]
    assert check_question(q, allowlist(), NOW_GATES, "owner").code == "QS_STAGE_OFF"


@pytest.mark.parametrize("raw", [None, [], "q_synth00001", 5, 1.5, True, {1: "x"}, {"question_id": "q_synth00001"}, {}])
def test_a_wrong_shape_is_refused_with_a_code_and_never_raises(raw):
    result = check_question(raw, allowlist(), NOW_GATES, "owner")
    assert not result.ok and result.code in REFUSAL_CODES


@pytest.mark.parametrize(
    "patch, expect",
    [
        ({"question_id": "q_synth00001\n"}, "QS_FIELD_REFUSED"),
        ({"question_id": "Q_synth00001"}, "QS_FIELD_REFUSED"),
        ({"question_id": "q_short"}, "QS_FIELD_REFUSED"),
        ({"question_id": "q_" + "a" * 27}, "QS_FIELD_REFUSED"),
        ({"spec_version": "2"}, "QS_FIELD_REFUSED"),
        ({"spec_version": 1}, "QS_FIELD_REFUSED"),
        ({"genes": [{"hgnc_id": "HGNC:900001\n"}]}, "QS_NOT_ONE_ID"),
        ({"genes": [{"hgnc_id": "HGNC:\u0663"}]}, "QS_NOT_ONE_ID"),
        ({"genes": [{"hgnc_id": "HGNC:1234567"}]}, "QS_NOT_ONE_ID"),
        ({"genes": [{"hgnc_id": "HGNC:1", "extra": "x"}]}, "QS_NOT_ONE_ID"),
        ({"genes": ["HGNC:1"]}, "QS_NOT_ONE_ID"),
        ({"genes": {"hgnc_id": "HGNC:1"}}, "QS_FIELD_REFUSED"),
        ({"diseases": [{"curie": "MONDO:123456"}]}, "QS_NOT_ONE_ID"),
        ({"diseases": [{"curie": "MONDO:1234567"}]}, None),
        ({"diseases": [{"curie": "ORPHA:12345678"}]}, "QS_NOT_ONE_ID"),
        ({"diseases": [{"curie": "ORPHA:1"}]}, None),
        ({"knowledge_asof": "2025-02-30"}, "QS_FIELD_REFUSED"),
        ({"knowledge_asof": "2025-6-1"}, "QS_FIELD_REFUSED"),
        ({"knowledge_asof": 20250601}, "QS_FIELD_REFUSED"),
        ({"stages": "6"}, "QS_FIELD_REFUSED"),
        ({"stages": [6]}, "QS_FIELD_REFUSED"),
        ({"stages": ["99"]}, "QS_STAGE_OFF"),
        ({"mechanism_set": "GoF"}, "QS_FIELD_REFUSED"),
        ({"mechanism_set": ["gof"]}, "QS_FIELD_REFUSED"),
    ],
)
def test_edge_cases_of_each_field(patch, expect):
    q = valid_question()
    q.update(copy.deepcopy(patch))
    result = check_question(q, allowlist(), NOW_GATES, "owner")
    assert result.code == expect


def test_the_audience_is_a_closed_choice_and_is_never_read_from_the_question():
    assert AUDIENCES == ("owner", "outside")
    with pytest.raises(ValueError):
        check_question(valid_question(), allowlist(), NOW_GATES, "admin")
    q = valid_question()
    q["audience"] = "owner"  # an attempt to claim the audience inside the question is a closed-key failure
    assert check_question(q, allowlist(), NOW_GATES, "outside").code == "QS_FIELD_REFUSED"


def test_an_accepted_question_is_frozen_and_has_no_field_for_a_person_a_sample_or_a_variant():
    question = check_question(valid_question(), allowlist(), NOW_GATES, "owner").question
    assert question is not None
    with pytest.raises(Exception):
        question.question_id = "q_other0000"  # type: ignore[misc]
    names = set(QuestionSpec.model_fields)
    assert names == {"question_id", "spec_version", "genes", "diseases", "mechanism_set", "stages", "knowledge_asof"}
    assert not [n for n in names if any(w in n for w in ("variant", "patient", "person", "sample", "name", "note", "text"))]
