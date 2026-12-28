"""VER23-022: the withdrawal functions refuse an empty or non-text case reference, entries that are not a list, and an entry that is not an object with a kind
and the keys its kind needs. The refusal is a `WithdrawalError` with a code from a closed list and a message that names a rule or a position, never a value.
Every entry here is SYNTHETIC."""

import pytest
from genoarch_svcnv_ext import apply_withdrawal, retained_view, withdrawal_plan
from genoarch_svcnv_ext.withdrawal import WITHDRAWAL_CODES, WithdrawalError

from .helpers_ext import add_hypothesis, new_ledger

ADVICE = "start treatment with drug X at 5 mg daily"  # text that must never be echoed back


def _ledger():
    ledger = new_ledger()
    add_hypothesis(ledger, 1, "cr_aa")
    return ledger


@pytest.mark.parametrize("bad", ["", "   ", None, 5, ["cr_aa"]])
def test_an_empty_or_non_text_case_reference_is_refused_by_all_three_functions(bad):
    ledger = _ledger()
    calls = (
        lambda: withdrawal_plan(ledger.entries, bad),
        lambda: retained_view(ledger.entries, bad),
        lambda: apply_withdrawal(ledger, bad, receipt_prefix="w1", recorded_at="2026-12-25"),
    )
    for call in calls:
        with pytest.raises(WithdrawalError) as caught:
            call()
        assert caught.value.code == "CASE_REF_INVALID" and caught.value.code in WITHDRAWAL_CODES
    assert len(ledger) == 1  # nothing was appended


@pytest.mark.parametrize("bad", ["abc", None, {"a": 1}, 7])
def test_entries_that_are_not_a_list_are_refused(bad):
    with pytest.raises(WithdrawalError) as caught:
        withdrawal_plan(bad, "cr_aa")
    assert caught.value.code == "ENTRIES_INVALID"


def test_an_entry_without_a_kind_is_refused_naming_the_position_and_the_rule():
    entry = dict(_ledger().entries[0])
    del entry["kind"]
    with pytest.raises(WithdrawalError) as caught:
        withdrawal_plan([entry], "cr_aa")
    assert caught.value.code == "ENTRY_INVALID" and "entry 0" in str(caught.value) and "kind" in str(caught.value)
    assert "cr_aa" not in str(caught.value)


@pytest.mark.parametrize("entry", ["x", None, 3, ["kind"], {"kind": ADVICE, "entry_id": "e1"}, {"kind": ["hypothesis"], "entry_id": "e1"}])
def test_an_entry_that_is_not_an_object_of_a_known_kind_is_refused_without_echoing_it(entry):
    with pytest.raises(WithdrawalError) as caught:
        withdrawal_plan([_ledger().entries[0], entry], "cr_aa")
    assert caught.value.code == "ENTRY_INVALID" and "entry 1" in str(caught.value) and ADVICE not in str(caught.value)


@pytest.mark.parametrize(
    "kind, missing", [("hypothesis", "case_ref"), ("hypothesis", "state"), ("outcome", "hypothesis_hash"), ("candidate", "hypothesis_hash")]
)
def test_an_entry_that_lacks_a_key_its_kind_needs_is_refused_naming_the_key(kind, missing):
    entry = {"kind": kind, "entry_id": "e1", "case_ref": "cr_aa", "state": "active", "hypothesis_hash": "sha256:" + "ab" * 32}
    del entry[missing]
    with pytest.raises(WithdrawalError) as caught:
        withdrawal_plan([entry], "cr_aa")
    assert caught.value.code == "ENTRY_INVALID" and missing in str(caught.value)


def test_valid_ledger_entries_and_a_case_with_no_entries_are_unchanged():
    ledger = _ledger()
    plan = withdrawal_plan(ledger.entries, "cr_aa")
    assert plan["counts"] == {"tombstone": 1}
    empty = withdrawal_plan(ledger.entries, "cr_zz")
    assert empty["actions"] == [] and empty["counts"] == {}
    assert withdrawal_plan([], "cr_aa")["actions"] == []
