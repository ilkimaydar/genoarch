"""VER18-023: the question-id guard of the entry package (row AD24, `is_question_id`) is named by a test of this package.

The shape is `q_` and 8 to 26 lower-case letters or digits, matched over the whole text. The guard also has a clause for variant-like text; no string of
the shape can trigger it, so only the shape is pinned here. This package's own id check (`id_problems`) must agree with the guard on every shape case.
"""

import pytest
from genoarch_entry.ids import is_question_id
from genoarch_handoff_report.ids import id_problems

CASES = [
    ("q_abcdefgh", True), ("q_" + "a" * 26, True), ("q_0123456789", True), ("q_abcdefg", False), ("q_" + "a" * 27, False), ("Q_abcdefgh", False),
    ("q_ABCDEFGH", False), ("q_abcdefgh!", False), ("abcdefgh", False), ("q_abcd-efgh", False), ("", False), (None, False), (5, False),
]


@pytest.mark.parametrize("value,expected", CASES)
def test_the_question_id_guard_reads_the_shipped_shape(value, expected):
    assert is_question_id(value) is expected
    if value is not None:
        assert (id_problems(question_id=value) == []) is expected


def test_the_guard_matches_the_whole_text_so_a_trailing_line_break_is_refused():
    assert is_question_id("q_abcdefgh") is True and is_question_id("q_abcdefgh\n") is False
