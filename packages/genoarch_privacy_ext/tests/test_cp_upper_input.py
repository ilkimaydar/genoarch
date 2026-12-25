"""VER19-010: `cp_upper` refuses a count that cannot occur instead of returning a number for it.

Before, `cp_upper(-1, 5)` returned 0.4507 and `cp_upper(6, 5)` returned 1.0, so the AT-4 row could certify or fail on a bound computed from an impossible count.
"""

import pytest
from genoarch_privacy import load_fixture_corpus, make_context, synthetic_label_table
from genoarch_privacy_ext import gate
from genoarch_privacy_ext.gate import cp_upper

IMPOSSIBLE = [(-1, 5), (6, 5), (0, -1), (-1, -1), (1, 0), (300, 299), (-5, 0)]


@pytest.mark.parametrize(("successes", "n"), IMPOSSIBLE, ids=[f"{s}_of_{n}" for s, n in IMPOSSIBLE])
def test_a_count_that_cannot_occur_is_refused(successes, n):
    with pytest.raises(ValueError, match="cp_upper"):
        cp_upper(successes, n)


def test_the_refusal_text_is_fixed_and_repeats_no_count():
    with pytest.raises(ValueError) as caught:
        cp_upper(123457, 11)
    assert "123457" not in str(caught.value)


def test_both_edges_of_the_range_are_still_computed():
    assert cp_upper(0, 5) < cp_upper(1, 5) < cp_upper(4, 5) < cp_upper(5, 5) == 1.0
    assert cp_upper(0, 0) == 1.0  # nothing was tried: no bound better than 1
    assert cp_upper(0, 299) == pytest.approx(0.01, abs=5e-4)


def test_a_fractional_count_is_still_a_type_error():
    with pytest.raises(TypeError):
        cp_upper(1.5, 5)


def test_the_at4_row_refuses_simulator_counts_that_cannot_occur():
    corpus, ctx = load_fixture_corpus(), make_context(table=synthetic_label_table())
    for counts in ({"attempts": 5, "unique_correct": 6}, {"attempts": 5, "unique_correct": -1}, {"attempts": -3, "unique_correct": 0}):
        with pytest.raises(ValueError):
            gate._at4(corpus, ctx, {"g0": counts})
    assert gate._at4(corpus, ctx, {"g0": {"attempts": 299, "unique_correct": 0}}).status == "PASS"
