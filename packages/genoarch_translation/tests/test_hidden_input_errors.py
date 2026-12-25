"""A validation error of BlockCase or DossierInput used directly repeats nothing of the typed case id (VER28D-004, VER14-F23).

`assemble_from_dict` already gives a fixed message. A caller that validates one of the two models first, or that logs the exception a refusal was raised
from, would print the sentence and the date that the case-id type exists to keep out, unless the model hides its input in errors (VER15-07: the same
setting that nine entry models carry). The words below are made up.
"""

import pytest
from genoarch_translation import DossierRefused, assemble_from_dict
from genoarch_translation.dossier import DossierInput
from genoarch_translation.inputs import BlockCase
from pydantic import ValidationError

SENTENCE = "Jane Doe born 1980-01-01"
TYPED = ["Jane Doe born 1980-01-01", "born 01/02/1980", "1980-01-01", "SYNTH 1980-01-01 Roe"]
WORDS = ("Jane", "Doe", "Roe", "born", "1980", "01/02")
RAW_CASE = {"profile": "internal", "run_id": "run_SYNTH_0015", "knowledge_asof": "2026-12-23", "run_at": "2026-12-23T12:30:00Z", "pins": {}}


def _texts(error: BaseException) -> str:
    return str(error) + " " + repr(error)


@pytest.mark.parametrize("typed", TYPED)
def test_a_direct_block_case_error_holds_neither_the_name_nor_the_date(typed):
    with pytest.raises(ValidationError) as err:
        BlockCase.model_validate(dict(RAW_CASE, case_id=typed))
    text = _texts(err.value)
    assert not any(word in text for word in WORDS)
    assert "case_id" in text and "input_value" not in text  # the field and the rule stay in the message


@pytest.mark.parametrize("typed", TYPED)
def test_a_direct_dossier_input_error_holds_neither_the_name_nor_the_date(doc, typed):
    doc["case_id"] = typed
    with pytest.raises(ValidationError) as err:
        DossierInput.model_validate(doc)
    text = _texts(err.value)
    assert not any(word in text for word in WORDS)
    assert "case_id" in text and "input_value" not in text


def test_the_error_that_a_dossier_refusal_was_raised_from_holds_neither_the_name_nor_the_date(doc):
    doc["case_id"] = SENTENCE
    with pytest.raises(DossierRefused) as err:
        assemble_from_dict(doc)
    cause = err.value.__cause__
    assert isinstance(cause, ValidationError) and not any(word in _texts(cause) for word in WORDS)
    assert not any(word in _texts(err.value) for word in WORDS)


@pytest.mark.parametrize("model", [BlockCase, DossierInput])
def test_both_models_hide_their_input_in_errors_and_keep_the_other_settings(model):
    config = model.model_config
    assert config.get("hide_input_in_errors") is True
    assert config.get("extra") == "forbid" and config.get("frozen") is True and config.get("populate_by_name") is True


def test_a_valid_block_case_and_dossier_input_are_unchanged(doc):
    assert BlockCase.model_validate(dict(RAW_CASE, case_id="SYNTH-S15-001")).case_id == "SYNTH-S15-001"
    assert DossierInput.model_validate(doc).case_id == doc["case_id"]
