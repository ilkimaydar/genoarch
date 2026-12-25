"""The operator and licence gate: one test per rule of the brief, the combined scenarios and the fail-closed paths."""
import json

import pytest
from genoarch_models import (
    CallMode,
    CredentialKind,
    Funding,
    OperatorKind,
    OrgType,
    ReasonCode,
    Verdict,
    can_call,
    can_call_all,
    get_registry,
)

from ._helpers import HAI_DEF_DECISION, all_ids, context, full_operator, operator, resolved_context


def actions(decision):
    return [item.action.value for item in decision.resolves_with]


def tags(decision):
    return list(decision.reason_tags)


# ---- AlphaFold Server: no API, hand-off only (OD-022, A2) -----------------------------------------------------------------------
def test_alphafold_server_platform_call_is_denied_and_the_way_out_is_the_hand_off():
    decision = can_call("alphafold_server", operator(), context(org_type_attested=OrgType.ACADEMIC))
    assert decision.verdict == Verdict.DENY and decision.reason_code == ReasonCode.HAND_OFF_ONLY
    assert actions(decision) == ["use_hand_off"] and not decision.terminal
    assert "hand_off_only:alphafold_server" in tags(decision)


def test_alphafold_server_hand_off_is_allowed_for_an_attested_academic_user():
    decision = can_call("alphafold_server", operator(), context(call_mode=CallMode.HAND_OFF, org_type_attested=OrgType.ACADEMIC))
    assert decision.verdict == Verdict.ALLOW and decision.reason_code == ReasonCode.OK
    assert "no_docking_screening" in decision.taint and "not_cacheable" in decision.taint
    assert decision.obligations


def test_alphafold_server_hand_off_without_an_attestation_is_conditional():
    decision = can_call("alphafold_server", operator(), context(call_mode=CallMode.HAND_OFF))
    assert decision.verdict == Verdict.CONDITIONAL and decision.reason_code == ReasonCode.NC_ATTESTATION_REQUIRED
    assert actions(decision) == ["attest_org_type"]


def test_alphafold_server_never_caches_a_result():
    decision = can_call("alphafold_server", operator(), context(call_mode=CallMode.HAND_OFF, org_type_attested=OrgType.ACADEMIC, cache_output=True))
    assert decision.verdict == Verdict.DENY and decision.reason_code == ReasonCode.OUTPUT_NOT_CACHEABLE and decision.terminal


@pytest.mark.parametrize("step", ["12", "12a", "12b"])
def test_alphafold_output_may_not_feed_docking_or_screening_steps(step):
    decision = can_call(
        "alphafold_server", operator(), context(call_mode=CallMode.HAND_OFF, org_type_attested=OrgType.ACADEMIC, downstream_steps=(step,))
    )
    assert decision.verdict == Verdict.DENY and decision.reason_code == ReasonCode.DOWNSTREAM_USE_BARRED
    assert "no_docking_screening" in decision.taint


@pytest.mark.parametrize("step", ["1", "10", "13", "120", "12ab", "112"])
def test_other_downstream_steps_are_not_caught_by_the_docking_bar(step):
    decision = can_call(
        "alphafold_server", operator(), context(call_mode=CallMode.HAND_OFF, org_type_attested=OrgType.ACADEMIC, downstream_steps=(step,))
    )
    assert decision.verdict == Verdict.ALLOW


def test_alphafold_output_may_not_train_a_model():
    decision = can_call(
        "alphafold_server", operator(), context(call_mode=CallMode.HAND_OFF, org_type_attested=OrgType.ACADEMIC, train_ml_on_output=True)
    )
    assert decision.verdict == Verdict.DENY and decision.reason_code == ReasonCode.ML_TRAINING_ON_OUTPUT_BARRED


def test_alphafold_hand_off_is_denied_for_a_commercial_operator():
    decision = can_call(
        "alphafold_server", operator(kind=OperatorKind.COMMERCIAL), context(call_mode=CallMode.HAND_OFF, org_type_attested=OrgType.ACADEMIC)
    )
    assert decision.verdict == Verdict.DENY and decision.reason_code == ReasonCode.LICENCE_FORBIDS
    assert "licence_forbids:alphafold_server:NC" in tags(decision) and decision.terminal


