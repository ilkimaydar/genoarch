"""Fail closed: a record that does not load, is altered, is not active, is outside its window, or a request the gate does not define, is denied.

SF1 section 7: "Gate library, schema or record unavailable or invalid: deny everything." Nothing here may ever give an allow.
"""
from __future__ import annotations

import copy
import json
from datetime import datetime, timedelta, timezone

import genoarch_gov as gov
import pytest
from genoarch_gov import gate

from ._helpers import ALL_ACTIONS, BASE_CONTEXT, NAMES, NOW, STAGE_ACTIONS, code_of, decide, finalize, invalid_cases, load_example, mutate


def denied_with(d, code):
    assert d.verdict is gov.Verdict.DENY, d.as_dict()
    assert code_of(d) == code, d.as_dict()
    assert not d.allowed
    assert d.message and d.resolves_with
    return d


# ---- no record, wrong type of record ----------------------------------------------------------------------------------------------------

BAD_RECORDS = [
    pytest.param(None, id="none"), pytest.param(42, id="int"), pytest.param(3.14, id="float"), pytest.param("text", id="str"),
    pytest.param(b"bytes", id="bytes"), pytest.param([], id="list"), pytest.param((), id="tuple"), pytest.param({1, 2}, id="set"),
    pytest.param(object(), id="object"), pytest.param({}, id="empty-dict"), pytest.param({"schema_version": "cgr/1.0"}, id="stub"),
    pytest.param([load_example("cgr_c1_deidentified")], id="list-of-record"), pytest.param(True, id="bool"),
]


@pytest.mark.parametrize("record", BAD_RECORDS)
@pytest.mark.parametrize("action", ALL_ACTIONS)
def test_a_missing_or_malformed_record_denies_every_action(record, action):
    d = denied_with(decide(record, action, BASE_CONTEXT[action]), "GOV_NO_RECORD")
    assert d.governance_hash is None


def test_a_record_with_a_missing_hash_is_not_a_record():
    rec = load_example("cgr_c1_deidentified")
    del rec["audit"]["entry_hash"]
    denied_with(decide(rec, "egress", {"level": "E0"}), "GOV_NO_RECORD")


# ---- altered records ---------------------------------------------------------------------------------------------------------------------


def _flip_ceiling(rec):
    rec["egress_ceiling"] = "E0" if rec["egress_ceiling"] != "E0" else "E1"


def _flip_status(rec):
    rec["status"] = "draft"


def _flip_hash(rec):
    h = rec["audit"]["entry_hash"]
    rec["audit"]["entry_hash"] = h[:-1] + ("0" if h[-1] != "0" else "1")


def _add_field(rec):
    rec["notes"] = "added after sealing"


def _change_processors(rec):
    rec["processors_allowed"] = ["extra_processor_x"]


TAMPERS = [pytest.param(fn, id=fn.__name__.lstrip("_")) for fn in (_flip_ceiling, _flip_status, _flip_hash, _add_field, _change_processors)]


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("tamper", TAMPERS)
def test_an_altered_record_is_denied_as_a_hash_mismatch(name, tamper):
    rec = load_example(name)
    tamper(rec)
    for action in ("egress", "export"):
        denied_with(decide(rec, action, BASE_CONTEXT[action]), "GOV_HASH_MISMATCH")


def test_an_altered_record_instance_is_denied_too():
    record, _ = gov.load_record(load_example("cgr_c1_deidentified"))
    forged = record.model_copy(update={"egress_ceiling": "E0"})  # model_copy does not validate or re-seal
    denied_with(decide(forged, "egress", {"level": "E0"}), "GOV_HASH_MISMATCH")


def test_an_instance_built_without_validation_is_denied():
    record, _ = gov.load_record(load_example("cgr_c1_deidentified"))
    broken = record.model_copy(update={"status": "not_a_status"})
    assert not decide(broken, "egress", {"level": "E0"}).allowed


def test_a_record_that_changes_after_loading_is_checked_again_on_each_call():
    rec = load_example("cgr_c1_deidentified")
    assert decide(rec, "egress", {"level": "E0"}).allowed
    rec["status"] = "revoked"
    denied_with(decide(rec, "egress", {"level": "E0"}), "GOV_HASH_MISMATCH")


