"""Property tests (hypothesis): the conformal bound, table lookup, interval ordering, order independence of genes, model round trips."""

from __future__ import annotations

import copy
import math

from genoarch_mechanism import S06Input
from genoarch_mechanism import calibration as K
from genoarch_mechanism.abstain import format_lr
from genoarch_mechanism.models import prune, to_jsonable
from hypothesis import given, settings
from hypothesis import strategies as st
from mech_helpers import load_case, run

finite = st.floats(min_value=-50, max_value=50, allow_nan=False, allow_infinity=False)


@given(st.integers(min_value=0, max_value=5000), st.floats(min_value=0.005, max_value=0.5))
def test_conformal_bound_never_exceeds_alpha(n, alpha):
    bound = K.miss_rate_bound(n, alpha)
    if bound is None:
        assert K.conformal_index(n, alpha) == -1 and K.conformal_threshold([0.0] * n, alpha) is None
    else:
        assert bound <= alpha + 1e-12 and bound > 0


@given(st.lists(finite, min_size=20, max_size=300), st.floats(min_value=0.02, max_value=0.2), st.floats(min_value=0.02, max_value=0.2))
def test_threshold_is_monotone_in_alpha(scores, a, b):
    low, high = sorted((a, b))
    t_low, t_high = K.conformal_threshold(scores, low), K.conformal_threshold(scores, high)
    if t_low is not None and t_high is not None:
        assert t_low <= t_high
    assert (t_low is None) or (t_high is not None)  # a larger alpha never loses the threshold


@given(st.lists(finite, min_size=20, max_size=200), st.randoms(use_true_random=False))
def test_threshold_ignores_the_order_of_scores(scores, rnd):
    shuffled = list(scores)
    rnd.shuffle(shuffled)
    assert K.conformal_threshold(scores, 0.05) == K.conformal_threshold(shuffled, 0.05)


@given(st.lists(finite, min_size=1, max_size=6, unique=True), st.floats(min_value=-80, max_value=80, allow_nan=False))
def test_lookup_returns_the_bin_that_contains_the_score(cuts, x):
    cuts = sorted(cuts)
    bins = []
    for i in range(len(cuts) + 1):
        lo = None if i == 0 else cuts[i - 1]
        hi = None if i == len(cuts) else cuts[i]
        bins.append({"id": f"E{i + 1}", "lo": lo, "hi": hi, "llr": float(i), "ci80": [i - 0.5, i + 0.5]})
    table = K.ModuleTable.model_validate(
        {"module": "m", "family": "expression", "unit": "gene-disease pair", "n_cal": 10, "label": "SYNTHETIC property table", "bins": bins}
    )
    chosen = table.lookup(x)
    assert (chosen.lo is None or chosen.lo <= x) and (chosen.hi is None or x < chosen.hi)


@given(st.lists(st.tuples(finite, st.floats(min_value=0.0, max_value=5.0)), min_size=1, max_size=4), st.text(min_size=1, max_size=8))
def test_combined_interval_is_ordered_and_repeatable(modules, seed):
    groups = [[(llr, (llr - w, llr + w)) for llr, w in modules]]
    first = K.combine_interval(groups + [[(0.5, (0.0, 1.0))]], seed, draws=200)
    assert first[0] <= first[1]
    assert first == K.combine_interval(groups + [[(0.5, (0.0, 1.0))]], seed, draws=200)


@settings(max_examples=25)
@given(
    st.lists(st.floats(min_value=-4, max_value=4, allow_nan=False), min_size=10, max_size=60),
    st.lists(st.floats(min_value=-4, max_value=4, allow_nan=False), min_size=10, max_size=60),
)
def test_fitted_table_is_always_valid(causal, decoys):
    table = K.fit_bin_table("m", "network", "gene-disease pair", causal, decoys, [-1.0, 0.0, 1.0], "SYNTHETIC property fit", id_prefix="N", draws=50)
    assert [b.llr for b in table.bins] == sorted(b.llr for b in table.bins)
    assert table.n_cal == len(causal) + len(decoys)
    assert K.ModuleTable.model_validate(table.model_dump(mode="json")) == table


@given(st.floats(min_value=-30, max_value=30, allow_nan=False))
def test_format_lr_is_a_positive_number_text(llr):
    text = format_lr(llr)
    assert float(text) > 0 and math.isfinite(float(text))


@settings(max_examples=15)
@given(st.permutations(["GENE_A", "GENE_B", "GENE_C"]))
def test_candidate_order_never_changes_a_gene_result(order):
    case = load_case()
    by_symbol = {c["gene"]["symbol"]: c for c in case["candidates"]}
    base = {v.gene: v.model_dump_json() for v in run(case).verdicts}
    shuffled = copy.deepcopy(case)
    shuffled["candidates"] = [copy.deepcopy(by_symbol[s]) for s in order]
    assert {v.gene: v.model_dump_json() for v in run(shuffled).verdicts} == base


@settings(max_examples=8)
@given(st.floats(min_value=0, max_value=1), st.floats(min_value=0, max_value=1))
def test_the_prior_is_passed_through_and_never_used(p, q):
    case = load_case()
    case["candidates"][0]["prior"] = p
    other = copy.deepcopy(case)
    other["candidates"][0]["prior"] = q
    assert to_jsonable(run(case)) == to_jsonable(run(other))


def test_input_round_trips_through_json():
    inp = S06Input.model_validate(load_case())
    assert S06Input.model_validate(inp.model_dump(mode="json", by_alias=True)) == inp
    assert prune(prune(to_jsonable(inp))) == prune(to_jsonable(inp))