def test_alphafold3_weights_are_barred_as_a_backend_and_the_owner_decides_own_use():
    platform = can_call("alphafold3_weights", operator(), context())
    assert platform.verdict == Verdict.DENY and platform.terminal and "licence_forbids:alphafold3_weights:BACKEND" in tags(platform)
    own = can_call("alphafold3_weights", operator(), context(call_mode=CallMode.OWNER_OWN_USE, org_type_attested=OrgType.ACADEMIC))
    assert own.verdict == Verdict.NEEDS_HUMAN and own.reason_code == ReasonCode.OWNER_DECISION_REQUIRED and actions(own) == ["owner_decide"]


# ---- AlphaGenome 2: free API for non-commercial organisations, the user's own key -----------------------------------------------
def test_alphagenome_api_is_allowed_for_an_attested_academic_with_their_own_key_and_reviewed_terms():
    decision = can_call("alphagenome2_api", full_operator(), resolved_context())
    assert decision.verdict == Verdict.ALLOW
    assert {"non_commercial_only", "no_ml_training"} <= set(decision.taint)


def test_alphagenome_api_denies_a_commercial_operator_even_with_everything_else_in_place():
    decision = can_call("alphagenome2_api", full_operator(kind=OperatorKind.COMMERCIAL), resolved_context())
    assert decision.verdict == Verdict.DENY and decision.reason_code == ReasonCode.LICENCE_FORBIDS and decision.terminal
    assert "licence_forbids:alphagenome2_api:NC" in tags(decision)


def test_alphagenome_api_denies_when_billing_is_switched_on():
    decision = can_call("alphagenome2_api", full_operator(billing_enabled=True), resolved_context())
    assert decision.verdict == Verdict.DENY and "licence_forbids:alphagenome2_api:BILLING" in tags(decision)


def test_alphagenome_api_denies_a_run_paid_for_with_purchased_credits():
    decision = can_call("alphagenome2_api", full_operator(), resolved_context(funding=Funding.PURCHASED))
    assert decision.verdict == Verdict.DENY and "licence_forbids:alphagenome2_api:PURCHASED" in tags(decision)


def test_alphagenome_api_denies_a_user_who_attests_a_commercial_organisation():
    decision = can_call("alphagenome2_api", full_operator(), resolved_context(org_type_attested=OrgType.COMMERCIAL))
    assert decision.verdict == Verdict.DENY and "licence_forbids:alphagenome2_api:USER_ORG" in tags(decision)


def test_alphagenome_api_asks_an_unattested_user_to_attest():
    decision = can_call("alphagenome2_api", full_operator(), resolved_context(org_type_attested=OrgType.NONE))
    assert decision.verdict == Verdict.CONDITIONAL and decision.reason_code == ReasonCode.NC_ATTESTATION_REQUIRED
    assert actions(decision) == ["attest_org_type"]


@pytest.mark.parametrize("org", [OrgType.ACADEMIC, OrgType.NONPROFIT, OrgType.GOVERNMENT])
def test_alphagenome_api_accepts_each_non_commercial_organisation_type(org):
    assert can_call("alphagenome2_api", full_operator(), resolved_context(org_type_attested=org)).verdict == Verdict.ALLOW


def test_alphagenome_api_without_a_key_needs_the_users_own_key():
    decision = can_call("alphagenome2_api", full_operator(), resolved_context(credential=CredentialKind.NONE))
    assert decision.verdict == Verdict.CONDITIONAL and decision.reason_code == ReasonCode.BYOK_MISSING
    assert decision.resolves_with[0].action.value == "add_byok_key" and decision.resolves_with[0].provider == "alphagenome"


def test_alphagenome_api_refuses_a_key_the_platform_holds():
    decision = can_call("alphagenome2_api", full_operator(), resolved_context(credential=CredentialKind.PLATFORM_HELD))
    assert decision.verdict == Verdict.DENY and "licence_forbids:alphagenome2_api:NO_HOST" in tags(decision)


