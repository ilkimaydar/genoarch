"""VER18-029: a stage message of exactly the limit is kept whole and unflagged; one character more is cut to the limit with `...` and flagged."""

from __future__ import annotations

import pytest
from genoarch_handoff_target.gate import normalise_abstention


def _item(n):
    return {"reason": "no_evidence_found", "code": "X1", "message": "a" * n}


def test_a_message_of_300_characters_is_kept_whole_and_one_of_301_is_cut_and_flagged():
    whole = normalise_abstention(_item(300))
    assert whole.detail_truncated is False and whole.abstention.detail == "a" * 300 and whole.original_detail_chars == 300
    cut = normalise_abstention(_item(301))
    assert cut.detail_truncated is True and len(cut.abstention.detail) == 300 and cut.abstention.detail.endswith("...")
    assert cut.original_detail_chars == 301 and cut.full_message == "a" * 301


@pytest.mark.parametrize("n", [302, 303, 304, 305, 306])
def test_a_message_a_few_characters_over_the_limit_is_flagged_as_cut(n):
    normal = normalise_abstention(_item(n))
    assert normal.detail_truncated is True and len(normal.abstention.detail) == 300 and normal.original_detail_chars == n


def test_the_same_edge_holds_for_another_limit():
    assert normalise_abstention(_item(10), detail_limit=10).detail_truncated is False
    assert normalise_abstention(_item(11), detail_limit=10).detail_truncated is True
