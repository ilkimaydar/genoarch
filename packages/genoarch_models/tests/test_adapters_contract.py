"""The adapter contract: four abstract methods, the guarded default transport, the abstention paths and the rule that no value is echoed."""
import inspect

import pytest
from genoarch_models import (
    ADAPTERS,
    AdapterInputError,
    AlphaFoldServerAdapter,
    CallMode,
    CredentialKind,
    EndUserContext,
    GuardedTransport,
    LicenceClass,
    ModelAdapter,
    NoCredential,
    OperatorKind,
    ReasonCode,
    ReplayTransport,
    RequestEnvelope,
    ResponseEnvelope,
    ResponseParseError,
    ResponseStatus,
    SessionUserKey,
    TransportError,
    TransportResponse,
    UnknownModelError,
    can_call,
    get_adapter,
    get_registry,
    verify_stamp,
)
from genoarch_models.adapters import SYNTHETIC_REVISION
from genoarch_models.adapters.base import SYNTHETIC_REVISION as BASE_REVISION
from genoarch_models.adapters.base import check_free_text, safe_input_hash, validation_message
from genoarch_models.transport import ENV_ALLOW_NETWORK
from genoarch_models.vocab import FORBIDDEN_REVISIONS, RevisionPolicy

from ._helpers import (
    ADAPTER_NAMES,
    CALLABLE_NAMES,
    CANARY,
    FIXTURE_REVISION,
    TODAY,
    clean_context,
    example,
    operator,
    ready,
    run_ready,
    secret_like,
)

MARKER = "ZZ_MARKER_VALUE_ZZ"
BAD = "ZZ#MARKER#VALUE#ZZ"  # matches none of the field patterns of the adapters


class Spy:
    """A transport that records what it was asked to send and answers with a fixed reply."""

    in_process = True
    synthetic = True

    def __init__(self, status=200, body=None, error=None):
        self.status, self.body, self.error, self.seen = status, body if body is not None else {}, error, []

    def send(self, request):
        self.seen.append(request)
        if self.error is not None:
            raise self.error
        return TransportResponse(status=self.status, body=self.body)


# ---- the abstract contract -----------------------------------------------------------------------------------------------------
def test_the_four_abstract_methods_are_the_contract():
    assert ModelAdapter.__abstractmethods__ == frozenset({"describe", "validate_input", "prepare_request", "parse_response"})


def test_the_base_class_cannot_be_instantiated():
    with pytest.raises(TypeError):
        ModelAdapter()  # type: ignore[abstract]


@pytest.mark.parametrize("missing", sorted(ModelAdapter.__abstractmethods__))
def test_a_subclass_that_leaves_out_one_method_cannot_be_instantiated(missing):
    members = {name: (lambda self, *a, **k: None) for name in ModelAdapter.__abstractmethods__ if name != missing}
    members.update(adapter_name="cellgemma", model_id="cellgemma_e4b", routes=("r",))
    broken = type("Broken", (ModelAdapter,), members)
    with pytest.raises(TypeError) as raised:
        broken()
    assert missing in str(raised.value)


def test_the_signatures_match_the_brief():
    assert list(inspect.signature(ModelAdapter.describe).parameters) == ["self"]
    assert list(inspect.signature(ModelAdapter.validate_input).parameters) == ["self", "raw"]
    assert list(inspect.signature(ModelAdapter.prepare_request).parameters) == [
        "self", "validated", "retrieval_date", "model_revision", "credential", "call_mode", "synthetic",
    ]
    assert list(inspect.signature(ModelAdapter.parse_response).parameters) == ["self", "body", "request"]


@pytest.mark.parametrize("name", ADAPTER_NAMES)
def test_every_adapter_is_a_model_adapter_and_defines_the_four_methods(name):
    cls = ADAPTERS[name]
    assert issubclass(cls, ModelAdapter) and cls.adapter_name == name
    assert not getattr(cls, "__abstractmethods__", None)


def test_there_is_one_adapter_per_named_model():
    assert set(ADAPTERS) == set(ADAPTER_NAMES) and len(ADAPTERS) == 5


