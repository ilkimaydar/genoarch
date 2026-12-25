"""Replay of the composed status over a set of cases (S17 task 14): counts for metrics 6 and 7, verification, counts behind metric 9. Synthetic cases only."""

from __future__ import annotations

import copy
import itertools
import json

from genoarch_report import CaseOutcome, assemble_or_refuse, replay, replay_case
from genoarch_report.replay import STATUS_ORDER, ceiling_of, top_gene_of

from ._helpers import envelope, load_input

S05_STATES = [
    ("answered", True, None, [1, 2]),
    ("answered_no_carry", True, None, []),
    ("below_threshold_carry", False, "below_threshold", [1, 2]),
    ("below_threshold_no_carry", False, "below_threshold", []),
    ("calibration_void_carry", False, "calibration_void", [1, 2]),
    ("nota_leads", False, "nota_leads", [1, 2]),
]
S07_LABELS = ["corroborated", "contradicted", "weakly_against", "discordant"]


def case_for(state, label):
    """One synthetic case: the example input with S05's gate and the top candidate's S07 label edited."""
    _, answered, why, carry = state
    raw = load_input()
    payload = envelope(raw, "S05")["payload"]
    payload["gate"].update({"answered": answered, "withheld_because": why})
    payload["carry_forward"] = carry
    if not answered:
        envelope(raw, "S05")["status"] = "ABSTAINED"
        envelope(raw, "S08")["payload"].update({"cascade_status": "ABSTAINED", "status": "ABSTAINED"})
    for cand in envelope(raw, "S07")["payload"]["candidates"]:
        if cand.get("rank") == 1:
            cand["label"] = label
    return raw


def expected_status(state, label):
    """Written out here from S17 section 4.2, independently of the package."""
    _, answered, why, carry = state
    if answered:
        return "candidate" if label in ("contradicted", "discordant") else "answered"
    return "candidate" if carry and why in ("below_threshold", "calibration_void") else "abstained"


CASES = {f"{state[0]}|{label}": case_for(state, label) for state, label in itertools.product(S05_STATES, S07_LABELS)}


def test_the_example_replays_as_a_built_deterministic_monotone_verified_case():
    outcome = replay_case("example", load_input())
    assert outcome == CaseOutcome("example", True, (), "candidate", "answered", True, True, True, None)


def test_a_grid_of_twenty_four_cases_replays_with_the_status_of_the_rule_and_never_above_its_ceiling():
    result = replay(CASES)
    assert result["n_cases"] == 24 and result["built"] == 24 and result["refused"] == 0
    assert result["deterministic"] == result["monotone"] == result["verified"] == 24
    by_id = {c["case_id"]: c for c in result["cases"]}
    for (state, label), key in zip(itertools.product(S05_STATES, S07_LABELS), CASES):
        assert by_id[key]["status"] == expected_status(state, label), key
        assert STATUS_ORDER.index(by_id[key]["status"]) <= STATUS_ORDER.index(by_id[key]["ceiling"]), key
    counts = result["status_counts"]
    expected = [expected_status(state, label) for state, label in itertools.product(S05_STATES, S07_LABELS)]
    assert sum(counts.values()) == 24 and counts == {status: expected.count(status) for status in STATUS_ORDER}


def test_a_refused_case_is_counted_as_refused_with_its_codes_and_not_in_the_other_totals():
    broken = load_input()
    broken["envelopes"].remove(envelope(broken, "S06"))
    result = replay({"good": load_input(), "broken": broken})
    assert (result["n_cases"], result["built"], result["refused"]) == (2, 1, 1)
    assert result["monotone"] == result["verified"] == result["deterministic"] == 1
    refused = next(c for c in result["cases"] if c["case_id"] == "broken")
    assert refused["built"] is False and refused["refusal_codes"] == ["S17-REFUSE-INPUT"] and refused["status"] is None


def test_the_ceiling_is_read_from_the_raw_input_for_every_gate_state():
    for state in S05_STATES:
        withheld_with_carry = bool(state[3]) and state[2] != "nota_leads"
        assert ceiling_of(case_for(state, "corroborated")) == ("answered" if state[1] else ("candidate" if withheld_with_carry else "abstained"))
    no_gate = load_input()
    envelope(no_gate, "S05")["payload"]["gate"] = None
    assert ceiling_of(no_gate) == "abstained" and ceiling_of({}) == "abstained" and top_gene_of({}) is None
    assert top_gene_of(load_input()) == "GENE_A"


def test_the_solved_gene_is_counted_only_for_answered_reports_and_no_rate_is_computed():
    answered = case_for(S05_STATES[0], "corroborated")
    withheld = case_for(S05_STATES[2], "corroborated")
    result = replay({"a": answered, "b": answered, "c": answered, "d": withheld}, {"a": "GENE_A", "b": "GENE_B", "d": "GENE_A"})
    assert result["answered"] == {"n": 3, "top_gene_is_solved_gene": 1, "top_gene_differs": 1, "no_solved_gene": 1}
    keys = set()
    pending = [result]
    while pending:
        node = pending.pop()
        if isinstance(node, dict):
            keys.update(node)
            pending.extend(node.values())
        elif isinstance(node, list):
            pending.extend(node)
    assert not [k for k in keys if any(word in k for word in ("rate", "error", "interval", "p_value", "threshold"))]
    assert "no interval and no threshold" in result["note"]


def test_a_check_can_fail_an_assembler_that_raises_the_status_or_changes_between_runs_is_caught():
    def raising(raw):
        report, refusals = assemble_or_refuse(raw)
        return report.model_copy(update={"verdict": report.verdict.model_copy(update={"status": "answered"})}), refusals

    outcome = replay_case("raised", load_input(), assemble=raising)
    assert outcome.status == "answered" and outcome.ceiling == "answered" and outcome.monotone is True
    withheld = case_for(S05_STATES[2], "corroborated")
    outcome = replay_case("raised", withheld, assemble=raising)
    assert outcome.status == "answered" and outcome.ceiling == "candidate" and outcome.monotone is False and outcome.verified is False

    calls = itertools.count()

    def drifting(raw):
        report, refusals = assemble_or_refuse(raw)
        header = report.header.model_copy(update={"content_sha256": "sha256:" + str(next(calls)) * 64})
        return report.model_copy(update={"header": header}), refusals

    assert replay_case("drift", load_input(), assemble=drifting).deterministic is False


def test_replaying_does_not_change_the_cases_and_gives_the_same_result_twice():
    before = copy.deepcopy(CASES)
    first, second = replay(CASES), replay(CASES)
    assert CASES == before and json.dumps(first, sort_keys=True) == json.dumps(second, sort_keys=True)