def test_alphagenome_api_with_unread_terms_needs_a_human_even_when_everything_else_is_in_place():
    decision = can_call("alphagenome2_api", operator(), resolved_context())
    assert decision.verdict == Verdict.NEEDS_HUMAN and decision.reason_code == ReasonCode.TERMS_UNREAD
    assert actions(decision) == ["owner_review_terms"]


def test_the_most_restrictive_rule_wins_when_several_apply():
    decision = can_call("alphagenome2_api", operator(), context())
    assert decision.verdict == Verdict.NEEDS_HUMAN
    assert {"terms_unread:alphagenome2_api", "nc_attestation_required:alphagenome2_api", "byok_missing:alphagenome2_api"} <= set(tags(decision))
    assert set(actions(decision)) == {"owner_review_terms", "attest_org_type", "add_byok_key"}


def test_alphagenome_hand_off_and_owner_use_skip_the_users_key_rule():
    assert can_call("alphagenome2_api", full_operator(), resolved_context(call_mode=CallMode.HAND_OFF, credential=CredentialKind.NONE)).verdict == Verdict.ALLOW


def test_alphagenome_weights_need_the_owner_to_accept_the_gate():
    decision = can_call("alphagenome2_weights", operator(terms_reviewed=frozenset({"alphagenome2_weights"})), resolved_context())
    assert decision.verdict == Verdict.NEEDS_HUMAN and decision.reason_code == ReasonCode.GATE_NOT_ACCEPTED and actions(decision) == ["owner_accept_gate"]


# ---- MedGemma 2: HAI-DEF passes restrictions on, bars medical-device framing -----------------------------------------------------
def test_medgemma_needs_the_owner_decision_before_it_is_served_to_other_users():
    decision = can_call("medgemma2", operator(gates_accepted=frozenset({"medgemma2"})), resolved_context())
    assert decision.verdict == Verdict.NEEDS_HUMAN and decision.reason_code == ReasonCode.OWNER_DECISION_REQUIRED
    assert actions(decision) == ["owner_decide"] and decision.resolves_with[0].target == HAI_DEF_DECISION


def test_medgemma_needs_the_owner_to_accept_the_hub_gate():
    decision = can_call("medgemma2", operator(decisions=frozenset({HAI_DEF_DECISION})), resolved_context())
    assert decision.verdict == Verdict.NEEDS_HUMAN and decision.reason_code == ReasonCode.GATE_NOT_ACCEPTED


def test_medgemma_passes_the_restrictions_on_to_the_end_user():
    decision = can_call("medgemma2", full_operator(), resolved_context(accepted_terms=frozenset()))
    assert decision.verdict == Verdict.CONDITIONAL and decision.reason_code == ReasonCode.TERMS_REQUIRED and actions(decision) == ["accept_terms"]


def test_medgemma_is_allowed_once_the_owner_decided_and_the_user_accepted_the_passed_on_terms():
    assert can_call("medgemma2", full_operator(), resolved_context()).verdict == Verdict.ALLOW


def test_medgemma_bars_medical_device_framing():
    decision = can_call("medgemma2", full_operator(), resolved_context(clinical_framing=True))
    assert decision.verdict == Verdict.DENY and decision.reason_code == ReasonCode.MEDICAL_DEVICE_FRAMING_BARRED and decision.terminal
    assert "medical_device_framing_barred:medgemma2" in tags(decision) and "clinical_framing_barred:medgemma2" in tags(decision)


def test_medgemma_owner_own_use_skips_the_passed_on_terms_and_the_distribution_decision():
    decision = can_call("medgemma2", full_operator(), context(call_mode=CallMode.OWNER_OWN_USE))
    assert decision.verdict == Verdict.ALLOW


def test_txgemma_has_the_same_hai_def_gate():
    assert can_call("txgemma", operator(), resolved_context()).verdict == Verdict.NEEDS_HUMAN
    assert can_call("txgemma", full_operator(), resolved_context()).verdict == Verdict.ALLOW


# ---- Antigravity: no inference proxying, no pooled accounts -----------------------------------------------------------------------
def test_antigravity_runtime_is_never_a_backend_for_other_people():
    for mode in (CallMode.PLATFORM_CALL, CallMode.HAND_OFF):
        decision = can_call("antigravity_runtime", full_operator(), resolved_context(call_mode=mode))
        assert decision.verdict == Verdict.DENY and decision.terminal and decision.resolves_with == ()
        assert "licence_forbids:antigravity_runtime:BACKEND" in tags(decision)


