"""Problem documents, idempotency keys and the credential rule."""

import pytest
from genoarch_interop_ext import IdempotencyStore, abstention_result, authorize, build_document, operations, problem, refusal_problem, requires_session
from genoarch_interop_ext.api_rules import PROBLEM_TYPE_BASE, TTL_SECONDS

ABSTENTION = {"reason": "input_out_of_domain", "detail": "static text", "code": "E_V1_VERSION", "statistic": None, "next_action": "correct_v1_spec"}


def test_a_problem_document_follows_rfc_9457_and_carries_the_abstention_as_a_member():
    doc = refusal_problem(ABSTENTION, instance="/v1/imports/phenopacket-v2")
    assert doc["status"] == 422 and doc["type"] == PROBLEM_TYPE_BASE + "e-v1-version" and doc["abstention"]["reason"] == "input_out_of_domain"
    assert set(problem(409, "t", code="c")) == {"type", "title", "status"}


def test_an_abstention_is_a_200_result_not_a_problem():
    status, body = abstention_result(ABSTENTION)
    assert status == 200 and body["reason"] == "input_out_of_domain" and "type" not in body


def test_idempotency_missing_invalid_in_flight_changed_and_replay():
    store = IdempotencyStore()
    assert store.begin(None, {"a": 1}, now=0).status == 400 and store.begin("", {"a": 1}, now=0).kind == "missing"
    assert store.begin("bad key!", {"a": 1}, now=0).kind == "invalid"
    assert store.begin("k1", {"a": 1}, now=0).kind == "proceed"
    assert store.begin("k1", {"a": 1}, now=1).status == 409
    assert store.begin("k1", {"a": 2}, now=1).status == 422
    store.finish("k1", {"ok": True})
    replay = store.begin("k1", {"a": 1}, now=2)
    assert replay.kind == "replay" and replay.response == {"ok": True}
    assert store.begin("k1", {"a": 2}, now=2).kind == "changed"


def test_a_key_older_than_the_window_is_new_again():
    store = IdempotencyStore()
    store.begin("k", {"a": 1}, now=0)
    store.finish("k", {"ok": True})
    assert store.begin("k", {"a": 2}, now=TTL_SECONDS + 1).kind == "proceed"


def test_payload_key_order_does_not_change_the_digest():
    store = IdempotencyStore()
    store.begin("k", {"a": 1, "b": 2}, now=0)
    store.finish("k", {})
    assert store.begin("k", {"b": 2, "a": 1}, now=1).kind == "replay"


def test_an_api_key_gets_403_on_session_only_operations_and_a_session_may_do_them():
    ops = {name: o["operation"] for name, o in operations(build_document()).items()}
    assert authorize(ops["createAttestation"], "api_key")[0] == 403 and authorize(ops["createAttestation"], "session")[0] == 200
    assert authorize(ops["getExport"], "api_key", {"level": 1, "target": "tsv"})[0] == 200
    assert authorize(ops["getExport"], "api_key", {"level": 2, "target": "tsv"})[0] == 403
    assert authorize(ops["getExport"], "api_key", {"level": 1, "target": "mme"})[0] == 403
    assert authorize(ops["getExport"], "session", {"level": 2, "target": "mme"})[0] == 200
    assert authorize(ops["listProfiles"], None)[0] == 401 and authorize(ops["listProfiles"], "cookie")[0] == 401
    assert authorize(ops["createAttestation"], "api_key")[1]["status"] == 403
    assert not requires_session(ops["listProfiles"]) and requires_session(ops["createAttestation"])


@pytest.mark.parametrize("key", ["a" * 256, "a b", "é", "a/b"])
def test_keys_outside_the_accepted_shape_are_invalid(key):
    assert IdempotencyStore().begin(key, {}, now=0).kind == "invalid"
