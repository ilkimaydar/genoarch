"""An invalid input is refused by place and error type; the value (a variant, a name, free text) is never echoed, by the library or the command line."""

import json

import pytest
from genoarch_mechanism import S06Input
from genoarch_mechanism.__main__ import main
from mech_helpers import EXAMPLES, load_case
from pydantic import ValidationError

SENTINEL = "ZZ-SENTINEL-VALUE-77"


def bad_case(field: str):
    case = load_case()
    if field == "variant":
        case["candidates"][0]["variants"][0]["id"] = SENTINEL
    elif field == "phenotype":
        case["phenotype"]["present"] = [SENTINEL]
    else:
        case["as_of"] = SENTINEL
    return case


@pytest.mark.parametrize("field", ["variant", "phenotype", "as_of"])
def test_library_validation_error_does_not_carry_the_input_value(field):
    with pytest.raises(ValidationError) as caught:
        S06Input.model_validate(bad_case(field))
    assert SENTINEL not in str(caught.value)


def test_command_line_refuses_without_a_traceback_or_the_value(tmp_path, capsys):
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(bad_case("variant")), encoding="utf-8")
    code = main(["run", "--case", str(path), "--examples-dir", str(EXAMPLES)])
    seen = capsys.readouterr()
    assert code == 2 and "input refused" in seen.err
    assert SENTINEL not in seen.err and SENTINEL not in seen.out and "Traceback" not in seen.err
