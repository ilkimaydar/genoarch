"""NOT_BUILT stubs for S12 and S13 (IFC03 row 94, sketch A18): S15 sees all 14 envelopes, and the stubs say nothing about a screen."""

from __future__ import annotations

import copy
from datetime import date

import pytest
from genoarch_handoff_target import HandoffRefused, Settings
from genoarch_handoff_target.stubs import STUB_CODE, complete_envelopes, not_built_envelope
from genoarch_translation import assemble_from_dict
from genoarch_translation.dossier import StageEnvelope

from .helpers import sibling_example

DAY = date(2026, 12, 25)


def example():
    document = sibling_example("genoarch_translation/examples/dossier_input.synthetic.json")
    if document is None:
        pytest.skip("the S15 example folder is not beside this package")
    return copy.deepcopy(document)


def test_a_stub_abstains_with_a_named_code_and_holds_no_screen_result():
    envelope = not_built_envelope("S12", DAY)
    assert envelope.status == "ABSTAINED" and envelope.stage_version == "NOT_BUILT"
    assert envelope.abstentions[0]["code"] == STUB_CODE == "NOT_BUILT"
    assert envelope.payload["stage_not_built"] is True and envelope.payload["outputs"] == []
    assert envelope.pins == [] and envelope.prov_events == [] and envelope.risk_ledger.guarantee == "none"
    assert not_built_envelope("S13", DAY).stage == "S13"


def test_negative_only_s12_and_s13_may_be_stubbed():
    for stage in ("S05", "S09", "S14", "S99"):
        with pytest.raises(HandoffRefused) as caught:
            not_built_envelope(stage, DAY)
        assert caught.value.refusal.code == "HO_ENVELOPE_MISSING"


def test_the_status_of_a_stub_is_a_named_choice_that_changes_the_output():
    default = not_built_envelope("S12", DAY)
    skipped = not_built_envelope("S12", DAY, Settings(stub_status="SKIPPED"))
    assert (default.status, skipped.status) == ("ABSTAINED", "SKIPPED")
    assert default.payload["default_assumed"] != skipped.payload["default_assumed"]
    assert skipped.payload["default_assumed"][0].startswith("DEFAULT_ASSUMED:stub_status=SKIPPED")


def test_s15_assembles_with_the_stubs_in_place_of_the_two_stage_envelopes():
    document = example()
    kept = [item for item in document["envelopes"] if item["stage"] not in ("S12", "S13")]
    day = date.fromisoformat(document["knowledge_asof"])
    envelopes = complete_envelopes([StageEnvelope.model_validate(item) for item in kept], day)
    assert [e.stage for e in envelopes] == [f"S{n:02d}" for n in range(1, 15)]
    assert envelopes[11].stage_version == "NOT_BUILT" and envelopes[12].stage_version == "NOT_BUILT"
    document["envelopes"] = [e.model_dump(mode="json") for e in envelopes]
    dossier = assemble_from_dict(document)
    assert dossier is not None


def test_a_real_envelope_for_s12_is_kept_and_a_duplicate_or_a_gap_is_refused():
    document = example()
    everything = [StageEnvelope.model_validate(item) for item in document["envelopes"]]
    assert [e.stage_version for e in complete_envelopes(everything, DAY)][11] == "0.1.0-spec"
    with pytest.raises(HandoffRefused):
        complete_envelopes([*everything, everything[0]], DAY)
    with pytest.raises(HandoffRefused) as caught:
        complete_envelopes([e for e in everything if e.stage != "S09" and e.stage not in ("S12", "S13")], DAY)
    assert caught.value.refusal.code == "HO_ENVELOPE_MISSING"


CANARY = "CANARY-Q7Z-should-never-be-repeated"


def test_a_refusal_for_a_bad_stage_word_never_repeats_the_word_it_was_given():
    """Review VER18: the README says a refusal detail never repeats an input value; the stage argument of three adapters used to be echoed."""
    from genoarch_handoff_target.to_s15 import skipped_envelope, stage_envelope

    calls = (
        lambda: not_built_envelope(CANARY, DAY),
        lambda: stage_envelope(CANARY, status="SUCCEEDED", version="v1", case_date=DAY),
        lambda: skipped_envelope(CANARY, "HO_UPSTREAM_ABSTAINED", "no direction", version="v1", case_date=DAY),
    )
    for call in calls:
        with pytest.raises(HandoffRefused) as caught:
            call()
        assert CANARY not in str(caught.value) and CANARY not in caught.value.refusal.detail
        assert CANARY not in repr(caught.value.refusal) and caught.value.refusal.to_abstention().detail == caught.value.refusal.detail
