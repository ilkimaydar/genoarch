import json
import re

import pytest
from genoarch_schema.canonical import canonical_json, hmac_sha256_hex, sha256_hex
from genoarch_schema.stage import (
    A10_STAGE_NAMES,
    KNOWN_RESOLVE_ACTIONS,
    STAGE_RULES,
    Abstention,
    AbstentionReason,
    DeterminismClass,
    PinRef,
    ResolveWith,
    StageResult,
    make_stage_result,
    screen_detail,
)
from pydantic import ValidationError

from ._fixtures import AT, error_types
from ._golden import assert_golden

KEY = b"0123456789abcdef-test-key-not-secret"
HEX_A = "a" * 64
HEX_B = "b" * 64
TOKEN = re.compile(r"^[a-z][a-z0-9_]{1,47}$")


def abstention(**overrides) -> dict:
    base = {
        "reason": "no_evidence_found",
        "detail": "no record found for 2 of 5 genes",
        "resolves_with": [{"action": "add_byok_key", "provider": "alphagenome"}],
    }
    base.update(overrides)
    return base


def result_dict(**overrides) -> dict:
    base = {
        "stage": "phenotype_rank", "version": "1.0.0", "input_hash": HEX_A, "output_hash": HEX_B, "determinism_class": "exact", "payload": {"genes": ["GENE1"]},
    }
    base.update(overrides)
    return base


# ---- Abstention ------------------------------------------------------------------------------------------------------------


def test_reason_enum_is_the_a10_list_minus_the_two_moved_reasons_plus_evidence_conflict():
    assert [r.value for r in AbstentionReason] == [
        "below_threshold", "no_evidence_found", "ambiguous_mapping", "input_out_of_domain", "upstream_abstained", "sequence_too_long", "evidence_conflict",
    ]


@pytest.mark.parametrize("reason", ["licence_forbids", "insufficient_credits"])
def test_reasons_that_sf6_moved_to_denial_code_are_not_abstention_reasons(reason):
    with pytest.raises(ValidationError) as caught:
        Abstention.model_validate(abstention(reason=reason))
    assert error_types(caught.value) == ["enum"]


def test_abstention_round_trips_through_json():
    original = Abstention.model_validate(abstention(code="S09-ABSTAIN-01", statistic={"p": 0.41, "max_t": 1.92}))
    again = Abstention.model_validate_json(original.model_dump_json())
    assert again == original and again.statistic == {"p": 0.41, "max_t": 1.92}


def test_abstention_defaults_have_no_statistic_code_or_actions():
    a = Abstention.model_validate({"reason": "below_threshold", "detail": "p above the cut"})
    assert (a.code, a.statistic, a.resolves_with) == (None, None, [])


@pytest.mark.parametrize("detail", ["", "x" * 301, "two\nlines", "tab\there", "bell\x07"])
def test_detail_must_be_short_visible_text(detail):
    with pytest.raises(ValidationError):
        Abstention.model_validate(abstention(detail=detail))


@pytest.mark.parametrize(
    "detail",
    ["write to someone" + AT + "example.invalid", "SSN 000-00-0000 on file", "MRN 00123456 on file", "NHS 0000000000 on file"],
)
def test_detail_that_looks_like_an_identifier_is_rejected_as_st_01(detail):
    with pytest.raises(ValidationError) as caught:
        Abstention.model_validate(abstention(detail=detail))
    assert error_types(caught.value) == ["ST-01"]


def test_detail_may_hold_long_decimals_and_symbols():
    text = "p = 0.123456789012 above 0.05 (n_perm=20000); 7 of 12 terms unmapped"
    assert Abstention.model_validate(abstention(detail=text)).detail == text


def test_screen_detail_returns_clean_text_and_raises_on_an_identifier_shape():
    assert screen_detail("no evidence") == "no evidence"
    with pytest.raises(ValueError):
        screen_detail("mail me at a" + AT + "b.invalid")