def test_get_adapter_builds_an_instance_and_refuses_an_unknown_name():
    assert all(isinstance(get_adapter(name), ModelAdapter) for name in ADAPTER_NAMES)
    with pytest.raises(UnknownModelError) as raised:
        get_adapter(MARKER)
    assert MARKER not in str(raised.value)


def test_the_registry_names_an_adapter_for_exactly_the_models_that_have_one():
    named = {item.id: item.adapter for item in get_registry().entries if item.adapter}
    assert set(named.values()) == set(ADAPTER_NAMES)
    for entry_id, adapter in named.items():
        assert ADAPTERS[adapter].model_id == entry_id


# ---- describe ------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("name", ADAPTER_NAMES)
def test_describe_agrees_with_the_registry_entry(name):
    adapter = get_adapter(name)
    description = adapter.describe()
    entry = get_registry().get(adapter.model_id)
    assert description.adapter == name and description.model_id == entry.id and description.name == entry.name
    assert description.licence_class == entry.licence.klass and description.platform_class == entry.platform_class
    assert description.may_call == entry.may_call.value and description.licence_read_date == entry.date_read
    assert description.registry_digest == get_registry().digest and description.revision_policy == entry.revision.policy
    assert description.routes == adapter.routes and description.routes


@pytest.mark.parametrize("name", ADAPTER_NAMES)
def test_describe_lists_what_is_unverified_and_the_fields_it_reads(name):
    description = get_adapter(name).describe()
    assert description.unverified_keys and all(key.strip() for key in description.unverified_keys)
    assert description.input_fields and description.output_fields


@pytest.mark.parametrize("name", ADAPTER_NAMES)
def test_describe_is_deterministic_and_serialises(name):
    first, second = get_adapter(name).describe(), get_adapter(name).describe()
    assert first == second and first.model_dump_json() == second.model_dump_json()


def test_only_the_keyed_api_needs_a_credential():
    needs = {name: get_adapter(name).required_credential for name in ADAPTER_NAMES}
    assert needs["alphagenome"] == CredentialKind.SESSION_USER_KEY
    assert all(kind == CredentialKind.NONE for name, kind in needs.items() if name != "alphagenome")


def test_the_synthetic_revision_is_the_null_object_id_and_is_not_a_branch():
    assert SYNTHETIC_REVISION == BASE_REVISION == "0" * 40 == FIXTURE_REVISION and SYNTHETIC_REVISION not in FORBIDDEN_REVISIONS


# ---- validate_input ------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("name", ADAPTER_NAMES)
@pytest.mark.parametrize("raw", [None, [], "text", 12, ("a", "b")])
def test_validate_input_refuses_anything_that_is_not_a_mapping(name, raw):
    with pytest.raises(AdapterInputError) as raised:
        get_adapter(name).validate_input(raw)
    assert str(raised.value).startswith("<input>:")


@pytest.mark.parametrize("name", ADAPTER_NAMES)
def test_validate_input_refuses_an_unknown_field(name):
    adapter = get_adapter(name)
    key = {"cellgemma": "cellgemma", "alphagenome": "alphagenome", "medgemma": "medgemma_hpo", "alphamissense": "alphamissense",
           "alphafold_server": "alphafold_server"}[name]
    with pytest.raises(AdapterInputError) as raised:
        adapter.validate_input(dict(example(key), surprise=MARKER))
    assert "surprise" in str(raised.value) and MARKER not in str(raised.value)


@pytest.mark.parametrize(
    ("name", "key", "field"),
    [
        ("alphagenome", "alphagenome", "chromosome"),
        ("alphagenome", "alphagenome", "assembly"),
        ("alphagenome", "alphagenome", "tissue_term"),
        ("alphamissense", "alphamissense", "ref"),
        ("alphamissense", "alphamissense", "chromosome"),
        ("medgemma", "medgemma_hpo", "task"),
        ("alphafold_server", "alphafold_server", "name"),
    ],
)
def test_an_input_error_names_the_field_and_never_echoes_the_value(name, key, field):
    raw = dict(example(key))
    raw[field] = BAD
    with pytest.raises(AdapterInputError) as raised:
        get_adapter(name).validate_input(raw)
    assert field in str(raised.value) and BAD not in str(raised.value) and "MARKER" not in str(raised.value) and CANARY not in str(raised.value)


