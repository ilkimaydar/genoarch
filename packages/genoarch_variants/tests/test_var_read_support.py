"""SB1 sub-step 2a, the read-support rule behind `denovo_permit` (VER11-003): the 0.5 floor and the 50-call minimum are pinned at their edges.

The dedicated fingerprint tests read headers only, so no homozygous-reference call reached the rule. Here every case is a SYNTHETIC file of homozygous-reference
calls, one depth above zero or one depth of zero per call, run through the whole pipeline with the default thresholds.
"""

import pytest
from genoarch_variants import Declared, QcThresholds, run_s02
from var_helpers import AT, bundle, make_vcf, snv_row


def hom_ref_vcf(with_depth: int, without_depth: int) -> str:
    """`with_depth` homozygous-reference calls with a depth of 30, then `without_depth` with a depth of 0 (a depth of 0 is no read support)."""
    total = with_depth + without_depth
    return make_vcf([snv_row(1000 + 10 * i, "G", "A", gt="0/0", dp=30 if i < with_depth else 0) for i in range(total)])


def support_of(with_depth: int, without_depth: int, thresholds=None):
    """`(denovo_permit, ref_call_support)` of the pipeline fingerprint for such a file."""
    run = run_s02(
        hom_ref_vcf(with_depth, without_depth),
        at=AT,
        run_id="run_support",
        declared=Declared(assay="WES", build="GRCh38"),
        thresholds=thresholds,
        bundle=bundle(),
    )
    return run.report.pipeline["consequences"]["denovo_permit"], run.report.pipeline["ref_call_support"]


def test_the_defaults_are_the_sb1_values():
    th = QcThresholds()
    assert th.read_support_min == 0.5 and th.read_support_min_calls == 50


@pytest.mark.parametrize(
    "with_depth,without_depth,permit,value",
    [
        pytest.param(49, 51, "limited", 0.49, id="49-of-100-is-below-the-floor"),
        pytest.param(50, 50, "ok", 0.5, id="50-of-100-is-at-the-floor-and-passes"),
        pytest.param(51, 49, "ok", 0.51, id="51-of-100-is-above-the-floor"),
        pytest.param(0, 100, "limited", 0.0, id="no-depth-at-all-is-below-the-floor"),
    ],
)
def test_the_default_floor_of_half_the_reference_calls_decides_the_denovo_permit(with_depth, without_depth, permit, value):
    got_permit, support = support_of(with_depth, without_depth)
    assert (got_permit, support["value"], support["n_hom_ref"], support["basis"]) == (permit, value, 100, "share_with_dp_gt_0")


@pytest.mark.parametrize(
    "with_depth,without_depth,permit,value,basis",
    [
        pytest.param(49, 0, "not_assessed", None, "not_computed", id="49-calls-are-too-few"),
        pytest.param(25, 24, "not_assessed", None, "not_computed", id="49-calls-are-too-few-whatever-their-depth"),
        pytest.param(50, 0, "ok", 1.0, "share_with_dp_gt_0", id="50-calls-are-enough"),
        pytest.param(25, 25, "ok", 0.5, "share_with_dp_gt_0", id="50-calls-at-the-floor-are-enough-and-pass"),
        pytest.param(24, 26, "limited", 0.48, "share_with_dp_gt_0", id="50-calls-below-the-floor"),
    ],
)
def test_the_default_minimum_of_50_reference_calls_decides_whether_support_is_assessed(with_depth, without_depth, permit, value, basis):
    got_permit, support = support_of(with_depth, without_depth)
    assert (got_permit, support["value"], support["basis"]) == (permit, value, basis)
    assert support["n_hom_ref"] == with_depth + without_depth


def test_another_floor_changes_the_output():
    # The default is an uncalibrated pick of SB1 section 4; a caller's value reaches the rule and a floor of 0.6 turns 51 of 100 into `limited`.
    assert support_of(51, 49)[0] == "ok"
    assert support_of(51, 49, QcThresholds(read_support_min=0.6))[0] == "limited"


def test_another_minimum_of_calls_changes_the_output():
    assert support_of(40, 0)[0] == "not_assessed"
    assert support_of(40, 0, QcThresholds(read_support_min_calls=40))[0] == "ok"
