"""F1b: outbound payloads carry identifiers only (acceptance F1B-5)."""

from __future__ import annotations

import json

import pytest
from genoarch_connectors.egress import looks_like_variant_string
from genoarch_entry import EgressCapture, EgressRefused, ReplayStepClient, check_outbound, guarded_call, run_question, variant_like

from ._helpers import NOW_GATES, allowlist, valid_question

NOTATIONS = ["1-12345-A-G", "chr7-55191822-T-G", "rs123456", "c.123A>G", "NM_000000.1:c.100A>G"]
IDENTIFIERS = ["HGNC:900001", "MONDO:9000001", "ORPHA:12345", "q_synth00001"]


def test_the_variant_like_screen_flags_five_notations_and_not_the_identifiers_used_in_questions():
    assert all(variant_like(n) for n in NOTATIONS), [n for n in NOTATIONS if not variant_like(n)]
    assert not any(variant_like(i) for i in IDENTIFIERS)


def test_the_connectors_package_screen_agrees_on_the_same_strings():
    assert all(looks_like_variant_string(n) for n in NOTATIONS)
    assert not any(looks_like_variant_string(i) for i in IDENTIFIERS)


def test_a_question_run_sends_four_payloads_for_four_offered_public_steps_and_they_carry_identifiers_only():
    run = run_question(valid_question(), allowlist(), NOW_GATES, "owner", ReplayStepClient(), attestation_made=True)
    payloads = [json.loads(p) for p in run.egress]
    assert [p["stage"] for p in payloads] == ["S06", "S09", "S14", "4c"]
    assert all(check_outbound(p) == [] for p in payloads)
    assert not any(variant_like(p) or looks_like_variant_string(p) for p in run.egress)
    assert {k for p in payloads for k in p} <= {"stage", "ids", "knowledge_asof", "mechanism_set"}


@pytest.mark.parametrize(
    "payload, problem",
    [
        ({"stage": "S06", "ids": ["HGNC:1"], "notes": "free text"}, "key_not_allowed"),
        ({"stage": "S06", "ids": ["HGNC:1"], "patient_id": "p-1"}, "key_not_allowed"),
        ({"stage": "S06", "ids": ["a person's name"]}, "id_not_an_identifier"),
        ({"stage": "S06", "ids": ["HGNC:1,HGNC:2"]}, "id_not_an_identifier"),
        ({"stage": "S06", "ids": []}, "ids_missing_or_too_many"),
        ({"stage": "S06"}, "ids_missing_or_too_many"),
        ({"stage": "S06", "ids": ["HGNC:%d" % i for i in range(61)]}, "ids_missing_or_too_many"),
        ({"stage": "somewhere", "ids": ["HGNC:1"]}, "stage_not_a_step_name"),
        ({"ids": ["HGNC:1"]}, "stage_not_a_step_name"),
        ({"stage": "S06", "ids": ["HGNC:1"], "knowledge_asof": "yesterday"}, "asof_not_a_date"),
        ({"stage": "S06", "ids": ["HGNC:1"], "mechanism_set": ["loss of function"]}, "mechanism_not_closed"),
        ({"stage": "S06", "ids": ["MONDO:9000001", "rs123456"]}, "id_not_an_identifier"),
        ({"stage": "S06", "ids": ["HGNC:1"], "knowledge_asof": "2025-06-01", "x": 1}, "key_not_allowed"),
    ],
)
def test_a_payload_that_is_not_identifiers_is_refused_with_a_problem_token(payload, problem):
    assert problem in check_outbound(payload)


def test_a_payload_that_is_not_an_object_or_cannot_be_written_as_json_is_refused():
    assert check_outbound(["HGNC:1"]) == ["not_an_object"]
    assert "not_canonicalisable" in check_outbound({"stage": "S06", "ids": ["HGNC:1"], "knowledge_asof": float("nan")})


class _ExplodingClient:
    def __init__(self) -> None:
        self.called = False

    def call(self, *args, **kwargs):
        self.called = True
        raise AssertionError("a refused payload reached the client")


def test_guarded_call_refuses_before_the_client_is_reached_and_captures_nothing():
    client, capture = _ExplodingClient(), EgressCapture()
    with pytest.raises(EgressRefused) as info:
        guarded_call(client, capture, "S06", ["rs123456"])
    assert not client.called and capture.sent == ()
    assert "rs123456" not in str(info.value)  # the message names the problem token, never the value


def test_a_payload_is_captured_before_the_call_so_a_failing_client_still_leaves_a_record():
    class Failing:
        def call(self, *args, **kwargs):
            raise RuntimeError("down")

    capture = EgressCapture()
    with pytest.raises(RuntimeError):
        guarded_call(Failing(), capture, "S06", ["HGNC:1"])
    assert [json.loads(p)["stage"] for p in capture.sent] == ["S06"]


def test_the_replay_client_is_synthetic_and_echoes_only_a_count():
    client = ReplayStepClient()
    answer = client.call("S06", ("HGNC:1", "MONDO:1234567"), knowledge_asof=None, mechanism_set=())
    assert answer["synthetic"] is True and answer["n_ids"] == 2
    assert "HGNC" not in json.dumps(answer)