def test_a_validation_error_never_echoes_the_rejected_detail():
    secret = "someone" + AT + "example.invalid"
    with pytest.raises(ValidationError) as caught:
        Abstention.model_validate(abstention(detail=secret))
    assert secret not in str(caught.value)


@pytest.mark.parametrize("statistic", [{"P": 1.0}, {"1p": 1.0}, {"p value": 1.0}, {"p": float("nan")}, {"p": float("inf")}, {"p": "high"}])
def test_statistic_needs_token_keys_and_finite_numbers(statistic):
    with pytest.raises(ValidationError):
        Abstention.model_validate(abstention(statistic=statistic))


def test_statistic_and_action_lists_have_size_limits():
    with pytest.raises(ValidationError):
        Abstention.model_validate(abstention(statistic={f"s{i}": 1.0 for i in range(17)}))
    with pytest.raises(ValidationError):
        Abstention.model_validate(abstention(resolves_with=[{"action": f"act_{i}"} for i in range(9)]))


def test_abstention_rejects_unknown_fields_such_as_a10_next_action():
    with pytest.raises(ValidationError) as caught:
        Abstention.model_validate(abstention(next_action="try later"))
    assert error_types(caught.value) == ["extra_forbidden"]


# ---- ResolveWith -----------------------------------------------------------------------------------------------------------


def test_resolve_with_keeps_integer_and_float_quantities_apart():
    assert ResolveWith(action="buy_credits", quantity=3).quantity == 3 and isinstance(ResolveWith(action="buy_credits", quantity=3).quantity, int)
    assert ResolveWith(action="run_test", quantity=2.5).quantity == 2.5


@pytest.mark.parametrize("quantity", [-1, -0.5, float("nan"), float("inf"), "3"])
def test_resolve_with_quantity_must_be_a_finite_non_negative_number(quantity):
    with pytest.raises(ValidationError):
        ResolveWith(action="run_test", quantity=quantity)


@pytest.mark.parametrize("action", ["", "A", "Buy", "buy credits", "x", "1buy", "a" * 49])
def test_resolve_with_action_must_be_a_lower_case_token(action):
    with pytest.raises(ValidationError):
        ResolveWith(action=action)


@pytest.mark.parametrize("provider", ["AlphaGenome", "a", "key_" + "0123456789abcdef" * 2, "sk-abc", "has space"])
def test_resolve_with_provider_must_be_a_short_name_not_a_key(provider):
    with pytest.raises(ValidationError):
        ResolveWith(action="add_byok_key", provider=provider)


def test_resolve_with_has_no_slot_for_the_s16_extras():
    with pytest.raises(ValidationError) as caught:
        ResolveWith.model_validate({"action": "run_test", "id": "x"})
    assert error_types(caught.value) == ["extra_forbidden"]


def test_known_resolve_actions_are_tokens_with_a_named_source():
    assert len(KNOWN_RESOLVE_ACTIONS) == 22
    assert all(TOKEN.match(name) for name in KNOWN_RESOLVE_ACTIONS)
    assert set(KNOWN_RESOLVE_ACTIONS.values()) == {"SL06", "SX1", "SX3", "SB6"}
    assert all(ResolveWith(action=name).action == name for name in KNOWN_RESOLVE_ACTIONS)


def test_a10_stage_names_are_distinct_tokens():
    assert len(A10_STAGE_NAMES) == len(set(A10_STAGE_NAMES)) == 12
    assert all(TOKEN.match(name) for name in A10_STAGE_NAMES)


# ---- PinRef ----------------------------------------------------------------------------------------------------------------


def pin(**overrides) -> dict:
    base = {"pin_id": 41, "resource_id": "hpo", "version_label": "HPO 2026-09-01", "published_at": "2026-09-01", "date_quality": "release", "sha256": HEX_A}
    base.update(overrides)
    return base


