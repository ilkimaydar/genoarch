"""Envelopes: model revision (never a branch name), licence class, retrieval date, the provenance stamp and the three abstentions."""
import json
import math

import pytest
from genoarch_models import (
    CallMode,
    EndUserContext,
    LicenceClass,
    OperatorKind,
    Provenance,
    ReasonCode,
    RequestEnvelope,
    ResponseEnvelope,
    ResponseStatus,
    Verdict,
    can_call,
    get_adapter,
    get_registry,
    stage_mapping,
    status_for_decision,
    to_denial,
    verify_stamp,
)
from genoarch_models.envelope import compute_input_hash, compute_stamp, make_provenance
from genoarch_models.vocab import ABSTENTION_STATUSES, FORBIDDEN_REVISIONS, SL06_REASON_CODES
from genoarch_schema.runs import Denial
from pydantic import ValidationError

from ._helpers import (
    FIXTURE_REVISION,
    TODAY,
    alphagenome_blocked,
    alphagenome_needs_key,
    cellgemma_ok,
    cellgemma_unavailable,
    clean_context,
    example,
    operator,
    secret_like,
)

DIGEST = "sha256:" + "a" * 64
HASH = "sha256:" + "b" * 64


def provenance(**overrides):
    data = dict(
        adapter="cellgemma", adapter_version="0.1.0", model_id="cellgemma_e4b", model_revision=FIXTURE_REVISION,
        licence_class=LicenceClass.OPEN_ATTRIBUTION_OTHER, registry_digest=DIGEST, input_hash=HASH, retrieval_date=TODAY, licence_read_date=TODAY,
        synthetic=True,
    )
    data.update(overrides)
    return make_provenance(**data)


def request_envelope():
    adapter = get_adapter("cellgemma")
    return adapter.prepare_request(adapter.validate_input(example("cellgemma")), retrieval_date=TODAY, model_revision=FIXTURE_REVISION, synthetic=True)


# ---- the input hash ------------------------------------------------------------------------------------------------------------
def test_the_input_hash_is_sha256_prefixed_and_stable():
    first = compute_input_hash("m_one", "route_a", {"a": 1, "b": [1, 2]})
    assert first.startswith("sha256:") and len(first) == 71
    assert first == compute_input_hash("m_one", "route_a", {"a": 1, "b": [1, 2]})


def test_the_input_hash_ignores_key_order():
    assert compute_input_hash("m_one", "r", {"a": 1, "b": 2}) == compute_input_hash("m_one", "r", {"b": 2, "a": 1})


@pytest.mark.parametrize(
    ("model_id", "route", "payload"),
    [("m_two", "r", {"a": 1}), ("m_one", "s", {"a": 1}), ("m_one", "r", {"a": 2}), ("m_one", "r", {"a": 1, "b": 0}), ("m_one", "r", {"a": [1]})],
)
def test_the_input_hash_changes_with_the_model_the_route_or_the_payload(model_id, route, payload):
    assert compute_input_hash(model_id, route, payload) != compute_input_hash("m_one", "r", {"a": 1})


# ---- the provenance stamp ------------------------------------------------------------------------------------------------------
def test_a_fresh_provenance_verifies():
    assert verify_stamp(provenance()) is True


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("adapter", "other_adapter"),
        ("adapter_version", "9.9.9"),
        ("model_id", "other_model"),
        ("model_revision", "1" * 40),
        ("licence_class", LicenceClass.PAID),
        ("registry_digest", "sha256:" + "c" * 64),
        ("input_hash", "sha256:" + "d" * 64),
        ("retrieval_date", "2026-12-24"),
        ("licence_read_date", "2026-12-22"),
        ("synthetic", False),
    ],
)
def test_changing_any_provenance_field_breaks_the_stamp(field, value):
    tampered = provenance().model_copy(update={field: value})
    assert verify_stamp(tampered) is False


