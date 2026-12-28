"""VER23-023: an incomplete corpus and a malformed audit row are refused with a closed ValueError, not a bare KeyError.

`score_second_author({})` used to raise `KeyError: 'neutrals'` and `sl06_decision` on a log row without `action` used to raise `KeyError: 'action'`. Both now
raise a ValueError with a fixed text that names what is needed and repeats no value. A paused step (S11) is used for the log case, because only a paused step
reads the log. Everything here is SYNTHETIC.
"""
import pytest
from genoarch_dag import GateRequest, Placement
from genoarch_entry_ext import corpus as C
from genoarch_entry_ext.sl06_hook import review_gate, sl06_decision

NOW = "2026-12-25T12:00:00Z"
MARKER = "STANDIN-ROW-0001"


@pytest.mark.parametrize(
    "corpus",
    [
        {},
        None,
        [],
        "x",
        {"positives": []},
        {"positives": [{"id": "P1", "text": "t"}], "heldout_paraphrases": [], "neutrals": None},
        {"positives": [], "heldout_paraphrases": [], "neutrals": []},
    ],
)
def test_an_incomplete_corpus_is_a_closed_value_error(corpus):
    with pytest.raises(ValueError, match="the corpus must hold") as caught:
        C.score_second_author(corpus)
    assert not isinstance(caught.value, KeyError)


@pytest.mark.parametrize("row", [{}, {"at": "2026-12-25T10:00:00Z"}, {"action": 5, "at": "2026-12-25T10:00:00Z"}, "text", None, ["scope_guard.deny"]])
def test_a_log_row_without_an_action_is_a_closed_value_error_for_a_paused_step(row):
    with pytest.raises(ValueError, match="an audit row") as caught:
        sl06_decision("S11", [row], NOW)
    assert not isinstance(caught.value, KeyError)


def test_the_error_does_not_repeat_the_row():
    with pytest.raises(ValueError) as caught:
        sl06_decision("S11", [{"note": MARKER}], NOW)
    assert MARKER not in str(caught.value)


def test_an_unpaused_step_does_not_read_the_log_and_a_valid_log_is_still_counted():
    assert sl06_decision("S01", [{}], NOW).allow is True  # S01 is not a paused step: the log is not read
    rows = [{"action": "scope_guard.deny", "at": f"2026-12-25T1{i}:00:00Z"} for i in range(3)]
    decision = sl06_decision("S11", rows, NOW)
    assert decision.allow is False and decision.reason == "scope_guard"
    assert sl06_decision("S11", [], NOW).allow is True


def test_the_dag_gate_form_raises_the_same_closed_error_for_a_paused_step_and_none_for_another():
    gate = review_gate(lambda: [{}], lambda: NOW)
    request = lambda stage: GateRequest("run_synth0001", stage, "1", "gov_synth0001", Placement.T1_API, (), None, "g0")  # noqa: E731
    with pytest.raises(ValueError, match="an audit row"):
        gate(request("S11"))
    assert gate(request("S06")).allowed is True
