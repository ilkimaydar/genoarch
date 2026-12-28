"""VER20-26 (coverage and weights of a hand-built AncestryResult): the result is held to the rules of a declaration, so no caller text reaches a gate reason.

Before the fix `AncestryResult("self", {"afr": 1.0}, coverage={"afr": "<any text>"})` was accepted and `representation_gate` put that text in its reason.
Weights that do not sum to 1 and a group with no coverage entry are NOT changed here (see the README, Known limits). Every input is SYNTHETIC.
"""

import genoarch_annotate_ext.ancestry as an
import pytest
from genoarch_annotate.codes import RARE_RESOLVED, UNRESOLVED_ANCESTRY

ADVICE = "MARKER take 5 mg daily"


def test_a_coverage_class_outside_the_three_names_is_refused_without_repeating_it():
    for bad in (ADVICE, "Direct", "", "direct ", None, 3, ["direct"]):
        with pytest.raises(an.AncestryError) as raised:
            an.AncestryResult("self", {"afr": 1.0}, coverage={"afr": bad})
        assert ADVICE not in str(raised.value) and "MARKER" not in str(raised.value)
        assert str(raised.value) == "a coverage class must be one of: direct, proxy, none"


def test_the_gate_reason_never_carries_text_that_a_caller_typed():
    with pytest.raises(an.AncestryError):
        an.AncestryResult("self", {"afr": 1.0}, coverage={"afr": ADVICE})
    weak = an.AncestryResult("self", {"afr": 1.0}, coverage={"afr": "none"})
    state, reason = an.representation_gate(RARE_RESOLVED, weak)
    assert state == UNRESOLVED_ANCESTRY and reason == "required group afr has coverage class none in the RepresentationMap"


def test_a_coverage_group_id_that_is_not_a_token_is_refused():
    for bad in ("AFR", "a", "afr nfe", "afr; take 5 mg", 7, None):
        with pytest.raises(an.AncestryError):
            an.AncestryResult("self", {"afr": 1.0}, coverage={bad: "direct"})


def test_coverage_that_is_not_an_object_is_refused():
    for bad in (["afr"], "direct", 1):
        with pytest.raises(an.AncestryError):
            an.AncestryResult("self", {"afr": 1.0}, coverage=bad)


def test_weights_of_a_hand_built_result_follow_the_rules_of_a_declaration():
    for bad in ({"afr": 1.8}, {"afr": -0.1}, {"afr": True}, {"afr": "0.5"}, {"AFR": 0.5}, {"afr nfe": 0.5}, [("afr", 0.5)]):
        with pytest.raises(an.AncestryError):
            an.AncestryResult("self", bad)


def test_valid_results_still_build_and_the_documented_pass_without_coverage_information_stays():
    plain = an.AncestryResult("self", {"afr": 1.0})
    assert an.representation_gate(RARE_RESOLVED, plain) == (RARE_RESOLVED, None)  # a result with no coverage information passes unchanged (documented)
    assert an.AncestryResult("unknown") == an.UNKNOWN
    for klass in an.COVERAGE_CLASSES:
        assert an.AncestryResult("self", {"afr": 0.5, "nfe": 0.5}, coverage={"afr": klass, "nfe": "direct"}).coverage["afr"] == klass
