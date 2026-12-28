"""The typed vocabulary: `Decision` invariants, the request `Context`, the `DeploymentProfile`, and the loader and message texts they rely on."""

from __future__ import annotations

import json

import genoarch_gov as gov
import pytest
from genoarch_gov import contracts, texts
from genoarch_schema.governance import GovCode, GovDecision, gov_code_info

from ._helpers import NAMES, NOW, finalize, load_example, mutate

# ---- Decision -----------------------------------------------------------------------------------------------------------------------


def test_the_four_verdicts_have_a_strict_severity_order():
    ranks = [gov.VERDICT_RANK[v] for v in (gov.Verdict.ALLOW, gov.Verdict.ALLOW_WITH_CONDITIONS, gov.Verdict.NEEDS_HUMAN, gov.Verdict.DENY)]
    assert ranks == [0, 1, 2, 3] and {v.value for v in gov.Verdict} == {"allow", "allow_with_conditions", "needs_human", "deny"}


def test_the_seven_actions_and_the_six_stage_actions():
    assert [a.value for a in gov.Action] == ["egress", "persistence", "model_call", "purpose", "licence_use", "export", "class_change"]
    assert [a.value for a in gov.STAGE_ACTIONS] == ["egress", "persistence", "model_call", "purpose", "licence_use", "export"]


def test_an_allow_carries_no_code_and_a_conditional_allow_has_conditions():
    allow = contracts.make_allow()
    assert allow.allowed and not allow.denied and not allow.needs_human and allow.code is None and allow.rank == 0 and allow.message == "Allowed."
    conditional = contracts.make_allow(("attribution_string_required",))
    assert conditional.allowed and conditional.rank == 1 and conditional.message == "Allowed with conditions: attribution string required."
    with pytest.raises(ValueError):
        gov.Decision(gov.Verdict.ALLOW, None, GovCode.GOV_NO_RECORD, "x", "x", None)
    with pytest.raises(ValueError):
        gov.Decision(gov.Verdict.ALLOW_WITH_CONDITIONS, None, None, "x", "x", None, ())
    with pytest.raises(ValueError):
        gov.Decision(gov.Verdict.ALLOW, None, None, "x", "x", None, ("a_condition",))


def test_a_denial_must_carry_a_denial_code_and_a_human_request_a_human_code():
    with pytest.raises(ValueError):
        gov.Decision(gov.Verdict.DENY, None, None, "x", "x", None)
    human_only = [c for c in GovCode if gov_code_info(c).decision is GovDecision.NEEDS_HUMAN and not gov_code_info(c).also_needs_human]
    assert human_only
    with pytest.raises(ValueError):
        gov.Decision(gov.Verdict.DENY, None, human_only[0], "x", "x", None)
    deny_only = [c for c in GovCode if gov_code_info(c).decision is GovDecision.DENY and not gov_code_info(c).also_needs_human]
    with pytest.raises(ValueError):
        gov.Decision(gov.Verdict.NEEDS_HUMAN, None, deny_only[0], "x", "x", None)


def test_every_code_can_be_built_into_a_decision_of_a_matching_verdict():
    for code in GovCode:
        info = gov_code_info(code)
        if info.decision is GovDecision.DENY:
            assert contracts.make_deny(code, "a reason").denied
        if info.decision is GovDecision.NEEDS_HUMAN or info.also_needs_human:
            assert contracts.make_human(code, "a reason").needs_human


def test_a_decision_is_frozen_and_has_no_dict():
    decision = contracts.make_deny(GovCode.GOV_NO_RECORD, "no record")
    with pytest.raises((AttributeError, TypeError)):
        decision.verdict = gov.Verdict.ALLOW  # type: ignore[misc]
    assert not hasattr(decision, "__dict__")


def test_stamping_sets_the_action_and_the_hash_and_changes_nothing_else():
    base = contracts.make_deny(GovCode.GOV_NO_RECORD, "no record", ("INV-01",))
    stamped = base.stamped(gov.Action.EGRESS, "a" * 64)
    assert stamped.action is gov.Action.EGRESS and stamped.governance_hash == "a" * 64
    assert (stamped.verdict, stamped.code, stamped.reason, stamped.message, stamped.details) == (
        base.verdict,
        base.code,
        base.reason,
        base.message,
        base.details,
    )
    assert base.action is None and base.governance_hash is None


