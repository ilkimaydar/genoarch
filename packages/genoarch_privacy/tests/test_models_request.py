"""PrivacyRequest: one negative test for each constraint, and the positive cases next to them."""
import pytest
from pydantic import ValidationError

from genoarch_privacy.models import REQUEST_RULES, PrivacyRequest

from ._helpers import AT, deep, request


def base():
    return request("Seizures began early.")


def mutate(path, value):
    """A mutation that sets a dotted path in a copy of the base request (a value of KeyError deletes it)."""

    def apply(doc):
        node = doc
        parts = path.split(".")
        for part in parts[:-1]:
            node = node[int(part)] if part.isdigit() else node[part]
        if value is KeyError:
            del node[parts[-1]]
        else:
            node[int(parts[-1]) if parts[-1].isdigit() else parts[-1]] = value
        return doc

    return apply


def nested(depth):
    node = {}
    leaf = node
    for _ in range(depth):
        leaf["k"] = {}
        leaf = leaf["k"]
    return node


BAD = {
    "case_id_upper": mutate("case_id", "CASE_UPPER001"),
    "case_id_no_prefix": mutate("case_id", "synth00201xx"),
    "case_id_short": mutate("case_id", "case_short"),
    "case_id_long": mutate("case_id", "case_" + "a" * 27),
    "case_id_digits_look_like_an_id": mutate("case_id", "case_123456789012"),
    "case_id_missing": mutate("case_id", KeyError),
    "texts_not_a_list": mutate("texts", "text"),
    "texts_over_limit": lambda d: {**d, "texts": [{"id": f"n{i}", "text": "x"} for i in range(101)]},
    "text_id_missing": mutate("texts.0.id", KeyError),
    "text_id_space": mutate("texts.0.id", "bad id"),
    "text_id_long": mutate("texts.0.id", "a" * 65),
    "text_id_empty": mutate("texts.0.id", ""),
    "text_not_a_string": mutate("texts.0.text", 5),
    "text_over_model_limit": mutate("texts.0.text", "x" * 1_000_001),
    "lang_upper": mutate("texts.0.lang", "EN_us"),
    "lang_digits": mutate("texts.0.lang", "123"),
    "text_extra_key": mutate("texts.0.note", "x"),
    "duplicate_text_ids": lambda d: {**d, "texts": [{"id": "a", "text": "x"}, {"id": "a", "text": "y"}]},
    "fields_not_an_object": mutate("fields", ["a"]),
    "fields_too_deep": mutate("fields", nested(40)),
    "fields_int_key": mutate("fields", {1: "a"}),
    "fields_nan": mutate("fields", {"a": float("nan")}),
    "fields_infinity": mutate("fields", {"a": float("inf")}),
    "fields_set_value": mutate("fields", {"a": {1, 2}}),
    "fields_too_many_values": mutate("fields", {"a": list(range(50_001))}),
    "step_e4": mutate("dest.step", "E4"),
    "step_lower": mutate("dest.step", "e1"),
    "payload_unknown": mutate("dest.payload", "images"),
    "payload_missing": mutate("dest.payload", KeyError),
    "service_upper": mutate("dest.service", "Platform"),
    "service_short": mutate("dest.service", "a"),
    "service_long": mutate("dest.service", "a" * 41),
    "dest_extra_key": mutate("dest.region", "eu"),
    "dest_missing": mutate("dest", KeyError),
    "as_of_not_a_date": mutate("as_of", "2026-02-30"),
    "as_of_month_13": mutate("as_of", "2026-13-01"),
    "as_of_short_year": mutate("as_of", "26-01-01"),
    "as_of_no_padding": mutate("as_of", "2026-1-1"),
    "as_of_compact": mutate("as_of", "20260101"),
    "gov_missing": mutate("gov", KeyError),
    "governance_id_upper": mutate("gov.governance_id", "gov_UPPERCASE1"),
    "governance_id_short": mutate("gov.governance_id", "gov_abc"),
    "record_version_zero": mutate("gov.record_version", 0),
    "record_version_over": mutate("gov.record_version", 100001),
    "record_version_string": mutate("gov.record_version", "1"),
    "record_version_bool": mutate("gov.record_version", True),
    "governance_hash_short": mutate("gov.governance_hash", "abc"),
    "governance_hash_upper": mutate("gov.governance_hash", "A" * 64),
    "governance_hash_63": mutate("gov.governance_hash", "a" * 63),
    "data_class_c4": mutate("gov.data_class", "C4"),
    "data_class_lower": mutate("gov.data_class", "c1"),
    "deid_method_unknown": mutate("gov.deid_method", "magic"),
    "deployment_kind_unknown": mutate("gov.deployment_kind", "cloud"),
    "ceiling_unknown": mutate("gov.egress_ceiling", "E9"),
    "processors_repeated": mutate("gov.processors_allowed", ["svc.one", "svc.one"]),
    "processors_bad_name": mutate("gov.processors_allowed", ["Bad Name"]),
    "processors_over_forty": mutate("gov.processors_allowed", [f"svc{i:02d}" for i in range(41)]),
    "generative_unknown": mutate("gov.generative_model_use", "gpt"),
    "contains_missing_flag": mutate("gov.contains.images", KeyError),
    "contains_not_bool": mutate("gov.contains.free_text", 1),
    "contains_string_bool": mutate("gov.contains.dates", "true"),
    "contains_extra_flag": mutate("gov.contains.audio", True),
    "tau_between": mutate("gov.reid_tau", 0.03),
    "tau_string": mutate("gov.reid_tau", "0.05"),
    "tau_integer": mutate("gov.reid_tau", 5),
    "tau_zero": mutate("gov.reid_tau", 0),
    "top_level_extra": mutate("extra", 1),
    "gov_extra": mutate("gov.owner", "x"),
}


