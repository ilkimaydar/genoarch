"""NEW15-IMP101-01: the model refuses a boolean for platform_uses.sharing_level, exactly as the committed schema does.

Python reads False as 0 and True as 1, so a field typed as a Literal of integers let a boolean through: the model took false and, for a
record whose real level is 1, also true, while the exported schema (an enum of integers) refused both. The README says that a boolean is
refused where an integer is meant.
"""
import json

import pytest
from genoarch_schema._types import safe_error_paths
from genoarch_schema.governance import GovernanceRecord
from pydantic import ValidationError

from ._contracts import model_accepts, put, schema_accepts
from ._fixtures import load_cgr

PATH = "platform_uses.sharing_level"
RECORDS = ["c1_deidentified", "c0_public_case"]  # the real level is 0 in the first and 1 in the second


@pytest.mark.parametrize("value", [False, True])
@pytest.mark.parametrize("name", RECORDS)
def test_a_boolean_sharing_level_is_refused_by_the_model_as_by_the_schema(name, value):
    data = put(load_cgr(name), PATH, value)
    assert not schema_accepts("GovernanceRecord", data)
    assert not model_accepts("GovernanceRecord", data)


@pytest.mark.parametrize("value", ["false", "true"])
@pytest.mark.parametrize("name", RECORDS)
def test_a_json_boolean_is_refused_too_when_the_record_comes_in_as_text(name, value):
    marker = '"sharing_level": '
    text = json.dumps(put(load_cgr(name), PATH, None))
    assert marker + "null" in text
    with pytest.raises(ValidationError):
        GovernanceRecord.model_validate_json(text.replace(marker + "null", marker + value))


@pytest.mark.parametrize("name", RECORDS)
def test_the_refusal_names_the_field_and_never_the_value(name):
    with pytest.raises(ValidationError) as caught:
        GovernanceRecord.model_validate(put(load_cgr(name), PATH, False))
    assert safe_error_paths(caught.value) == [PATH]
    assert "input_value" not in str(caught.value)


@pytest.mark.parametrize("name", RECORDS)
def test_the_level_the_record_really_has_stays_accepted_by_both(name):
    record = load_cgr(name)
    assert isinstance(record["platform_uses"]["sharing_level"], int) and not isinstance(record["platform_uses"]["sharing_level"], bool)
    assert model_accepts("GovernanceRecord", record) and schema_accepts("GovernanceRecord", record)


@pytest.mark.parametrize("value", [3, -1])
@pytest.mark.parametrize("name", RECORDS)
def test_a_level_outside_zero_to_two_is_still_refused_by_both(name, value):
    data = put(load_cgr(name), PATH, value)
    assert not model_accepts("GovernanceRecord", data) and not schema_accepts("GovernanceRecord", data)
