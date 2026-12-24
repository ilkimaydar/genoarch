"""The abstention-code map and the normaliser for the five shapes."""
from __future__ import annotations

import json

import pytest
from genoarch_qa import abstain
from genoarch_qa.abstain import AbstentionMap, AbstentionMapError, load_map, normalise_abstention
from genoarch_qa.constants import A10_REASONS, PROPOSED_REASONS
from pydantic import ValidationError

MAP = load_map()


def test_the_map_has_the_twelve_sourced_entries():
    assert len(MAP.entries) == 12
    assert {e.status for e in MAP.entries} == {"example", "proposed_pick"}
    assert sum(1 for e in MAP.entries if e.status == "example") == 6


def test_every_reason_is_an_a10_or_f15_reason():
    assert all(e.a10_reason in set(A10_REASONS) | set(PROPOSED_REASONS) for e in MAP.entries)


@pytest.mark.parametrize(("stage", "code", "reason"), [("S11", "NO_MEASURED_ACTIVES", "no_evidence_found"), ("S11", "EVIDENCE_FLOOR_NOT_MET",
"below_threshold"),
                                                       ("S13", "COVERAGE_CELLTYPE", "input_out_of_domain"), ("S13", "LICENCE_BLOCKED", "licence_forbids"),
                                                       ("S01.1d", "SET_TOO_LARGE", "below_threshold"), ("S15.refuse", "S15-REFUSE-RUO", "licence_forbids")])
def test_lookup(stage, code, reason):
    assert MAP.lookup(stage, code) == reason


def test_lookup_of_an_unmapped_code_is_none_not_a_guess():
    assert MAP.lookup("S03", "NO_PEDIGREE") is None
    assert MAP.lookup("S11", "no_measured_actives") is None


def test_the_same_code_in_another_stage_is_not_mapped():
    assert MAP.lookup("S13", "NO_MEASURED_ACTIVES") is None


def test_manifest_entries_have_three_fields():
    assert all(set(e.model_dump()) == {"stage", "stage_code", "a10_reason"} for e in MAP.manifest_entries())


def test_the_map_file_names_where_each_pairing_comes_from():
    assert all(len(e.source) > 10 for e in MAP.entries)


# ---- the five shapes ----------------------------------------------------------------------------------------------------------------------------
def test_shape_a10_reason_only():
    n = normalise_abstention("S04", {"reason": "below_threshold", "detail": "x", "statistic": {}, "next_action": []}, MAP)
    assert (n.a10_reason, n.code, n.shape) == ("below_threshold", None, "a10")


def test_shape_code_and_message():
    n = normalise_abstention("S11", {"code": "NO_MEASURED_ACTIVES", "message": "x"}, MAP)
    assert (n.a10_reason, n.code, n.shape) == ("no_evidence_found", "NO_MEASURED_ACTIVES", "code")


def test_shape_code_message_resolves_with():
    n = normalise_abstention("S13", {"code": "LICENCE_BLOCKED", "message": "x", "resolves_with": []}, MAP)
    assert n.a10_reason == "licence_forbids"


def test_shape_reason_plus_code_agreeing():
    n = normalise_abstention("S11", {"code": "NO_MEASURED_ACTIVES", "message": "x", "reason": "no_evidence_found"}, MAP)
    assert (n.a10_reason, n.shape) == ("no_evidence_found", "reason+code")


def test_shape_reason_and_detail_code():
    n = normalise_abstention("S09", {"reason": "evidence_conflict", "detail_code": "MECHANISM_CONFLICT"}, MAP)
    assert (n.a10_reason, n.code, n.shape) == ("evidence_conflict", "MECHANISM_CONFLICT", "reason+code")


def test_conflict_between_map_and_stated_reason_is_an_error():
    with pytest.raises(AbstentionMapError) as caught:
        normalise_abstention("S11", {"code": "NO_MEASURED_ACTIVES", "reason": "below_threshold"}, MAP)
    assert caught.value.kind == "CONFLICT"


@pytest.mark.parametrize(("raw", "kind"), [({"code": "NO_PEDIGREE", "message": "x"}, "UNMAPPED"), ({"reason": "made_up"}, "INVALID_REASON"),
({"message": "x"}, "SHAPE"),
                                           ({}, "SHAPE"), ({"code": 7}, "SHAPE"), ({"code": "A" * 80}, "SHAPE")])
def test_errors(raw, kind):
    with pytest.raises(AbstentionMapError) as caught:
        normalise_abstention("S03", raw, MAP)
    assert caught.value.kind == kind


def test_not_an_object_is_a_shape_error():
    with pytest.raises(AbstentionMapError) as caught:
        normalise_abstention("S03", ["x"], MAP)  # type: ignore[arg-type]
    assert caught.value.kind == "SHAPE"


def test_a_map_with_a_duplicate_key_or_unknown_reason_is_refused():
    data = json.loads(abstain.MAP_FILE.read_text(encoding="utf-8"))
    with pytest.raises(ValidationError):
        AbstentionMap.model_validate({**data, "entries": data["entries"] + [data["entries"][0]]})
    bad = json.loads(json.dumps(data))
    bad["entries"][0]["a10_reason"] = "made_up"
    with pytest.raises(ValidationError):
        AbstentionMap.model_validate(bad)
