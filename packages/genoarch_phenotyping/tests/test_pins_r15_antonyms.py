"""R15 pin (IMP104, tranche A) for the prefix pairs that mark two findings as opposites.

PIN15-phenotyping-038 (ANTONYM_PREFIX_PAIRS).

`constants.py` marks the list as a PICK ("replace the prefix heuristic by a curated antonym list", owner step) and S01 section 4 gives one example
(hypotonia against hypertonia), so the other six pairs are pinned at their current value: a change is an owner decision about the heuristic, not a bug
fix. No public seam reaches the pairs without a built index, so the tests call the helper `normalise._antonyms` (private) on synthetic names; the
existing test of the public path covers the first pair only. Found by a flip: dropping the large/small pair left the old suite green.
"""
import pytest
from genoarch_phenotyping import constants as C
from genoarch_phenotyping.normalise import _antonyms

PAIRS = (
    ("hyper", "hypo"), ("macro", "micro"), ("poly", "oligo"), ("increased", "decreased"), ("long", "short"), ("large", "small"), ("tall", "short"),
)


def test_the_pair_list_is_the_current_one():
    """ANTONYM_PREFIX_PAIRS (PIN15-phenotyping-038): seven prefix pairs that mark opposite findings; S01 section 4 gives one example, the rest is a PICK."""
    assert C.ANTONYM_PREFIX_PAIRS == PAIRS


@pytest.mark.parametrize("left,right", PAIRS)
def test_two_names_that_differ_only_by_a_listed_prefix_pair_are_antonyms_in_both_directions(left, right):
    """Each listed prefix pair makes two names antonyms in either order; only one example has a source (S01 section 4), the other six pairs are a PICK."""
    assert _antonyms(f"{left.capitalize()} ears", f"{right.capitalize()} ears")
    assert _antonyms(f"{right} ears", f"{left} ears")


def test_a_different_remainder_or_an_unlisted_prefix_is_not_an_antonym():
    """Control: a different remainder, an unlisted prefix or equal names are not antonyms; the pair list is a PICK (S01 section 4 gives one example only)."""
    assert not _antonyms("Large ears", "Small eyes")
    assert not _antonyms("Large ears", "Tiny ears")
    assert not _antonyms("Large ears", "Large ears")