def test_the_stamp_depends_on_every_field_and_on_nothing_else():
    values = dict(
        adapter="a", adapter_version="1", model_id="m", model_revision="r", licence_class="OPEN_CC0", registry_digest=DIGEST, input_hash=HASH,
        retrieval_date=TODAY, licence_read_date=TODAY, synthetic=False,
    )
    base = compute_stamp(**values)
    assert base == compute_stamp(**values)
    for key, other in (("adapter", "b"), ("adapter_version", "2"), ("model_id", "n"), ("model_revision", "s"), ("licence_class", "PAID"),
                       ("registry_digest", HASH), ("input_hash", DIGEST), ("retrieval_date", "2027-01-01"), ("licence_read_date", "2027-01-01"),
                       ("synthetic", True)):
        assert compute_stamp(**dict(values, **{key: other})) != base, key


@pytest.mark.parametrize("revision", sorted(FORBIDDEN_REVISIONS) + ["Main", "MAIN", "refs/heads/main", "head", "latest", "", " ", "x" * 300])
def test_a_branch_or_floating_revision_is_never_accepted_in_a_provenance(revision):
    with pytest.raises(ValidationError):
        provenance(model_revision=revision)


def test_a_commit_hash_and_the_two_documented_labels_are_accepted():
    for revision in (FIXTURE_REVISION, "a1b2c3d4e5f6a7b8c9d0a1b2c3d4e5f6a7b8c9d0", "hand_off_not_executed", "not_pinned"):
        assert provenance(model_revision=revision).model_revision == revision


def test_a_provenance_with_an_unknown_licence_class_is_refused():
    with pytest.raises(ValidationError):
        Provenance.model_validate(dict(provenance().model_dump(mode="json"), licence_class="MIT_LIKE"))


def test_a_provenance_needs_a_real_calendar_date():
    for bad in ("2026-13-01", "2026-02-30", "23-12-2026", "2026/12/23"):
        with pytest.raises(ValidationError):
            provenance(retrieval_date=bad)


# ---- the request envelope ------------------------------------------------------------------------------------------------------
def test_a_request_envelope_carries_revision_licence_class_retrieval_date_and_stamp():
    request = request_envelope()
    entry = get_registry().get("cellgemma_e4b")
    assert request.model_revision == FIXTURE_REVISION and request.model_revision not in FORBIDDEN_REVISIONS
    assert request.licence_class == entry.licence.klass and request.platform_class == entry.platform_class
    assert request.retrieval_date == TODAY and request.provenance.licence_read_date == entry.date_read
    assert verify_stamp(request.provenance) and request.provenance.registry_digest == get_registry().digest
    assert request.input_hash == compute_input_hash(request.model_id, request.route, request.payload)
    assert request.credential_ref.kind.value == "none" and request.synthetic is True


def test_a_request_envelope_refuses_a_branch_name_as_the_revision():
    request = request_envelope()
    with pytest.raises(ValidationError):
        RequestEnvelope.model_validate(dict(request.model_dump(mode="json"), model_revision="main"))


def test_a_request_envelope_is_frozen():
    request = request_envelope()
    with pytest.raises(ValidationError):
        request.model_revision = "1" * 40  # type: ignore[misc]


def test_a_request_envelope_whose_payload_was_changed_no_longer_validates():
    data = request_envelope().model_dump(mode="json")
    data["payload"]["top_k"] = 99
    with pytest.raises(ValidationError) as raised:
        RequestEnvelope.model_validate(data)
    assert "input_hash does not match" in str(raised.value)


def test_a_request_envelope_whose_provenance_disagrees_no_longer_validates():
    data = request_envelope().model_dump(mode="json")
    other = provenance(
        model_revision="1" * 40, input_hash=data["input_hash"], retrieval_date=data["retrieval_date"], licence_class=LicenceClass(data["licence_class"])
    )
    data["provenance"] = other.model_dump(mode="json")
    with pytest.raises(ValidationError) as raised:
        RequestEnvelope.model_validate(data)
    assert "provenance disagrees" in str(raised.value)


