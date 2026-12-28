"""The figures that the SF3 acceptance tests state in words, held as literals (task F3-13).

`test_harness.py` compares each measured value with the module constant, so a constant that is lowered together with its check would still pass. These tests
hold the constants to the numbers the specification states: AT-1 (at least 299 spans of each of seven pattern classes, lower bound 0.99) and the 59 spans that
give 0.95 at AT-2. They do not pin the OCR rate, the language tags or the AT-2 floor for the noise variant: those are picks that the owner is asked about
(register row OWN05-031).
"""

from __future__ import annotations

from collections import Counter

from genoarch_privacy_ext import harness


def test_the_pattern_classes_are_the_seven_of_at_1_in_the_order_of_the_specification():
    assert harness.PATTERN_CLASSES == ("email", "phone", "ssn_like", "mrn_like", "url", "ip", "date")


def test_at_1_asks_for_299_spans_of_each_class_and_a_lower_bound_of_0_99():
    assert harness.PER_CLASS == 299 and harness.FLOOR_PATTERN == 0.99


def test_299_is_the_smallest_class_size_whose_zero_miss_bound_reaches_0_99():
    assert harness.bound(299, 299)["lower_bound_95"] >= 0.99 > harness.bound(298, 298)["lower_bound_95"]


def test_the_default_corpus_holds_exactly_299_spans_of_each_class():
    counts = Counter(case.cls for case in harness.pattern_class_cases())
    assert dict(counts) == {name: 299 for name in harness.PATTERN_CLASSES}


def test_59_is_the_smallest_name_group_whose_zero_miss_bound_reaches_0_95():
    assert harness.NAME_FLOOR_N == 59
    assert harness.bound(59, 59)["lower_bound_95"] >= 0.95 > harness.bound(58, 58)["lower_bound_95"]
