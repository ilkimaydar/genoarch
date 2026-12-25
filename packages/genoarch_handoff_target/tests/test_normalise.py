"""Abstentions at the A10 boundary (IFC03 rows 8 to 18; AM19): shape normalisation, denial codes and the payload-or-abstention rule."""

from __future__ import annotations

import pytest
from genoarch_handoff_target import HandoffRefused, Settings
from genoarch_handoff_target.gate import is_stopped, normalise_abstention, split_reason, to_stage_result
from genoarch_schema import DeterminismClass
from genoarch_schema.runs import Denial

from .helpers import s09_outputs, s11_output


def test_a_real_s09_abstention_is_cut_to_the_limit_and_keeps_the_full_message():
    item = s09_outputs()[2]["abstentions"][0]
    assert len(item["message"]) > 300
    normal = normalise_abstention(item)
    assert len(normal.abstention.detail) <= 300
    assert normal.detail_truncated and normal.original_detail_chars == len(item["message"])
    assert normal.full_message == item["message"]
    assert normal.abstention.reason.value == "evidence_conflict"
    assert normal.abstention.code == item["code"]
    assert all(action.action == action.action.lower() for action in normal.abstention.resolves_with)


def test_a_prose_action_without_a_token_is_dropped_and_counted_not_invented():
    item = {"reason": "no_evidence_found", "code": "X1", "message": "short", "resolves_with": [{"action": "Provide more data now", "text": "free text"}]}
    normal = normalise_abstention(item)
    assert normal.abstention.resolves_with == [] and normal.dropped_actions == 1
    mapped = normalise_abstention(item, prose_to_token={"Provide more data now": "provide_data"})
    assert [action.action for action in mapped.abstention.resolves_with] == ["provide_data"]


def test_an_s11_abstention_with_string_actions_is_read_through_the_mapping():
    item = {"reason": "below_threshold", "detail_code": "NO_FLOOR", "message": "no calibrated floor", "resolves_with": ["supply_calibration"]}
    normal = normalise_abstention(item)
    assert normal.abstention.code == "NO_FLOOR"
    assert [action.action for action in normal.abstention.resolves_with] == ["supply_calibration"]


def test_licence_and_credit_reasons_are_denials_not_abstentions():
    """VER16-07: IMP44 writes licence_forbids as an abstention reason; the A10 schema has it as a denial code."""
    for word in ("licence_forbids", "insufficient_credits"):
        result = split_reason({"reason": word, "message": "not allowed under the licence of a source"})
        assert isinstance(result, Denial) and result.code == word
    with pytest.raises(HandoffRefused):
        normalise_abstention({"reason": "licence_forbids", "message": "x"})


def test_an_unknown_reason_word_is_refused():
    with pytest.raises(HandoffRefused) as caught:
        normalise_abstention({"reason": "no_such_reason", "message": "x"})
    assert caught.value.refusal.code == "HO_BAD_SHAPE"


def test_is_stopped_reads_the_decision_and_the_direction():
    outputs = s09_outputs()
    assert [is_stopped(o) for o in outputs] == [False, False, True, True]


def test_the_stage_result_holds_a_payload_or_an_abstention_never_both():
    proceed, abstain = s09_outputs()[0], s09_outputs()[2]
    ran = to_stage_result("S09", proceed, version="0.1.0", stage_input={"case": "SYN-001"}, determinism_class=DeterminismClass.EXACT)
    assert ran.result.payload is not None and ran.result.abstention is None and not ran.stopped
    flagged = to_stage_result("S09", abstain, version="0.1.0", stage_input={"case": "SYN-001"})
    assert flagged.stopped and flagged.result.payload is not None and flagged.result.abstention is None
    assert flagged.result.payload["stage_flag"] == "abstained" and flagged.abstention is not None
    sidecar = to_stage_result("S09", abstain, version="0.1.0", stage_input={"case": "SYN-001"}, settings=Settings(partial_panels="sidecar"))
    assert sidecar.result.abstention is not None and sidecar.result.payload is None
    assert sidecar.sidecar.get("panels") is not None


def test_the_default_assumed_choice_for_partial_panels_changes_the_output():
    abstain = s09_outputs()[2]
    flagged = to_stage_result("S09", abstain, version="0.1.0", stage_input={"case": "SYN-001"}, settings=Settings(partial_panels="payload_flag"))
    sidecar = to_stage_result("S09", abstain, version="0.1.0", stage_input={"case": "SYN-001"}, settings=Settings(partial_panels="sidecar"))
    assert flagged.result != sidecar.result and flagged.sidecar != sidecar.sidecar
    assert any("partial_panels=payload_flag" in label for label in flagged.default_assumed)
    assert any("partial_panels=sidecar" in label for label in sidecar.default_assumed)


def test_an_s11_output_that_ran_becomes_a_payload_result():
    result = to_stage_result("S11", s11_output(), version="0.1.0", stage_input={"case": "SYN-001"})
    assert result.result.payload is not None