def test_the_base_request_is_valid():
    request_model = PrivacyRequest.model_validate(base())
    assert request_model.gov.reid_tau == 0.05
    assert request_model.dest.step == "E3"


@pytest.mark.parametrize("name", sorted(BAD))
def test_each_constraint_rejects_its_violation(name):
    with pytest.raises(ValidationError):
        PrivacyRequest.model_validate(BAD[name](deep(base())))


@pytest.mark.parametrize(
    ("step", "ceiling", "accepted"),
    [("E0", "E0", True), ("E0", "E3", True), ("E1", "E1", True), ("E2", "E3", True), ("E3", "E3", True),
     ("E1", "E0", False), ("E2", "E1", False), ("E3", "E2", False), ("E3", "E0", False), ("E2", "E0", False)],
)
def test_pr_01_the_destination_may_not_pass_the_ceiling(step, ceiling, accepted):
    doc = base()
    doc["dest"]["step"] = step
    doc["gov"]["egress_ceiling"] = ceiling
    if accepted:
        PrivacyRequest.model_validate(doc)
    else:
        with pytest.raises(ValidationError, match="PR-01"):
            PrivacyRequest.model_validate(doc)


@pytest.mark.parametrize(("name", "rule"), [("duplicate_text_ids", "PR-02"), ("as_of_not_a_date", "PR-03"), ("fields_too_deep", "PR-04"), ("fields_nan", "PR-04"),
                                            ("case_id_digits_look_like_an_id", "PR-05"), ("processors_repeated", "PR-06")])
def test_cross_field_rules_name_their_id(name, rule):
    with pytest.raises(ValidationError, match=rule):
        PrivacyRequest.model_validate(BAD[name](deep(base())))


def test_every_request_rule_has_a_test_above():
    assert set(REQUEST_RULES) == {"PR-01", "PR-02", "PR-03", "PR-04", "PR-05", "PR-06"}


@pytest.mark.parametrize("tau", [0.02, 0.05, 0.1, 0.10])
def test_the_three_tau_values_are_accepted(tau):
    doc = base()
    doc["gov"]["reid_tau"] = tau
    assert PrivacyRequest.model_validate(doc).gov.reid_tau == tau


def test_a_missing_tau_means_the_default():
    doc = base()
    del doc["gov"]["reid_tau"]
    assert PrivacyRequest.model_validate(doc).gov.reid_tau == 0.05


def test_texts_and_fields_may_be_absent():
    doc = base()
    del doc["texts"]
    assert PrivacyRequest.model_validate(doc).texts == []


def test_a_nested_fields_object_within_the_limits_is_accepted():
    doc = base()
    doc["fields"] = {"phenopacket": nested(30)}
    assert PrivacyRequest.model_validate(doc).fields is not None


def test_validation_errors_never_repeat_the_input():
    secret = "Quinn-Secret-Surname-" + AT
    for doc in (mutate("case_id", secret)(base()), mutate("texts.0.id", secret)(base()), mutate("dest.service", secret)(base()), mutate("gov.data_class", secret)(base())):
        with pytest.raises(ValidationError) as caught:
            PrivacyRequest.model_validate(doc)
        assert "Surname" not in str(caught.value)
        assert "Surname" not in repr(caught.value)


def test_models_are_frozen():
    model = PrivacyRequest.model_validate(base())
    with pytest.raises(ValidationError):
        model.case_id = "case_other0001"
