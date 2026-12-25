"""Key handling: a canary key goes through the whole adapter flow and must show up nowhere but in the header the injected transport receives."""
import copy
import dataclasses
import json
import logging
import pickle
import traceback

import pytest
from genoarch_models import (
    CredentialError,
    CredentialKind,
    CredentialRef,
    CredentialSource,
    NoCredential,
    PlatformHeldKey,
    ResponseStatus,
    SecretValue,
    SessionUserKey,
    TransportRequest,
    TransportResponse,
    get_adapter,
    load_fixture,
)
from genoarch_models.credentials import REDACTED

from ._helpers import CANARY, FIXTURE_REVISION, TODAY, context, example, full_operator, resolved_context


class CapturingTransport:
    """A test-defined transport that behaves like a real one in the one respect that matters here: it asks the credential for its header at send time.

    It is the positive control of the redaction tests: the canary must reach this header, and must reach nothing else.
    """

    in_process = True
    synthetic = True

    def __init__(self, body):
        self.body = body
        self.headers = []
        self.requests = []

    def send(self, request: TransportRequest) -> TransportResponse:
        headers = {}
        request.credential.authorise(headers)
        self.headers.append(headers)
        self.requests.append(request)
        return TransportResponse(status=200, body=self.body)


def alphagenome_body():
    return load_fixture("alphagenome.synthetic.json")["routes"]["predict_variant_effect"]["body"]


def surfaces(*objects):
    """Every text a log line, a debugger or a serialiser could make of each object."""
    texts = []
    for item in objects:
        texts += [repr(item), str(item), format(item), f"{item}", "%s" % (item,), "%r" % (item,)]  # noqa: UP031
        if hasattr(item, "model_dump_json"):
            texts.append(item.model_dump_json())
            texts.append(json.dumps(item.model_dump(mode="json"), sort_keys=True))
        if hasattr(item, "__dict__"):
            texts.append(repr(vars(item)))
        try:
            texts.append(pickle.dumps(item).decode("latin-1"))
        except Exception as error:  # noqa: BLE001 - a refusal is fine: its message is checked as a surface too
            texts.append(f"{type(error).__name__}: {error}")
    return texts


def run_flow(source, *, transport=None, context_credential=CredentialKind.SESSION_USER_KEY):
    adapter = get_adapter("alphagenome")
    transport = transport if transport is not None else CapturingTransport(alphagenome_body())
    response = adapter.call(
        example("alphagenome"), operator=full_operator(), context=resolved_context(credential=context_credential), retrieval_date=TODAY,
        credential=source, transport=transport, model_revision=FIXTURE_REVISION, synthetic=True,
    )
    return adapter, response, transport


# ---- SecretValue ---------------------------------------------------------------------------------------------------------------
def test_a_secret_value_shows_nothing_in_any_text_form():
    secret = SecretValue(CANARY)
    for text in surfaces(secret):
        assert CANARY not in text
    assert repr(secret) == f"SecretValue({REDACTED})"
    assert str(secret) == REDACTED and format(secret) == REDACTED and f"{secret:>40}" == REDACTED


def test_a_secret_value_reveals_its_secret_only_on_request():
    assert SecretValue(CANARY).reveal() == CANARY


@pytest.mark.parametrize("bad", ["", "   ", "\n\t", None, 12345, b"bytes", ["x"]])
def test_a_secret_value_refuses_an_empty_or_non_string_secret(bad):
    with pytest.raises(CredentialError) as raised:
        SecretValue(bad)
    assert "non-empty string" in str(raised.value)


def test_a_secret_value_cannot_be_pickled():
    for protocol in range(0, pickle.HIGHEST_PROTOCOL + 1):
        with pytest.raises(CredentialError) as raised:
            pickle.dumps(SecretValue(CANARY), protocol=protocol)
        assert CANARY not in str(raised.value)


def test_a_secret_value_cannot_be_copied():
    secret = SecretValue(CANARY)
    for fn in (copy.copy, copy.deepcopy):
        with pytest.raises(CredentialError) as raised:
            fn(secret)
        assert CANARY not in str(raised.value)


def test_a_secret_value_cannot_be_serialised_to_json():
    with pytest.raises(TypeError) as raised:
        json.dumps({"key": SecretValue(CANARY)})
    assert CANARY not in str(raised.value)
    assert CANARY not in json.dumps({"key": str(SecretValue(CANARY))})


