"""F6a: the budget binding registry and the alpha floor (SX1 checks F6A-2.xx, SX1-13)."""
import math
from fractions import Fraction

import pytest
from genoarch_runpolicy import ALPHA_PRESETS, Binding, RunPolicy, alpha_floor, check_alpha, floor_text, parse_bindings, render
from pydantic import ValidationError

from .helpers import load_example

POL = load_example("run_policies.synthetic.json")
P = {name: RunPolicy.model_validate(raw) for name, raw in POL["policies"].items()}
BIND = parse_bindings(POL["bindings"])
CAL = POL["calibration_sets"]


def chk(name, stage, stratum, free=False):
    return check_alpha(P[name], stage, BIND, CAL, stratum, free)


def test_a_non_preset_is_refused_by_default():
    result = chk("P_bad_alpha", "S01", "text|n7p|high")
    assert (not result.ok) and result.code == "POLICY_ALPHA_NOT_PRESET" and result.text == render("POLICY_ALPHA_NOT_PRESET")  # F6A-2.01


def test_with_free_alpha_on_the_floor_names_024_at_n_40():
    result = chk("P_bad_alpha", "S01", "text|n7p|high", True)
    assert result.code == "POLICY_ALPHA_FLOOR" and "0.024" in result.text and " 40 " in result.text  # F6A-2.02
    assert result.floor_exact == "1/41"


def test_the_small_group_refuses_005_and_prints_floor_0077():
    result = chk("P2", "S01", "text|n1-3|low")
    assert (not result.ok) and result.code == "POLICY_ALPHA_FLOOR" and "0.077" in result.text and " 12 " in result.text  # F6A-2.03
    assert result.resolves_with == ("choose_looser_budget",)


def test_005_is_allowed_at_n_40_and_n_140():
    assert chk("P2", "S01", "text|n7p|high").ok and chk("P2", "S01", "text|n4-6|mid").ok  # F6A-2.04


def test_ltt_grid_stage_takes_only_its_listed_values():
    assert chk("P1", "S05", "all").ok and chk("P3", "S05", "all").ok
    refused = chk("P2", "S05", "all")
    assert refused.code == "POLICY_ALPHA_UNAVAILABLE" and "S05" in refused.text  # F6A-2.05


def test_stages_without_a_calibrated_gate_say_budget_not_applicable():
    for stage in ("S09", "S11", "S14"):
        result = chk("P1", stage, None)
        assert result.ok and result.not_applicable  # F6A-2.06
    assert render("BUDGET_NA") == "budget not applicable"
    assert chk("P1", "S99", None).not_applicable  # a stage with no binding is none


def test_the_stage_default_is_always_allowed():
    assert all(chk("P_default", s, "all").ok for s in ("S01", "S05", "S09"))  # F6A-2.07


def _feasible(n, alpha):
    return math.ceil((n + 1) * (1 - Fraction(alpha))) <= n


@pytest.mark.parametrize("n", [12, 18, 19, 40, 140])
@pytest.mark.parametrize("alpha", ALPHA_PRESETS)
def test_the_quantile_exists_exactly_when_alpha_is_at_least_one_over_n_plus_one(n, alpha):
    assert _feasible(n, alpha) == (Fraction(alpha) >= Fraction(1, n + 1))  # F6A-2.08
    policy = RunPolicy.model_validate({"alpha": alpha})
    cal = {"S01": {"g": n}}
    assert check_alpha(policy, "S01", BIND, cal, "g").ok == _feasible(n, alpha)  # F6A-2.09


def test_the_boundary_is_exact_alpha_005_needs_19_cases():
    policy = RunPolicy.model_validate({"alpha": "0.05"})
    assert not check_alpha(policy, "S01", BIND, {"S01": {"g": 18}}, "g").ok
    assert check_alpha(policy, "S01", BIND, {"S01": {"g": 19}}, "g").ok
    assert min(n for n in range(1, 100) if _feasible(n, "0.05")) == 19


def test_floor_values_and_rounding_rule():
    assert alpha_floor(12) == Fraction(1, 13) and floor_text(alpha_floor(12)) == "0.077" and floor_text(alpha_floor(40)) == "0.024"
    assert float(alpha_floor(40)) > 0.024  # the printed floor is below the exact one at n=40: documented in the README
    with pytest.raises(ValueError):
        alpha_floor(-1)
    with pytest.raises(ValueError):
        alpha_floor(True)


def test_a_conformal_stage_with_no_calibration_group_is_refused_fail_closed():
    policy = RunPolicy.model_validate({"alpha": "0.10"})
    assert check_alpha(policy, "S01", BIND, CAL, "no such group").code == "POLICY_ALPHA_UNAVAILABLE"
    assert check_alpha(policy, "S01", BIND, CAL, None).code == "POLICY_ALPHA_UNAVAILABLE"
    assert check_alpha(policy, "S01", BIND, {}, "text|n7p|high").code == "POLICY_ALPHA_UNAVAILABLE"


def test_spelling_variants_compare_as_numbers_in_a_grid():
    grid = {"S05": Binding(kind="ltt_grid", supported=("0.1", "0.2"))}
    assert check_alpha(RunPolicy.model_validate({"alpha": "0.10"}), "S05", grid, {}, None).ok


@pytest.mark.parametrize(
    "raw",
    [
        {"kind": "none", "supported": ["0.1"]},
        {"kind": "conformal", "supported": ["0.1"]},
        {"kind": "conformal"},
        {"kind": "ltt_grid"},
        {"kind": "ltt_grid", "supported": []},
        {"kind": "ltt_grid", "supported": ["nope"]},
        {"kind": "mystery"},
        {"kind": "none", "extra": 1},
    ],
)
def test_bad_bindings_are_refused(raw):
    with pytest.raises(ValidationError):
        Binding.model_validate(raw)
