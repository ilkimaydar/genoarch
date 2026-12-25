"""Transports: the network switch, the guarded default, the replay transport and the fixture loader. No test here opens a connection."""
import json
import socket

import genoarch_models.transport as transport_module
import pytest
from genoarch_models import (
    CredentialError,
    CredentialKind,
    GuardedTransport,
    NetworkDisabledError,
    NoCredential,
    NoLiveTransportError,
    ReplayMissError,
    ReplayTransport,
    SessionUserKey,
    TransportError,
    TransportRequest,
    TransportResponse,
    load_fixture,
    network_allowed,
    require_network_allowed,
)
from genoarch_models.transport import ENV_ALLOW_NETWORK, FIXTURE_DIR, RecordedCall

from ._helpers import CANARY, FIXTURE_REVISION


def request(route="rank_perturbation_effects", credential=None, payload=None):
    return TransportRequest(
        model_id="cellgemma_e4b", route=route, payload=payload if payload is not None else {"a": 1}, credential=credential or NoCredential(),
        model_revision=FIXTURE_REVISION,
    )


class Spy:
    in_process = False
    synthetic = False

    def __init__(self):
        self.seen = []

    def send(self, req):
        self.seen.append(req)
        return TransportResponse(status=200, body={"ok": True})


# ---- the switch ----------------------------------------------------------------------------------------------------------------
def test_the_switch_name_is_the_one_in_the_brief():
    assert ENV_ALLOW_NETWORK == "GENOARCH_ALLOW_NETWORK"


@pytest.mark.parametrize("value", ["1"])
def test_only_the_exact_value_one_switches_the_network_on(value):
    assert network_allowed({ENV_ALLOW_NETWORK: value}) is True


@pytest.mark.parametrize("value", ["0", "", "true", "True", "yes", "on", "01", "1 ", " 1", "11", "2", "-1", "one", "1\n"])
def test_every_other_value_leaves_the_network_off(value):
    assert network_allowed({ENV_ALLOW_NETWORK: value}) is False


def test_an_unset_variable_leaves_the_network_off():
    assert network_allowed({}) is False
    assert network_allowed({"OTHER": "1"}) is False


def test_the_switch_reads_the_process_environment_by_default(monkeypatch):
    monkeypatch.delenv(ENV_ALLOW_NETWORK, raising=False)
    assert network_allowed() is False
    monkeypatch.setenv(ENV_ALLOW_NETWORK, "1")
    assert network_allowed() is True
    monkeypatch.setenv(ENV_ALLOW_NETWORK, "0")
    assert network_allowed() is False


def test_require_network_allowed_raises_with_the_variable_name_and_no_request_made():
    with pytest.raises(NetworkDisabledError) as raised:
        require_network_allowed({})
    assert ENV_ALLOW_NETWORK in str(raised.value) and "no request was made" in str(raised.value)
    require_network_allowed({ENV_ALLOW_NETWORK: "1"})  # does not raise


def test_the_two_refusals_are_transport_errors():
    assert issubclass(NetworkDisabledError, TransportError) and issubclass(NoLiveTransportError, TransportError)
    assert issubclass(ReplayMissError, TransportError)


# ---- the guarded transport -----------------------------------------------------------------------------------------------------
def test_the_guarded_transport_refuses_by_default(monkeypatch):
    monkeypatch.delenv(ENV_ALLOW_NETWORK, raising=False)
    with pytest.raises(NetworkDisabledError):
        GuardedTransport().send(request())


def test_the_guarded_transport_with_the_switch_on_still_has_nothing_to_forward_to():
    with pytest.raises(NoLiveTransportError) as raised:
        GuardedTransport(environ={ENV_ALLOW_NETWORK: "1"}).send(request())
    assert "no network code" in str(raised.value)


def test_the_guarded_transport_forwards_only_when_the_switch_is_on_and_an_inner_transport_exists():
    spy = Spy()
    off = GuardedTransport(spy, environ={})
    with pytest.raises(NetworkDisabledError):
        off.send(request())
    assert spy.seen == []  # the inner transport was never reached
    on = GuardedTransport(spy, environ={ENV_ALLOW_NETWORK: "1"})
    assert on.send(request()).body == {"ok": True}
    assert len(spy.seen) == 1


