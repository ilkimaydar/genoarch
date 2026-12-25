"""SB6 gates of sub-steps 7d and 7e pinned at their edges, on both sides, with the nearest accepted input (rows SB6-09 and SB6-13). SYNTHETIC data only.

The spec words each edge ("at least", "under", "at most"). Edges pinned here: an assay on the as-of day, the reference-control minimum, the 30 of the
control arm, the 0.5 power gate, the 0.8 contradiction power, the 0.48 ratio cut of a non-match and the 0.95 identity gate. Where the real bounds cannot land
on an edge (they come from counts), the two interval ends are fixed, so that the engine's own arithmetic meets the edge exactly.
"""

import copy

import pytest
from genoarch_omics import AsOfRefused, load_long_read_case, load_methylation_case, load_registry, run_7d, run_7e
from genoarch_omics import methylation as methylation_module
from helpers import EXAMPLES, read_json


def registry_raw():
    return read_json(EXAMPLES / "M7D_registry.synthetic.json")


def case_raw():
    return read_json(EXAMPLES / "M7D_case.synthetic.json")


def run(calibrated, reg=None, case=None):
    registry = load_registry(copy.deepcopy(reg or registry_raw()), allow_synthetic_header=True)
    case = load_methylation_case(copy.deepcopy(case or case_raw()), allow_synthetic_header=True)
    return run_7d(registry, case, calibration_release=calibrated)


def one_signature(call="match", **counts):
    """The first example signature (validated 40 of 40, 0 of 60, at least 30 controls) with some counts replaced, and a case with only its candidate and row."""
    reg = registry_raw()
    reg["signatures"] = [dict(reg["signatures"][0], **counts)]
    case = case_raw()
    case["candidates"] = [case["candidates"][0]]
    case["rows"] = [dict(case["rows"][0], call=call)]
    return reg, case


@pytest.fixture
def fixed_bounds(monkeypatch):
    def apply(s_lo, f_hi):
        monkeypatch.setattr(methylation_module, "cp_lower", lambda k, n: s_lo)
        monkeypatch.setattr(methylation_module, "cp_upper", lambda k, n: f_hi)

    return apply


def test_an_assay_on_the_as_of_day_is_accepted_and_a_day_later_is_refused():
    case = case_raw()
    assert case["knowledge_asof"] == "2026-12-23"
    case["assay_date"] = "2026-12-23"
    assert len(run(True, case=case)) == len(case["candidates"])
    case["assay_date"] = "2026-12-24"
    with pytest.raises(AsOfRefused):
        run(True, case=case)


@pytest.mark.parametrize(("controls", "code"), [(60, None), (31, None), (30, None), (29, "REF")])
def test_reference_controls_at_the_minimum_are_enough_and_one_fewer_is_not(controls, code):
    reg, case = one_signature()
    assert reg["signatures"][0]["min_controls"] == 30
    case["rows"][0]["n_reference_controls"] = controls
    assert run(True, reg, case)[0]["code"] == code


@pytest.mark.parametrize(("sens_n", "controls_n", "calibrated"), [(30, 30, True), (31, 31, True), (29, 30, False), (30, 29, False)])
def test_a_cell_is_calibrated_from_thirty_in_each_arm(sens_n, controls_n, calibrated):
    reg, case = one_signature(sens_k=sens_n, sens_n=sens_n, fp_k=0, controls_n=controls_n)
    assert run(True, reg, case)[0]["calibrated"] is calibrated


@pytest.mark.parametrize(("s_lo", "code"), [(0.4999, "POWER"), (0.5, None)])
def test_a_non_match_is_gated_below_a_lower_bound_of_one_half_and_not_at_it(fixed_bounds, s_lo, code):
    reg, case = one_signature("no_match")
    fixed_bounds(s_lo, 0.0)
    assert run(True, reg, case)[0]["code"] == code


@pytest.mark.parametrize(
    ("s_lo", "label"),
    [(0.5199, "uninformative"), (0.52, "weakly_against"), (0.7999, "weakly_against"), (0.8, "contradicted"), (0.95, "contradicted")],
)
def test_a_non_match_label_changes_at_the_ratio_cut_and_at_the_contradiction_power(fixed_bounds, s_lo, label):
    reg, case = one_signature("no_match")
    fixed_bounds(s_lo, 0.0)  # the ratio is (1 - s_lo) / 1: 0.4801 for 0.5199 and exactly 0.48 for 0.52
    record = run(True, reg, case)[0]
    assert (record["outcome"], record["code"], record["label"]) == ("no_hit", None, label)


@pytest.mark.parametrize(("concordance", "code"), [(0.95, None), (0.9501, None), (0.9499, "ID"), (0.62, "ID")])
def test_identity_concordance_at_the_registry_minimum_passes_and_just_below_abstains(concordance, code):
    raw = read_json(EXAMPLES / "L7E_case.synthetic.json")
    assert raw["registry"]["min_identity"] == 0.95
    raw["long_read_sets"][0]["identity_concordance"] = concordance  # LR-1 passes every other gate
    records = run_7e(load_long_read_case(copy.deepcopy(raw), allow_synthetic_header=True))
    first = next(record for record in records if record["set_id"] == "LR-1")
    assert first["state"] == ("abstained" if code else "compared") and first.get("code") == code