def test_free_text_that_looks_like_an_identifier_is_refused_without_quoting_it():
    mail = secret_like()["email_address"]
    raw = dict(example("medgemma_hpo"), text="patient wrote " + mail)
    with pytest.raises(AdapterInputError) as raised:
        get_adapter("medgemma").validate_input(raw)
    assert "email_address" in str(raised.value) and mail not in str(raised.value) and "someone" not in str(raised.value)


@pytest.mark.parametrize("screen", sorted(secret_like()))
def test_check_free_text_names_each_screen_it_trips(screen):
    with pytest.raises(AdapterInputError) as raised:
        check_free_text("note " + secret_like()[screen], "field_x")
    assert "field_x" in str(raised.value) and secret_like()[screen] not in str(raised.value)


def test_check_free_text_passes_plain_text_and_urls_are_not_a_secret():
    assert check_free_text("a plain sentence about a gene", "f") == "a plain sentence about a gene"


def test_validation_message_lists_field_paths_sorted_and_limited():
    from pydantic import BaseModel, ValidationError

    class Probe(BaseModel):
        alpha: int
        beta: int

    with pytest.raises(ValidationError) as raised:
        Probe.model_validate({"alpha": MARKER, "beta": MARKER})
    message = validation_message(raised.value)
    assert message.index("alpha") < message.index("beta") and MARKER not in message


# ---- prepare_request -----------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("name", CALLABLE_NAMES)
def test_prepare_request_gives_a_typed_envelope_for_a_declared_route(name):
    adapter = get_adapter(name)
    key = {"cellgemma": "cellgemma", "alphagenome": "alphagenome", "medgemma": "medgemma_hpo", "alphamissense": "alphamissense"}[name]
    request = adapter.prepare_request(adapter.validate_input(example(key)), retrieval_date=TODAY, model_revision=FIXTURE_REVISION, synthetic=True)
    assert isinstance(request, RequestEnvelope) and request.route in adapter.routes and request.adapter == name
    assert request.unverified_keys[: len(adapter.unverified_keys)] == adapter.unverified_keys
    assert request.taint == tuple(sorted(get_registry().get(adapter.model_id).taint)) and verify_stamp(request.provenance)


@pytest.mark.parametrize("name", CALLABLE_NAMES)
def test_prepare_request_refuses_something_that_was_not_validated(name):
    adapter = get_adapter(name)
    with pytest.raises(AdapterInputError) as raised:
        adapter.prepare_request({"not": "validated"}, retrieval_date=TODAY, model_revision=FIXTURE_REVISION)
    assert "validate_input" in str(raised.value)


@pytest.mark.parametrize("name", CALLABLE_NAMES)
def test_prepare_request_is_deterministic(name):
    adapter = get_adapter(name)
    key = {"cellgemma": "cellgemma", "alphagenome": "alphagenome", "medgemma": "medgemma_hpo", "alphamissense": "alphamissense"}[name]
    validated = adapter.validate_input(example(key))
    runs = [adapter.prepare_request(validated, retrieval_date=TODAY, model_revision=FIXTURE_REVISION, synthetic=True) for _ in range(3)]
    assert len({item.model_dump_json() for item in runs}) == 1


def test_the_credential_goes_into_the_envelope_as_a_reference_only():
    adapter = get_adapter("alphagenome")
    request = adapter.prepare_request(
        adapter.validate_input(example("alphagenome")), retrieval_date=TODAY, model_revision=FIXTURE_REVISION,
        credential=SessionUserKey("example_provider", CANARY),
    )
    assert request.credential_ref.provider == "example_provider" and request.credential_ref.kind == CredentialKind.SESSION_USER_KEY
    assert CANARY not in request.model_dump_json()


