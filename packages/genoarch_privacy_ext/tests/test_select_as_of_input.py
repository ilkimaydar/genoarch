"""VER19-004: select_as_of reads its as-of text as a calendar date; a malformed one is refused, not answered with the newest corpus, and is not repeated."""

import pytest
from genoarch_privacy_ext.corpus_pin import select_as_of

from ._helpers import toy_corpus

CANARY = "CANARYQZ7"


def corpora():
    return [toy_corpus([({"HP:1000001"}, set(), None)], corpus_id=i, date=d) for i, d in (("A", "2026-01-01"), ("B", "2026-06-01"), ("C", "2026-06-01"))]


@pytest.mark.parametrize(
    "as_of", ["not a date", CANARY, "9999", "20261225", "2026-13-45", "2026-02-30", "2026-1-5", "2026/12/25", "", None, 20261225, b"2026-12-25"]
)
def test_a_malformed_as_of_is_refused_not_answered_with_the_newest_corpus(as_of):
    with pytest.raises(ValueError) as caught:
        select_as_of(corpora(), as_of)
    assert str(caught.value) == "as_of is a calendar date written YYYY-MM-DD" and CANARY not in str(caught.value)


def test_an_empty_list_of_corpora_does_not_hide_a_malformed_as_of():
    with pytest.raises(ValueError):
        select_as_of([], "not a date")


def test_a_calendar_date_still_selects_the_nearest_earlier_release_and_none_when_none_is_that_old():
    assert select_as_of(corpora(), "2026-12-25").corpus_id == "B"
    assert select_as_of(corpora(), "2026-05-31").corpus_id == "A"
    assert select_as_of(corpora(), "2025-12-31") is None
    assert select_as_of([], "2026-12-25") is None
