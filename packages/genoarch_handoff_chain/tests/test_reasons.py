"""A12 (abstention reasons and token actions): the register is composed from the stage packages; S03's picks are DEFAULT_ASSUMED (TH13)."""
from __future__ import annotations

import pytest
from genoarch_annotate.codes import BUILD_UNSUPPORTED, NO_PEDIGREE, S03_MESSAGES, S03_RESOLVES
from genoarch_annotate.codes import abstention as s03_abstention
from genoarch_handoff_chain import (
    HandoffRefused,
    ReasonPicks,
    action_token,
    normalise_abstention,
    reason_register,
    reason_table,
    unmapped_codes,
)
from genoarch_schema import Abstention
from handoff_chain_helpers import load


def test_the_s03_gap_is_closed_and_every_row_names_a_reason_the_converter_knows():
    assert unmapped_codes() == ()
    reasons = {
        "below_threshold", "no_evidence_found", "ambiguous_mapping", "input_out_of_domain", "upstream_abstained", "sequence_too_long", "evidence_conflict",
    }
    reasons |= {"licence_forbids"}  # a denial reason: the converter returns a Denial for it, not an Abstention
    register = reason_register()
    assert len(register) >= 40 and {row.reason for row in register} <= reasons
    assert {row.stage for row in register} == {"S01", "S02", "S03", "S04", "S16", "S20"}


def test_the_register_agrees_with_each_stage_package_table():
    from genoarch_pedigree.abstain import REASONS as s16
    from genoarch_svcnv.constants import CODE_REASONS as s20
    from genoarch_variants.abstain import A10_REASON as s02

    assert {c: r for c, (r, _) in reason_table("S16").items()} == s16
    assert {c: r for c, (r, _) in reason_table("S20").items()} == {c: r for c, (r, _) in s20.items()}
    assert {c: r for c, (r, _) in reason_table("S02").items()} == {c: r.value for c, r in s02.items()}


def test_the_same_code_in_two_stages_keeps_two_rows():
    assert reason_table("S02")["BUILD_UNDETERMINED"][0] != reason_table("S20")["BUILD_UNDETERMINED"][0]
    assert reason_table("S03")["PEDIGREE_INCONSISTENT"][0] == reason_table("S16")["PEDIGREE_INCONSISTENT"][0]


def test_s03_abstention_round_trip_gives_a_token_action_and_keeps_the_sentence():
    raw = s03_abstention(NO_PEDIGREE, S03_MESSAGES, S03_RESOLVES[NO_PEDIGREE])
    result = normalise_abstention(raw, stage="S03")
    assert isinstance(result.abstention, Abstention) and result.abstention.reason.value == "no_evidence_found" and result.abstention.code == "NO_PEDIGREE"
    assert [a.action for a in result.abstention.resolves_with] == ["add_parents_or_a_trio", "add_phased_long_reads"]
    assert result.action_texts[0] == ("add_parents_or_a_trio", "add parents or a trio")
    assert "DEFAULT_ASSUMED" in result.reason_origin and result.denial is None


def test_the_s20_event_id_is_carried_in_the_detail_and_actions_stay_tokens():
    first = load("s20_abstentions.synthetic.json")["abstentions"][0]
    result = normalise_abstention(first, stage="S20")
    assert result.abstention.detail.endswith(f"[event {first['event']}]") and "EVENT_CARRIED_IN_DETAIL" in result.notes
    assert result.abstention.reason.value == first["reason"] and len(result.abstention.detail) <= 300


def test_another_pick_changes_the_s03_reason():
    changed = ReasonPicks(s03=tuple((c, "evidence_conflict" if c == "NO_PEDIGREE" else r) for c, r in ReasonPicks().s03))
    raw = s03_abstention(NO_PEDIGREE, S03_MESSAGES, S03_RESOLVES[NO_PEDIGREE])
    assert normalise_abstention(raw, stage="S03", picks=changed).abstention.reason.value == "evidence_conflict"


