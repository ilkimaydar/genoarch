"""A forbidden key inside a stage payload is refused, not dropped by the payload view (VER14-F22; S17 section 2: no diagnosis, dose or recommendation field)."""

from __future__ import annotations

import pytest

from ._helpers import assemble, built, codes, envelope

STAGES = ["S04", "S05", "S06", "S07", "S08"]
TYPED = "ZQXTYPEDVALUE"


@pytest.mark.parametrize("stage", STAGES)
@pytest.mark.parametrize("key", ["diagnosis", "recommendation", "Dose", "free_text", "email"])
def test_a_forbidden_key_at_the_top_of_a_payload_is_refused(stage, key):
    def add(raw):
        envelope(raw, stage)["payload"][key] = TYPED

    report, refusals = assemble(add)
    assert report is None
    assert "FORBIDDEN" in codes(refusals)
    assert all(r.pointer.startswith(f"{stage}/payload") for r in refusals if r.code.endswith("FORBIDDEN"))


def test_a_forbidden_key_inside_a_nested_record_is_refused():
    def hypothesis(raw):
        envelope(raw, "S05")["payload"]["hypotheses"][0]["recommendation"] = TYPED

    def evidence(raw):
        envelope(raw, "S05")["payload"]["next_evidence"][0]["interpretation"] = TYPED

    for mutate in (hypothesis, evidence):
        report, refusals = assemble(mutate)
        assert report is None and "FORBIDDEN" in codes(refusals)


def test_the_refusal_repeats_neither_the_typed_value_nor_a_caller_key_outside_the_closed_list():
    def add(raw):
        envelope(raw, "S08")["payload"]["note_" + TYPED] = {"diagnosis": TYPED}

    _, refusals = assemble(add)
    text = " ".join(r.message + r.pointer for r in refusals)
    assert refusals and TYPED not in text


def test_one_refusal_per_stage_and_key_and_the_example_is_untouched():
    def twice(raw):
        envelope(raw, "S05")["payload"]["hypotheses"][0]["diagnosis"] = TYPED
        envelope(raw, "S05")["payload"]["hypotheses"][1]["diagnosis"] = TYPED

    _, refusals = assemble(twice)
    assert [r.code for r in refusals].count("S17-REFUSE-FORBIDDEN") == 1
    assert built().verdict.status == "candidate"
