"""Calibration tables, the conformal rule against the specification's demonstration numbers, Monte Carlo intervals, the table builder."""

from __future__ import annotations

import json
import math

import pytest
from genoarch_mechanism import calibration as K
from genoarch_mechanism.reference import load_json
from mech_helpers import EXAMPLES, FIXTURE_DIR
from pydantic import ValidationError


def table_dict(**kw):
    base = {
        "module": "m",
        "family": "expression",
        "unit": "gene-disease pair",
        "n_cal": 100,
        "label": "SYNTHETIC table for tests",
        "bins": [
            {"id": "E1", "lo": None, "hi": 1.0, "llr": -1.0, "ci80": [-1.5, -0.5]},
            {"id": "E2", "lo": 1.0, "hi": 5.0, "llr": 0.0, "ci80": [-0.5, 0.5]},
            {"id": "E3", "lo": 5.0, "hi": None, "llr": 1.0, "ci80": [0.5, 1.5]},
        ],
    }
    base.update(kw)
    return base


def test_shipped_tables_validate_and_are_synthetic():
    tables = K.CalibrationTables.model_validate(load_json(EXAMPLES / "reference" / "calibration.synthetic.json"))
    assert tables.modules
    for table in tables.modules.values():
        assert table.label.startswith("SYNTHETIC")
    assert tables.needs_stack() is False


def test_table_lookup_is_half_open():
    t = K.ModuleTable.model_validate(table_dict())
    assert t.lookup(0.99).id == "E1"
    assert t.lookup(1.0).id == "E2"
    assert t.lookup(5.0).id == "E3"
    assert t.lookup(-1e9).id == "E1" and t.lookup(1e9).id == "E3"


@pytest.mark.parametrize(
    "mutate",
    [
        lambda d: d["bins"].pop(),  # last bin must reach plus infinity
        lambda d: d["bins"][0].update(lo=0.0),
        lambda d: d["bins"][1].update(lo=1.5),  # gap
        lambda d: d["bins"][1].update(lo=0.5),  # overlap
        lambda d: d["bins"][2].update(llr=-2.0, ci80=[-2.5, -1.5]),  # not isotonic
        lambda d: d["bins"][1].update(id="E1"),  # duplicate id
        lambda d: d["bins"][1].update(ci80=[0.5, 0.6]),  # llr outside its interval
        lambda d: d["bins"][1].update(hi=0.5),  # lo above hi
        lambda d: d.update(bins=[]),
        lambda d: d.update(family="structure"),
        lambda d: d.update(label="short"),
    ],
)
def test_table_rejects(mutate):
    data = table_dict()
    mutate(data)
    with pytest.raises(ValidationError):
        K.ModuleTable.model_validate(data)


# ---------------------------------------------------------------------------------------------------------------- conformal


@pytest.mark.parametrize(("n", "kmax"), [(0, -1), (18, -1), (19, 0), (39, 1), (50, 1), (100, 4), (400, 19)])
def test_conformal_index(n, kmax):
    assert K.conformal_index(n, 0.05) == kmax


def test_conformal_threshold_is_the_demonstration_rule():
    scores = [float(i) for i in range(1, 101)]
    assert K.conformal_threshold(scores, 0.05) == pytest.approx(5.0 - 1e-9)  # kmax 4: the fifth smallest minus 1e-9
    assert K.conformal_threshold(scores[:18], 0.05) is None
    assert K.conformal_threshold(list(reversed(scores)), 0.05) == K.conformal_threshold(scores, 0.05)  # order free


def test_miss_rate_bound_never_exceeds_alpha():
    for n in range(19, 700, 7):
        bound = K.miss_rate_bound(n, 0.05)
        assert bound is not None and bound <= 0.05
    assert K.miss_rate_bound(10, 0.05) is None


def test_miss_rate_bound_matches_the_specification_demo():
    """S06_examples/family_calibration_demo.out.json, one family, mean test miss by n; the exact bound is within 0.003 of each simulated mean."""
    demo = json.loads((FIXTURE_DIR / "family_calibration_demo.out.json").read_text(encoding="utf-8"))
    rows = [r for r in demo["B_conformal_implausible_verdict"]["rows"] if r["d"] == "one_family"]
    assert [r["n_cal_causal"] for r in rows] == [19, 50, 100, 400]
    for row in rows:
        assert abs(K.miss_rate_bound(row["n_cal_causal"], 0.05) - row["mean_test_miss"]) < 0.003


