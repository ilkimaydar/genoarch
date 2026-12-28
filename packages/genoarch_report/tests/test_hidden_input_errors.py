"""A validation error of a report model used directly repeats nothing of the typed case id in its printed text, `str()` and `repr()` (VER30C-002; the report
half of VER28D-004 and VER14-F23).

`assemble_or_refuse` already gives a fixed message that names the field only. A caller that validates `S17Input`, `SignOff` or `Header` first, or that logs
the exception it got, would print the sentence and the date that the case-id type exists to keep out, unless the base class `Strict` hides the input in
errors (the same setting that `genoarch_translation` sets on `BlockCase` and `DossierInput`). The setting hides the input from the printed text only:
`errors()` still has the key `input` with the typed text and `json()` carries it too (VER33C-006), so a caller that serialises either must drop that key
itself. No source of this package reads or prints it: an error is read for its `loc` (`error_pointers` in inputs.py, used by verify.py and assemble.py) and, in
verify.py, its `type`. The words below are made up.
"""

from __future__ import annotations

import json

import pytest
from genoarch_report.model import Header, S17Input, SignOff, Strict
from pydantic import ValidationError

from ._helpers import EXAMPLES, load_input

SENTENCE = "Jane Doe born 1980-01-01"  # synthetic: a made-up name and a date
TYPED = [SENTENCE, "born 01/02/1980", "1980-01-01", "SYNTH 1980-01-01 Roe"]
WORDS = ("Jane", "Doe", "Roe", "born", "1980", "01/02")


def _texts(error: BaseException) -> str:
    return str(error) + " " + repr(error)


def _golden_header() -> dict:
    return json.loads((EXAMPLES / "s17_report.synthetic.json").read_text(encoding="utf-8"))["header"]


def _input() -> dict:
    """The example input without its top-level `_label` note, which `S17Input` refuses on its own (extra_forbidden)."""
    return {key: value for key, value in load_input().items() if not key.startswith("_")}


def _input_with(typed: str) -> dict:
    raw = _input()
    raw["case_id"] = typed
    return raw


def _signoff_with(typed: str) -> dict:
    record = load_input()["signoffs"][0]
    record["case_id"] = typed
    return record


def _header_with(typed: str) -> dict:
    header = _golden_header()
    header["case_id"] = typed
    return header


CASES = [(S17Input, _input_with), (SignOff, _signoff_with), (Header, _header_with)]


@pytest.mark.parametrize("typed", TYPED)
@pytest.mark.parametrize("model,make", CASES, ids=[model.__name__ for model, _ in CASES])
def test_a_direct_error_holds_neither_the_name_nor_the_date(model, make, typed):
    with pytest.raises(ValidationError) as err:
        model.model_validate(make(typed))
    assert [error["loc"][-1] for error in err.value.errors()] == ["case_id"]  # the one error is the case id, not an unrelated key
    text = _texts(err.value)
    assert not any(word in text for word in WORDS)
    assert "case_id" in text and "input_value" not in text  # the field and the rule stay in the message


@pytest.mark.parametrize("model", [Strict, S17Input, SignOff, Header])
def test_the_base_class_and_its_users_hide_their_input_in_errors_and_keep_the_other_settings(model):
    config = model.model_config
    assert config.get("hide_input_in_errors") is True
    assert config.get("extra") == "forbid" and config.get("frozen") is True


def test_a_valid_input_sign_off_and_header_are_unchanged():
    raw = _input()
    assert S17Input.model_validate(raw).case_id == raw["case_id"]
    assert SignOff.model_validate(raw["signoffs"][0]).case_id == raw["signoffs"][0]["case_id"]
    assert Header.model_validate(_golden_header()).case_id == "SYNTH-CASE-0001"
