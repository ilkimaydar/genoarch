"""VER19-015: an input with neither case text nor HPO terms is refused when `S01Input` is built, and the README says so.

`run_step1` takes an `S01Input`, so no abstention record can exist for such a form: the refusal is a pydantic ValidationError that carries the rule text
S1X-01 and no input value. A caller that wants an abstention for an empty form checks the two fields before it builds the input. The exception to the
abstention rule is documented and pinned here; it is not turned into a record.
"""
from pathlib import Path

import pytest
from genoarch_phenotyping_ext import S01Input
from genoarch_phenotyping_ext.models import EXT_RULES
from pydantic import ValidationError

README = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
SENTINEL_CASE = "SENTINEL-CASE-IDENTIFIER"
BASE = {"case_id": SENTINEL_CASE, "alpha": 0.1, "consent": {"send_text_to_server": False}}


@pytest.mark.parametrize("extra", [{}, {"clinical_text": ""}, {"clinical_text": "  \n\t "}, {"hpo_terms": []}, {"clinical_text": None, "hpo_terms": []}])
def test_neither_text_nor_terms_is_refused_with_the_rule_text_and_no_input_value(extra):
    with pytest.raises(ValidationError) as caught:
        S01Input.model_validate({**BASE, **extra})
    message = str(caught.value)
    assert EXT_RULES["S1X-01"] in message
    assert SENTINEL_CASE not in message and "input_value" not in message


def test_one_of_the_two_is_enough():
    assert S01Input.model_validate({**BASE, "clinical_text": "x"}).hpo_terms == []
    assert S01Input.model_validate({**BASE, "hpo_terms": [{"id": "HP:0001250"}]}).clinical_text is None


def test_the_readme_documents_the_exception_to_the_abstention_rule():
    assert "neither case text nor HPO terms" in README
    for needle in ("S1X-01", "ValidationError", "no abstention record", "VER19-015"):
        assert needle in README, needle
