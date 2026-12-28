"""Four rules of the stand-in wording lint that the earlier tests left open (found by flipping one operator at a time in a scratch copy of `lint.py`).

Each follows the spec's reference lint (`S18_examples/s18_note.py`, section "stand-in for the shared wording lint"); no rule here is new.
This lint is a stand-in for the shared production guard and is measured only by the seeded and neutral sets: nothing here is a recall figure for real text.
"""

from __future__ import annotations

import pytest
from genoarch_feasibility.lint import lint, normalize

# Cyrillic a, e, o, s, r, kh, u, i: the eight look-alike letters of the reference map, then the Latin letters they fold to.
LOOK_ALIKES = "\u0430\u0435\u043e\u0441\u0440\u0445\u0443\u0456"
LATIN = "aeocpxyi"


def test_all_eight_look_alike_letters_of_the_reference_map_fold_to_latin_and_the_folded_words_are_caught():
    assert normalize(LOOK_ALIKES) == LATIN
    assert lint("\u0430dv\u0456se on the next step") == ["SG1-DIRECTIVE"], "Cyrillic a and i inside 'advise'"
    assert lint("act immediatel\u0443") == ["SG1-CLAIM"], "Cyrillic u inside 'immediately'"


@pytest.mark.parametrize("text", ["a shoulder injury", "the mustard seed", "a mustache"])
def test_should_and_must_match_whole_words_only(text):
    assert lint(text) == []
    assert lint("they should wait") == ["SG1-DIRECTIVE"] and lint("this must wait") == ["SG1-DIRECTIVE"]


def test_a_directive_stem_that_ends_in_e_matches_by_its_root():
    assert lint("advising on the next step") == ["SG1-DIRECTIVE"] and lint("advised on the next step") == ["SG1-DIRECTIVE"]
    assert lint("advise on the next step") == ["SG1-DIRECTIVE"]


def test_a_spaced_nucleotide_run_is_caught_at_ten_letters_and_not_at_nine():
    assert lint("a c g t a c g t a c") == ["SG1-NUCLEOTIDE_RUN"] and lint("a-c-g-t-a-c-g-t-a-c") == ["SG1-NUCLEOTIDE_RUN"]
    assert lint("a c g t a c g t a") == [] and lint("a-c-g-t-a-c-g-t-a") == []