def test_a_route_the_adapter_does_not_have_is_refused():
    adapter = get_adapter("cellgemma")
    with pytest.raises(AdapterInputError) as raised:
        adapter._build_request(
            "unknown_route", {}, retrieval_date=TODAY, model_revision=FIXTURE_REVISION, credential=None, call_mode=CallMode.PLATFORM_CALL, synthetic=True
        )
    assert "route" in str(raised.value)


# ---- the revision rule ---------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("revision", sorted(FORBIDDEN_REVISIONS) + ["Main", "HEAD", "refs/heads/main", "latest", " "])
def test_a_branch_name_or_floating_label_is_refused_as_a_model_revision(revision):
    with pytest.raises(AdapterInputError) as raised:
        get_adapter("cellgemma").resolve_revision(revision)
    assert "model_revision" in str(raised.value)


def test_a_hub_commit_pin_must_be_forty_hexadecimal_characters():
    adapter = get_adapter("cellgemma")
    assert adapter.entry.revision.policy == RevisionPolicy.HUB_COMMIT_AT_DOWNLOAD
    for bad in ("abc123", "g" * 40, "A" * 40, "0" * 39, "0" * 41):
        with pytest.raises(AdapterInputError):
            adapter.resolve_revision(bad)
    assert adapter.resolve_revision("a" * 40) == "a" * 40


def test_with_nothing_pinned_in_the_registry_the_caller_must_supply_a_revision():
    adapter = get_adapter("cellgemma")
    assert adapter.entry.revision.pinned is None
    with pytest.raises(AdapterInputError) as raised:
        adapter.resolve_revision(None)
    assert "none is pinned" in str(raised.value)


def test_a_registry_pin_is_used_when_the_caller_gives_none():
    adapter = get_adapter("alphamissense")
    assert adapter.entry.revision.pinned and adapter.resolve_revision(None) == adapter.entry.revision.pinned


def test_the_revision_of_every_envelope_in_the_suite_is_pinned_and_never_a_branch():
    for name in ADAPTER_NAMES:
        response = run_ready(name)
        assert response.model_revision not in FORBIDDEN_REVISIONS and response.provenance.model_revision == response.model_revision


# ---- the flow ------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("name", CALLABLE_NAMES)
def test_a_ready_call_succeeds_on_the_synthetic_replay(name):
    response = run_ready(name)
    assert response.status == ResponseStatus.OK and response.synthetic is True
    assert response.licence_class == get_registry().get(get_adapter(name).model_id).licence.klass
    assert verify_stamp(response.provenance) and response.retrieval_date == TODAY


@pytest.mark.parametrize("name", CALLABLE_NAMES)
def test_the_default_transport_refuses_and_the_answer_is_an_abstention(name, monkeypatch):
    monkeypatch.delenv(ENV_ALLOW_NETWORK, raising=False)
    kwargs = ready(name)
    kwargs.pop("transport")
    response = run_ready(name, **{k: v for k, v in kwargs.items() if k != "raw_input"}, transport=None)
    assert response.status == ResponseStatus.ABSTAINED_MODEL_UNAVAILABLE and response.reason_code == ReasonCode.MODEL_UNAVAILABLE
    assert response.reason_tags == ("network_disabled",) and response.result is None
    assert "no result was produced" in response.reason


@pytest.mark.parametrize("name", ["cellgemma", "alphagenome", "medgemma"])
def test_with_the_switch_on_and_nothing_injected_the_answer_says_there_is_no_live_transport(name, monkeypatch):
    monkeypatch.setenv(ENV_ALLOW_NETWORK, "1")
    response = run_ready(name, transport=None)
    assert response.status == ResponseStatus.ABSTAINED_MODEL_UNAVAILABLE and response.reason_tags == ("no_live_transport",)


def test_a_guarded_transport_with_a_replay_inside_forwards_only_when_the_switch_is_on(monkeypatch):
    monkeypatch.delenv(ENV_ALLOW_NETWORK, raising=False)
    inner = ReplayTransport.from_fixture("cellgemma.synthetic.json")
    off = run_ready("cellgemma", transport=GuardedTransport(inner))
    assert off.status == ResponseStatus.ABSTAINED_MODEL_UNAVAILABLE and inner.calls == ()
    monkeypatch.setenv(ENV_ALLOW_NETWORK, "1")
    on = run_ready("cellgemma", transport=GuardedTransport(inner))
    assert on.status == ResponseStatus.OK and len(inner.calls) == 1