def test_the_guarded_transport_reads_the_switch_at_each_send(monkeypatch):
    spy = Spy()
    guarded = GuardedTransport(spy)
    monkeypatch.setenv(ENV_ALLOW_NETWORK, "1")
    guarded.send(request())
    monkeypatch.setenv(ENV_ALLOW_NETWORK, "0")
    with pytest.raises(NetworkDisabledError):
        guarded.send(request())
    assert len(spy.seen) == 1


def test_the_guarded_transport_is_not_in_process_and_not_synthetic():
    guarded = GuardedTransport()
    assert guarded.in_process is False and guarded.synthetic is False
    assert repr(guarded) == "GuardedTransport(inner=none)" and repr(GuardedTransport(Spy())) == "GuardedTransport(inner=set)"


# ---- the replay transport ------------------------------------------------------------------------------------------------------
def test_the_replay_transport_serves_a_recorded_route_and_records_the_call_without_payload_or_key():
    replay = ReplayTransport.from_fixture("cellgemma.synthetic.json")
    source = SessionUserKey("example_provider", CANARY)
    reply = replay.send(request(credential=source, payload={"secret_looking": "value"}))
    assert reply.status == 200 and "ranked_tokens" in reply.body
    (call,) = replay.calls
    assert isinstance(call, RecordedCall)
    assert call.credential_kind == "session_user_key" and call.provider == "example_provider" and call.authorised is True
    assert call.payload_sha256.startswith("sha256:") and len(call.payload_sha256) == 71
    text = repr(call) + json.dumps(call.__dict__, default=str) + repr(replay)
    assert CANARY not in text and "secret_looking" not in text


def test_the_replay_transport_marks_an_unkeyed_call_as_not_authorised():
    replay = ReplayTransport.from_fixture("cellgemma.synthetic.json")
    replay.send(request())
    assert replay.calls[0].authorised is False and replay.calls[0].credential_kind == "none" and replay.calls[0].provider is None


def test_the_replay_transport_raises_on_a_route_it_has_no_record_for():
    replay = ReplayTransport.from_fixture("cellgemma.synthetic.json")
    with pytest.raises(ReplayMissError):
        replay.send(request(route="no_such_route"))
    assert replay.calls == ()


def test_the_replay_transport_exercises_the_credential_and_a_revoked_key_raises():
    replay = ReplayTransport.from_fixture("cellgemma.synthetic.json")
    source = SessionUserKey("example_provider", CANARY)
    source.revoke()
    with pytest.raises(CredentialError):
        replay.send(request(credential=source))
    assert replay.calls == ()


def test_the_replay_transport_returns_a_fresh_copy_of_the_body_each_time():
    replay = ReplayTransport.from_fixture("cellgemma.synthetic.json")
    first = replay.send(request())
    first.body["ranked_tokens"].append("+MUTATED")
    second = replay.send(request())
    assert "+MUTATED" not in second.body["ranked_tokens"]


def test_the_replay_transport_copies_the_routes_it_is_given():
    routes = {"r": {"status": 200, "body": {"x": [1]}}}
    replay = ReplayTransport(routes)
    routes["r"]["body"]["x"].append(2)
    assert replay.send(request(route="r")).body == {"x": [1]}


def test_a_recorded_status_defaults_to_200_and_may_be_an_error():
    replay = ReplayTransport({"ok": {"body": {"a": 1}}, "bad": {"status": 503, "body": {}}})
    assert replay.send(request(route="ok")).status == 200
    assert replay.send(request(route="bad")).status == 503


@pytest.mark.parametrize("routes", [{"r": {"status": 200}}, {"r": {"body": []}}, {"r": {"body": "text"}}, {"r": {"body": None}}])
def test_a_replay_route_without_an_object_body_is_refused(routes):
    with pytest.raises(TransportError):
        ReplayTransport(routes)