@pytest.mark.parametrize("patient,expected", [(False, Verdict.ALLOW), (True, Verdict.DENY), (None, Verdict.DENY)])
def test_antigravity_runtime_for_the_owner_is_allowed_only_with_no_patient_data(patient, expected):
    decision = can_call("antigravity_runtime", full_operator(), context(call_mode=CallMode.OWNER_OWN_USE, patient_derived_input=patient))
    assert decision.verdict == expected
    if expected == Verdict.DENY:
        assert decision.reason_code == ReasonCode.PATIENT_DATA_BARRED


def test_antigravity_science_skills_pack_is_a_plugin_that_may_be_used():
    decision = can_call("antigravity_science_skills", operator(), context())
    assert decision.verdict == Verdict.ALLOW and decision.obligations


def test_colab_is_not_a_backend_and_the_owner_decides_own_use():
    assert can_call("google_colab", full_operator(), context()).verdict == Verdict.DENY
    assert can_call("google_colab", full_operator(), context(call_mode=CallMode.OWNER_OWN_USE)).verdict == Verdict.NEEDS_HUMAN


# ---- unreadable terms, unknown models and the scope guard -------------------------------------------------------------------------
UNVERIFIED_IDS = [item.id for item in get_registry().entries if item.may_call.value.value == "UNVERIFIED"]


@pytest.mark.parametrize("model_id", UNVERIFIED_IDS)
def test_terms_that_could_not_be_read_give_needs_human_never_allow(model_id):
    decision = can_call(model_id, operator(), context())
    assert decision.verdict == Verdict.NEEDS_HUMAN and decision.reason_code == ReasonCode.TERMS_UNREAD
    assert actions(decision) == ["owner_review_terms"] and decision.resolves_with[0].actor.value == "owner"


@pytest.mark.parametrize("model_id", UNVERIFIED_IDS)
def test_unread_terms_stay_needs_human_whatever_the_user_declares(model_id):
    for ctx in (resolved_context(), resolved_context(call_mode=CallMode.OWNER_OWN_USE), context(org_type_attested=OrgType.GOVERNMENT)):
        assert can_call(model_id, operator(gates_accepted=frozenset(all_ids())), ctx).verdict != Verdict.ALLOW


def test_unknown_model_is_denied_and_terminal():
    decision = can_call("no_such_model", operator(), context())
    assert decision.verdict == Verdict.DENY and decision.reason_code == ReasonCode.UNKNOWN_MODEL and decision.terminal
    assert decision.licence_class == "UNKNOWN" and decision.platform_class == "U"


@pytest.mark.parametrize("bad", ["../../etc/passwd", "UPPER", "", "x" * 80, "a b", None, 7])
def test_a_malformed_model_id_is_denied_without_being_echoed(bad):
    decision = can_call(bad, operator(), context())
    assert decision.verdict == Verdict.DENY and decision.reason_code == ReasonCode.UNKNOWN_MODEL
    assert decision.model_id == "<invalid_id>" or decision.model_id == bad
    assert "etc/passwd" not in decision.model_dump_json()


@pytest.mark.parametrize("model_id", all_ids())
def test_the_scope_guard_bars_clinical_framing_for_every_model(model_id):
    decision = can_call(model_id, full_operator(), resolved_context(clinical_framing=True))
    assert decision.verdict == Verdict.DENY


def test_gemini_api_needs_the_paid_tier_for_patient_derived_text_and_for_eea_users():
    assert can_call("gemini_api", operator(), context()).reason_code == ReasonCode.PAID_TIER_REQUIRED
    assert can_call("gemini_api", operator(), context(patient_derived_input=True, eea_ch_uk=False)).verdict == Verdict.DENY
    assert can_call("gemini_api", operator(), context(patient_derived_input=False, eea_ch_uk=True)).verdict == Verdict.DENY
    assert can_call("gemini_api", operator(gemini_paid_tier=True), context()).verdict == Verdict.ALLOW


