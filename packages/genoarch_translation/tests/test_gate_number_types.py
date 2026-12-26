"""A text token in a number that the cascade reads from S05 is refused with the fixed S15-REFUSE-INPUT message, not raised as a pydantic error (VER28D-009).

The assembler passed the gate confidence, threshold and target risk (and the nota mass) to `Measured` without a type check, so a text token gave a raw
`ValidationError` that repeated the token (IMP92 named the defect in its report and no tracker row carried it). The refusal names the field path and never
the value.
"""

import pytest
from genoarch_translation import DossierRefused, assemble_from_dict
from pydantic import ValidationError

CANARY = "ZQXCANARY_text_token"
# field, the part of the S05 payload that holds it ("" for the payload itself), the name in the message, the pointer below /envelopes/S05/payload
FIELDS = [
    ("confidence", "gate", "gate confidence", "gate/confidence"),
    ("threshold", "gate", "gate threshold", "gate/threshold"),
    ("target_risk", "gate", "gate target risk", "gate/target_risk"),
    ("nota_mass", "", "nota mass", "nota_mass"),
]
# NaN and the two infinities are read by Python's json and reach `Measured` as floats, so they are refused here as well (VER30C-004)
NOT_NUMBERS = [CANARY, "0.9", "", None, True, [0.9], {"value": 0.9}, float("nan"), float("inf"), float("-inf")]
MESSAGE = "Dossier not assembled: stage S05 sent a {name} that is not a number. A stage that did not run must still send a result record that says so."


def _holder(doc, part):
    payload = next(e for e in doc["envelopes"] if e["stage"] == "S05")["payload"]
    return payload[part] if part else payload


@pytest.mark.parametrize("field,part,name,path", FIELDS)
@pytest.mark.parametrize("token", NOT_NUMBERS, ids=repr)
def test_a_number_that_is_not_a_number_is_refused_with_the_fixed_message(doc, field, part, name, path, token):
    _holder(doc, part)[field] = token
    with pytest.raises(DossierRefused) as err:
        assemble_from_dict(doc)
    refused = err.value
    assert refused.code == "S15-REFUSE-INPUT" and refused.pointer == f"/envelopes/S05/payload/{path}"
    assert refused.message == MESSAGE.format(name=name) and len(refused.refusals) == 1
    assert refused.__cause__ is None and not isinstance(refused, ValidationError)


@pytest.mark.parametrize("field,part,name,path", FIELDS)
def test_the_text_token_is_never_printed(doc, field, part, name, path):
    _holder(doc, part)[field] = CANARY
    with pytest.raises(DossierRefused) as err:
        assemble_from_dict(doc)
    text = " ".join([str(err.value), repr(err.value), err.value.message, err.value.pointer] + [f"{r.message} {r.pointer}" for r in err.value.refusals])
    assert "ZQXCANARY" not in text


@pytest.mark.parametrize("field", ["confidence", "threshold", "target_risk"])
def test_a_missing_gate_number_keeps_its_own_refusal(doc, field):
    del _holder(doc, "gate")[field]
    with pytest.raises(DossierRefused) as err:
        assemble_from_dict(doc)
    assert err.value.pointer == "/envelopes/S05/payload/gate" and "no gate with confidence, threshold and target risk" in err.value.message


def test_the_example_numbers_are_still_read(doc, dossier):
    gate = _holder(doc, "gate")
    assert dossier.cascade.gate_confidence.value == gate["confidence"]
    assert dossier.cascade.gate_threshold.value == gate["threshold"]
    assert dossier.cascade.target_risk.value == gate["target_risk"]
    assert dossier.cascade.nota_mass.value == _holder(doc, "")["nota_mass"]


def test_an_int_too_large_for_a_float_is_still_read_not_raised_as_an_overflow(doc):
    """`Measured` reads a huge int as an int; a bare `math.isfinite` on it would raise OverflowError, so the finite test is for floats only (VER30C-004)."""
    _holder(doc, "gate")["confidence"] = 10**400
    dossier = assemble_from_dict(doc)
    assert dossier.cascade.gate_confidence.value == 10**400 and isinstance(dossier.cascade.gate_confidence.value, int)


@pytest.mark.parametrize("field,part,name,path", FIELDS)
@pytest.mark.parametrize("number", [0, 1, 0.5])
def test_an_int_or_a_float_is_still_read(doc, field, part, name, path, number):
    _holder(doc, part)[field] = number
    try:
        assemble_from_dict(doc)
    except DossierRefused as refused:  # another rule may still refuse the value (for example an answered gate below its threshold), but never the type
        assert "is not a number" not in refused.message
