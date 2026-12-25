"""Property tests of the gate (hypothesis): tightening the operator profile never turns a deny into an allow, and the gate is monotone and deterministic."""
from collections import Counter

from genoarch_models import (
    CallMode,
    CredentialKind,
    EndUserContext,
    Funding,
    OperatorKind,
    OperatorProfile,
    OrgType,
    ReasonCode,
    Verdict,
    can_call,
    get_registry,
)
from genoarch_models.gate import _step_in_family
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from ._helpers import HAI_DEF_DECISION, all_ids, full_operator, resolved_context

IDS = all_ids()
# The models whose gate asks for something the user or the owner can supply are drawn more often, so that conditional verdicts are common.
GATED_IDS = [item.id for item in get_registry().entries if item.may_call.value.value in ("conditional", "UNVERIFIED")]
MODEL_IDS = st.sampled_from(list(IDS) + GATED_IDS * 3)
SETTINGS = settings(max_examples=80, deadline=None, derandomize=True, suppress_health_check=[HealthCheck.too_slow])
HEADLINE_SETTINGS = settings(max_examples=200, deadline=None, derandomize=True, suppress_health_check=[HealthCheck.too_slow])
STEPS = ["1", "4", "10", "12", "12a", "12b", "13", "15"]
KIND_RANK = {OperatorKind.NON_COMMERCIAL_INDIVIDUAL: 0, OperatorKind.NON_COMMERCIAL_ORG: 0, OperatorKind.COMMERCIAL: 1}


@st.composite
def operators(draw):
    return OperatorProfile(
        kind=draw(st.sampled_from(list(OperatorKind))),
        billing_enabled=draw(st.booleans()),
        gates_accepted=frozenset(draw(st.sets(st.sampled_from(IDS)))),
        terms_reviewed=frozenset(draw(st.sets(st.sampled_from(IDS)))),
        decisions=frozenset(draw(st.sets(st.sampled_from([HAI_DEF_DECISION, "other_decision"])))),
        gemini_paid_tier=draw(st.booleans()),
    )


@st.composite
def tightened(draw, profile):
    """A profile that is the same as `profile` or stricter in every respect the gate reads."""
    kind = profile.kind
    if draw(st.booleans()):
        kind = OperatorKind.COMMERCIAL
    return OperatorProfile(
        kind=kind,
        billing_enabled=profile.billing_enabled or draw(st.booleans()),
        gates_accepted=frozenset(item for item in sorted(profile.gates_accepted) if draw(st.booleans())),
        terms_reviewed=frozenset(item for item in sorted(profile.terms_reviewed) if draw(st.booleans())),
        decisions=frozenset(item for item in sorted(profile.decisions) if draw(st.booleans())),
        gemini_paid_tier=profile.gemini_paid_tier and draw(st.booleans()),
    )


@st.composite
def rich_operators(draw):
    """Operators whose owner has done most of what the gates ask, so that conditional verdicts and allows are common."""
    keep = st.sampled_from([True] * 9 + [False])
    return OperatorProfile(
        kind=draw(st.sampled_from([OperatorKind.NON_COMMERCIAL_ORG] * 4 + [OperatorKind.NON_COMMERCIAL_INDIVIDUAL, OperatorKind.COMMERCIAL])),
        billing_enabled=draw(st.sampled_from([False] * 9 + [True])),
        gates_accepted=frozenset(item for item in IDS if draw(keep)),
        terms_reviewed=frozenset(item for item in IDS if draw(keep)),
        decisions=frozenset(item for item in (HAI_DEF_DECISION,) if draw(keep)),
        gemini_paid_tier=draw(keep),
    )


@st.composite
def contexts(draw):
    return EndUserContext(
        call_mode=draw(st.sampled_from(list(CallMode))),
        org_type_attested=draw(st.sampled_from(list(OrgType))),
        funding=draw(st.sampled_from(list(Funding))),
        credential=draw(st.sampled_from(list(CredentialKind))),
        accepted_terms=frozenset(draw(st.sets(st.sampled_from(["hai_def_flow_down", "other_terms"])))),
        patient_derived_input=draw(st.sampled_from([True, False, None])),
        clinical_framing=draw(st.booleans()),
        train_ml_on_output=draw(st.booleans()),
        cache_output=draw(st.booleans()),
        downstream_steps=tuple(draw(st.lists(st.sampled_from(STEPS), max_size=3))),
        eea_ch_uk=draw(st.sampled_from([True, False, None])),
    )