def test_pin_round_trips_and_optional_fields_default_to_none():
    assert PinRef.model_validate_json(PinRef.model_validate(pin()).model_dump_json()) == PinRef.model_validate(pin())
    bare = PinRef.model_validate({"pin_id": 1, "resource_id": "hf:facebook/esmfold_v1", "version_label": "rev 1"})
    assert (bare.published_at, bare.date_quality, bare.sha256) == (None, None, None)


def test_date_quality_without_a_date_is_rejected_as_st_02():
    with pytest.raises(ValidationError) as caught:
        PinRef.model_validate(pin(published_at=None))
    assert error_types(caught.value) == ["ST-02"]


@pytest.mark.parametrize(
    "change",
    [
        {"pin_id": 0}, {"pin_id": -3}, {"pin_id": 1.5}, {"resource_id": "Hpo"}, {"resource_id": ""}, {"version_label": ""}, {"version_label": "a" + AT + "b"},
        {"published_at": "2026-02-30"}, {"published_at": "2026-9-1"}, {"date_quality": "approximate"}, {"sha256": "A" * 64}, {"sha256": "ab" * 31},
    ],
)
def test_pin_fields_are_checked(change):
    with pytest.raises(ValidationError):
        PinRef.model_validate(pin(**change))


# ---- StageResult -----------------------------------------------------------------------------------------------------------


def test_result_with_a_payload_is_valid_and_not_abstained():
    r = StageResult.model_validate(result_dict())
    assert not r.abstained and r.payload == {"genes": ["GENE1"]}


def test_result_with_an_abstention_is_valid_and_abstained():
    r = StageResult.model_validate(result_dict(payload=None, abstention=abstention()))
    assert r.abstained and r.abstention.reason is AbstentionReason.NO_EVIDENCE_FOUND


@pytest.mark.parametrize("both", [True, False])
def test_result_needs_exactly_one_of_payload_and_abstention_as_st_03(both):
    data = result_dict(abstention=abstention()) if both else result_dict(payload=None)
    with pytest.raises(ValidationError) as caught:
        StageResult.model_validate(data)
    assert error_types(caught.value) == ["ST-03"]


def test_an_empty_payload_still_counts_as_a_payload():
    assert StageResult.model_validate(result_dict(payload={})).payload == {}


@pytest.mark.parametrize("payload", [{"x": float("nan")}, {"x": float("inf")}, {"x": {1, 2}}, {"x": b"bytes"}])
def test_payload_that_cannot_be_canonicalised_is_rejected_as_st_05(payload):
    with pytest.raises(ValidationError) as caught:
        StageResult.model_validate(result_dict(payload=payload))
    assert error_types(caught.value) == ["ST-05"]


def test_provenance_is_sorted_by_pin_id():
    r = StageResult.model_validate(result_dict(provenance=[pin(pin_id=9), pin(pin_id=2, resource_id="ensembl_rest")]))
    assert [p.pin_id for p in r.provenance] == [2, 9]


def test_duplicate_provenance_pins_are_rejected_as_st_04():
    with pytest.raises(ValidationError) as caught:
        StageResult.model_validate(result_dict(provenance=[pin(), pin(version_label="other")]))
    assert error_types(caught.value) == ["ST-04"]


@pytest.mark.parametrize(
    "change",
    [
        {"stage": "Phenotype"}, {"version": "1.0"}, {"version": "v1.0.0"}, {"input_hash": "sha256:" + HEX_A}, {"output_hash": HEX_A[:-1]},
        {"determinism_class": "stochastic"}, {"determinism_class": "not_applicable"}, {"status": "SUCCEEDED"},
    ],
)
def test_envelope_fields_are_checked(change):
    with pytest.raises(ValidationError):
        StageResult.model_validate(result_dict(**change))


def test_result_is_frozen():
    r = StageResult.model_validate(result_dict())
    with pytest.raises(ValidationError):
        r.stage = "other"  # type: ignore[misc]


def test_result_round_trips_through_json_for_payload_and_abstention():
    for data in (result_dict(), result_dict(payload=None, abstention=abstention(statistic={"p": 0.41}), provenance=[pin()])):
        r = StageResult.model_validate(data)
        assert StageResult.model_validate_json(r.model_dump_json()) == r


