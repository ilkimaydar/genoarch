"""NEW15-IMP101-01, sibling hole: the model refuses a number for report.hpo_terms_checked_against_release, as the committed schema does.

The sibling check of the sharing-level fix (the same Literal equality in the other direction) found one more field where the model is looser
than the exported schema: Python reads 0 as False, so a field typed Literal[False] took the integer 0 and the float 0.0, while the schema
(const false, a boolean) refuses them. The flag is the importer's statement that no HPO term was checked against a release.
"""
import json

import pytest
from genoarch_schema._types import safe_error_paths
from genoarch_schema.phenopacket import ImportResult
from pydantic import ValidationError

from ._contracts import DELETE, EXAMPLES, model_accepts, put, schema_accepts

PATH = "report.hpo_terms_checked_against_release"


@pytest.mark.parametrize("value", [0, 0.0])
def test_a_number_zero_for_the_flag_is_refused_by_the_model_as_by_the_schema(value):
    data = put(EXAMPLES["ImportResult"], PATH, value)
    assert not schema_accepts("ImportResult", data)
    assert not model_accepts("ImportResult", data)


def test_the_integer_zero_is_refused_too_when_the_result_comes_in_as_json_text():
    marker = '"hpo_terms_checked_against_release": '
    text = json.dumps(put(EXAMPLES["ImportResult"], PATH, None))
    assert marker + "null" in text
    with pytest.raises(ValidationError):
        ImportResult.model_validate_json(text.replace(marker + "null", marker + "0"))


def test_the_refusal_names_the_field_and_never_the_value():
    with pytest.raises(ValidationError) as caught:
        ImportResult.model_validate(put(EXAMPLES["ImportResult"], PATH, 0))
    assert safe_error_paths(caught.value) == [PATH]
    assert "input_value" not in str(caught.value)


@pytest.mark.parametrize("value", [False, DELETE])
def test_false_and_an_omitted_flag_stay_accepted_by_both(value):
    data = put(EXAMPLES["ImportResult"], PATH, value)
    assert model_accepts("ImportResult", data) and schema_accepts("ImportResult", data)


@pytest.mark.parametrize("value", [True, 1, 1.0, "false", None])
def test_every_other_value_stays_refused_by_both(value):
    data = put(EXAMPLES["ImportResult"], PATH, value)
    assert not model_accepts("ImportResult", data) and not schema_accepts("ImportResult", data)
