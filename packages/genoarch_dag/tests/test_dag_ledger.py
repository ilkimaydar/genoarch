"""Credit ledger: integer credits, reserve then settle or refund, hard ceiling (SF6 AT-6)."""
import random

import pytest
from genoarch_dag import CreditLedger, HoldClosed, InsufficientCredits, LedgerError, UnknownHold


def test_reserve_settle_and_refund_move_the_balances():
    ledger = CreditLedger(10)
    a, b = ledger.reserve("s1", 4), ledger.reserve("s2", 3)
    assert (ledger.held, ledger.available, ledger.spent) == (7, 3, 0)
    ledger.settle(a, 1)
    ledger.refund(b, "infrastructure")
    assert (ledger.spent, ledger.held, ledger.available, ledger.refunded) == (1, 0, 9, 3)


def test_a_reservation_that_would_pass_the_ceiling_is_refused_at_the_boundary():
    ledger = CreditLedger(5)
    ledger.reserve("s", 5)
    with pytest.raises(InsufficientCredits) as err:
        ledger.reserve("t", 1)
    assert (err.value.requested, err.value.spent, err.value.held, err.value.ceiling) == (1, 0, 5, 5)
    assert ledger.held == 5 and len(ledger.snapshot()["entries"]) == 1


def test_zero_credit_holds_are_allowed_even_at_a_full_ceiling():
    ledger = CreditLedger(0)
    ledger.settle(ledger.reserve("free", 0), 0)
    assert ledger.spent == 0


def test_a_hold_is_a_hard_cap_on_the_charge():
    ledger = CreditLedger(10)
    hold = ledger.reserve("s", 2)
    with pytest.raises(LedgerError):
        ledger.settle(hold, 3)
    ledger.settle(hold, 2)


def test_the_unused_part_of_a_settled_hold_is_released_not_refunded():
    ledger = CreditLedger(10)
    ledger.settle(ledger.reserve("s", 5), 2)
    assert (ledger.spent, ledger.available, ledger.refunded) == (2, 8, 0)
    assert ledger.snapshot()["entries"][-1]["released"] == 3


def test_a_hold_closes_once():
    ledger = CreditLedger(10)
    hold = ledger.reserve("s", 2)
    ledger.settle(hold, 1)
    for action in (lambda: ledger.settle(hold, 1), lambda: ledger.refund(hold, "x")):
        with pytest.raises(HoldClosed):
            action()
    with pytest.raises(UnknownHold):
        ledger.refund("h99", "x")


@pytest.mark.parametrize("bad", [-1, 1.5, True, "3", None])
def test_credits_are_non_negative_integers(bad):
    with pytest.raises(LedgerError):
        CreditLedger(bad)
    ledger = CreditLedger(10)
    with pytest.raises(LedgerError):
        ledger.reserve("s", bad)
    with pytest.raises(LedgerError):
        ledger.settle(ledger.reserve("s", 1), bad)


def test_open_holds_lists_what_is_still_held():
    ledger = CreditLedger(10)
    a, b = ledger.reserve("s", 1), ledger.reserve("t", 1)
    ledger.settle(a, 1)
    assert ledger.open_holds() == [b]


def test_snapshot_is_plain_data_and_a_copy():
    ledger = CreditLedger(10)
    ledger.settle(ledger.reserve("s", 2), 2)
    snap = ledger.snapshot()
    snap["entries"].clear()
    assert len(ledger.snapshot()["entries"]) == 2
    assert [e["op"] for e in ledger.snapshot()["entries"]] == ["reserve", "settle"]
    assert {"ceiling", "spent", "held", "available", "refunded", "entries"} == set(snap)


def test_random_operation_sequences_keep_the_book_balanced():
    rng = random.Random(1)
    for _ in range(200):
        ceiling = rng.randint(0, 30)
        ledger, open_holds, spent, refunded = CreditLedger(ceiling), {}, 0, 0
        for _ in range(40):
            op = rng.choice(["reserve", "settle", "refund"])
            if op == "reserve":
                amount = rng.randint(0, 12)
                try:
                    open_holds[ledger.reserve("s", amount)] = amount
                except InsufficientCredits:
                    assert amount > ledger.available
            elif open_holds:
                hold = rng.choice(sorted(open_holds))
                amount = open_holds.pop(hold)
                if op == "settle":
                    used = rng.randint(0, amount)
                    ledger.settle(hold, used)
                    spent += used
                else:
                    ledger.refund(hold, "r")
                    refunded += amount
            assert ledger.spent == spent and ledger.refunded == refunded and ledger.held == sum(open_holds.values())
            assert 0 <= ledger.spent + ledger.held <= ceiling
            assert ledger.available == ceiling - ledger.spent - ledger.held
