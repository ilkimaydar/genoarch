"""B9: the hard stop and the acknowledgement of D-S21-2, the soft stop default, the context text (SYNTHETIC outputs of the R12 example)."""

import json

import pytest
from genoarch_landscape.engine import run_landscape
from genoarch_landscape.sources import ReplaySources
from genoarch_landscape_ext.audit import scan_emitted
from genoarch_landscape_ext.defaults import DEFAULT_ASSUMED, OVERRIDDEN, Settings
from genoarch_landscape_ext.stopgate import TEMPLATES, Acknowledgement, GateInputError, blocked_disease_ids, gate_candidate, gate_run

from .helpers import base, r12_fixture

OUTPUTS = run_landscape(base.landscape_input(), ReplaySources(r12_fixture())).outputs  # A proceed_with_context, B proceed, C stop_for_review
HARD = Settings().with_values(stop_mode="hard")
ACK = Acknowledgement(3, "SYNTH:DIS_C_GROUP", ("AMBIGUOUS_MAPPING",), "2026-12-24T09:00:00Z")


def test_soft_stop_is_the_default_step_9_runs_and_the_banner_is_shown():
    decisions = gate_run(OUTPUTS)
    assert [d.step9_may_run for d in decisions] == [True, True, True]
    assert decisions[2].mode == "soft" and decisions[2].notice.startswith("Disease mapping for SYNTH:DIS_C_GROUP is not fixed")
    assert decisions[2].needs_acknowledgement is False
    assert decisions[0].labels[0]["label"] == DEFAULT_ASSUMED


def test_a_therapy_record_gives_a_context_text_and_a_plain_proceed_gives_none():
    decisions = gate_run(OUTPUTS)
    assert "a therapy record exists in the sources searched" in decisions[0].context and decisions[0].notice is None
    assert decisions[1].context is None and decisions[1].notice is None


def test_hard_stop_blocks_step_9_until_a_matching_acknowledgement_exists():
    decisions = gate_run(OUTPUTS, HARD)
    assert [d.step9_may_run for d in decisions] == [True, True, False]
    assert decisions[2].needs_acknowledgement and not decisions[2].acknowledged
    assert blocked_disease_ids(decisions) == ("SYNTH:DIS_C_GROUP",)
    assert decisions[2].labels[0]["label"] == OVERRIDDEN


def test_a_matching_acknowledgement_lets_step_9_run_and_is_recorded():
    decisions = gate_run(OUTPUTS, HARD, [ACK])
    assert decisions[2].step9_may_run and decisions[2].acknowledged and decisions[2].notice.startswith("A researcher acknowledged")
    assert blocked_disease_ids(decisions) == ()


@pytest.mark.parametrize(
    "ack",
    [
        Acknowledgement(2, "SYNTH:DIS_C_GROUP", ("AMBIGUOUS_MAPPING",), "2026-12-24T09:00:00Z"),
        Acknowledgement(3, "SYNTH:DIS_B", ("AMBIGUOUS_MAPPING",), "2026-12-24T09:00:00Z"),
        Acknowledgement(3, "SYNTH:DIS_C_GROUP", ("OUT_OF_DOMAIN",), "2026-12-24T09:00:00Z"),
        Acknowledgement(3, "SYNTH:DIS_C_GROUP", ("AMBIGUOUS_MAPPING",), "2026-12-24"),
        Acknowledgement(3, "SYNTH:DIS_C_GROUP", ("AMBIGUOUS_MAPPING",), "2026-12-24T09:00:00Z", role="Dr. A. Person"),
        Acknowledgement(3, "SYNTH:DIS_C_GROUP", (), "2026-12-24T09:00:00Z"),
    ],
)
def test_an_acknowledgement_for_another_candidate_reason_or_with_a_bad_time_or_role_is_ignored(ack):
    decisions = gate_run(OUTPUTS, HARD, [ack])
    assert not decisions[2].step9_may_run and decisions[2].ignored_acknowledgements == 1


def test_an_acknowledgement_never_blocks_or_unblocks_other_outcomes_and_soft_mode_ignores_it():
    soft = gate_run(OUTPUTS, Settings(), [ACK])
    assert [d.step9_may_run for d in soft] == [True, True, True] and soft[2].acknowledged is False


def test_the_decision_record_is_plain_data_without_names_and_with_the_labels():
    plain = gate_candidate(OUTPUTS[2], HARD, [ACK]).to_plain()
    text = json.dumps(plain)
    assert plain["decisions"][0]["decision_id"] == "D-S21-2" and plain["decisions"][0]["register_id"] == "OD-086"
    assert "@" not in text and "Person" not in text
    assert gate_candidate(OUTPUTS[2].to_plain(), HARD).step9_may_run is False  # a plain dictionary is read as well as a model


def test_every_notice_ends_with_the_research_use_only_sentence_and_holds_no_scope_word():
    for name, text in TEMPLATES.items():
        assert text.rstrip().endswith("Research use only; not a treatment recommendation."), name
    assert scan_emitted(TEMPLATES.values()) == []


def _with_stop_rule(**changes):
    plain = json.loads(json.dumps(OUTPUTS[2].to_plain()))
    plain["stop_rule"].update(changes)
    return plain


@pytest.mark.parametrize("outcome", ["STOP_FOR_REVIEW", "stop", "", None, "garbage", "proceed ", 3])
def test_an_unknown_outcome_is_refused_in_both_modes_and_never_lets_step_9_run(outcome):
    # VER23 IMP73: before this fix an outcome outside the closed set fell through to step9_may_run=True, even in hard mode.
    for settings in (Settings(), HARD):
        with pytest.raises(GateInputError) as caught:
            gate_candidate(_with_stop_rule(outcome=outcome), settings)
        assert str(caught.value) == "unknown_stop_outcome"


def test_an_unknown_reason_is_refused_with_a_closed_code_that_does_not_echo_the_value():
    secret = "FREE TEXT REASON ORPHA:99"
    for settings in (Settings(), HARD):
        with pytest.raises(GateInputError) as caught:
            gate_candidate(_with_stop_rule(reasons=["AMBIGUOUS_MAPPING", secret]), settings)
        assert str(caught.value) == "unknown_stop_reason" and "ORPHA" not in repr(caught.value)


@pytest.mark.parametrize("broken", [{}, {"stop_rule": None}, {"stop_rule": {"outcome": "proceed"}}, {"candidate": {"rank": "x", "disease": {"id": "D"}}}])
def test_a_node_1_output_without_a_readable_stop_rule_or_candidate_is_refused_with_a_closed_code(broken):
    plain = json.loads(json.dumps(OUTPUTS[2].to_plain()))
    plain.update(broken) if broken else plain.pop("stop_rule")
    with pytest.raises(GateInputError) as caught:
        gate_candidate(plain, HARD)
    assert str(caught.value) in {"missing_stop_rule", "missing_candidate"}


def test_the_three_known_outcomes_are_still_decided_as_before():
    assert [gate_candidate(o, HARD).step9_may_run for o in OUTPUTS] == [True, True, False]