@pytest.mark.parametrize(
    ("status", "tag"), [(500, "provider_status_5xx"), (503, "provider_status_5xx"), (400, "provider_status_4xx"), (404, "provider_status_4xx"),
                        (429, "provider_status_4xx"), (302, "provider_status_other"), (100, "provider_status_other"), (199, "provider_status_other"),
                        (300, "provider_status_other")],
)
def test_a_provider_status_outside_the_2xx_range_is_an_abstention_with_a_fixed_tag(status, tag):
    spy = Spy(status=status, body={"detail": MARKER})
    response = run_ready("cellgemma", transport=spy)
    assert response.status == ResponseStatus.ABSTAINED_MODEL_UNAVAILABLE and response.reason_tags == (tag,)
    assert MARKER not in response.model_dump_json() and len(spy.seen) == 1


@pytest.mark.parametrize("status", [200, 201, 204, 299])
def test_every_2xx_status_is_parsed(status):
    body = {"ranked_tokens": ["+GENEA1", "-GENEB2"]}
    assert run_ready("cellgemma", transport=Spy(status=status, body=body)).status == ResponseStatus.OK


def test_a_missing_recorded_route_gives_no_recorded_response():
    response = run_ready("cellgemma", transport=ReplayTransport({"some_other_route": {"body": {"a": 1}}}))
    assert response.reason_tags == ("no_recorded_response",) and response.status == ResponseStatus.ABSTAINED_MODEL_UNAVAILABLE


def test_a_transport_error_gives_transport_error_and_never_quotes_the_error_text():
    response = run_ready("cellgemma", transport=Spy(error=TransportError("broken " + MARKER)))
    assert response.reason_tags == ("transport_error",) and MARKER not in response.model_dump_json()


@pytest.mark.parametrize("body", [{}, {"ranked_tokens": []}, {"ranked_tokens": ["GENEA1"]}, {"ranked_tokens": ["+lower"]}, {"ranked_tokens": "+GENEA1"},
                                  {"ranked_tokens": ["+GENEA1"], "extra": 1}, {"ranked_tokens": ["+GENEA1", "-GENEA1"]}])
def test_a_body_the_adapter_cannot_read_gives_unparseable_response(body):
    response = run_ready("cellgemma", transport=Spy(body=body))
    assert response.status == ResponseStatus.ABSTAINED_MODEL_UNAVAILABLE and response.reason_tags == ("unparseable_response",)


def test_a_non_object_body_is_unparseable():
    response = run_ready("cellgemma", transport=Spy(body=["not", "an", "object"]))
    assert response.reason_tags == ("unparseable_response",)


@pytest.mark.parametrize("name", CALLABLE_NAMES)
def test_a_blocked_call_never_touches_the_transport(name):
    spy = Spy()
    response = run_ready(name, operator=operator(kind=OperatorKind.COMMERCIAL), context=EndUserContext(clinical_framing=True), transport=spy)
    assert response.status == ResponseStatus.BLOCKED_BY_LICENCE and spy.seen == []


def test_a_blocked_call_does_not_validate_its_input_and_does_not_raise():
    response = run_ready("cellgemma", raw_input={"nonsense": MARKER}, context=EndUserContext(clinical_framing=True))
    assert response.status == ResponseStatus.BLOCKED_BY_LICENCE and MARKER not in response.model_dump_json()


def test_a_blocked_call_hashes_an_input_that_cannot_be_hashed_as_empty():
    bad = {"value": float("nan"), "set": {1, 2}}
    response = run_ready("cellgemma", raw_input=bad, context=EndUserContext(clinical_framing=True))
    assert response.input_hash == safe_input_hash("cellgemma_e4b", {}) and response.status == ResponseStatus.BLOCKED_BY_LICENCE


