"""VER21-009: pin the edges of the A2 acceptance test (S05 section 8) and of the MaveDB score thresholds, each on both sides.

Before these tests a pooled risk of twice the bound, or a score exactly on a threshold, could change the verdict with the whole suite green: the existing test
used a risk of 0.3 and a share of 0.5, far from the edge. The edge values below are taken from the plan or the calibration object, so a pin follows a setting
that the owner changes (register row OWN05-169) and fails only when the comparison itself changes."""

import pytest
from genoarch_reconcile_ext import defaults, gateplan, mavedb

RISK_REASON = "pooled realised risk is above the plan's bound"
SHARE_REASON = "too many resplits have risk above alpha"
PLAN = gateplan.default_plan()
RISK_MAX = PLAN.abstention.a2_pooled_risk_max
SHARE_MAX = PLAN.abstention.a2_exceed_share_max


def resplit(pooled_risk: float, exceed_share: float) -> gateplan.ResplitResult:
    return gateplan.ResplitResult(
        alpha=0.1,
        n_resplits=10,
        method="binomial",
        n_without_threshold=0,
        n_answering=10,
        n_exceeding=0,
        exceed_share=exceed_share,
        pooled_answered=100,
        pooled_wrong=5,
        pooled_risk=pooled_risk,
        coverage=0.5,
        seed=1,
        default_assumed=[],
    )


def test_the_spec_numbers_of_the_a2_bounds_are_the_plan_numbers():
    """S05 section 8 as listed in the S05-T8 row (DEFAULT_ASSUMED): 0.12 for the pooled risk, 0.10 for the share of resplits above alpha."""
    assert (defaults.DEFAULT_SETTINGS.a2_pooled_risk_max, defaults.DEFAULT_SETTINGS.a2_exceed_share_max) == (0.12, 0.10)
    assert (RISK_MAX, SHARE_MAX) == (0.12, 0.10)


@pytest.mark.parametrize(
    ("pooled_risk", "passes"),
    [
        (RISK_MAX - 0.001, True),
        (RISK_MAX, True),  # the bound itself still passes: the comparison is strict
        (RISK_MAX + 0.001, False),
        (1.5 * RISK_MAX, False),  # between the bound and twice it
        (2 * RISK_MAX + 0.001, False),
    ],
)
def test_pooled_risk_passes_up_to_the_bound_and_fails_above_it(pooled_risk, passes):
    decision = gateplan.a2_decision(resplit(pooled_risk, 0.0), PLAN, "SIGNED")
    assert (RISK_REASON not in decision.reasons) is passes
    assert decision.ship == ("gate" if passes else "fail_closed")


@pytest.mark.parametrize(
    ("exceed_share", "passes"),
    [
        (SHARE_MAX - 0.001, True),
        (SHARE_MAX, True),  # the limit itself still passes
        (SHARE_MAX + 0.001, False),
        (1.5 * SHARE_MAX, False),  # between the limit and twice it
        (2 * SHARE_MAX + 0.001, False),
    ],
)
def test_exceed_share_passes_up_to_the_limit_and_fails_above_it(exceed_share, passes):
    decision = gateplan.a2_decision(resplit(0.0, exceed_share), PLAN, "SIGNED")
    assert (SHARE_REASON not in decision.reasons) is passes
    assert decision.ship == ("gate" if passes else "fail_closed")


def test_the_two_bounds_are_not_swapped_in_the_decision():
    """A risk between the two bounds trips only the risk reason and a share between them only the share reason (0.12 and 0.10 differ)."""
    between = (RISK_MAX + SHARE_MAX) / 2
    assert gateplan.a2_decision(resplit(between, 0.0), PLAN, "SIGNED").ship == "gate"
    assert gateplan.a2_decision(resplit(0.0, between), PLAN, "SIGNED").reasons == [SHARE_REASON]


CAL = mavedb.Calibration(provenance="SYNTHETIC thresholds", abnormal_at_or_below=0.2, normal_at_or_above=0.8)


@pytest.mark.parametrize(
    ("score", "expected"),
    [
        (0.2 - 1e-9, "abnormal"),
        (0.2, "abnormal"),  # a score on the abnormal threshold is abnormal: the comparison is closed
        (0.2 + 1e-9, "indeterminate"),
        (0.8 - 1e-9, "indeterminate"),
        (0.8, "normal"),  # a score on the normal threshold is normal
        (0.8 + 1e-9, "normal"),
    ],
)
def test_a_score_on_a_threshold_takes_the_class_of_that_threshold(score, expected):
    assert mavedb.classify(score, CAL) == expected
