"""VER19-003: a form that breaks the schema abstains with HOLD_SCHEMA and field paths only, as the shipped `triage_raw` does (S19 sections 2 and 7).

Before, `assess_document` let a pydantic ValidationError (a patient-name key, a free-text field, a free-text HPO id) or a KeyError (no `case_spec`) escape.
The shipped triage returns HOLD with the code HOLD_SCHEMA, the paths and no value; the assessment now carries that result and every feed abstains.
Nothing is read from the form.
"""
import json

import pytest
from genoarch_intake_ext import IntakeAssessment, assess_document, assessment_text
from genoarch_schema import triage_raw

from ._helpers import form

SENTINEL_NAME = "Sentinel Person Name"
SENTINEL_TEXT = "sentinel free text about care"


def with_intake_keys():
    doc = form()
    doc["intake"]["patient_name"] = SENTINEL_NAME
    doc["intake"]["prior_tests_extra_method"] = SENTINEL_TEXT
    return doc


def with_free_text_hpo_id():
    doc = form()
    doc["case_spec"]["phenotype_terms"] = [{"hpo_id": SENTINEL_TEXT, "status": "present"}]
    return doc


def without_case_spec():
    doc = form()
    del doc["case_spec"]
    return doc


def with_case_spec_text():
    return {**form(), "case_spec": SENTINEL_TEXT}


def with_intake_text():
    return {**form(), "intake": SENTINEL_TEXT}


def with_extra_case_key():
    doc = form()
    doc["case_spec"]["patient_name"] = SENTINEL_NAME
    return doc


BAD_FORMS = {
    "intake_keys": with_intake_keys,
    "free_text_hpo_id": with_free_text_hpo_id,
    "no_case_spec": without_case_spec,
    "case_spec_is_text": with_case_spec_text,
    "intake_is_text": with_intake_text,
    "extra_case_key": with_extra_case_key,
}


@pytest.mark.parametrize("name", sorted(BAD_FORMS))
def test_a_form_that_breaks_the_schema_abstains_with_hold_schema(name):
    doc = BAD_FORMS[name]()
    out = assess_document(doc)
    assert isinstance(out, IntakeAssessment)
    assert out.verdict == "HOLD" and out.abstention is not None and out.abstention.code == "HOLD_SCHEMA"
    assert out.calibration == "NOT_CALIBRATED_V0" and out.synthetic_notice == "SYNTHETIC, not a real person"
    assert out.spec_hash is None and out.intake_hash is None


@pytest.mark.parametrize("name", sorted(BAD_FORMS))
def test_the_paths_are_those_of_the_shipped_triage_and_no_value_is_echoed(name):
    doc = BAD_FORMS[name]()
    out = assess_document(doc)
    shipped = triage_raw(doc.get("case_spec"), doc.get("intake"))
    assert shipped.abstention is not None and out.abstention is not None
    assert out.abstention.fields == shipped.abstention.fields and out.abstention.fields
    text = assessment_text(out)
    assert SENTINEL_NAME not in text and SENTINEL_TEXT not in text


def test_the_two_paths_named_by_the_specification_example_are_listed():
    out = assess_document(with_intake_keys())
    assert out.abstention is not None and out.abstention.fields == ["intake.patient_name", "intake.prior_tests_extra_method"]
    assert out.intake_supplied is True


def test_a_held_schema_assessment_passes_nothing_on_to_any_consumer():
    out = assess_document(with_intake_keys())
    assert out.s01.terms == [] and out.s01.abstention is not None and out.s01.abstention.code == "ADAPT_INTAKE_HELD"
    assert out.s02.abstention is not None and out.s02.abstention.code == "ADAPT_INTAKE_HELD" and out.s02.thin_tests == []
    assert out.s03.abstention is not None and out.s03.ancestry_source is None and out.s03.family is None
    assert out.s04.abstention is not None and out.s08.abstention is not None
    assert out.next_evidence.items == [] and out.suppressed_request_codes == [] and out.reinterpretation == []
    assert out.restart.tests == [] and out.restart.earliest is None and out.handoff.outcomes == []


def test_the_held_assessment_is_byte_stable_and_a_valid_form_is_not_held():
    first, second = assessment_text(assess_document(with_intake_keys())), assessment_text(assess_document(with_intake_keys()))
    assert first == second and json.loads(first)["abstention"]["code"] == "HOLD_SCHEMA"
    assert assess_document(form()).abstention is None or assess_document(form()).abstention.code != "HOLD_SCHEMA"


def test_the_synthetic_notice_check_still_comes_first():
    doc = without_case_spec()
    del doc["synthetic_notice"]
    with pytest.raises(ValueError):
        assess_document(doc)