# ---- records that break the schema or an invariant ----------------------------------------------------------------------------------------

CASES = invalid_cases()


@pytest.mark.parametrize("case", CASES, ids=[f"N{i:02d}-{c['expect']}" for i, c in enumerate(CASES, start=1)])
def test_each_invalid_case_is_denied_for_every_stage_action(case):
    for action in STAGE_ACTIONS:
        d = denied_with(decide(case["record"], action, BASE_CONTEXT[action]), "GOV_NO_RECORD")
        if case["expect"].startswith("INV-"):
            assert case["expect"] in d.details, (case["expect"], d.details)
        text = d.to_json()
        assert "Jane Doe" not in text and "patient seen at clinic" not in text  # a value from the record is never echoed


def test_an_unknown_egress_ceiling_in_the_record_makes_it_unloadable():
    rec = mutate(load_example("cgr_c1_deidentified"), lambda x: x.update(egress_ceiling="E9"))
    denied_with(decide(rec, "egress", {"level": "E0"}), "GOV_NO_RECORD")


@pytest.mark.parametrize("field,value", [("data_class", "C9"), ("generative_model_use", "everything"), ("status", "maybe"), ("schema_version", "cgr/9.9")])
def test_an_unknown_enum_value_in_the_record_makes_it_unloadable(field, value):
    rec = mutate(load_example("cgr_c1_deidentified"), lambda x: x.update({field: value}))
    denied_with(decide(rec, "egress", {"level": "E0"}), "GOV_NO_RECORD")


# ---- status, windows, access register ------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("status", ["draft", "suspended", "revoked", "expired", "closed"])
@pytest.mark.parametrize("action", ALL_ACTIONS)
def test_a_record_that_is_not_active_denies_every_action(status, action):
    rec = mutate(load_example("cgr_c1_deidentified"), lambda x: x.update(status=status))
    denied_with(decide(rec, action, BASE_CONTEXT[action]), "GOV_NOT_ACTIVE")


def _at(year, month, day, hour=0, minute=0, second=0, tz=timezone.utc):
    return datetime(year, month, day, hour, minute, second, tzinfo=tz)


@pytest.mark.parametrize(
    "now,expected",
    [
        (_at(2025, 12, 31, 23, 59, 59), "GOV_NOT_YET_VALID"),
        (_at(2026, 1, 1), "OK"),
        (_at(2027, 12, 31, 23, 59, 59), "OK"),
        (_at(2028, 1, 1), "GOV_EXPIRED"),
        (_at(2027, 12, 31, 22, 0, tz=timezone(timedelta(hours=-5))), "GOV_EXPIRED"),  # 03:00 UTC on 1 January 2028
        (_at(2028, 1, 1, 2, 0, tz=timezone(timedelta(hours=3))), "OK"),  # 23:00 UTC on 31 December 2027
    ],
)
def test_the_ethics_window_is_judged_by_the_utc_date(now, expected):
    d = decide(load_example("cgr_c1_deidentified"), "egress", {"level": "E0"}, now=now)
    assert code_of(d) == expected


@pytest.mark.parametrize(
    "now,expected",
    [(_at(2026, 9, 30), "GOV_ACCESS_EXPIRED"), (_at(2026, 10, 1), "OK"), (_at(2027, 9, 30, 23, 59, 59), "OK"), (_at(2027, 10, 1), "GOV_ACCESS_EXPIRED")],
)
def test_a_controlled_access_approval_must_be_inside_its_dates(now, expected):
    rec = mutate(load_example("cgr_controlled_access"), lambda x: x["legal_basis"].update(valid_to="2029-12-31"))
    assert code_of(decide(rec, "egress", {"level": "E0"}, now=now)) == expected


@pytest.mark.parametrize("status", ["pending", "expired", "revoked"])
def test_a_controlled_access_approval_that_is_not_active_denies_even_local_use(status):
    rec = mutate(load_example("cgr_controlled_access"), lambda x: x["access_register"][0].update(status=status))
    denied_with(decide(rec, "egress", {"level": "E0"}), "GOV_ACCESS_EXPIRED")


