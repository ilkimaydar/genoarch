"""SF4 task 10 (partial): the document-driven client with an injected transport, keys, polling, version rule and local validation."""

import json

import pytest
from genoarch_interop_ext import ApiError, Client, NetworkRefused, RefusingTransport, SdkError, check_server_version, poll_until, validate_import_locally
from genoarch_interop_ext.sdk import ApiRequest, ApiResponse, major

from .helpers import load_example

BODY_RESULT = {"report": {"warnings": [], "dropped": {}, "identifier_class_dropped": [], "answer_bearing_fields_ignored": []}}
ABSTENTION = {"reason": "input_out_of_domain", "detail": "static", "code": None, "statistic": None, "next_action": None}


class Fake:
    def __init__(self, *answers):
        self.answers, self.seen = list(answers), []

    def send(self, request):
        self.seen.append(request)
        status, body = self.answers.pop(0)
        return ApiResponse(status, (), json.dumps(body).encode("utf-8") if body is not None else b"")


def test_the_default_transport_refuses_even_when_the_network_variable_is_set(monkeypatch):
    monkeypatch.setenv("GENOARCH_ALLOW_NETWORK", "1")
    with pytest.raises(NetworkRefused) as info:
        Client().list_profiles()
    assert info.value.code == "E_NO_TRANSPORT"
    with pytest.raises(NetworkRefused):
        RefusingTransport().send(ApiRequest("GET", "/v1/profiles"))


def test_requests_are_built_from_the_document_with_encoding_and_headers():
    client = Client(Fake(), credential="YOUR_TOKEN_HERE")
    request = client.build_request("getExport", path_params={"id": "run 1/x", "target": "tsv"}, query={"level": 1})
    assert request.path == "/v1/runs/run%201%2Fx/exports/tsv" and request.query == (("level", "1"),) and request.headers == (("x-api-key", "YOUR_TOKEN_HERE"),)
    session = Client(Fake(), credential="YOUR_TOKEN_HERE", credential_kind="session").build_request("listProfiles")
    assert session.headers == (("authorization", "Bearer YOUR_TOKEN_HERE"),)
    posted = client.build_request("importProfile", path_params={"profile": "vcf"}, body={"b": 1, "a": 2}, idempotency_key="k-1")
    assert posted.body == b'{"a":2,"b":1}' and ("idempotency-key", "k-1") in posted.headers and ("content-type", "application/json") in posted.headers
    assert Client(Fake()).build_request("listProfiles").headers == ()


@pytest.mark.parametrize(
    ("call", "code"),
    [
        (lambda c: c.build_request("nope"), "E_UNKNOWN_OPERATION"),
        (lambda c: c.build_request("getExport", path_params={"id": "r"}), "E_MISSING_PARAMETER"),
        (lambda c: c.build_request("importProfile", path_params={"profile": "vcf"}, body={}), "E_MISSING_PARAMETER"),
        (lambda c: c.build_request("importProfile", path_params={"profile": "vcf"}, idempotency_key="k"), "E_MISSING_BODY"),
        (lambda c: c.get_export("run_1", "mme"), "E_ATTESTATION_NEEDED"),
        (lambda c: c.get_export("run_1", "tsv", level=2), "E_ATTESTATION_NEEDED"),
    ],
)
def test_the_client_refuses_before_sending(call, code):
    fake = Fake()
    with pytest.raises(SdkError) as info:
        call(Client(fake))
    assert info.value.code == code and fake.seen == []


def test_the_repr_never_shows_the_credential():
    assert "YOUR_TOKEN_HERE" not in repr(Client(credential="YOUR_TOKEN_HERE")) and "has_credential=True" in repr(Client(credential="x"))
    with pytest.raises(SdkError):
        Client(credential_kind="cookie")


def test_an_abstention_is_a_result_and_an_error_status_raises_with_the_problem_document():
    client = Client(Fake((200, ABSTENTION), (200, BODY_RESULT), (422, {"type": "t", "title": "x", "status": 422}), (500, None)))
    assert client.import_profile("phenopacket-v2", {}, requested_stages=["b", "a"], idempotency_key="k").kind == "abstention"
    assert client.import_profile("phenopacket-v2", {}, requested_stages=["a"], idempotency_key="k2").kind == "result"
    with pytest.raises(ApiError) as info:
        client.import_profile("phenopacket-v2", {}, requested_stages=["a"], idempotency_key="k3")
    assert info.value.status == 422 and info.value.problem["status"] == 422
    with pytest.raises(ApiError) as bad:
        client.list_profiles()
    assert bad.value.problem is None and bad.value.status == 500


def test_export_and_profile_calls_use_the_documented_routes():
    fake = Fake((200, {"profiles": [{"id": "x"}]}), (200, {"content_sha256": "0" * 64}))
    client = Client(fake)
    assert client.list_profiles() == [{"id": "x"}]
    assert client.get_export("run_1", "mme", level=2, attestation_id="att_1").kind == "export"
    assert fake.seen[1].query == (("attestation_id", "att_1"), ("level", "2")) and fake.seen[1].path == "/v1/runs/run_1/exports/mme"


def test_the_client_refuses_a_server_with_a_newer_major_version():
    check_server_version("1.4.2")
    check_server_version("1.0.0", "1.9.9")
    with pytest.raises(SdkError) as info:
        check_server_version("2.0.0")
    assert info.value.code == "E_SERVER_MAJOR_NEWER"
    assert major("10.2.0") == 10
    for text in ("x", "1", 1):
        with pytest.raises(SdkError):
            major(text)


def test_polling_stops_when_done_and_runs_out_with_a_code():
    states = iter(["running", "running", "done"])
    sleeps = []
    assert poll_until(lambda: next(states), lambda s: s == "done", attempts=5, delay_seconds=2, sleep=sleeps.append) == "done" and sleeps == [2, 2]
    with pytest.raises(SdkError) as info:
        poll_until(lambda: "running", lambda s: False, attempts=2, delay_seconds=1, sleep=sleeps.append)
    assert info.value.code == "E_POLL_EXHAUSTED"


def test_local_validation_uses_the_server_library_and_sends_nothing():
    assert validate_import_locally("phenopacket-v2", load_example("family_trio.input.synthetic.json"))["ok"] is True
    assert validate_import_locally("phenopacket-v2", {"phenopacketSchemaVersion": "1.0"})["ok"] is False
    assert validate_import_locally("ped", "")["ok"] is False
    assert validate_import_locally("vcf", "not a vcf")["ok"] is False
    with pytest.raises(SdkError):
        validate_import_locally("tsv", "x")
