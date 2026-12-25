"""A gate that says answered while its confidence is below its own threshold is refused (VER14-F09; S05 section 5: answer only if confidence >= tau)."""

from __future__ import annotations

from ._helpers import assemble, built, codes, envelope


def _gate(**fields):
    def mutate(raw):
        envelope(raw, "S05")["payload"]["gate"].update(fields)

    return mutate


def test_answered_with_confidence_below_threshold_is_refused_as_an_input_contradiction():
    report, refusals = assemble(_gate(confidence=0.2, threshold=0.78))
    assert report is None
    assert codes(refusals) == ["INPUT"]
    assert [r.pointer for r in refusals] == ["S05/payload/gate"]


def test_the_refusal_names_the_rule_and_repeats_no_number_of_the_gate():
    _, refusals = assemble(_gate(confidence=0.2123456, threshold=0.7812345))
    text = " ".join(r.message + r.pointer for r in refusals)
    assert "threshold" in text and "0.2123456" not in text and "0.7812345" not in text


def test_the_smallest_step_below_the_threshold_is_refused_and_equality_is_accepted():
    assert assemble(_gate(confidence=0.7799999, threshold=0.78))[0] is None
    assert built(_gate(confidence=0.78, threshold=0.78)).verdict.status in ("answered", "candidate")


def test_a_withheld_gate_below_its_threshold_is_not_a_contradiction():
    def withheld(raw):
        _gate(answered=False, withheld_because="below_threshold", confidence=0.6)(raw)
        envelope(raw, "S05")["status"] = "ABSTAINED"
        envelope(raw, "S08")["payload"]["cascade_status"] = "ABSTAINED"
        envelope(raw, "S08")["payload"]["status"] = "ABSTAINED"

    assert built(withheld).verdict.answer_withheld