def test_as_dict_has_fixed_keys_and_the_json_is_canonical():
    decision = contracts.make_deny(GovCode.GOV_NO_RECORD, "no record").stamped(gov.Action.PURPOSE, None)
    assert sorted(decision.as_dict()) == ["action", "code", "conditions", "details", "governance_hash", "message", "reason", "resolves_with", "verdict"]
    text = decision.to_json()
    assert text == json.dumps(json.loads(text), sort_keys=True, separators=(",", ":")) and json.loads(text)["action"] == "purpose"


def test_a_denial_message_is_the_section_5_stem_then_the_reason_as_a_sentence():
    decision = contracts.make_deny(GovCode.GOV_RETENTION, "R0: nothing may be stored on the server")
    assert decision.message.startswith(gov_code_info(GovCode.GOV_RETENTION).message_stem) and decision.message.endswith("on the server.")
    assert decision.resolves_with == gov_code_info(GovCode.GOV_RETENTION).resolves_with


# ---- Context ---------------------------------------------------------------------------------------------------------------------------


def test_the_context_vocabulary_is_the_sorted_field_list():
    assert gov.CONTEXT_FIELDS == tuple(sorted(gov.CONTEXT_FIELDS)) and "level" in gov.CONTEXT_FIELDS and "disease_ids" in gov.CONTEXT_FIELDS
    assert len(gov.CONTEXT_FIELDS) == len(set(gov.CONTEXT_FIELDS)) == 18


def test_no_context_and_an_empty_mapping_give_the_same_empty_context():
    assert contracts.Context.from_any(None) == contracts.Context.from_any({}) == contracts.Context()


def test_a_context_object_is_passed_through_unchanged():
    ctx = contracts.Context(level="E1")
    assert contracts.Context.from_any(ctx) is ctx


@pytest.mark.parametrize(
    "ctx,field",
    [
        ({"level": 3}, "level"),
        ({"level": "E" * 81}, "level"),
        ({"ttl_days": -1}, "ttl_days"),
        ({"ttl_days": 1.5}, "ttl_days"),
        ({"ttl_days": True}, "ttl_days"),
        ({"ttl_days": 10_000_001}, "ttl_days"),
        ({"sharing_level": "1"}, "sharing_level"),
        ({"noncommercial_only": "yes"}, "noncommercial_only"),
        ({"human_accepted_terms": 1}, "human_accepted_terms"),
        ({"fresh_attestation": None}, "fresh_attestation"),
        ({"disease_ids": "SYNTH:0001"}, "disease_ids"),
        ({"disease_ids": [1]}, "disease_ids"),
        ({"disease_ids": ["x"] * 31}, "disease_ids"),
        ({"disease_ids": ["x" * 41]}, "disease_ids"),
        ({"user_id": ["usr_synth00001"]}, "user_id"),
        ({"typo_level": "E1"}, "typo_level"),
        ({"Level": "E1"}, "<invalid_key>"),
        ({5: "E1"}, "<invalid_key>"),
        ({"level\n": "E1"}, "<invalid_key>"),
    ],
)
def test_a_context_outside_the_vocabulary_is_refused_and_names_only_a_safe_field(ctx, field):
    with pytest.raises(contracts.ContextError) as caught:
        contracts.Context.from_any(ctx)
    assert caught.value.field == field


@pytest.mark.parametrize("ctx", [[], "level", 5, ("level", "E1"), object(), b"level"])
def test_a_context_that_is_not_a_mapping_is_refused(ctx):
    with pytest.raises(contracts.ContextError):
        contracts.Context.from_any(ctx)


def test_a_full_valid_context_is_accepted_and_disease_ids_become_a_tuple():
    ctx = contracts.Context.from_any(
        {"level": "E1", "processor": "gnomad", "ttl_days": 0, "sharing_level": 2, "disease_ids": ["SYNTH:0001"], "fresh_attestation": True}
    )
    assert ctx.disease_ids == ("SYNTH:0001",) and ctx.ttl_days == 0 and ctx.fresh_attestation is True and ctx.level == "E1"


# ---- DeploymentProfile -----------------------------------------------------------------------------------------------------------------


