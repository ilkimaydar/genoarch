"""A reliability bin is checked when it is built, and a bin of one test case reads in the singular (V17-IMP49-003)."""

import math

import pytest
from genoarch_training import CatalogueError, ReliabilityBin, confidence_text, load_catalogue, natural_frequency_sentence

FIXED_TEXT = "a reliability bin must be a range inside 0..1 with n of at least 1 and an accuracy in 0..1"
BAD = {
    "n zero": (0.0, 1.0, 0, 0.5),
    "n negative": (0.0, 1.0, -5, 0.5),
    "n a bool": (0.0, 1.0, True, 0.5),
    "n a float": (0.0, 1.0, 2.5, 0.5),
    "accuracy above one": (0.0, 1.0, 10, 1.7),
    "accuracy below zero": (0.0, 1.0, 10, -0.1),
    "accuracy nan": (0.0, 1.0, 10, math.nan),
    "empty range": (0.5, 0.5, 10, 0.5),
    "reversed range": (0.6, 0.4, 10, 0.5),
    "low below zero": (-0.1, 0.5, 10, 0.5),
    "high above one": (0.5, 1.2, 10, 0.5),
    "low nan": (math.nan, 0.5, 10, 0.5),
    "text range": ("0", 0.5, 10, 0.5),
}


@pytest.mark.parametrize("name", sorted(BAD))
def test_a_bin_that_is_not_a_range_with_a_positive_count_and_a_share_is_refused(name):
    with pytest.raises(CatalogueError) as error:
        ReliabilityBin(*BAD[name])
    assert str(error.value) == FIXED_TEXT  # one fixed text for every bad bin: it repeats no value


def test_a_valid_bin_is_accepted_and_the_boundaries_are_inclusive_where_the_file_check_says():
    assert ReliabilityBin(0.0, 1.0, 1, 0.0).k == 0 and ReliabilityBin(0.0, 1.0, 1, 1.0).k == 1 and ReliabilityBin(0.2, 0.3, 465, 0.5).n == 465


def test_one_test_case_reads_in_the_singular_and_two_in_the_plural():
    one = natural_frequency_sentence(ReliabilityBin(0.0, 1.0, 1, 1.0))
    two = natural_frequency_sentence(ReliabilityBin(0.0, 1.0, 2, 0.5))
    assert one.startswith("Of 1 past test case where") and "test cases" not in one and one.endswith("right one in 1.")
    assert two.startswith("Of 2 past test cases where") and two.endswith("right one in 1.")


def test_the_confidence_text_of_a_valid_single_case_bin_still_carries_the_caveat():
    sentence, caveat = confidence_text(load_catalogue(), 0.5, [ReliabilityBin(0.0, 1.0, 1, 1.0)])
    assert sentence.startswith("Of 1 past test case") and caveat
