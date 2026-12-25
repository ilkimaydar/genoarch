"""DEFAULT_ASSUMED machinery: labels, ids, validation, and that another value changes a label."""

import pytest
from genoarch_landscape_ext.defaults import DECISIONS, DEFAULT_ASSUMED, OVERRIDDEN, Settings


def test_every_default_setting_is_labelled_default_assumed_with_both_ids():
    labels = Settings().labels()
    assert [x["decision_id"] for x in labels] == ["D-S21-2", "D-S21-4", "D-S21-5", "D-S21-7"]
    assert [x["register_id"] for x in labels] == ["OD-086", "OD-087", "OD-088", "OD-089"]
    assert all(x["label"] == DEFAULT_ASSUMED for x in labels)


def test_the_recommended_values_are_the_ones_of_the_decision_pack():
    assert (Settings().stop_mode, Settings().oopd_acquisition, Settings().seed_policy) == ("soft", "manual_export", "static_dated_table")
    assert (Settings().individualized_max, Settings().cluster_max) == (2, 9)  # spec 4.8


@pytest.mark.parametrize("name,value", [("stop_mode", "hard"), ("oopd_acquisition", "ask_fda"), ("seed_policy", "drop_seed"), ("cluster_max", 12)])
def test_another_value_is_labelled_overridden_not_default(name, value):
    settings = Settings().with_values(**{name: value})
    decision = next(d for d in DECISIONS.values() if d.setting == name)
    assert settings.label(decision.decision_id)["label"] == OVERRIDDEN


@pytest.mark.parametrize(
    "values",
    [
        {"stop_mode": "medium"},
        {"oopd_acquisition": "scrape"},
        {"seed_policy": "x"},
        {"cluster_max": 2},
        {"cluster_max": -1},
        {"individualized_max": True},
        {"cluster_max": "9"},
    ],
)
def test_invalid_settings_are_refused(values):
    with pytest.raises(ValueError):
        Settings(**values)


def test_settings_are_immutable():
    with pytest.raises(AttributeError):
        Settings().stop_mode = "hard"  # type: ignore[misc]


def test_each_decision_names_its_source_and_a_meaning_in_words():
    for decision in DECISIONS.values():
        assert decision.source and len(decision.meaning) > 40 and decision.register_id.startswith("OD-")
