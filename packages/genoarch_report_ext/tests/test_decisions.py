"""The settings object, the labels and the options that are not built (R13 brief, item 9)."""

import pytest
from genoarch_report_ext import decisions
from genoarch_report_ext.decisions import BY_ID, DECISIONS, LABEL, Settings, assumed, default_settings, require_built, settings_from
from genoarch_report_ext.errors import REFUSALS, ExtRefused


def test_every_decision_has_a_setting_and_a_default_inside_its_list():
    base = default_settings()
    for record in DECISIONS:
        assert hasattr(base, record.setting)
        assert getattr(base, record.setting) in decisions._ALLOWED[record.setting]
    assert len(BY_ID) == len(DECISIONS)


def test_default_outputs_are_labelled_default_assumed_and_a_changed_value_is_chosen():
    rows = assumed(default_settings(), "D-S16-4", "D-S17-6")
    assert [r["label"] for r in rows] == [LABEL, LABEL]
    changed = assumed(Settings(s16_prefill_mode="display_only"), "D-S16-4")
    assert changed[0]["label"] == "CHOSEN" and changed[0]["choice"] == "display_only"
    assert assumed(Settings(s16_size_cap=8), "D-S16-8")[0]["size_cap"] == 8


@pytest.mark.parametrize(
    "bad", [{"s16_compute_tier": "cloud"}, {"s16_size_cap": 0}, {"s16_size_cap": True}, {"s16_size_cap": 65}, {"s17_ro_crate_version": "2.0"}]
)
def test_a_value_outside_its_list_is_refused(bad):
    with pytest.raises(ExtRefused) as caught:
        Settings(**bad)
    assert caught.value.code == "SETTING_VALUE"


def test_unknown_setting_names_and_non_mappings_are_refused_and_none_gives_defaults():
    assert settings_from(None) == default_settings()
    for bad in ({"nope": 1}, [("s17_core", "share")]):
        with pytest.raises(ExtRefused):
            settings_from(bad)
    assert settings_from({"s16_size_cap": 6}).s16_size_cap == 6


@pytest.mark.parametrize(
    "name,value",
    [
        ("s16_prefill_mode", "clingen_integer_table"),
        ("s16_relatives_data", "store_pseudonymous_pedigree"),
        ("s17_core", "copy"),
        ("s17_status_composer", "s08_reevaluates"), ("s17_status_composer", "none"),
        ("sf4_fragment_status_words", "level2_diagnosis"),
    ],
)
def test_an_option_that_is_not_built_is_refused_and_not_approximated(name, value):
    require_built(default_settings(), name)
    with pytest.raises(ExtRefused) as caught:
        require_built(Settings(**{name: value}), name)
    assert caught.value.code == "OPTION_NOT_BUILT"


def test_refusal_messages_are_fixed_by_the_code_and_repeat_nothing():
    for code, sentence in REFUSALS.items():
        assert str(ExtRefused(code)) == f"{code}: {sentence}"
