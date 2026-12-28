"""VER15-14: an empty or non-text input is never reported as a pass that read something.

`verify_chain` refuses an input that is not a list of rows (a mapping, a string, None, a number) with the closed code `NOT_A_LIST`, and a row that is not a
mapping with `BAD_ROW`; an empty chain still verifies (a fresh chain has no row, and `test_local.py` pins that) but the result now carries `checked == 0`, so a
caller can tell an empty pass from a verified one. `check_output` fails closed with the rule `NOTHING_CHECKED` for a top-level value that holds no key, item or
text (None, a number, a boolean, an empty or blank string, an empty list, tuple or mapping). Everything here is SYNTHETIC.
"""
import pytest
from genoarch_runpolicy import AuditLog, ChainResult, LocalAuditChain, check_output, guarded_release, verify_chain

from .helpers import NOW


@pytest.mark.parametrize("value", [{}, {"seq": 1}, "", "abc", None, 5, b"abc"])
def test_verify_chain_refuses_an_input_that_is_not_a_list_of_rows(value):
    result = verify_chain(value)
    assert (result.ok, result.bad_seq, result.code) == (False, None, "NOT_A_LIST")


@pytest.mark.parametrize("bad_row", ["x", 5, None, ["seq"]])
def test_a_row_that_is_not_a_mapping_is_a_closed_refusal_and_not_an_exception(bad_row):
    chain = LocalAuditChain()
    chain.append("local.start", "allowed", network="none")
    assert verify_chain([bad_row]) == ChainResult(False, 1, "BAD_ROW")
    assert verify_chain(list(chain.rows) + [bad_row]) == ChainResult(False, 2, "BAD_ROW")
    assert verify_chain(tuple(chain.rows)).ok  # a tuple of rows is still accepted


def test_an_empty_chain_still_verifies_but_says_that_it_checked_nothing():
    assert verify_chain([]).ok and verify_chain([]).checked == 0 and verify_chain([]).nothing_checked
    assert LocalAuditChain().verify().ok and LocalAuditChain().verify().nothing_checked
    chain = LocalAuditChain()
    chain.append("local.start", "allowed", network="none")
    chain.append("local.export", "allowed", files="1", level="1")
    result = chain.verify()
    assert result.ok and result.checked == 2 and not result.nothing_checked
    assert result == ChainResult(True)  # the count is information: it does not change equality


@pytest.mark.parametrize("value", [None, "", "   ", [], (), {}, 0, -1, 1.5, True, False])
def test_check_output_does_not_pass_a_top_level_value_that_holds_nothing_to_read(value):
    result = check_output(value)
    assert not result.passed and [(hit.rule_id, hit.path) for hit in result.hits] == [("NOTHING_CHECKED", "")]
    assert result.to_dict()["pass"] is False and result.to_dict()["hits"] == [{"rule_id": "NOTHING_CHECKED", "path": ""}]


def test_a_value_that_has_something_to_read_is_checked_as_before():
    assert check_output({"a": None}).passed and check_output({"a": {}}).passed and check_output([0]).passed
    assert check_output("A plain sentence about a gene list.").passed
    assert not check_output({"dose": 1}).passed and [hit.rule_id for hit in check_output({"dose": 1}).hits] == ["KEY-dose"]


def test_the_release_gate_withholds_an_empty_output_and_writes_one_refusal_event():
    log = AuditLog()
    released, refusal = guarded_release(log, stage="S09", target="out_synth001", output={}, at=NOW)
    assert released is False and refusal["rule"] == "NOTHING_CHECKED" and "Output withheld" in refusal["message"]
    assert len(log.rows) == 1 and log.rows[0]["detail"]["rule"] == "NOTHING_CHECKED" and log.rows[0]["action"] == "lint.refuse"
