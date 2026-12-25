"""VER18-034: an over-long abstention detail with an S20 event id is cut and written back under the key the row already uses.

`detail` for a row that has only `detail`, `message` for a row that has a `message` (the converter reads `message` first and ignores a second `detail`). The
second flip of VER18-034, the hgvsc check, is pinned in test_ver18_013_refusal_branches.py (an empty hgvsc is refused).
"""
from __future__ import annotations

from genoarch_handoff_chain import normalise_abstention
from handoff_chain_helpers import load

LONG = "A long fixed sentence. " * 30


def s20_row():
    first = dict(load("s20_abstentions.synthetic.json")["abstentions"][0])
    first.pop("message")
    return first


def test_a_detail_only_row_is_cut_under_detail_and_nothing_is_added_beside_it():
    row = s20_row()
    result = normalise_abstention(dict(row, detail=LONG), stage="S20")
    assert len(result.abstention.detail) == 300 and result.abstention.detail.endswith(f"[event {row['event']}]")
    assert result.notes == ("EVENT_CARRIED_IN_DETAIL",)  # a second key written beside `detail` would be reported as an ignored field


def test_a_message_only_row_is_cut_under_message_and_nothing_is_added_beside_it():
    row = s20_row()
    result = normalise_abstention(dict(row, message=LONG), stage="S20")
    assert len(result.abstention.detail) == 300 and result.abstention.detail.endswith(f"[event {row['event']}]")
    assert result.notes == ("EVENT_CARRIED_IN_DETAIL",)


def test_a_row_with_both_keys_is_cut_under_message_which_the_converter_reads():
    row = s20_row()
    result = normalise_abstention(dict(row, message="short sentence", detail=LONG), stage="S20")
    assert result.abstention.detail == f"short sentence [event {row['event']}]"
    assert "UNKNOWN_FIELDS_IGNORED" in result.notes  # the second field is ignored by the converter, as before
