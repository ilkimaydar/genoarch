"""R15 pins for two tables of the abstention converter (rows PIN15-interop-002 and PIN15-interop-011).

`NON_TERMINAL` is the set of A10 stage states that have no position in the cascade. The module's own `normalise_status` lists the same four words
(pending, ready, running, cancelling) as `NOT_TERMINAL`, so the two statements must agree; the test pins that agreement for every state of
`StageStatus`. `LEDGER_FIELDS` is the list of the six keys of the S15 risk ledger that travel with a stage entry (the source comment names S15 `RiskLedger`).
In S15 itself `calibration_asof` is PROPOSED and optional (`calibration_asof?`), and `stage` is a key of the stage envelope, not of its `risk_ledger` object, so
the six names are this converter's list. No spec outside the code is read. Input is the enum of the schema package and one synthetic ledger; nothing reads a
file or the network.
"""

import pytest
from genoarch_interop import abstention as ab
from genoarch_schema import StageStatus

NOT_FINISHED = ("PENDING", "READY", "RUNNING", "CANCELLING")


def test_the_set_of_non_terminal_states_is_the_four_that_have_not_finished():
    """The value is the four states a stage passes through before it ends; `NON_TERMINAL` is checked against the words written out here."""
    assert ab.NON_TERMINAL == frozenset(StageStatus(word) for word in NOT_FINISHED)


@pytest.mark.parametrize("state", list(StageStatus), ids=lambda state: state.value)
def test_positivity_refuses_a_state_only_when_it_is_one_of_the_four_and_status_words_agree(state):
    """`positivity` raises NOT_TERMINAL for exactly the four unfinished states; the others have a rank, and `normalise_status` says the same of its word."""
    if state.value in NOT_FINISHED:
        with pytest.raises(ab.ConversionError) as raised:
            ab.positivity(state)
        assert raised.value.code == "NOT_TERMINAL"
        with pytest.raises(ab.ConversionError) as word_raised:
            ab.normalise_status(state.value.lower())
        assert word_raised.value.code == "NOT_TERMINAL"
    else:
        assert ab.positivity(state) in (0, 1, 2, 3, 4)


def test_a_stage_entry_keeps_all_six_ledger_fields_and_drops_any_other_key():
    """The six names are `stage`, `guarantee`, `stratum`, `n_cal`, `alpha_spent` and `calibration_asof`; the old test checks five of them (not `stage`).

    `calibration_asof` is PROPOSED in the source comment and optional in S15, which adds that no stage emits it yet.

    The ledger below is synthetic. A seventh key is dropped from the entry and noted by name, never carried.
    """
    ledger = {"stage": "phenotype_rank", "guarantee": "stratum", "stratum": "s1", "n_cal": 200, "alpha_spent": 0.05, "calibration_asof": "2026-11-01"}
    assert set(ab.LEDGER_FIELDS) == set(ledger) and len(ab.LEDGER_FIELDS) == 6
    record = {"stage": "phenotype_rank", "status": "SUCCEEDED", "output_hash": "a" * 64}
    kept = ab.export_stage_entries([{**record, "ledger": ledger}])
    assert kept.entries[0]["ledger"] == dict(sorted(ledger.items()))
    extra = ab.export_stage_entries([{**record, "ledger": {**ledger, "free_text": "x"}}])
    assert extra.entries[0]["ledger"] == dict(sorted(ledger.items())) and "free_text" not in extra.entries[0]["ledger"]