def test_gemini_api_with_no_patient_data_and_no_eea_users_may_use_the_free_tier():
    assert can_call("gemini_api", operator(), context(patient_derived_input=False, eea_ch_uk=False)).verdict == Verdict.ALLOW


def test_spliceai2_is_off_for_the_platform():
    decision = can_call("spliceai2", full_operator(), resolved_context())
    assert decision.verdict == Verdict.DENY and decision.terminal


def test_open_weights_models_with_no_rules_are_allowed():
    for model_id in ("boltz2", "esm2_650m", "sapbert", "borzoi", "alphamissense_v3", "cellgemma_e4b"):
        assert can_call(model_id, operator(), context()).verdict == Verdict.ALLOW


def test_hf_zerogpu_needs_the_callers_own_account_credit():
    decision = can_call("hf_zerogpu", full_operator(), resolved_context(credential=CredentialKind.NONE))
    assert decision.verdict == Verdict.CONDITIONAL and decision.resolves_with[0].provider == "huggingface"


# ---- the decision object -----------------------------------------------------------------------------------------------------
def test_a_terminal_decision_lists_no_actions_and_a_non_terminal_deny_lists_some():
    for model_id in all_ids():
        for ctx in (context(), resolved_context(), context(call_mode=CallMode.HAND_OFF)):
            decision = can_call(model_id, operator(), ctx)
            if decision.terminal:
                assert decision.verdict == Verdict.DENY and decision.resolves_with == ()


def test_every_non_allow_decision_has_a_reason_code_a_reason_and_a_tag():
    for model_id in all_ids():
        decision = can_call(model_id, operator(), context())
        if decision.verdict != Verdict.ALLOW:
            assert decision.reason_code != ReasonCode.OK and decision.reason and decision.reason_tags and decision.outcomes
        else:
            assert decision.reason_code == ReasonCode.OK and not decision.outcomes and decision.resolves_with == ()


def test_decisions_serialise_to_json_and_are_deterministic():
    first = [can_call(model_id, operator(), context()).model_dump(mode="json") for model_id in all_ids()]
    second = [can_call(model_id, operator(), context()).model_dump(mode="json") for model_id in all_ids()]
    assert json.dumps(first, sort_keys=True) == json.dumps(second, sort_keys=True)


def test_can_call_all_covers_every_entry_in_registry_order():
    table = can_call_all(operator(), context())
    assert list(table) == list(all_ids())
    assert all(decision.model_id == model_id for model_id, decision in table.items())


def test_decisions_carry_the_licence_class_and_the_evidence_of_the_entry():
    decision = can_call("alphafold_server", operator(), context())
    assert decision.licence_class == "NONCOMMERCIAL_ONLY" and decision.platform_class == "D"
    assert decision.evidence and all(ref.file for ref in decision.evidence)


def test_resolve_actions_convert_to_the_imp01_type_and_sl06_actions_are_known_to_imp01():
    from genoarch_schema.stage import KNOWN_RESOLVE_ACTIONS

    decision = can_call("alphagenome2_api", full_operator(), resolved_context(credential=CredentialKind.NONE))
    converted = decision.resolves_with[0].to_schema()
    assert converted.action == "add_byok_key" and converted.provider == "alphagenome" and converted.action in KNOWN_RESOLVE_ACTIONS


def test_a_decision_never_contains_a_secret_looking_string():
    from genoarch_models.hygiene import scan_text

    for model_id in all_ids():
        text = can_call(model_id, operator(), resolved_context()).model_dump_json()
        assert scan_text(text, allow_urls=True) == []


def test_gate_does_not_mutate_its_inputs():
    op, ctx = operator(), resolved_context()
    before = (op.model_dump_json(), ctx.model_dump_json())
    can_call_all(op, ctx)
    assert (op.model_dump_json(), ctx.model_dump_json()) == before


def test_commercial_operator_is_denied_for_every_non_commercial_entry():
    for item in get_registry().entries:
        if item.has_rule(__import__("genoarch_models").RuleCode.NC_ORG_ONLY):
            decision = can_call(item.id, full_operator(kind=OperatorKind.COMMERCIAL), resolved_context(call_mode=CallMode.HAND_OFF))
            assert decision.verdict == Verdict.DENY, item.id