def test_simulated_miss_rate_stays_within_alpha():
    import random

    rng = random.Random("imp28-conformal")
    n, trials, miss = 100, 4000, 0
    for _ in range(trials):
        cal = [rng.gauss(1.0, 1.0) for _ in range(n)]
        threshold = K.conformal_threshold(cal, 0.05)
        if rng.gauss(1.0, 1.0) < threshold:
            miss += 1
    assert miss / trials < 0.05 + 3 * math.sqrt(0.05 * 0.95 / trials)


# ------------------------------------------------------------------------------------------------------------ Monte Carlo


def test_combine_interval_is_deterministic_and_ordered():
    fams = [[(1.0, (0.2, 1.8))], [(0.5, (-0.3, 1.3)), (0.7, (0.1, 1.3))]]
    a = K.combine_interval(fams, "seed-a", draws=500)
    assert a == K.combine_interval(fams, "seed-a", draws=500)
    assert a != K.combine_interval(fams, "seed-b", draws=500)
    assert a[0] < a[1]
    assert a[0] < 1.0 + 0.6 < a[1]


def test_combine_interval_single_module_returns_its_interval():
    assert K.combine_interval([[(1.0, (0.2, 1.8))]], "s") == (0.2, 1.8)


def test_combine_interval_rejects_empty():
    with pytest.raises(ValueError):
        K.combine_interval([], "s")
    with pytest.raises(ValueError):
        K.combine_interval([[]], "s")


def test_sd_and_percentile():
    assert K.sd_of((-1.2815515655446004, 1.2815515655446004)) == pytest.approx(1.0)
    assert K.sd_of((2.0, 1.0)) == 0.0
    assert K.percentile([1.0, 2.0, 3.0, 4.0, 5.0], 0.5) == 3.0
    assert K.percentile([1.0, 2.0], 0.0) == 1.0 and K.percentile([1.0, 2.0], 1.0) == 2.0


# ------------------------------------------------------------------------------------------------------------- the builder


def fit(seed="t", draws=300):
    import random

    rng = random.Random("fit-data")
    causal = [rng.gauss(1.0, 1.0) for _ in range(120)]
    decoys = [rng.gauss(0.0, 1.0) for _ in range(2280)]
    return K.fit_bin_table(
        "m", "expression", "gene-disease pair", causal, decoys, [-0.5, 0.5, 1.5], "SYNTHETIC fit for tests", id_prefix="E", seed=seed, draws=draws
    )


def test_fit_bin_table_gives_a_valid_isotonic_table():
    table = fit()
    assert len(table.bins) <= 4
    llrs = [b.llr for b in table.bins]
    assert llrs == sorted(llrs)
    assert llrs[-1] > 0 > llrs[0]
    assert table.n_cal == 120 + 2280
    assert K.ModuleTable.model_validate(table.model_dump(mode="json")) == table


def test_fit_bin_table_is_deterministic_per_seed():
    assert fit("a") == fit("a")
    assert fit("a") != fit("b")


def test_fit_pools_non_monotone_bins():
    # The middle bin has a worse ratio than the first, so pool-adjacent-violators merges them.
    causal = [-1.0] * 30 + [0.0] * 10 + [2.0] * 60
    decoys = [-1.0] * 100 + [0.0] * 100 + [2.0] * 100
    table = K.fit_bin_table("m", "network", "gene-disease pair", causal, decoys, [-0.5, 1.0], "SYNTHETIC pooled", id_prefix="N", draws=200)
    llrs = [b.llr for b in table.bins]
    assert llrs == sorted(llrs) and len(table.bins) == 2


@pytest.mark.parametrize("args", [([], [1.0], [0.0]), ([1.0], [], [0.0]), ([1.0], [0.0], [1.0, 1.0]), ([1.0], [0.0], [float("inf")])])
def test_fit_bin_table_rejects(args):
    causal, decoys, cuts = args
    with pytest.raises(ValueError):
        K.fit_bin_table("m", "expression", "gene-disease pair", causal, decoys, cuts, "SYNTHETIC bad", id_prefix="E")


def test_residual_correlation_and_stack_flag():
    same = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0]
    assert K.max_residual_correlation({"a": same, "b": [x * 2 + 1 for x in same]}) == pytest.approx(1.0)
    flat = K.max_residual_correlation({"a": same, "b": [1.0, -1.0, 1.0, -1.0, 1.0, -1.0]})
    assert abs(flat) < 0.6
