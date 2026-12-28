"""R15 pin for the gate: the order in which equally restrictive rule outcomes are reported (PIN15-models-014).

Every context here is a plain declaration built in the test (SYNTHETIC, not a real person); the registry entries are the shipped ones. No network, no
model, no key and no machine path is needed. The scenario tests compare the order of the rules they name and nothing else (VER29E-004): the licence and
operator data of an entry belong to the owner, so a rule that a registry change adds to or drops from an entry beside the named ones must not fail them.
"""
from genoarch_models import CredentialKind, EndUserContext, OperatorKind, OperatorProfile, OrgType, ReasonCode, Verdict, can_call, get_registry
from genoarch_models.gate import RULE_PRIORITY, _combine, _outcome
from genoarch_models.vocab import RuleCode

EXPECTED_ORDER = (
    "blocked_as_backend",
    "hand_off_only",
    "nc_org_only",
    "hai_def_flow_down",
    "no_clinical",
    "no_ml_training_on_output",
    "no_cache_output",
    "no_docking_feed",
    "paid_tier_required",
    "byok_required",
    "per_user_terms",
    "gate_owner_accept",
    "terms_review",
    "baseline",
)
OPERATOR = OperatorProfile(kind=OperatorKind.NON_COMMERCIAL_ORG)


def declared(**fields):
    """A context that declares no patient-derived input and no EEA, Switzerland or UK users, so only the named fields add outcomes."""
    return EndUserContext(**dict({"patient_derived_input": False, "eea_ch_uk": False}, **fields))


def outcome_rules(model_id, context):
    decision = can_call(model_id, OPERATOR, context)
    return decision, [(item.rule, item.verdict.value) for item in decision.outcomes]


def named_in_reported_order(rules, expected):
    """The (rule, verdict) pairs of `rules` whose rule `expected` names, in the order the gate reported them: the subsequence a test claims. A rule
    outside `expected` is left out, so another rule on the entry does not matter; a named rule that is missing, repeated or out of place does."""
    named = {rule for rule, _ in expected}
    return [pair for pair in rules if pair[0] in named]


def test_the_report_order_is_the_listed_priority_and_covers_every_rule_code():
    """RULE_PRIORITY (gate.py) lists the rules in the order the gate reports equally restrictive outcomes: earlier means its reason code is reported
    first. The source comment states only that order and that the passed-on terms of the health-model licence come before the general scope guard;
    nothing states the rest of the order. This is a value pin with no seam: a change is an owner decision, not a bug."""
    assert RULE_PRIORITY == EXPECTED_ORDER
    assert set(RULE_PRIORITY) == {code.value for code in RuleCode} | {"baseline"}


def test_equally_restrictive_outcomes_are_reported_in_priority_order_whatever_order_they_arrive_in():
    """The combiner sorts by verdict first and then by RULE_PRIORITY: all fourteen outcomes below are denials, handed over in reverse priority order,
    and the reason tags come out in priority order. The outcomes are invented for the test; the entry is a shipped one that only supplies evidence."""
    entry = get_registry().get("alphafold_server")
    outcomes = [_outcome(rule, Verdict.DENY, ReasonCode.LICENCE_FORBIDS, f"{rule}:synthetic", "SYNTHETIC outcome") for rule in reversed(EXPECTED_ORDER)]
    decision = _combine("alphafold_server", entry, EndUserContext(), outcomes)
    assert list(decision.reason_tags) == [f"{rule}:synthetic" for rule in EXPECTED_ORDER]


def test_a_hand_off_only_model_reports_the_hand_off_before_the_user_organisation_and_the_baseline():
    """Real entry, public seam: AlphaFold Server called by a platform on behalf of a user who attests a commercial organisation. The hand-off rule,
    the non-commercial rule and the baseline all deny; the hand-off reason comes first because the hand-off is the only way out. The registry
    says so for this entry; the order between the three is pinned as it stands."""
    decision, rules = outcome_rules("alphafold_server", declared(org_type_attested=OrgType.COMMERCIAL))
    expected = [("hand_off_only", "deny"), ("nc_org_only", "deny"), ("baseline", "deny")]
    assert named_in_reported_order(rules, expected) == expected
    assert decision.reason_code == ReasonCode.HAND_OFF_ONLY


def test_a_keyed_api_reports_the_user_organisation_before_the_use_rules_and_the_key_rule():
    """Real entry, public seam: the AlphaGenome 2 API with a commercial user, a scope-guard flag, a training flag and a platform-held key. The
    non-commercial rule, the two use rules and the key rule all deny; a person-must-read outcome ranks below them. The order is pinned as it stands."""
    decision, rules = outcome_rules(
        "alphagenome2_api",
        declared(org_type_attested=OrgType.COMMERCIAL, clinical_framing=True, train_ml_on_output=True, credential=CredentialKind.PLATFORM_HELD),
    )
    expected = [
        ("nc_org_only", "deny"),
        ("no_clinical", "deny"),
        ("no_ml_training_on_output", "deny"),
        ("byok_required", "deny"),
        ("terms_review", "needs_human"),
    ]
    assert named_in_reported_order(rules, expected) == expected
    assert decision.reason_code == ReasonCode.LICENCE_FORBIDS


def test_the_scope_guard_comes_before_the_paid_tier_rule():
    """Real entry, public seam: the Gemini API with the scope-guard flag and patient-derived input on the free tier. Both rules deny; the scope guard
    is reported first. The order is pinned as it stands."""
    decision, rules = outcome_rules("gemini_api", declared(clinical_framing=True, patient_derived_input=True))
    expected = [("no_clinical", "deny"), ("paid_tier_required", "deny")]
    assert named_in_reported_order(rules, expected) == expected
    assert decision.reason_code == ReasonCode.CLINICAL_FRAMING_BARRED


def test_the_owner_gate_comes_before_the_terms_review_and_both_before_a_conditional():
    """Real entry, public seam: open weights behind an owner gate with nothing recorded by the owner. Two person-must-act outcomes tie on verdict; the
    gate is reported before the terms review; the attestation request, which a user can fix, ranks below both. The order is pinned as it stands."""
    decision, rules = outcome_rules("alphagenome2_weights", declared())
    expected = [("gate_owner_accept", "needs_human"), ("terms_review", "needs_human"), ("nc_org_only", "conditional")]
    assert named_in_reported_order(rules, expected) == expected
    assert decision.reason_code == ReasonCode.GATE_NOT_ACCEPTED


def test_the_passed_on_terms_rule_comes_before_the_general_scope_guard():
    """Real entry, public seam: the health model whose licence passes terms on to the end user, with the scope-guard flag. The source comment in
    gate.py states this order: the specific reason (the medical-device framing) is reported before the general scope guard."""
    decision, rules = outcome_rules("medgemma2", declared(clinical_framing=True))
    assert rules[:2] == [("hai_def_flow_down", "deny"), ("no_clinical", "deny")]
    assert decision.reason_code == ReasonCode.MEDICAL_DEVICE_FRAMING_BARRED


def test_a_backend_bar_comes_before_the_scope_guard_and_the_baseline():
    """Real entry, public seam: weights barred as a backend for other people, with the scope-guard flag. The three denials come in the order of the
    list, the backend bar first. The order is pinned as it stands."""
    decision, rules = outcome_rules("alphafold3_weights", declared(clinical_framing=True))
    assert rules[:3] == [("blocked_as_backend", "deny"), ("no_clinical", "deny"), ("baseline", "deny")]
    assert decision.reason_code == ReasonCode.LICENCE_FORBIDS