def test_build_unsupported_from_the_vocabulary_adapter_normalises():
    from genoarch_handoff_chain import chain_build

    note = chain_build("CHM13").abstention
    assert normalise_abstention(note, stage="S03").abstention.reason.value == "input_out_of_domain"
    assert note["message"] == S03_MESSAGES[BUILD_UNSUPPORTED].format(build="T2T_CHM13")


def test_an_unmapped_code_a_wrong_stage_and_a_bad_shape_are_refused():
    with pytest.raises(HandoffRefused) as unmapped:
        normalise_abstention({"code": "HGVS_NOT_PINNED", "message": "x", "resolves_with": []}, stage="S03")
    assert unmapped.value.code == "ABSTENTION_CODE_UNMAPPED"
    with pytest.raises(HandoffRefused) as stage:
        normalise_abstention({"code": "NO_PEDIGREE", "message": "x"}, stage="S99")
    assert stage.value.code == "ABSTENTION_SHAPE_UNKNOWN"
    for bad in ("text", None, {"foo": 1}):
        with pytest.raises(HandoffRefused) as shape:
            normalise_abstention(bad, stage="S03")
        assert shape.value.code == "ABSTENTION_SHAPE_UNKNOWN"


def test_a_stated_reason_that_disagrees_with_the_table_is_refused_not_overridden():
    with pytest.raises(HandoffRefused) as error:
        normalise_abstention({"code": "TOO_FEW_INFORMATIVE_MEIOSES", "reason": "no_evidence_found", "message": "m", "resolves_with": []}, stage="S16")
    assert error.value.code == "ABSTENTION_SHAPE_UNKNOWN" and error.value.cause == "REASON_CONFLICT"


def test_action_tokens_follow_one_rule_and_fall_back_to_a_fixed_word():
    assert action_token("Add parents, or a trio!") == "add_parents_or_a_trio"
    assert action_token("1 2 3") == "see_message" and action_token("") == "see_message" and action_token(None) == "see_message"
    assert len(action_token("word " * 40)) <= 48


def test_s16_rows_with_a_gain_value_and_ids_keep_the_value_as_quantity_and_say_what_was_not_carried():
    entry = {
        "code": "TOO_FEW_INFORMATIVE_MEIOSES", "reason": "below_threshold", "message": "The family is too small.",
        "resolves_with": [{"action": "test_relative", "id": "S9", "needs": "genotype", "value": 0.17}, {"action": "add_affected_relative", "quantity": 2}],
    }
    result = normalise_abstention(entry, stage="S16")
    assert [(a.action, a.quantity) for a in result.abstention.resolves_with] == [("test_relative", 0.17), ("add_affected_relative", 2)]
    assert {"VALUE_USED_AS_QUANTITY", "RESOLVES_ID_AND_NEEDS_NOT_CARRIED"} <= set(result.notes) and "RESOLVES_FIELDS_NOT_CARRIED" not in result.notes
    entry["resolves_with"] = [{"action": "test_relative", "unexpected": 1}]
    assert "RESOLVES_FIELDS_NOT_CARRIED" in normalise_abstention(entry, stage="S16").notes


def test_the_s20_sentence_is_kept_beside_the_token_action():
    first = load("s20_abstentions.synthetic.json")["abstentions"][0]
    result = normalise_abstention(first, stage="S20")
    assert ("junction_resolving_assay", first["resolves_with"][0]["text"]) in result.action_texts


def test_every_register_row_normalises_to_an_abstention_or_denial_with_its_own_reason_and_never_to_a_result():
    for row in reason_register():
        result = normalise_abstention({"code": row.code, "message": "A fixed test sentence.", "resolves_with": []}, stage=row.stage)
        item = result.abstention or result.denial
        assert item is not None and (result.abstention is None) != (result.denial is None) and item.code in {row.code, row.reason}
        if result.abstention is not None:
            assert result.abstention.reason.value == row.reason


def test_a_long_message_keeps_the_event_id_at_its_end_inside_the_limit():
    entry = dict(load("s20_abstentions.synthetic.json")["abstentions"][0], message="A long fixed sentence. " * 30)
    result = normalise_abstention(entry, stage="S20")
    assert len(result.abstention.detail) == 300 and result.abstention.detail.endswith(f"[event {entry['event']}]")