def test_the_two_named_profiles_are_the_public_prototype_and_the_institution_deployment():
    assert (gov.PUBLIC_PROFILE.e3_enabled, gov.PUBLIC_PROFILE.server_side_classes) == (False, frozenset({"C0", "C1"}))
    assert (gov.INSTITUTION_PROFILE.e3_enabled, gov.INSTITUTION_PROFILE.server_side_classes) == (True, frozenset({"C0", "C1", "C2", "C3"}))
    assert contracts.DeploymentProfile.from_any(None) is gov.PUBLIC_PROFILE


@pytest.mark.parametrize(
    "fields",
    [
        {"name": "Upper"},
        {"name": "profile\n"},
        {"name": "x"},
        {"name": 5},
        {"name": "a" * 40},
        {"e3_enabled": 1},
        {"e3_enabled": "yes"},
        {"server_side_classes": {"C0"}},
        {"server_side_classes": frozenset({"C9"})},
        {"operator": "commercial"},
        {"operator_submission_use": "always"},
        {"retention_model": "c"},
        {"retention_model": "z"},
    ],
)
def test_a_profile_outside_its_vocabulary_is_refused(fields):
    with pytest.raises(contracts.ProfileError):
        contracts.DeploymentProfile(**fields)


@pytest.mark.parametrize(
    "value",
    [5, "public", [], {"e3_enabled": True, "unknown": 1}, {"server_side_classes": 5}, {"server_side_classes": [["C0"]]}, {"e3_enabled": "true"}],
)
def test_a_profile_mapping_outside_the_vocabulary_is_refused(value):
    with pytest.raises(contracts.ProfileError):
        contracts.DeploymentProfile.from_any(value)


def test_a_profile_mapping_in_the_reference_form_and_with_a_class_list_is_accepted():
    assert contracts.DeploymentProfile.from_any({"e3_enabled": True}).e3_enabled is True
    profile = contracts.DeploymentProfile.from_any({"server_side_classes": ["C0"], "retention_model": "b"})
    assert profile.server_side_classes == frozenset({"C0"}) and profile.retention_model == "b"


def test_with_changes_validates_and_leaves_the_original_alone():
    changed = gov.PUBLIC_PROFILE.with_changes(e3_enabled=True)
    assert changed.e3_enabled and not gov.PUBLIC_PROFILE.e3_enabled
    with pytest.raises(contracts.ProfileError):
        gov.PUBLIC_PROFILE.with_changes(retention_model="c")


def test_a_profile_is_frozen():
    with pytest.raises(Exception):
        gov.PUBLIC_PROFILE.e3_enabled = True  # type: ignore[misc]


# ---- the loader -----------------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("name", NAMES)
def test_a_record_loads_the_same_from_data_and_from_an_instance_and_dumps_back_to_the_stored_form(name):
    raw = load_example(name)
    from_data, none = gov.load_record(raw)
    assert none is None and from_data is not None
    again, none_again = gov.load_record(from_data)
    assert none_again is None and again == from_data
    assert gov.record_data(from_data) == raw


def test_the_loader_never_raises_and_says_why_in_closed_tokens():
    record, rejection = gov.load_record(None)
    assert record is None and rejection.code is GovCode.GOV_NO_RECORD and rejection.details == ()
    for value in (5, "x", [], b"x", object()):
        record, rejection = gov.load_record(value)
        assert record is None and rejection.code is GovCode.GOV_NO_RECORD
    broken = mutate(load_example("cgr_c1_deidentified"), lambda x: x.update(egress_ceiling="E3"))
    record, rejection = gov.load_record(broken)
    assert record is None and rejection.code is GovCode.GOV_NO_RECORD and "INV-07" in rejection.details


def test_load_or_raise_raises_a_rejected_error_with_the_code_and_returns_the_record_otherwise():
    assert gov.load_or_raise(load_example("cgr_c0_public_case")).case_id == "case_synth00001"
    with pytest.raises(gov.RecordRejected) as caught:
        gov.load_or_raise(None)
    assert caught.value.code is GovCode.GOV_NO_RECORD and str(caught.value).startswith("GOV_NO_RECORD:")


def test_a_rejection_never_contains_a_value_from_the_record():
    raw = load_example("cgr_c1_deidentified")
    raw["case_id"] = "this is a very distinctive and invalid value"
    finalize(raw)
    _, rejection = gov.load_record(raw)
    assert rejection is not None and "distinctive" not in repr(rejection) and rejection.details == ("case_id",)