def test_one_inactive_approval_among_several_denies():
    def two(x):
        second = copy.deepcopy(x["access_register"][0])
        second.update(status="revoked", resource_id="synthctrl-0002", approval_ref="SYNTH-DAR-0006")
        x["access_register"].append(second)

    denied_with(decide(mutate(load_example("cgr_controlled_access"), two), "egress", {"level": "E0"}), "GOV_ACCESS_EXPIRED")


# ---- actions the gate does not define -----------------------------------------------------------------------------------------------------

UNKNOWN_ACTIONS = [
    "teleport", "", " ", "EGRESS", "Egress", " egress", "egress ", "egress\n", "egress;", "persist", "model_invoke", "model", "save", "read", "sharing_level",
    None, 7, 1.5, True, ["egress"], ("egress",), {"action": "egress"}, b"egress", object(),
]


@pytest.mark.parametrize("action", UNKNOWN_ACTIONS, ids=[repr(a)[:20] for a in UNKNOWN_ACTIONS])
def test_an_unknown_action_is_denied(action):
    d = denied_with(decide(load_example("cgr_c1_deidentified"), action, {}), "GOV_UNKNOWN_ACTION")
    assert d.action is None


def test_an_unknown_action_is_denied_only_after_the_record_checks():
    rec = mutate(load_example("cgr_c1_deidentified"), lambda x: x.update(status="suspended"))
    denied_with(decide(rec, "teleport", {}), "GOV_NOT_ACTIVE")  # the record problem comes first, as in the reference gate


def test_the_action_may_be_given_as_the_enum_or_its_value():
    rec = load_example("cgr_c1_deidentified")
    assert decide(rec, gov.Action.EGRESS, {"level": "E0"}).allowed and decide(rec, "egress", {"level": "E0"}).allowed


# ---- levels, kinds, purposes, classes the gate does not define --------------------------------------------------------------------------------


@pytest.mark.parametrize("level", ["E4", "e1", "E", "", "E1 ", "E-1", "ALL", "3"])
def test_an_unknown_egress_level_is_above_the_ceiling(level):
    denied_with(decide(load_example("cgr_c0_public_case"), "egress", {"level": level, "processor": "gnomad"}), "GOV_EGRESS_CEILING")


def test_an_egress_request_without_a_level_is_refused():
    denied_with(decide(load_example("cgr_c0_public_case"), "egress", {}), "GOV_UNKNOWN_ACTION")


@pytest.mark.parametrize("kind", ["local", "hosted", "LOCAL_ONLY", "", "none", "third_party", "platform_hosted2"])
def test_an_unknown_model_kind_is_blocked(kind):
    denied_with(decide(load_example("cgr_c0_public_case"), "model_call", {"kind": kind}, profile=gov.INSTITUTION_PROFILE), "GOV_MODEL_BLOCKED")


@pytest.mark.parametrize("purpose", ["sharing_level", "operator_protocol_ref", "marketing", "", "Research", "research ", "reanalysis"])
def test_an_unknown_purpose_is_refused_even_when_it_is_a_key_of_the_record(purpose):
    denied_with(decide(load_example("cgr_c0_public_case"), "purpose", {"purpose": purpose}), "GOV_USE_NOT_PERMITTED")


@pytest.mark.parametrize("cls", ["E", "a", "AA", "", "0", "Z"])
def test_an_unknown_licence_class_is_refused(cls):
    denied_with(decide(load_example("cgr_c1_deidentified"), "licence_use", {"licence_class": cls}), "GOV_LICENCE_UNKNOWN")


@pytest.mark.parametrize("cls", ["C4", "c1", "", "D", "C"])
def test_an_unknown_target_class_is_refused(cls):
    d = decide(load_example("cgr_c1_deidentified"), "class_change", {"to_class": cls})
    assert not d.allowed and code_of(d) == "GOV_UNKNOWN_ACTION"


@pytest.mark.parametrize("level", [0, 3, 99])
def test_an_export_at_a_level_the_case_does_not_allow_is_refused(level):
    denied_with(decide(load_example("cgr_c0_public_case"), "export", {"sharing_level": level}), "GOV_SHARING_LEVEL")


