"""A model that refuses an input names the place and the error type; it does not repeat the value (a gene, a case label or free text)."""
import pytest
from genoarch_routing.contract import S08Input
from pydantic import ValidationError

SENTINEL = "ZZ-SENTINEL-VALUE-77"


@pytest.mark.parametrize("payload", [{"case_id": SENTINEL}, {"case_id": "SYN-0001", "extra_field": SENTINEL}])
def test_library_validation_error_does_not_carry_the_input_value(payload):
    with pytest.raises(ValidationError) as caught:
        S08Input.model_validate(payload)
    assert SENTINEL not in str(caught.value)