@pytest.mark.parametrize("key", ["not a safe key\n", "looks_fine\n", "x" * 41, "\u00e9"])
def test_an_invalid_field_name_in_the_record_is_shown_as_a_placeholder(key):
    raw = load_example("cgr_c1_deidentified")
    raw[key] = 1
    finalize(raw)
    _, rejection = gov.load_record(raw)
    assert rejection is not None and rejection.details == ("<invalid_key>",)


# ---- texts ------------------------------------------------------------------------------------------------------------------------------


def test_every_code_has_a_resolves_with_hint_and_the_source_of_each_is_named():
    assert len(GovCode) == 39
    spec_codes = sorted(code.value for code, source in texts.HINT_SOURCE.items() if source == texts.SOURCE_SPEC)
    assert spec_codes == ["GOV_DEPLOYMENT_OFF", "GOV_EGRESS_CEILING", "GOV_PROCESSOR_NOT_LISTED", "GOV_RETENTION"]
    assert sum(source == texts.SOURCE_OWN for source in texts.HINT_SOURCE.values()) == 35
    for code in GovCode:
        assert texts.hint_for(code).strip() and texts.stem_for(code).strip()


def test_the_hints_never_promise_that_a_script_or_a_service_can_do_a_persons_part():
    for code in GovCode:
        text = texts.hint_for(code).lower()
        assert "automatic" not in text and "bypass" not in text and "override" not in text, code


def test_the_unknown_action_stem_is_this_packages_own_sentence():
    assert gov_code_info(GovCode.GOV_UNKNOWN_ACTION).message_stem is None and texts.stem_for(GovCode.GOV_UNKNOWN_ACTION) == texts.UNKNOWN_ACTION_STEM


@pytest.mark.parametrize(
    "reason,expected",
    [
        ("record status is draft", "Record status is draft."),
        ("already ends.", "Already ends."),
        ("  spaced  ", "Spaced."),
        ("", ""),
        ("   ", ""),
        ("é accent", "É accent."),
        ("third_party_hosted model use", "Third party hosted model use."),
        ("user_id not supplied", "User id not supplied."),
    ],
)
def test_sentence_capitalises_and_ends_with_one_full_stop(reason, expected):
    assert texts.sentence(reason) == expected


@pytest.mark.parametrize(
    "tag,phrase",
    [
        ("obligation:publication_required", "publication required"),
        ("purge_after_days=30", "purge after 30 days"),
        ("obligation:publication_moratorium_until=2027-01-31", "publication moratorium until 2027-01-31"),
        ("limits_tighten_to_C2", "limits tighten to class C2"),
        ("widened:retention,egress_ceiling", "widened: retention,egress_ceiling"),
        ("never_persist", "never stored"),
        ("some_new_tag", "some_new_tag"),
        ("not a safe tag!", "condition"),
        ("tag_with_newline\n", "condition"),
        ("x" * 200, "condition"),
        ("purge_after_days=abc", "purge_after_days=abc"),
    ],
)
def test_conditions_are_described_in_plain_words_and_unsafe_tags_are_hidden(tag, phrase):
    assert texts.describe_condition(tag) == phrase


def test_every_condition_the_gate_produces_for_the_examples_has_a_phrase():
    seen: set[str] = set()
    for name in NAMES:
        rec = load_example(name)
        for action, ctx in (
            ("persistence", {"where": "server", "ttl_days": 1}),
            ("licence_use", {"licence_class": "B"}),
            ("licence_use", {"licence_class": "C"}),
            ("licence_use", {"licence_class": "D", "human_accepted_terms": True}),
            ("class_change", {"to_class": "C3"}),
            ("class_change", {"to_class": "C0", "fresh_attestation": True}),
            ("purpose", {"purpose": "research", "disease_ids": ["SYNTH:0001"]}),
        ):
            seen.update(gov.check(rec, action, ctx, gov.INSTITUTION_PROFILE, now=NOW).conditions)
    assert {"attribution_string_required", "never_persist", "request_scoped_only", "audit_rows_hold_no_case_content", "new_record_version"} <= seen
    for tag in seen:
        assert " " not in tag and texts.describe_condition(tag) not in (tag, "condition"), tag