def test_a_request_envelope_with_a_tampered_stamp_no_longer_validates():
    data = request_envelope().model_dump(mode="json")
    data["provenance"]["stamp"] = "sha256:" + "0" * 64
    with pytest.raises(ValidationError) as raised:
        RequestEnvelope.model_validate(data)
    assert "stamp does not match" in str(raised.value)


def test_a_request_envelope_round_trips_through_json():
    request = request_envelope()
    again = RequestEnvelope.model_validate_json(request.model_dump_json())
    assert again == request and again.model_dump_json() == request.model_dump_json()


@pytest.mark.parametrize("screen", sorted(secret_like()))
def test_a_payload_string_that_looks_like_a_secret_or_an_address_is_refused(screen):
    text = secret_like()[screen]
    data = request_envelope().model_dump(mode="json")
    data["payload"]["note"] = "text " + text
    data["input_hash"] = compute_input_hash(data["model_id"], data["route"], data["payload"])
    with pytest.raises(ValidationError) as raised:
        RequestEnvelope.model_validate(data)
    assert text not in str(raised.value)


def test_a_payload_string_that_looks_like_a_secret_is_refused_in_a_key_too():
    data = request_envelope().model_dump(mode="json")
    data["payload"][secret_like()["openai_style_key"]] = 1
    data["input_hash"] = compute_input_hash(data["model_id"], data["route"], data["payload"])
    with pytest.raises(ValidationError):
        RequestEnvelope.model_validate(data)


@pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf])
def test_a_payload_with_a_non_finite_number_is_refused(value):
    data = request_envelope().model_dump(mode="json")
    data["payload"]["weight"] = value
    with pytest.raises(ValidationError):
        RequestEnvelope.model_validate(data)


def test_an_unknown_field_in_an_envelope_is_refused():
    data = request_envelope().model_dump(mode="json")
    data["api_key"] = "YOUR_TOKEN_HERE"
    with pytest.raises(ValidationError):
        RequestEnvelope.model_validate(data)


def test_a_request_envelope_names_the_unverified_keys_of_its_adapter():
    request = request_envelope()
    assert request.unverified_keys == get_adapter("cellgemma").unverified_keys and all("UNVERIFIED" not in key or key for key in request.unverified_keys)


# ---- the response envelope -----------------------------------------------------------------------------------------------------
def test_an_ok_response_carries_the_terms_it_was_made_under():
    response = cellgemma_ok()
    entry = get_registry().get("cellgemma_e4b")
    assert response.status == ResponseStatus.OK and response.result is not None and response.reason_code is None
    assert response.model_revision == FIXTURE_REVISION and response.licence_class == entry.licence.klass
    assert response.retrieval_date == TODAY and verify_stamp(response.provenance)
    assert response.input_hash == response.provenance.input_hash and response.synthetic is True
    assert "experimental_validation_required" in response.labels and tuple(response.obligations) == tuple(entry.obligations)


def test_the_three_abstentions_are_the_statuses_of_the_brief():
    assert set(ABSTENTION_STATUSES) == {ResponseStatus.ABSTAINED_MODEL_UNAVAILABLE, ResponseStatus.BLOCKED_BY_LICENCE, ResponseStatus.NEEDS_USER_KEY}
    assert {item.value for item in ResponseStatus} == {"OK", "ABSTAINED_MODEL_UNAVAILABLE", "BLOCKED_BY_LICENCE", "NEEDS_USER_KEY"}


@pytest.mark.parametrize(
    ("build", "status"),
    [
        (cellgemma_ok, ResponseStatus.OK),
        (cellgemma_unavailable, ResponseStatus.ABSTAINED_MODEL_UNAVAILABLE),
        (alphagenome_needs_key, ResponseStatus.NEEDS_USER_KEY),
        (alphagenome_blocked, ResponseStatus.BLOCKED_BY_LICENCE),
    ],
)
def test_each_status_response_verifies_round_trips_and_carries_a_pinned_revision(build, status):
    response = build()
    assert response.status == status and response.is_abstention == (status != ResponseStatus.OK)
    assert verify_stamp(response.provenance) and response.model_revision not in FORBIDDEN_REVISIONS
    again = ResponseEnvelope.model_validate_json(response.model_dump_json())
    assert again == response
    assert json.loads(response.model_dump_json())["licence_class"] == response.licence_class.value


