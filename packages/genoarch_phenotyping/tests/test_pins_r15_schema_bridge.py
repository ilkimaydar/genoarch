"""R15 pin (IMP104, tranche A) for the actions that would resolve each abstention of this package.

PIN15-phenotyping-035 (ACTIONS_OF_CODE).

The comment in `bridge.py` says the actions are taken from `genoarch_schema.stage.KNOWN_RESOLVE_ACTIONS`; the choice of which action goes with which
code is this package's own and no spec lists it, so the test pins the current mapping: a change is an owner or spec decision, not a bug fix. Found by a
flip: dropping `choose_looser_budget` from one code left the old suite green (the existing bridge tests check the reason and the code, not each action).
"""
import pytest
from genoarch_phenotyping.bridge import abstention_of
from genoarch_schema.stage import KNOWN_RESOLVE_ACTIONS

ACTIONS = {
    "TOO_LITTLE_TEXT": ["extra_hpo_terms"],
    "CONTRADICTORY_FINDINGS": ["ask_reviewer"],
    "SET_TOO_LARGE": ["extra_hpo_terms", "choose_looser_budget"],
    "SCORE_BELOW_TAU": ["extra_hpo_terms"],
    "SET_EMPTY": ["extra_hpo_terms", "choose_looser_budget"],
    "UPSTREAM_ABSTAINED": [],
    "GATE_NOT_CALIBRATED": [],
}


@pytest.mark.parametrize("code,actions", sorted(ACTIONS.items()))
def test_each_abstention_code_lists_its_pinned_resolving_actions_in_order(code, actions):
    """ACTIONS_OF_CODE (PIN15-phenotyping-035): the actions that resolve each abstention code, in order; the pairing is the package's own, not in a spec."""
    assert [item.action for item in abstention_of(code, "A synthetic message.").resolves_with] == actions


def test_every_pinned_action_is_a_known_action_of_the_schema_package():
    """The action names come from `KNOWN_RESOLVE_ACTIONS` of the schema package (the comment of bridge.py says so); the pairing with codes is not stated."""
    assert {action for actions in ACTIONS.values() for action in actions} <= set(KNOWN_RESOLVE_ACTIONS)
