"""The UDPINT code system: one code per method word, the status each method has in S19 section 3, and the published file."""
import json
import re
from pathlib import Path

import pytest
from genoarch_intake_ext import AdapterPolicy
from genoarch_intake_ext.udpint import (
    CODE_PATTERN,
    METHODS,
    STATUS_OF,
    code_for,
    code_system_document,
    code_system_problems,
    ontology_status,
    publish_text,
    uses_local_code,
)

DATA = Path(__file__).resolve().parent.parent / "genoarch_intake_ext" / "data" / "udpint.json"


def test_there_are_sixteen_methods_and_one_distinct_code_for_each():
    assert len(METHODS) == 16 and len({code_for(m) for m in METHODS}) == 16
    assert all(CODE_PATTERN.match(code_for(m)) for m in METHODS) and code_system_problems() == []


def test_a_word_outside_the_case_model_has_no_code():
    with pytest.raises(ValueError):
        code_for("PANEL_OF_WORDS")


@pytest.mark.parametrize(
    ("method", "status"),
    [
        ("EXOME", "OBI_CLASS_REPORTED_FOUND"), ("RNA_SEQ", "OBI_CLASS_REPORTED_FOUND"), ("TARGETED_PANEL", "SEARCHED_NO_MATCH"),
        ("SANGER_SINGLE_GENE", "SEARCHED_NO_MATCH"), ("KARYOTYPE", "SEARCHED_NO_MATCH"), ("MLPA_OR_TARGETED_CNV", "SEARCH_ERRORED"),
        ("CMA", "SEARCH_ERRORED"), ("FISH", "NOT_SEARCHED"), ("UNKNOWN", "NOT_SEARCHED"),
    ],
)
def test_each_method_has_the_status_the_spec_reports(method, status):
    assert ontology_status(method) == status
    assert uses_local_code(method) == (status != "OBI_CLASS_REPORTED_FOUND")


def test_the_statuses_name_only_methods_of_the_case_model():
    assert set(STATUS_OF) <= set(METHODS)


def test_the_published_file_equals_the_generated_text():
    assert DATA.read_text(encoding="utf-8") == publish_text()
    assert json.loads(DATA.read_text(encoding="utf-8"))["system"] == "UDPINT"


def test_no_ontology_identifier_is_written_because_the_spec_names_none():
    text = publish_text()
    assert not re.search(r"\bOBI[:_][0-9]{4,}", text) and "UNVERIFIED" in text


def test_the_ownership_default_is_labelled_and_another_value_changes_the_file():
    default = code_system_document()["status"]
    other = code_system_document(AdapterPolicy(udpint_status="OWNER_UNDECIDED"))["status"]
    assert "DEFAULT_ASSUMED" in default and "D-S19-4" in default and other != default and "DEFAULT_ASSUMED" not in other
    assert publish_text(AdapterPolicy(udpint_status="OWNER_UNDECIDED")) != publish_text()


def test_the_licence_stays_unverified():
    assert code_system_document()["licence"] == "UNVERIFIED"
