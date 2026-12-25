"""VER11-008: the error text of the input models does not repeat the value that a caller typed.

Declared and LabQc take values from a person; a typed sentence or number must not come back inside the text of the validation error (pydantic prints it
as input_value=... unless the model hides it). A MARKER string stands for typed text. Every input is SYNTHETIC.
"""

import pytest
from genoarch_variants import Declared, LabQc, PedMember, QcThresholds
from genoarch_variants.models import S02Report
from pydantic import ValidationError

TYPED = "MARKER take 5 mg daily"


@pytest.mark.parametrize(
    "make,field",
    [
        pytest.param(lambda: Declared(build=TYPED), "build", id="declared-build"),
        pytest.param(lambda: Declared(sex=TYPED), "sex", id="declared-sex"),
        pytest.param(lambda: QcThresholds(eps0=TYPED), "eps0", id="thresholds-text-for-a-number"),
        pytest.param(lambda: PedMember(id="SYN_PROBAND", father=7), "father", id="pedigree-member-father-not-text"),
    ],
)
def test_a_validation_error_names_the_field_and_never_the_typed_value(make, field):
    with pytest.raises(ValidationError) as caught:
        make()
    text = str(caught.value)
    assert field in text and "MARKER" not in text and "5 mg" not in text and "input_value" not in text


def test_a_number_out_of_range_is_not_repeated_either():
    with pytest.raises(ValidationError) as caught:
        LabQc(contamination=5.5)
    text = str(caught.value)
    assert "contamination" in text and "5.5" not in text and "input_value" not in text


def test_every_model_of_the_package_hides_its_input_in_errors():
    # the setting sits on the shared base class, so a model added later has it too
    assert Declared.model_config.get("hide_input_in_errors") is True and S02Report.model_config.get("hide_input_in_errors") is True
    assert Declared.model_config.get("extra") == "forbid" and Declared.model_config.get("frozen") is True  # the old settings are kept