@st.composite
def rich_contexts(draw):
    """Contexts in which the user mostly did what the gates ask of them; the use flags are rarely set."""
    rare = st.sampled_from([False] * 12 + [True])
    return EndUserContext(
        call_mode=draw(st.sampled_from([CallMode.PLATFORM_CALL] * 5 + [CallMode.HAND_OFF, CallMode.OWNER_OWN_USE])),
        org_type_attested=draw(st.sampled_from([OrgType.ACADEMIC] * 3 + [OrgType.NONPROFIT, OrgType.GOVERNMENT, OrgType.NONE, OrgType.COMMERCIAL])),
        funding=draw(st.sampled_from([Funding.FREE] * 5 + [Funding.PROMO, Funding.PURCHASED])),
        credential=draw(st.sampled_from([CredentialKind.SESSION_USER_KEY] * 4 + [CredentialKind.NONE, CredentialKind.PLATFORM_HELD])),
        accepted_terms=frozenset(draw(st.sampled_from([("hai_def_flow_down",)] * 4 + [()]))),
        patient_derived_input=draw(st.sampled_from([False] * 4 + [True, None])),
        clinical_framing=draw(rare),
        train_ml_on_output=draw(rare),
        cache_output=draw(rare),
        downstream_steps=tuple(draw(st.lists(st.sampled_from(STEPS), max_size=2))) if draw(rare) else (),
        eea_ch_uk=draw(st.sampled_from([False] * 4 + [True, None])),
    )


@st.composite
def near_resolved_operators(draw):
    """The owner has done everything, except possibly one thing."""
    base = full_operator()
    gap = draw(st.sampled_from(["none", "none", "gate", "review", "decision", "tier"]))
    victim = draw(st.sampled_from(IDS))
    return base.model_copy(
        update={
            "gates_accepted": base.gates_accepted - ({victim} if gap == "gate" else set()),
            "terms_reviewed": base.terms_reviewed - ({victim} if gap == "review" else set()),
            "decisions": base.decisions - ({HAI_DEF_DECISION} if gap == "decision" else set()),
            "gemini_paid_tier": gap != "tier",
        }
    )


@st.composite
def near_resolved_contexts(draw):
    """The user has done everything, except possibly one thing the user can do (own key, attestation, passed-on terms)."""
    gap = draw(st.sampled_from(["none", "key", "org", "terms", "platform_key"]))
    ctx = resolved_context(call_mode=draw(st.sampled_from([CallMode.PLATFORM_CALL] * 4 + [CallMode.HAND_OFF])))
    update = {
        "key": {"credential": CredentialKind.NONE},
        "org": {"org_type_attested": OrgType.NONE},
        "terms": {"accepted_terms": frozenset()},
        "platform_key": {"credential": CredentialKind.PLATFORM_HELD},
    }.get(gap, {})
    return ctx.model_copy(update=update)


# Operator and context are drawn together, so that a well-prepared owner meets a well-prepared user as often as a careless one meets a careless one.
CASES = st.one_of(
    st.tuples(operators(), contexts()),
    st.tuples(rich_operators(), rich_contexts()),
    st.tuples(near_resolved_operators(), near_resolved_contexts()),
)


def test_tightening_the_operator_profile_never_turns_a_deny_into_an_allow():
    """The property of the brief. It also counts what it saw, so a generator that never reached a deny would fail here instead of passing vacuously."""
    seen = Counter()

    @HEADLINE_SETTINGS
    @given(MODEL_IDS, CASES, st.data())
    def check(model_id, case, data):
        profile, ctx = case
        tight = data.draw(tightened(profile))
        assert tight.at_least_as_tight_as(profile)
        before, after = can_call(model_id, profile, ctx), can_call(model_id, tight, ctx)
        seen["before_" + before.verdict.value] += 1
        if after.verdict != before.verdict:
            seen["changed"] += 1
        if before.verdict == Verdict.DENY:
            assert after.verdict != Verdict.ALLOW
            assert after.verdict == Verdict.DENY

    check()
    assert seen["before_deny"] >= 20 and seen["before_allow"] >= 5 and seen["before_conditional"] >= 5 and seen["before_needs_human"] >= 5
    assert seen["changed"] >= 5, dict(seen)


@SETTINGS
@given(MODEL_IDS, CASES, st.data())
def test_tightening_the_operator_profile_never_lowers_restrictiveness(model_id, case, data):
    profile, ctx = case
    tight = data.draw(tightened(profile))
    assert can_call(model_id, tight, ctx).restrictiveness >= can_call(model_id, profile, ctx).restrictiveness