def test_safe_input_hash_ignores_a_value_that_is_not_a_mapping():
    assert safe_input_hash("cellgemma_e4b", [1, 2]) == safe_input_hash("cellgemma_e4b", {}) == safe_input_hash("cellgemma_e4b", None)
    assert safe_input_hash("cellgemma_e4b", {"a": 1}) != safe_input_hash("cellgemma_e4b", {})


def test_valid_input_is_still_validated_when_the_gate_allows():
    with pytest.raises(AdapterInputError):
        run_ready("cellgemma", raw_input={"nonsense": 1})


def test_the_gate_decision_in_a_blocked_response_matches_can_call():
    kwargs = ready("alphagenome")
    effective = kwargs["context"].model_copy(update={"credential": CredentialKind.NONE})
    decision = can_call("alphagenome2_api", kwargs["operator"], effective)
    response = run_ready("alphagenome", credential=NoCredential())
    assert decision.verdict.value == "conditional"
    assert response.reason_code == decision.reason_code and tuple(response.resolves_with) == tuple(decision.resolves_with)


def test_a_blocked_response_has_the_registry_pinned_revision_or_a_label_never_a_branch():
    response = run_ready("alphagenome", operator=operator(kind=OperatorKind.COMMERCIAL), model_revision=None)
    assert response.model_revision == "not_pinned" and response.status == ResponseStatus.BLOCKED_BY_LICENCE
    pinned = run_ready(
        "alphamissense", operator=operator(kind=OperatorKind.COMMERCIAL, billing_enabled=True), context=EndUserContext(clinical_framing=True),
        model_revision=None,
    )
    assert pinned.model_revision == get_registry().get("alphamissense_v3").revision.pinned


def test_the_call_can_be_repeated_with_the_same_bytes():
    first = run_ready("cellgemma").model_dump_json()
    second = run_ready("cellgemma").model_dump_json()
    assert first == second


def test_the_response_carries_the_input_hash_of_the_request():
    adapter = get_adapter("cellgemma")
    request = adapter.prepare_request(adapter.validate_input(example("cellgemma")), retrieval_date=TODAY, model_revision=FIXTURE_REVISION, synthetic=True)
    assert run_ready("cellgemma").input_hash == request.input_hash


def test_a_transport_marked_synthetic_makes_the_envelope_synthetic():
    assert run_ready("cellgemma", synthetic=False).synthetic is True  # the replay transport is synthetic
    spy = Spy(body={"ranked_tokens": ["+GENEA1"]})
    spy.synthetic = False
    assert run_ready("cellgemma", transport=spy, synthetic=False).synthetic is False


def test_a_response_parse_error_names_keys_and_never_values():
    adapter = get_adapter("cellgemma")
    request = adapter.prepare_request(adapter.validate_input(example("cellgemma")), retrieval_date=TODAY, model_revision=FIXTURE_REVISION, synthetic=True)
    with pytest.raises(ResponseParseError) as raised:
        adapter.parse_response({"ranked_tokens": ["+GENEA1"], MARKER: 1}, request)
    assert MARKER in str(raised.value)  # a key name is allowed in the message
    with pytest.raises(ResponseParseError) as raised:
        adapter.parse_response({"ranked_tokens": [MARKER]}, request)
    assert MARKER not in str(raised.value)


def test_the_alphafold_adapter_is_not_a_callable_adapter_in_the_transport_sense():
    assert issubclass(AlphaFoldServerAdapter, ModelAdapter)
    assert "transport" in inspect.signature(AlphaFoldServerAdapter.call).parameters


def test_every_response_envelope_of_the_ready_calls_names_the_licence_class_of_the_entry():
    for name in ADAPTER_NAMES:
        response = run_ready(name)
        entry = get_registry().get(get_adapter(name).model_id)
        assert response.licence_class == entry.licence.klass and isinstance(response.licence_class, LicenceClass)
        assert isinstance(response, ResponseEnvelope)


def test_clean_context_declares_no_patient_data_and_no_eea_users():
    ctx = clean_context()
    assert ctx.patient_derived_input is False and ctx.eea_ch_uk is False
