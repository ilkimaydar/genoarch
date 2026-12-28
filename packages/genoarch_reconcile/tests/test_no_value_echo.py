"""An invalid input is refused by place and error type; the value (a genotype, a name, free text) is never echoed, by the library or the command line."""
import json

import pytest
from _util import example
from genoarch_reconcile import S05Input, S6aInput
from genoarch_reconcile.__main__ import main
from pydantic import ValidationError

SENTINEL = "ZZ-SENTINEL-VALUE-77"


def test_library_validation_error_does_not_carry_the_input_value():
    doc = {**example("s05_abstained.input.json"), "variants": [SENTINEL]}
    with pytest.raises(ValidationError) as caught:
        S05Input(**doc)
    assert SENTINEL not in str(caught.value) and "input_value" not in str(caught.value)


def test_library_validation_error_of_6a_does_not_carry_the_input_value():
    with pytest.raises(ValidationError) as caught:
        S6aInput.model_validate({**example("6a.input.json"), "variant_id": SENTINEL})
    assert SENTINEL not in str(caught.value)


@pytest.mark.parametrize("step", ["reconcile", "6a"])
def test_command_line_refuses_without_a_traceback_or_the_value(step, tmp_path, capsys):
    if step == "reconcile":
        doc = {**example("s05_abstained.input.json"), "variants": [SENTINEL]}
    else:
        doc = {**example("6a.input.json"), "variant_id": SENTINEL}
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(doc), encoding="utf-8")
    code = main([step, str(path)])
    seen = capsys.readouterr()
    assert code == 2 and "input refused" in seen.err
    assert SENTINEL not in seen.err and SENTINEL not in seen.out and "Traceback" not in seen.err