def test_a_secret_value_is_immutable():
    secret = SecretValue(CANARY)
    with pytest.raises(CredentialError):
        secret.reveal = lambda: "other"  # type: ignore[method-assign]
    with pytest.raises(CredentialError):
        secret._secret = "other"
    assert secret.reveal() == CANARY


def test_two_secret_values_with_the_same_text_are_not_equal_and_hash_by_identity():
    first, second = SecretValue(CANARY), SecretValue(CANARY)
    assert first != second and first == first  # noqa: PLR0124
    assert len({first, second}) == 2
    assert bool(first) is True


def test_a_secret_value_has_no_instance_dictionary_to_dump():
    assert not hasattr(SecretValue(CANARY), "__dict__")


# ---- SessionUserKey ------------------------------------------------------------------------------------------------------------
def test_a_session_key_never_shows_the_key_in_any_text_form():
    source = SessionUserKey("example_provider", CANARY)
    for text in surfaces(source, source.reference(), source.events()):
        assert CANARY not in text
    assert CANARY not in repr(source.events()) and CANARY not in " ".join(event.model_dump_json() for event in source.events())


def test_a_session_key_writes_its_header_at_send_time_and_only_there():
    source = SessionUserKey("example_provider", CANARY)
    headers = {}
    source.authorise(headers)
    assert headers == {"Authorization": f"Bearer {CANARY}"}
    other = {}
    source.authorise(other, header="X-Example-Key", scheme="", purpose="test")
    assert other == {"X-Example-Key": CANARY}


def test_a_session_key_records_events_without_the_key():
    source = SessionUserKey("example_provider", CANARY, key_id="session_1")
    source.authorise({}, purpose="model_call")
    source.revoke()
    events = source.events()
    assert [item.event for item in events] == ["key.store", "key.use", "key.revoke"]
    assert {item.key_id for item in events} == {"session_1"} and {item.provider for item in events} == {"example_provider"}
    assert [item.purpose for item in events] == ["session", "model_call", "session"]
    assert all(CANARY not in item.model_dump_json() for item in events)


def test_a_revoked_session_key_never_authorises_again_and_says_so_without_the_key():
    source = SessionUserKey("example_provider", CANARY)
    assert source.available()
    source.revoke()
    source.revoke()  # a second revoke changes nothing
    assert not source.available()
    headers = {}
    with pytest.raises(CredentialError) as raised:
        source.authorise(headers)
    assert headers == {}
    for text in (str(raised.value), repr(raised.value), "".join(traceback.format_exception(raised.value))):
        assert CANARY not in text
    assert [item.event for item in source.events()] == ["key.store", "key.revoke", "key.use_denied"]


def test_a_session_key_holds_its_secret_only_inside_a_secret_value():
    source = SessionUserKey("example_provider", CANARY)
    stored = vars(source)
    assert all(not (isinstance(value, str) and CANARY in value) for value in stored.values())
    assert isinstance(stored["_secret"], SecretValue)
    assert CANARY not in repr(stored)


def test_a_session_key_reference_has_kind_provider_and_key_id_only():
    ref = SessionUserKey("example_provider", CANARY, key_id="k9").reference()
    assert isinstance(ref, CredentialRef)
    assert ref.model_dump(mode="json") == {"kind": "session_user_key", "provider": "example_provider", "key_id": "k9"}


@pytest.mark.parametrize("provider", ["", "Upper", "1abc", "has space", "a" * 40, "slash/y", "http://x", "x"])
def test_a_session_key_refuses_an_odd_provider_name(provider):
    with pytest.raises(CredentialError) as raised:
        SessionUserKey(provider, CANARY)
    assert CANARY not in str(raised.value)


@pytest.mark.parametrize("key_id", ["has space", "", "x" * 40, "a/b", "k;1"])
def test_a_session_key_replaces_an_odd_key_id_with_the_default(key_id):
    assert SessionUserKey("example_provider", CANARY, key_id=key_id).reference().key_id == "k1"


def test_a_session_key_cannot_be_pickled_or_copied():
    source = SessionUserKey("example_provider", CANARY)
    for call in (pickle.dumps, copy.copy, copy.deepcopy):
        with pytest.raises(CredentialError) as raised:
            call(source)
        assert CANARY not in str(raised.value)


def test_a_session_key_rejects_an_empty_key():
    with pytest.raises(CredentialError):
        SessionUserKey("example_provider", "")