def test_an_abstention_has_a_reason_code_and_a_reason_and_no_result():
    for response in (cellgemma_unavailable(), alphagenome_needs_key(), alphagenome_blocked()):
        assert response.result is None and response.reason_code is not None and response.reason


def test_an_ok_response_with_a_reason_code_is_refused():
    data = cellgemma_ok().model_dump(mode="json")
    data["reason_code"] = "ok"
    with pytest.raises(ValidationError):
        ResponseEnvelope.model_validate(data)


def test_an_ok_response_without_a_result_is_refused():
    data = cellgemma_ok().model_dump(mode="json")
    data["result"] = None
    with pytest.raises(ValidationError):
        ResponseEnvelope.model_validate(data)


def test_an_abstention_with_a_result_is_refused():
    data = cellgemma_unavailable().model_dump(mode="json")
    data["result"] = {"x": 1}
    with pytest.raises(ValidationError):
        ResponseEnvelope.model_validate(data)


def test_an_abstention_without_a_reason_is_refused():
    data = cellgemma_unavailable().model_dump(mode="json")
    data["reason"] = None
    with pytest.raises(ValidationError):
        ResponseEnvelope.model_validate(data)


@pytest.mark.parametrize(
    ("build", "wrong_code"),
    [(cellgemma_unavailable, "licence_forbids"), (alphagenome_needs_key, "licence_forbids"), (alphagenome_needs_key, "model_unavailable"),
     (alphagenome_blocked, "model_unavailable"), (alphagenome_blocked, "ok")],
)
def test_a_reason_code_that_does_not_fit_the_status_is_refused(build, wrong_code):
    data = build().model_dump(mode="json")
    data["reason_code"] = wrong_code
    with pytest.raises(ValidationError):
        ResponseEnvelope.model_validate(data)


def test_a_response_with_a_changed_revision_fails_the_stamp_check():
    data = cellgemma_ok().model_dump(mode="json")
    data["model_revision"] = "1" * 40
    with pytest.raises(ValidationError):
        ResponseEnvelope.model_validate(data)


def test_a_response_with_a_changed_licence_class_fails_the_provenance_check():
    data = cellgemma_ok().model_dump(mode="json")
    data["licence_class"] = "PAID"
    with pytest.raises(ValidationError):
        ResponseEnvelope.model_validate(data)


def test_an_ok_result_with_an_address_inside_is_refused():
    data = cellgemma_ok().model_dump(mode="json")
    data["result"]["note"] = "contact " + secret_like()["email_address"]
    with pytest.raises(ValidationError):
        ResponseEnvelope.model_validate(data)


def test_a_blocked_response_names_its_reason_and_what_would_resolve_it():
    response = alphagenome_needs_key()
    assert response.reason_code == ReasonCode.BYOK_MISSING
    assert [item.action.value for item in response.resolves_with] == ["add_byok_key"]
    assert response.taint == tuple(sorted(get_registry().get("alphagenome2_api").taint))


# ---- status for a decision -----------------------------------------------------------------------------------------------------
def decision_for(model_id, op, ctx):
    return can_call(model_id, op, ctx)


def test_an_allow_decision_is_not_an_abstention():
    decision = decision_for("cellgemma_e4b", operator(), clean_context())
    assert decision.verdict == Verdict.ALLOW
    with pytest.raises(ValueError):
        status_for_decision(decision)


