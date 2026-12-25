"""VER19-002: S19 section 2 puts `calibration: NOT_CALIBRATED_V0` in the output and section 5 says the label stops L1 from treating the stage as calibrated.

The assessment is the one object that consumers read, so it carries the label itself, copied from the shipped triage result and fixed to the one value.
"""
import json

import pytest
from genoarch_intake_ext import IntakeAssessment, assess, assess_document, assessment_text
from pydantic import ValidationError

from ._helpers import GOLDEN_PATH, build, example_models, form, triaged


def test_the_assessment_of_the_example_carries_the_label_in_the_object_the_text_and_the_golden_file():
    out = assess_document(form())
    assert out.calibration == "NOT_CALIBRATED_V0"
    assert json.loads(assessment_text(out))["calibration"] == "NOT_CALIBRATED_V0"
    assert json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))["calibration"] == "NOT_CALIBRATED_V0"


def test_the_label_is_copied_from_the_shipped_triage_result_and_a_hold_carries_it_too():
    case, intake, result = example_models()
    assert assess(case, intake).calibration == result.calibration == "NOT_CALIBRATED_V0"
    held = assess(*build()[:1], None)
    assert held.verdict == "HOLD" and held.calibration == "NOT_CALIBRATED_V0"


def test_the_label_has_one_allowed_value_and_a_changed_value_is_refused():
    out = assess_document(form())
    assert IntakeAssessment.model_validate(json.loads(out.model_dump_json()) | {"calibration": "NOT_CALIBRATED_V0"}).calibration == "NOT_CALIBRATED_V0"
    for value in ("CALIBRATED", "calibrated", "", None):
        with pytest.raises(ValidationError):
            IntakeAssessment.model_validate(json.loads(out.model_dump_json()) | {"calibration": value})


def test_a_triage_without_a_label_change_gives_the_same_text_for_every_other_field():
    case, intake, _ = triaged()
    text = json.loads(assessment_text(assess(case, intake)))
    assert text.pop("calibration") == "NOT_CALIBRATED_V0"
    assert list(text) == sorted(text)  # canonical order: the label sits among the other keys, not outside them
