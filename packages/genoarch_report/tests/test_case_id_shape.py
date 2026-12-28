"""The case id of the report is an identifier, never a sentence or a date (VER28D-001, the report half of VER14-F23).

The report package keeps a local copy of the case-id type of `genoarch_translation`: its library may import only the standard library, pydantic and the named
sibling packages (test_hygiene), so it cannot import the translation package. The agreement test below compares the two shapes on one list of probes, so
a change made to one copy and not to the other fails here.
"""

from __future__ import annotations

import json

import pytest
from genoarch_report import Report, model
from genoarch_translation import models as translation_models
from pydantic import TypeAdapter, ValidationError

from ._helpers import EXAMPLES, assemble, codes

SENTENCE = "Jane Doe born 1980-01-01"  # synthetic: a made-up name and a date
FIXED_INPUT = "Report not assembled: the input does not fit the S17 contract (field /case_id)."
FIXED_SIGNOFF = "Report not assembled: a sign-off record does not fit the S17 contract (field /signoffs/0/case_id)."
TYPED_TEXT = ("Jane", "Doe", "born", "1980", "01/02")
BAD = [
    SENTENCE,
    "1980-01-01",
    "SYNTH-1980-01-01",
    "born 01/02/1980",
    "01/02/1980",
    "SYNTH 001",
    "SYNTH-001\n",
    " SYNTH-001",
    "",
    "S-" * 32 + "S",
    "-SYNTH",
]
GOOD = ["SYNTH-CASE-0001", "SYNTH-S15-001", "SYNTH:case_1", "case.A-2", "a", "S-" * 32, "A" * 64, "run/7"]


def golden_report():
    return json.loads((EXAMPLES / "s17_report.synthetic.json").read_text(encoding="utf-8"))


def _text(refusals):
    return " ".join(f"{r.code} {r.message} {r.pointer}" for r in refusals)


@pytest.mark.parametrize("value", BAD)
def test_a_case_id_that_is_a_sentence_or_a_date_is_refused_with_a_fixed_message(value):
    report, refusals = assemble(lambda raw: raw.__setitem__("case_id", value))
    assert report is None and codes(refusals) == ["INPUT"]
    assert [r.message for r in refusals] == [FIXED_INPUT] and [r.pointer for r in refusals] == ["/case_id"]
    assert not any(word in _text(refusals) for word in TYPED_TEXT)


@pytest.mark.parametrize("value", [SENTENCE, "01/02/1980", ""])
def test_a_sign_off_that_carries_such_a_case_id_is_refused_with_a_fixed_message(value):
    report, refusals = assemble(lambda raw: raw["signoffs"][0].__setitem__("case_id", value))
    assert report is None and codes(refusals) == ["SIGNOFF"]
    assert [r.message for r in refusals] == [FIXED_SIGNOFF]
    assert not any(word in _text(refusals) for word in TYPED_TEXT)


@pytest.mark.parametrize("value", GOOD)
def test_an_identifier_shaped_case_id_is_accepted_and_printed_as_given(value):
    def change(raw):
        raw["case_id"] = value
        for record in raw["signoffs"]:
            record["case_id"] = value

    report, refusals = assemble(change)
    assert report is not None and refusals == [] and report.header.case_id == value


def test_a_stored_report_whose_header_holds_a_sentence_does_not_fit_the_typed_contract():
    # The golden report carries a `_label` note that `Report` refuses on its own (extra_forbidden), which would pass this test even if `Header.case_id` were
    # plain text (VER30C-001). The note is dropped, the rest is shown to validate, and the refusal must lie at the header's case id.
    stored = {key: value for key, value in golden_report().items() if not key.startswith("_")}
    assert Report.model_validate(stored).header.case_id == "SYNTH-CASE-0001"
    stored["header"]["case_id"] = SENTENCE
    with pytest.raises(ValidationError) as err:
        Report.model_validate(stored)
    assert [error["loc"] for error in err.value.errors()] == [("header", "case_id")]


def test_the_example_input_and_the_golden_report_keep_the_shape():
    assert golden_report()["header"]["case_id"] == "SYNTH-CASE-0001" and (EXAMPLES / "s17_input.synthetic.json").exists()


# ----------------------------------------------------------------------------------------------------------------- the two copies agree
def _accepts(adapter, value):
    try:
        adapter.validate_python(value)
    except ValidationError:
        return False
    return True


def test_the_report_copy_and_the_translation_type_accept_and_refuse_the_same_strings():
    mine, theirs = TypeAdapter(model.CaseId), TypeAdapter(translation_models.CaseId)
    probes = BAD + GOOD + ["A" * 65, "x" * 64 + "\n", "ID#1", "a b", "é1", "2026-12-25", "SYNTH-2026-12-25-A", "12/25/26", "0123456789", "a" * 64]
    assert [_accepts(mine, p) for p in probes] == [_accepts(theirs, p) for p in probes]
    assert [p for p in probes if _accepts(mine, p)] == [p for p in probes if _accepts(theirs, p)]


def test_the_two_copies_hold_the_same_pattern_and_the_same_date_shape():
    assert model.CASE_ID_PATTERN == next(m.pattern for m in translation_models.CaseId.__metadata__ if hasattr(m, "pattern"))
    assert model.CASE_ID_DATE_SHAPE.pattern == translation_models._DATE_SHAPE.pattern