def test_the_replay_transport_is_in_process_and_synthetic():
    replay = ReplayTransport({})
    assert replay.in_process is True and replay.synthetic is True


def test_the_replay_transport_does_not_open_a_socket(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("a socket was created")

    monkeypatch.setattr(socket, "socket", refuse)
    ReplayTransport.from_fixture("cellgemma.synthetic.json").send(request())


# ---- fixtures ------------------------------------------------------------------------------------------------------------------
def test_every_packaged_fixture_is_named_synthetic_and_says_so_inside():
    files = sorted(FIXTURE_DIR.glob("*.json"))
    assert len(files) >= 5
    for path in files:
        assert path.name.endswith(".synthetic.json"), path.name
        data = json.loads(path.read_text(encoding="utf-8"))
        assert data["synthetic"] is True and data["description"].startswith("SYNTHETIC")
        assert load_fixture(path.name) == data


@pytest.mark.parametrize(
    "name",
    [
        "", "x.json", "x.synthetic.json.bak", "../x.synthetic.json", "dir/x.synthetic.json", "X.synthetic.json", "1x.synthetic.json", "x synthetic.json",
        ".synthetic.json",
    ],
)
def test_the_fixture_loader_refuses_a_name_that_is_not_of_the_form_name_dot_synthetic_dot_json(name):
    with pytest.raises(TransportError) as raised:
        load_fixture(name)
    assert "synthetic.json" in str(raised.value)


def test_the_fixture_loader_refuses_a_missing_file():
    with pytest.raises(TransportError) as raised:
        load_fixture("not_there.synthetic.json")
    assert "could not be read" in str(raised.value)


@pytest.mark.parametrize(
    ("text", "message"),
    [("{not json", "not valid JSON"), ("[1, 2]", "synthetic: true"), ('{"synthetic": false}', "synthetic: true"), ('{"adapter": "x"}', "synthetic: true"),
     ('{"synthetic": "true"}', "synthetic: true")],
)
def test_the_fixture_loader_refuses_a_file_that_is_not_flagged_synthetic(tmp_path, monkeypatch, text, message):
    (tmp_path / "odd.synthetic.json").write_text(text, encoding="utf-8")
    monkeypatch.setattr(transport_module, "FIXTURE_DIR", tmp_path)
    with pytest.raises(TransportError) as raised:
        load_fixture("odd.synthetic.json")
    assert message in str(raised.value)


def test_a_fixture_without_a_routes_object_cannot_make_a_replay_transport(tmp_path, monkeypatch):
    (tmp_path / "flat.synthetic.json").write_text('{"synthetic": true, "routes": []}', encoding="utf-8")
    monkeypatch.setattr(transport_module, "FIXTURE_DIR", tmp_path)
    with pytest.raises(TransportError):
        ReplayTransport.from_fixture("flat.synthetic.json")


def test_loading_a_fixture_does_not_touch_the_network():
    load_fixture("cellgemma.synthetic.json")
    load_fixture("alphamissense_table.synthetic.json")


# ---- the test suite's own guard ------------------------------------------------------------------------------------------------
def test_the_suite_refuses_outgoing_connections_unless_the_switch_is_on():
    if network_allowed():
        pytest.skip("GENOARCH_ALLOW_NETWORK=1 lifts the guard on purpose")
    with pytest.raises(OSError, match="refuse network"):
        socket.create_connection(("localhost", 9), timeout=0.1)
    with pytest.raises(OSError, match="refuse network"):
        socket.getaddrinfo("localhost", 9)
    sock = socket.socket()
    try:
        with pytest.raises(OSError, match="refuse network"):
            sock.connect(("127.0.0.1", 9))
    finally:
        sock.close()


def test_the_credential_kind_of_a_recorded_call_is_a_plain_string():
    replay = ReplayTransport.from_fixture("cellgemma.synthetic.json")
    replay.send(request(credential=NoCredential()))
    assert replay.calls[0].credential_kind == CredentialKind.NONE.value