# ---- PlatformHeldKey -----------------------------------------------------------------------------------------------------------
def test_a_platform_key_fetches_through_its_getter_at_send_time_and_keeps_nothing():
    calls = []

    def getter():
        calls.append(1)
        return CANARY

    source = PlatformHeldKey("example_provider", getter)
    assert calls == []  # nothing is fetched at construction
    headers = {}
    source.authorise(headers)
    assert headers == {"Authorization": f"Bearer {CANARY}"} and calls == [1]
    assert CANARY not in repr(vars(source)) and CANARY not in "".join(surfaces(source, source.reference()))


def test_a_platform_key_whose_getter_fails_is_unavailable_and_its_message_is_dropped():
    def getter():
        raise RuntimeError("the vault said " + CANARY)

    source = PlatformHeldKey("example_provider", getter)
    assert source.available() is False
    with pytest.raises(CredentialError) as raised:
        source.authorise({})
    assert raised.value.__cause__ is None and raised.value.__suppress_context__ is True
    for text in (str(raised.value), repr(raised.value), "".join(traceback.format_exception(raised.value))):
        assert CANARY not in text


@pytest.mark.parametrize("value", ["", "   "])
def test_a_platform_key_with_an_empty_secret_is_not_usable(value):
    source = PlatformHeldKey("example_provider", lambda: value)
    assert source.available() is False
    with pytest.raises(CredentialError):
        source.authorise({})


def test_a_platform_key_cannot_be_pickled_or_copied():
    source = PlatformHeldKey("example_provider", lambda: CANARY)
    for call in (pickle.dumps, copy.copy, copy.deepcopy):
        with pytest.raises(CredentialError) as raised:
            call(source)
        assert CANARY not in str(raised.value)


def test_a_platform_key_reference_names_the_kind_only():
    ref = PlatformHeldKey("example_provider", lambda: CANARY, key_id="p2").reference()
    assert ref.model_dump(mode="json") == {"kind": "platform_held", "provider": "example_provider", "key_id": "p2"}


# ---- NoCredential and the protocol ---------------------------------------------------------------------------------------------
def test_no_credential_adds_nothing_and_is_never_available():
    source = NoCredential()
    headers = {"X": "y"}
    source.authorise(headers)
    assert headers == {"X": "y"} and source.available() is False
    assert source.kind == CredentialKind.NONE and source.provider is None
    assert source.reference().model_dump(mode="json") == {"kind": "none", "provider": None, "key_id": None}


def test_the_three_sources_satisfy_the_credential_source_protocol():
    for source in (NoCredential(), SessionUserKey("example_provider", CANARY), PlatformHeldKey("example_provider", lambda: CANARY)):
        assert isinstance(source, CredentialSource)


def test_an_object_without_the_methods_is_not_a_credential_source():
    class Fake:
        kind = CredentialKind.NONE

    assert not isinstance(Fake(), CredentialSource)


def test_a_transport_request_cannot_be_turned_into_a_dictionary_with_the_key_inside():
    request = TransportRequest(
        model_id="alphagenome2_api", route="predict_variant_effect", payload={}, credential=SessionUserKey("example_provider", CANARY),
        model_revision=FIXTURE_REVISION,
    )
    assert "<source>" in repr(request) and CANARY not in repr(request)
    with pytest.raises(CredentialError):
        dataclasses.asdict(request)


# ---- the canary through the whole adapter flow --------------------------------------------------------------------------------
def test_the_positive_control_the_canary_reaches_the_transport_header():
    _, response, transport = run_flow(SessionUserKey("example_provider", CANARY))
    assert response.status == ResponseStatus.OK
    assert transport.headers == [{"Authorization": f"Bearer {CANARY}"}]  # if this fails the tests below prove nothing


def test_the_canary_is_in_no_envelope_repr_or_serialised_object(caplog):
    caplog.set_level(logging.DEBUG)
    source = SessionUserKey("example_provider", CANARY)
    adapter, response, transport = run_flow(source)
    validated = adapter.validate_input(example("alphagenome"))
    request = adapter.prepare_request(validated, retrieval_date=TODAY, model_revision=FIXTURE_REVISION, credential=source, synthetic=True)
    objects = [response, request, response.provenance, request.provenance, request.credential_ref, adapter.describe(), transport.requests[0], source]
    for text in surfaces(*objects):
        assert CANARY not in text
    assert request.credential_ref.model_dump(mode="json")["kind"] == "session_user_key"
    assert CANARY not in caplog.text