def test_only_a_missing_user_key_gives_needs_user_key():
    only_key = decision_for("alphagenome2_api", operator(terms_reviewed=frozenset({"alphagenome2_api"})), clean_context(org_type_attested="academic"))
    assert only_key.verdict == Verdict.CONDITIONAL and status_for_decision(only_key) == ResponseStatus.NEEDS_USER_KEY


def test_a_key_missing_together_with_another_reason_is_a_licence_block():
    both = decision_for("alphagenome2_api", operator(kind=OperatorKind.COMMERCIAL), clean_context(org_type_attested="academic"))
    assert {item.reason_code for item in both.outcomes} > {ReasonCode.BYOK_MISSING}
    assert status_for_decision(both) == ResponseStatus.BLOCKED_BY_LICENCE


def test_a_deny_and_a_needs_human_decision_are_licence_blocks():
    deny = decision_for("alphafold_server", operator(), EndUserContext())
    human = decision_for("medgemma2", operator(), clean_context())
    assert deny.verdict == Verdict.DENY and human.verdict == Verdict.NEEDS_HUMAN
    assert status_for_decision(deny) == status_for_decision(human) == ResponseStatus.BLOCKED_BY_LICENCE


# ---- the mapping onto IMP01 stage statuses ------------------------------------------------------------------------------------
def test_an_ok_response_maps_to_succeeded():
    mapping = stage_mapping(cellgemma_ok())
    assert mapping.stage_status == "SUCCEEDED" and mapping.denial_code is None and mapping.abstention_reason is None


def test_a_missing_key_maps_to_denied_with_an_sl06_code_and_the_action_that_resolves_it():
    mapping = stage_mapping(alphagenome_needs_key())
    assert (mapping.stage_status, mapping.denial_code, mapping.denial_kind) == ("DENIED", "byok_missing", "sl06")
    assert [item.action.value for item in mapping.resolves_with] == ["add_byok_key"]


def test_a_licence_block_maps_to_denied():
    mapping = stage_mapping(alphagenome_blocked())
    assert (mapping.stage_status, mapping.denial_code, mapping.denial_kind) == ("DENIED", "licence_forbids", "sl06")


def test_an_unavailable_model_maps_to_abstained_with_the_proposed_reason():
    mapping = stage_mapping(cellgemma_unavailable())
    assert (mapping.stage_status, mapping.abstention_reason, mapping.denial_code) == ("ABSTAINED", "model_unavailable", None)
    assert "SF6" in mapping.basis and "SL06" in mapping.basis  # the open decision between ABSTAINED and FAILED is named in the mapping itself


def test_a_reason_code_outside_sl06_maps_to_a_denial_of_kind_other():
    response = get_adapter("alphafold_server").call(
        example("alphafold_server"), operator=operator(), context=EndUserContext(), retrieval_date=TODAY, synthetic=True
    )
    assert response.status == ResponseStatus.BLOCKED_BY_LICENCE
    mapping = stage_mapping(response)
    assert mapping.stage_status == "DENIED"
    assert mapping.denial_kind == ("sl06" if mapping.denial_code in {item.value for item in SL06_REASON_CODES} else "other")


def test_to_denial_builds_an_imp01_denial():
    denial = to_denial(alphagenome_needs_key())
    assert isinstance(denial, Denial)
    assert denial.code == "byok_missing" and [item.action for item in denial.resolves_with] == ["add_byok_key"] and len(denial.detail) <= 300


def test_to_denial_refuses_an_ok_response_and_an_unavailable_model():
    for response in (cellgemma_ok(), cellgemma_unavailable()):
        with pytest.raises(ValueError):
            to_denial(response)


def test_the_denial_detail_is_one_line_and_free_of_newlines():
    for response in (alphagenome_needs_key(), alphagenome_blocked()):
        assert "\n" not in to_denial(response).detail


def test_the_call_mode_of_a_response_is_the_mode_the_gate_saw():
    assert cellgemma_ok().call_mode == CallMode.PLATFORM_CALL
    assert alphagenome_blocked().call_mode == CallMode.PLATFORM_CALL
