"""VER11-027: a PanelInputError names its code and the place of the problem, never the word that a caller typed.

A MARKER string stands for typed text. Every input is SYNTHETIC.
"""

import copy

import pytest
from genoarch_annotate import PanelInputError, run_3c

from .test_panels3c import CASE, GENES, RUN_UTC, snapshots


def snapshot_with(**changes):
    snaps = snapshots()
    snaps[0].update(changes)
    return snaps


def snapshot_with_entry_class(typed):
    snaps = snapshots()
    snaps[0]["entries"][0]["entry_class"] = typed
    return snaps


CASES = [
    pytest.param(lambda m: run_3c(snapshots(), GENES, CASE, use=[m], run_utc=RUN_UTC), "panel_not_in_snapshots", id="an-unknown-panel-id"),
    pytest.param(lambda m: run_3c(snapshots(), GENES, CASE, use=["SYN-PA-100"], mode=m, run_utc=RUN_UTC), "mode_unknown", id="an-unknown-mode"),
    pytest.param(
        lambda m: run_3c(snapshots(), GENES, CASE, use=["SYN-PA-100"], min_entry_class=m, run_utc=RUN_UTC), "min_entry_class_unknown", id="an-unknown-class"
    ),
    pytest.param(
        lambda m: run_3c(snapshot_with(licence_class=m), GENES, CASE, use=["SYN-PA-100"], run_utc=RUN_UTC),
        "licence_class_unknown",
        id="an-unknown-licence-class",
    ),
    pytest.param(
        lambda m: run_3c(snapshot_with(history=m), GENES, CASE, use=["SYN-PA-100"], run_utc=RUN_UTC),
        "history_class_unknown",
        id="an-unknown-history-class",
    ),
    pytest.param(
        lambda m: run_3c(snapshot_with_entry_class(m), GENES, CASE, use=["SYN-PA-100"], run_utc=RUN_UTC),
        "entry_class_unknown",
        id="an-unknown-entry-class",
    ),
]


@pytest.mark.parametrize("call,code", CASES)
def test_a_panel_input_error_names_the_code_and_the_place_and_never_the_typed_word(call, code):
    with pytest.raises(PanelInputError) as caught:
        call("MARKER take 5 mg daily")
    assert caught.value.code == code and "MARKER" not in str(caught.value) and "5 mg" not in str(caught.value)
    assert str(caught.value).startswith(code + " at ")


def test_the_message_of_a_duplicate_shortlist_id_does_not_repeat_the_id():
    case = copy.deepcopy(CASE)
    case["shortlist"].append(copy.deepcopy(case["shortlist"][0]))
    with pytest.raises(PanelInputError) as caught:
        run_3c(snapshots(), GENES, case, use=["SYN-PA-100"], run_utc=RUN_UTC)
    assert caught.value.code == "shortlist_duplicate_id" and case["shortlist"][0]["id"] not in str(caught.value)