def test_every_stage_rule_has_a_text_and_a_negative_test_in_this_file():
    assert sorted(STAGE_RULES) == ["ST-01", "ST-02", "ST-03", "ST-04", "ST-05"]
    source = open(__file__, encoding="utf-8").read()
    assert all(f'"{rule_id}"' in source for rule_id in STAGE_RULES)


# ---- make_stage_result and hashes ------------------------------------------------------------------------------------------


def test_make_stage_result_hashes_input_and_payload_with_plain_sha256():
    stage_input = {"terms": ["HP:0001250"], "n": 3}
    r = make_stage_result("phenotype_rank", "1.0.0", stage_input, DeterminismClass.EXACT, payload={"genes": ["GENE1"]})
    assert r.input_hash == sha256_hex(stage_input)
    assert r.output_hash == sha256_hex({"genes": ["GENE1"]})
    assert r.verify_output_hash()


def test_make_stage_result_hashes_an_abstention_object_when_the_stage_abstains():
    a = Abstention.model_validate(abstention())
    r = make_stage_result("phenotype_rank", "1.0.0", {"n": 1}, DeterminismClass.EXACT, abstention=a)
    assert r.abstained and r.payload is None and r.output_hash == sha256_hex(a)
    assert r.verify_output_hash()


def test_keyed_hashes_differ_from_plain_ones_and_verify_only_with_the_key():
    stage_input = {"terms": ["HP:0001250"]}
    r = make_stage_result("phenotype_rank", "1.0.0", stage_input, DeterminismClass.EXACT, payload={"k": 1}, key=KEY)
    assert r.input_hash == hmac_sha256_hex(stage_input, KEY) != sha256_hex(stage_input)
    assert r.verify_output_hash(KEY)
    assert not r.verify_output_hash()
    assert not r.verify_output_hash(b"another-sixteen-byte-key")


def test_a_changed_payload_fails_hash_verification():
    r = make_stage_result("phenotype_rank", "1.0.0", {}, DeterminismClass.EXACT, payload={"k": 1})
    changed = StageResult.model_validate({**r.model_dump(mode="json"), "payload": {"k": 2}})
    assert not changed.verify_output_hash()


def test_make_stage_result_needs_a_payload_or_an_abstention():
    with pytest.raises(ValueError):
        make_stage_result("phenotype_rank", "1.0.0", {}, DeterminismClass.EXACT)
    with pytest.raises(ValidationError) as caught:
        make_stage_result("phenotype_rank", "1.0.0", {}, DeterminismClass.EXACT, payload={}, abstention=Abstention.model_validate(abstention()))
    assert error_types(caught.value) == ["ST-03"]


def test_make_stage_result_refuses_a_short_key_and_sorts_provenance():
    with pytest.raises(ValueError):
        make_stage_result("phenotype_rank", "1.0.0", {}, DeterminismClass.EXACT, payload={}, key=b"short")
    pins = [PinRef.model_validate(pin(pin_id=5)), PinRef.model_validate(pin(pin_id=3, resource_id="gtex"))]
    assert [p.pin_id for p in make_stage_result("phenotype_rank", "1.0.0", {}, DeterminismClass.EXACT, payload={}, provenance=pins).provenance] == [3, 5]


def test_stage_result_canonical_json_matches_the_golden_file():
    a = Abstention.model_validate(abstention(code="S09-ABSTAIN-01", statistic={"max_t": 1.92, "p": 0.41}))
    r = make_stage_result("target_assessment", "1.2.0", {"gene": "GENE1"}, DeterminismClass.EXACT, abstention=a, provenance=[PinRef.model_validate(pin())])
    assert_golden("stage_result_abstained.canonical.json", canonical_json(r) + "\n")
    assert json.loads(canonical_json(r))["provenance"][0]["pin_id"] == 41
