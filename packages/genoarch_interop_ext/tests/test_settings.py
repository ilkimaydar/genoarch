"""Owner decisions: the defaults are the spec's recommended values, every output labels them, and another value changes the output."""

import pytest
from genoarch_interop_ext import CALLER_SET, DECISIONS, DEFAULT_ASSUMED, DEFAULT_SETTINGS, OptionNotBuilt, Settings


def test_every_default_is_the_recommended_value_and_labelled():
    for decision_id, decision in DECISIONS.items():
        assert DEFAULT_SETTINGS.value(decision_id) == decision.recommended
        assert DEFAULT_SETTINGS.basis(decision_id) == DEFAULT_ASSUMED
    assert DEFAULT_SETTINGS.label("D-SF4-4") == [{"decision": "D-SF4-4", "value": "1.3", "basis": "DEFAULT_ASSUMED"}]


def test_another_value_is_labelled_caller_set():
    assert Settings(ro_crate_version="1.2").basis("D-SF4-4") == CALLER_SET
    assert Settings(deprecation_notice_months=24).label("D-SF4-6")[0]["value"] == "24"


@pytest.mark.parametrize(
    ("field", "value", "code"),
    [
        ("casespec_shape", "B", "E_OPTION_NOT_BUILT"),
        ("status_words", "c", "E_OPTION_NOT_BUILT"),
        ("identifier_policy", "public_rest_hgvs", "E_OPTION_NOT_BUILT"),
        ("ro_crate_version", "9.9", "E_OPTION_UNKNOWN"),
        ("casespec_shape", "Z", "E_OPTION_UNKNOWN"),
    ],
)
def test_an_option_that_is_not_built_or_not_listed_is_refused(field, value, code):
    decision_id = next(d.decision_id for d in DECISIONS.values() if d.field == field)
    with pytest.raises(OptionNotBuilt) as info:
        Settings(**{field: value}).require(decision_id)
    assert info.value.code == code and decision_id in str(info.value)


def test_settings_are_frozen():
    with pytest.raises(AttributeError):
        DEFAULT_SETTINGS.ro_crate_version = "1.1"  # type: ignore[misc]