def test_the_canary_is_in_no_output_stream_or_log_line(capsys, caplog):
    caplog.set_level(logging.DEBUG)
    logger = logging.getLogger("genoarch_models.canary_test")
    source = SessionUserKey("example_provider", CANARY)
    _, response, transport = run_flow(source)
    logger.info("source=%s response=%s", source, response)
    logger.info("request=%r", transport.requests[0])
    print(repr(source), response, file=None)
    # The wrapper is formatted the way logging formats an argument (`%s`, and `%r` for a repr), so the text is the one a log line would carry.
    wrapper_text = "wrapper=%s repr=%r" % (SecretValue(CANARY), SecretValue(CANARY))
    out, err = capsys.readouterr()
    assert CANARY not in out and CANARY not in err and CANARY not in caplog.text and CANARY not in wrapper_text
    assert "SecretValue(<redacted>)" in wrapper_text and REDACTED in caplog.text  # the lines were written and are not empty


def test_the_log_capture_would_have_seen_the_canary_if_a_line_carried_it(caplog):
    caplog.set_level(logging.DEBUG)
    logging.getLogger("genoarch_models.canary_test").info("deliberate leak %s", CANARY)
    assert CANARY in caplog.text  # positive control for the log tests above


def test_the_canary_is_in_no_exception_raised_by_the_flow():
    source = SessionUserKey("example_provider", CANARY)
    adapter = get_adapter("alphagenome")
    bad = dict(example("alphagenome"), chromosome=CANARY)
    with pytest.raises(Exception) as raised:  # noqa: PT011 - the type is checked below
        adapter.call(
            bad, operator=full_operator(), context=resolved_context(), retrieval_date=TODAY, credential=source,
            transport=CapturingTransport(alphagenome_body()), model_revision=FIXTURE_REVISION, synthetic=True,
        )
    assert type(raised.value).__name__ == "AdapterInputError"
    for text in (str(raised.value), repr(raised.value), "".join(traceback.format_exception(raised.value))):
        assert CANARY not in text


def test_a_revoked_key_makes_the_flow_ask_for_a_key_again_without_the_key_in_the_answer():
    source = SessionUserKey("example_provider", CANARY)
    source.revoke()
    _, response, transport = run_flow(source)
    assert response.status == ResponseStatus.NEEDS_USER_KEY
    assert transport.headers == []  # the gate saw no key, so nothing was sent
    for text in surfaces(response):
        assert CANARY not in text


def test_a_key_revoked_between_the_gate_and_the_send_is_reported_as_needing_a_key():
    source = SessionUserKey("example_provider", CANARY)

    class RevokingTransport(CapturingTransport):
        def send(self, request):
            source.revoke()
            return super().send(request)

    _, response, _ = run_flow(source, transport=RevokingTransport(alphagenome_body()))
    assert response.status == ResponseStatus.NEEDS_USER_KEY and "credential_unusable" in response.reason_tags
    assert [action.action.value for action in response.resolves_with] == ["add_byok_key"]
    for text in surfaces(response):
        assert CANARY not in text


def test_a_platform_key_through_the_flow_is_denied_for_a_byok_model_and_never_fetched():
    fetched = []
    source = PlatformHeldKey("example_provider", lambda: fetched.append(1) or CANARY)
    _, response, transport = run_flow(source, context_credential=CredentialKind.PLATFORM_HELD)
    assert response.status == ResponseStatus.BLOCKED_BY_LICENCE
    assert transport.headers == [] and CANARY not in "".join(surfaces(response))


def test_a_context_that_claims_a_key_the_source_does_not_hold_is_treated_as_no_key():
    _, response, transport = run_flow(NoCredential(), context_credential=CredentialKind.SESSION_USER_KEY)
    assert response.status == ResponseStatus.NEEDS_USER_KEY and transport.headers == []


def test_the_gate_context_is_not_changed_by_the_flow():
    ctx = resolved_context()
    before = ctx.model_dump_json()
    get_adapter("alphagenome").call(
        example("alphagenome"), operator=full_operator(), context=ctx, retrieval_date=TODAY, credential=SessionUserKey("example_provider", CANARY),
        transport=CapturingTransport(alphagenome_body()), model_revision=FIXTURE_REVISION, synthetic=True,
    )
    assert ctx.model_dump_json() == before


def test_a_context_object_is_plain_data_with_no_key_field():
    assert "key" not in " ".join(context().model_dump(mode="json")).lower()