def test_a_request_that_misses_its_main_field_is_refused_for_each_action():
    rec = load_example("cgr_c0_public_case")
    for action in ("egress", "model_call", "purpose", "licence_use", "export", "class_change"):
        denied_with(decide(rec, action, {}), "GOV_UNKNOWN_ACTION")


# ---- the request context ------------------------------------------------------------------------------------------------------------------------

BAD_CONTEXTS = [
    pytest.param("level=E1", id="string"), pytest.param(["level"], id="list"), pytest.param(5, id="int"), pytest.param({"colour": "red"}, id="unknown-key"),
    pytest.param({"Level": "E1"}, id="case-sensitive-key"), pytest.param({1: "E1"}, id="non-string-key"), pytest.param({"level": 1}, id="level-int"),
    pytest.param({"level": ["E1"]}, id="level-list"), pytest.param({"level": "E" * 200}, id="level-too-long"),
    pytest.param({"ttl_days": True}, id="bool-as-int"), pytest.param({"ttl_days": "30"}, id="int-as-string"), pytest.param({"ttl_days": -1}, id="negative"),
    pytest.param({"ttl_days": 10**12}, id="huge"), pytest.param({"ttl_days": 1.5}, id="float"), pytest.param({"human_accepted_terms": 1}, id="int-as-bool"),
    pytest.param({"fresh_attestation": "yes"}, id="string-as-bool"), pytest.param({"disease_ids": "SYNTH:0001"}, id="string-as-list"),
    pytest.param({"disease_ids": [1]}, id="list-of-int"), pytest.param({"disease_ids": ["x"] * 31}, id="list-too-long"),
    pytest.param({"disease_ids": ["x" * 41]}, id="item-too-long"), pytest.param({"user_id": {"a": 1}}, id="user-dict"),
]


@pytest.mark.parametrize("ctx", BAD_CONTEXTS)
def test_a_malformed_context_is_refused(ctx):
    d = denied_with(decide(load_example("cgr_c0_public_case"), "egress", ctx), "GOV_UNKNOWN_ACTION")
    assert "the request context is not valid" in d.reason


def test_the_name_of_an_unknown_context_key_is_not_echoed_unless_it_is_a_safe_token():
    d = decide(load_example("cgr_c0_public_case"), "egress", {"level": "E0", "My Secret Key 123": 1})
    assert "My Secret" not in d.to_json() and "<invalid_key>" in d.details


def test_a_context_object_is_accepted():
    assert decide(load_example("cgr_c0_public_case"), "egress", gov.Context(level="E0")).allowed


# ---- the deployment profile -------------------------------------------------------------------------------------------------------------------

BAD_PROFILES = [
    pytest.param("public", id="string"), pytest.param(["e3_enabled"], id="list"), pytest.param(1, id="int"), pytest.param({"bogus": 1}, id="unknown-key"),
    pytest.param({"e3_enabled": "yes"}, id="e3-string"), pytest.param({"e3_enabled": 1}, id="e3-int"),
    pytest.param({"server_side_classes": ["C9"]}, id="class"),
    pytest.param({"server_side_classes": "C0"}, id="classes-string"), pytest.param({"server_side_classes": [["C0"]]}, id="classes-unhashable"),
    pytest.param({"retention_model": "c"}, id="retention-model-c"), pytest.param({"retention_model": "z"}, id="retention-model-z"),
    pytest.param({"operator_submission_use": "sometimes"}, id="submission-use"), pytest.param({"name": "Bad Name"}, id="name"),
    pytest.param({"operator": {"operator_profile": "commercial"}}, id="operator-dict"),
]


@pytest.mark.parametrize("profile", BAD_PROFILES)
def test_a_profile_outside_the_vocabulary_denies_everything(profile):
    for action in ("egress", "purpose"):
        denied_with(decide(load_example("cgr_c0_public_case"), action, BASE_CONTEXT[action], profile=profile), "GOV_DEPLOYMENT_OFF")


def test_a_profile_may_be_a_mapping_in_the_reference_form():
    rec = load_example("cgr_c0_public_case")
    assert decide(rec, "model_call", {"kind": "third_party_hosted"}, profile={"e3_enabled": True}).allowed
    denied_with(decide(rec, "model_call", {"kind": "third_party_hosted"}, profile={"e3_enabled": False}), "GOV_DEPLOYMENT_OFF")


