"""R15 pin for the set of non-terminal stage states (row PIN15-interop-002).

`NON_TERMINAL` is the set of A10 stage states that have no position in the cascade. The module's own `normalise_status` lists the same four words
(pending, ready, running, cancelling) as `NOT_TERMINAL`, so the two statements must agree; the test pins that agreement for every state of
`StageStatus`. No spec outside the code is read. Input is the enum of the schema package; nothing reads a file or the network.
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
