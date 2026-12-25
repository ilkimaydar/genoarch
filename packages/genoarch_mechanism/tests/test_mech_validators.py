"""VER13-019: one negative test for each validation rule that a `raise` replaced by `pass` left green.

The rules sit in calibration.py (bins, strata, table keys, the conformal index, the percentile, the table fit and the correlation helper), models.py (the
order of a verdict interval) and reference.py (stage labels, one object per file). Every case here is SYNTHETIC, not a real person. One rule of the review
list cannot be tested on its own: the check that a withheld implausible verdict is unassessable (models.py, VerdictOut) sits behind the licence-gate rule,
which refuses the same input first, so that line is an equivalent mutant; the combination itself is pinned in test_mech_models.py (test_verdict_rejects)."""

from __future__ import annotations

import copy
import math

import pytest
from genoarch_mechanism import CalibrationTables
from genoarch_mechanism import models as M
from genoarch_mechanism.calibration import Bin, StratumTable, conformal_index, fit_bin_table, max_residual_correlation, percentile
from genoarch_mechanism.reference import ReferenceBundle, load_json
from mech_helpers import EXAMPLES
from pydantic import ValidationError

CALIBRATION = EXAMPLES / "reference" / "calibration.synthetic.json"
REFERENCE = EXAMPLES / "reference" / "reference.synthetic.json"


@pytest.mark.parametrize(("lo", "hi"), [(2.0, 1.0), (1.0, 1.0)])
def test_a_bin_needs_lo_strictly_below_hi(lo, hi):
    Bin(id="A1", lo=0.0, hi=1.0, llr=0.0, ci80=(-1.0, 1.0))
    with pytest.raises(ValidationError, match="a bin has lo below hi"):
        Bin(id="A1", lo=lo, hi=hi, llr=0.0, ci80=(-1.0, 1.0))


@pytest.mark.parametrize("score", [math.nan, math.inf, -math.inf, True, "1.0", None])
def test_a_table_lookup_refuses_a_score_that_is_not_a_finite_number(score):
    table = CalibrationTables.model_validate(load_json(CALIBRATION)).modules["gtex"]
    assert table.lookup(50.0).id
    with pytest.raises(ValueError, match="a score is a finite number"):
        table.lookup(score)


def test_n_cal_of_a_stratum_equals_the_number_of_causal_llrs():
    assert StratumTable(name="stratum_a", n_cal=2, causal_llrs=(1.0, 2.0)).n_cal == 2
    with pytest.raises(ValidationError, match="n_cal equals the number of causal LLRs"):
        StratumTable(name="stratum_a", n_cal=3, causal_llrs=(1.0, 2.0))


def test_a_module_table_and_a_stratum_table_are_stored_under_their_own_names():
    doc = load_json(CALIBRATION)
    assert CalibrationTables.model_validate(doc)
    renamed_module = copy.deepcopy(doc)
    renamed_module["modules"]["renamed"] = renamed_module["modules"].pop("gtex")
    with pytest.raises(ValidationError, match="a module table is stored under its module name"):
        CalibrationTables.model_validate(renamed_module)
    renamed_stratum = copy.deepcopy(doc)
    first = next(iter(renamed_stratum["strata"]))
    renamed_stratum["strata"]["renamed"] = renamed_stratum["strata"].pop(first)
    with pytest.raises(ValidationError, match="a stratum table is stored under its name"):
        CalibrationTables.model_validate(renamed_stratum)


@pytest.mark.parametrize(("n", "alpha"), [(-1, 0.1), (10, 0.0), (10, 1.0), (10, -0.1), (10, 1.5)])
def test_the_conformal_index_refuses_a_negative_count_and_an_alpha_outside_the_open_unit_interval(n, alpha):
    assert (conformal_index(19, 0.05), conformal_index(0, 0.5)) == (0, -1)
    with pytest.raises(ValueError, match="alpha lies in"):
        conformal_index(n, alpha)


def test_a_percentile_of_no_values_is_refused():
    assert percentile([1.0, 3.0], 0.5) == 2.0
    with pytest.raises(ValueError, match="no values"):
        percentile([], 0.5)


@pytest.mark.parametrize("cuts", [[2.0, 1.0], [1.0, 1.0], [math.nan], [1.0, math.inf]])
def test_the_table_fit_refuses_cuts_that_are_not_finite_and_strictly_increasing(cuts):
    with pytest.raises(ValueError, match="cuts are finite and strictly increasing"):
        fit_bin_table("module_a", "expression", "SYNTHETIC unit", [1.0, 2.0], [0.5, 0.4], cuts, "SYNTHETIC label", id_prefix="T")


@pytest.mark.parametrize("columns", [{"a": [1.0, 2.0], "b": [1.0, 2.0]}, {"a": [1.0, 2.0, 3.0], "b": [1.0, 2.0]}])
def test_the_correlation_helper_needs_equal_columns_of_at_least_three(columns):
    assert max_residual_correlation({"a": [1.0, 2.0, 3.0], "b": [2.0, 4.0, 6.0]}) == pytest.approx(1.0)
    with pytest.raises(ValueError, match="same length, at least three"):
        max_residual_correlation(columns)


def test_a_verdict_interval_must_be_ordered():
    base = {"gene": "GENE_X", "verdict": "unassessable", "families": [], "abstentions": [{"code": "INCONCLUSIVE", "message": "A message that is long enough."}]}
    assert M.VerdictOut.model_validate({**base, "llr": 1.0, "llr_ci80": [0.5, 1.5]}).llr == 1.0
    with pytest.raises(ValidationError, match="the interval is ordered"):
        M.VerdictOut.model_validate({**base, "llr": 1.0, "llr_ci80": [2.0, 1.0]})


def test_every_stage_label_of_the_stage_table_is_in_the_stage_order():
    doc = load_json(REFERENCE)
    assert ReferenceBundle.model_validate(doc)
    doc["stage_table"][next(iter(doc["stage_table"]))] = "no_such_stage"
    with pytest.raises(ValidationError, match="every stage label of the stage table is in stage_order"):
        ReferenceBundle.model_validate(doc)


@pytest.mark.parametrize("text", ["[]", '"text"', "3"])
def test_a_reference_file_must_hold_one_object(tmp_path, text):
    path = tmp_path / "reference.json"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(ValueError, match="a reference file holds one object"):
        load_json(path)


@pytest.mark.parametrize(("verdict", "llr", "interval"), [("plausible", 1.0, [0.5, 1.5]), ("implausible", -1.4, [-2.3, -0.4])])
def test_a_withheld_implausible_code_on_a_decided_verdict_is_refused_by_the_licence_gate_rule(verdict, llr, interval):
    """The last rule of VerdictOut is never reached: the licence-gate rule before it already refuses a decided verdict that carries this code."""
    entry = {"gene": "GENE_X", "verdict": verdict, "llr": llr, "llr_ci80": interval, "families": []}
    abstention = [{"code": "IMPLAUSIBLE_WITHHELD", "message": "A message that is long enough."}]
    with pytest.raises(ValidationError, match="carries no abstention except a licence gate"):
        M.VerdictOut.model_validate({**entry, "abstentions": abstention})
