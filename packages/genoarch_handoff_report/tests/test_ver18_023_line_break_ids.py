"""Follow-up to VER18-023 (a new finding of this change): the id guard of the report package refuses a trailing line break.

`id_problems` matched the question id and the variant key with `re.Pattern.match`, whose `$` accepts a final line feed, so `q_abcdefgh` followed by a line
feed passed here while the guard of the entry package (`fullmatch`) refused it, and the same held for a canonical variant key. The two checks now match the
whole text. The case id and the run id go through their pydantic types, which already refuse the line break (pinned here as a control).
"""

from __future__ import annotations

import pytest
from genoarch_entry.ids import is_question_id
from genoarch_handoff_report import HandoffRefusal
from genoarch_handoff_report.ids import id_problems, require_ids

GOOD = {"question_id": "q_abcdefgh", "variant_key": "1-100-A-T"}


@pytest.mark.parametrize("name", sorted(GOOD))
@pytest.mark.parametrize("suffix", ["\n", "\n\n", "\r\n", " "], ids=["lf", "two-lf", "crlf", "space"])
def test_an_id_followed_by_a_line_break_or_space_is_refused(name, suffix):
    assert id_problems(**{name: GOOD[name]}) == []
    assert id_problems(**{name: GOOD[name] + suffix}) == [(name, "refused")]
    with pytest.raises(HandoffRefusal) as caught:
        require_ids(**{name: GOOD[name] + suffix})
    assert caught.value.code == "HR-ID-FORM"


def test_the_question_id_guard_of_this_package_agrees_with_the_one_of_the_entry_package_on_a_line_break():
    for value in ("q_abcdefgh", "q_abcdefgh\n", "q_abcdefgh\r\n"):
        assert (id_problems(question_id=value) == []) is is_question_id(value)
