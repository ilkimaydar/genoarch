"""The scoring helpers behind AT-15J, AT-15K and AT-15L. They run here on synthetic labels only: that shows the functions work, not how well a rule performs."""

import genoarch_translation_ext.evaluation as EV


def test_precision_and_recall_count_only_high_and_medium_matches_and_only_labelled_records():
    predicted = {"a": "high", "b": "medium", "c": "low", "d": "high", "z": "high"}
    gold = {"a": True, "b": False, "c": True, "d": True, "e": True}
    result = EV.precision_recall(predicted, gold)
    assert result["precision"] == 2 / 3 and result["recall"] == 2 / 4 and result["n_labelled"] == 5.0  # z is unlabelled and is left out


def test_precision_and_recall_are_none_when_a_denominator_is_zero():
    assert EV.precision_recall({}, {"a": True}) == {"precision": None, "recall": 0.0, "n_labelled": 1.0}
    assert EV.precision_recall({"a": "high"}, {"a": False}) == {"precision": 0.0, "recall": None, "n_labelled": 1.0}


def test_agreement_is_plain_agreement_over_shared_items_and_ignores_order_and_repeats():
    first = {"1": ["safety", "efficacy"], "2": ["business"], "3": ["unknown"], "only_first": ["x"]}
    second = {"1": ["efficacy", "safety", "safety"], "2": ["enrollment"], "3": ["unknown"], "only_second": ["y"]}
    assert EV.agreement(first, second) == 2 / 3
    assert EV.agreement({"a": ["x"]}, {"b": ["x"]}) is None


def test_classes_with_fewer_than_the_floor_are_reported_not_claimed():
    labels = {str(i): ["business"] for i in range(12)} | {"x1": ["safety"], "x2": ["safety", "efficacy"]}
    assert EV.small_classes(labels) == ["efficacy", "safety"] and EV.small_classes(labels, floor=1) == []


def test_catch_rate_reports_planted_defects_caught_and_clean_claims_failed():
    planted = {"c1": "NO_REF", "c2": "NUMBER_MISMATCH", "c3": "REF_AFTER_ASOF", "c4": "REF_NOT_FOUND"}
    observed = {"c1": ["NO_REF"], "c2": ["NUMBER_MISMATCH"], "c3": [], "c4": ["NO_REF"], "k1": [], "k2": [], "k3": ["NO_REF"], "k4": []}
    assert EV.catch_rate(planted, observed) == {"caught": 0.5, "false_fail": 0.25}
    assert EV.catch_rate({}, {}) == {"caught": 1.0, "false_fail": 0.0}