@SETTINGS
@given(MODEL_IDS, CASES, st.data())
def test_a_conditional_or_needs_human_verdict_never_becomes_an_allow_under_a_stricter_profile(model_id, case, data):
    profile, ctx = case
    tight = data.draw(tightened(profile))
    before = can_call(model_id, profile, ctx)
    if before.verdict != Verdict.ALLOW:
        assert can_call(model_id, tight, ctx).verdict != Verdict.ALLOW


@SETTINGS
@given(operators(), st.data())
def test_the_tightening_order_is_reflexive_and_the_strategy_only_tightens(profile, data):
    assert profile.at_least_as_tight_as(profile)
    tight = data.draw(tightened(profile))
    assert tight.at_least_as_tight_as(profile)
    assert KIND_RANK[tight.kind] >= KIND_RANK[profile.kind]


@SETTINGS
@given(MODEL_IDS, CASES)
def test_the_verdict_is_the_most_restrictive_outcome_of_the_rules(model_id, case):
    profile, ctx = case
    decision = can_call(model_id, profile, ctx)
    expected = max((item.verdict.rank for item in decision.outcomes), default=0)
    assert decision.restrictiveness == expected


@SETTINGS
@given(MODEL_IDS, CASES)
def test_the_gate_is_deterministic(model_id, case):
    profile, ctx = case
    assert can_call(model_id, profile, ctx).model_dump_json() == can_call(model_id, profile, ctx).model_dump_json()


@SETTINGS
@given(MODEL_IDS, CASES)
def test_decision_invariants(model_id, case):
    profile, ctx = case
    decision = can_call(model_id, profile, ctx)
    if decision.verdict == Verdict.ALLOW:
        assert decision.reason_code == ReasonCode.OK and decision.resolves_with == () and not decision.terminal
    else:
        assert decision.reason_code != ReasonCode.OK and decision.reason
    if decision.terminal:
        assert decision.verdict == Verdict.DENY and decision.resolves_with == ()


@SETTINGS
@given(MODEL_IDS, CASES)
def test_clinical_framing_is_denied_for_every_model_under_every_profile(model_id, case):
    profile, ctx = case
    assert can_call(model_id, profile, ctx.model_copy(update={"clinical_framing": True})).verdict == Verdict.DENY


@SETTINGS
@given(MODEL_IDS, CASES, st.sampled_from(["clinical_framing", "cache_output", "train_ml_on_output"]))
def test_tightening_the_use_never_lowers_restrictiveness(model_id, case, flag):
    profile, ctx = case
    tighter = ctx.model_copy(update={flag: True})
    assert can_call(model_id, profile, tighter).restrictiveness >= can_call(model_id, profile, ctx).restrictiveness


@SETTINGS
@given(MODEL_IDS, CASES)
def test_more_downstream_steps_and_purchased_funding_never_lower_restrictiveness(model_id, case):
    profile, ctx = case
    tighter = ctx.model_copy(update={"downstream_steps": ctx.downstream_steps + ("12",), "funding": Funding.PURCHASED})
    assert can_call(model_id, profile, tighter).restrictiveness >= can_call(model_id, profile, ctx).restrictiveness


@SETTINGS
@given(MODEL_IDS, CASES, st.sampled_from(["patient_derived_input", "eea_ch_uk"]))
def test_declaring_a_use_unknown_or_unsafe_never_lowers_restrictiveness(model_id, case, field):
    profile, ctx = case
    safe = ctx.model_copy(update={field: False})
    for worse in (None, True):
        assert can_call(model_id, profile, safe.model_copy(update={field: worse})).restrictiveness >= can_call(model_id, profile, safe).restrictiveness


@SETTINGS
@given(st.text(max_size=60), operators(), contexts())
def test_an_unknown_model_id_is_denied_and_never_raises(text, profile, ctx):
    if text in IDS:
        return
    decision = can_call(text, profile, ctx)
    assert decision.verdict == Verdict.DENY and decision.reason_code == ReasonCode.UNKNOWN_MODEL and decision.terminal


@SETTINGS
@given(st.text(alphabet="0123456789abz", max_size=5), st.lists(st.sampled_from(["12", "1", "4b", "10d"]), max_size=3))
def test_the_step_family_match_is_exact_apart_from_one_trailing_letter(step, families):
    hit = _step_in_family(step, families)
    if hit:
        assert any(step == family or (step.startswith(family) and len(step) == len(family) + 1 and step[-1].isalpha()) for family in families)