# ---- the clock and errors inside the gate -------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("now", [datetime(2026, 12, 23, 12, 0, 0), "2026-12-23T12:00:00Z", 1_800_000_000, 12.5, object()])
def test_a_clock_value_that_is_not_timezone_aware_is_refused(now):
    d = gov.check(load_example("cgr_c1_deidentified"), "egress", {"level": "E0"}, None, now=now)
    denied_with(d, "GOV_UNKNOWN_ACTION")


def test_without_a_clock_value_the_system_clock_is_read(monkeypatch):
    seen = []
    monkeypatch.setattr(gate, "system_clock", lambda: seen.append(1) or NOW)
    assert gov.check(load_example("cgr_c1_deidentified"), "egress", {"level": "E0"}).allowed
    assert seen == [1]


def test_an_exception_inside_a_handler_is_returned_as_a_denial_that_names_only_the_exception_type(monkeypatch):
    def boom(*args, **kwargs):
        raise RuntimeError("SECRET_TEXT_XYZ")

    monkeypatch.setitem(gate._HANDLERS, gov.Action.EGRESS, boom)
    d = denied_with(decide(load_example("cgr_c1_deidentified"), "egress", {"level": "E0"}), "GOV_NO_RECORD")
    assert "RuntimeError" in d.reason and "SECRET_TEXT_XYZ" not in d.to_json()


def test_an_exception_in_the_loader_is_returned_as_a_denial(monkeypatch):
    def boom(raw):
        raise ValueError("nope")

    monkeypatch.setattr(gate, "load_record", boom)
    denied_with(decide(load_example("cgr_c1_deidentified"), "egress", {"level": "E0"}), "GOV_NO_RECORD")


def test_check_never_raises_for_odd_arguments():
    odd = [None, 0, "", [], {}, object(), float("nan"), {"a": {"b": {"c": [1, 2, 3]}}}]
    for record in odd:
        for action in odd:
            for ctx in odd:
                d = gov.check(record, action, ctx, None, now=NOW)
                assert isinstance(d, gov.Decision) and not d.allowed


def test_a_deeply_nested_record_does_not_crash_the_gate():
    nested: object = {}
    for _ in range(3000):
        nested = {"x": nested}
    d = gov.check(nested, "egress", {"level": "E0"}, None, now=NOW)
    assert not d.allowed


def test_a_very_long_string_in_the_record_does_not_crash_the_gate():
    rec = load_example("cgr_c1_deidentified")
    rec["case_id"] = "case_" + "x" * 2_000_000
    assert not decide(rec, "egress", {"level": "E0"}).allowed


# ---- nothing the caller supplies is echoed ---------------------------------------------------------------------------------------------------


def test_no_caller_string_appears_in_a_decision():
    rec = load_example("cgr_c1_deidentified")
    sentinels = {"processor": "SECRET_PROC_123", "level": "SECRET_LEVEL_E9", "kind": "SECRET_KIND_77", "purpose": "SECRET_PURPOSE_5"}
    for action, field in (("egress", "processor"), ("egress", "level"), ("model_call", "kind"), ("purpose", "purpose")):
        ctx = {"level": "E2", "processor": "gnomad"} if action == "egress" else {}
        ctx[field] = sentinels[field]
        text = decide(rec, action, ctx).to_json()
        assert sentinels[field] not in text, (action, field)


def test_a_decision_never_carries_the_record():
    rec = load_example("cgr_c1_deidentified")
    d = decide(rec, "egress", {"level": "E2", "processor": "gnomad"})
    text = d.to_json()
    for forbidden in ("SYNTH-IRB-0001", "irb_exempt_determination", "usr_synth00001", "att_synth00001", rec["case_id"], rec["governance_id"]):
        assert forbidden not in text, forbidden


def test_every_denial_in_this_module_is_json_serialisable_and_stable():
    d = decide(None, "egress", {"level": "E0"})
    assert json.loads(d.to_json())["verdict"] == "deny" and d.to_json() == decide(None, "egress", {"level": "E0"}).to_json()
    assert finalize(load_example("cgr_c1_deidentified")) == load_example("cgr_c1_deidentified")
