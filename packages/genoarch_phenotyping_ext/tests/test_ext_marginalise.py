"""S01-12: Monte-Carlo marginalisation over uncertain terms, on a stub ranker (exact checks) and on the mini engine."""
import math
import random

import pytest
from ext_helpers import INTELLECT, MYOPIA, SEIZURE, stub_ranking
from genoarch_phenotyping_ext import EngineRanker, draw_seed, marginalise
from genoarch_phenotyping_ext import constants as C

WEIGHTS = {SEIZURE: {"D1": 6.0, "D2": 2.0, "D3": 2.0}, INTELLECT: {"D1": 1.0, "D2": 6.0, "D3": 3.0}, MYOPIA: {"D1": 1.0, "D2": 1.0, "D3": 8.0}}
GENES = {"D1": ("G1",), "D2": ("G2", "G3"), "D3": ()}


class CountingRanker:
    """Posteriors from the sum of per-term weights; counts its calls. SYNTHETIC."""

    def __init__(self):
        self.calls = []

    def __call__(self, present, absent):
        self.calls.append((tuple(present), tuple(absent)))
        score = {d: 0.1 + sum(WEIGHTS[t][d] for t in present) for d in ("D1", "D2", "D3")}
        return stub_ranking(score, GENES)


def replay(present, conf, n, seed, rank):
    """The draw loop written out again, for an exact comparison."""
    rng = random.Random(seed)
    total, tops, used = {}, [], 0
    for _ in range(n):
        kept = [t for t in sorted(present) if conf.get(t, 1.0) >= 1.0 or rng.random() < conf[t]]
        if not kept:
            continue
        used += 1
        ranking = rank(kept, [])
        tops.append(ranking.diseases[0].id)
        for d in ranking.diseases:
            total[d.id] = total.get(d.id, 0.0) + d.posterior
    return {d: v / used for d, v in total.items()}, tops, used


def test_without_uncertain_terms_the_ranker_runs_once_and_stability_is_one():
    rank = CountingRanker()
    result = marginalise([SEIZURE, INTELLECT], [], {SEIZURE: 1.0}, {}, rank, seed=1)
    assert len(rank.calls) == 1 and result.rank_stability == 1.0 and result.n_uncertain_terms == 0 and result.n_draws_requested == 0
    assert result.ranking == rank([SEIZURE, INTELLECT], [])


def test_the_average_equals_the_average_of_the_draws():
    conf = {SEIZURE: 0.9, INTELLECT: 0.6, MYOPIA: 0.3}
    present = [SEIZURE, INTELLECT, MYOPIA]
    result = marginalise(present, [], conf, {}, CountingRanker(), seed=7, n_draws=40)
    expected, tops, used = replay(present, conf, 40, 7, CountingRanker())
    assert result.n_draws_used == used and result.n_draws_requested == 40
    for row in result.ranking.diseases:
        assert row.posterior == pytest.approx(expected[row.id], abs=1e-12)
    top = max(expected, key=expected.get)
    assert result.ranking.diseases[0].id == top
    assert result.rank_stability == pytest.approx(sum(1 for t in tops if t == top) / used)


def test_identical_draws_are_ranked_once():
    rank = CountingRanker()
    result = marginalise([SEIZURE, INTELLECT], [], {SEIZURE: 0.9, INTELLECT: 0.9}, {}, rank, seed=3, n_draws=200)
    assert len(rank.calls) <= 4 and len(set(rank.calls)) == len(rank.calls)
    assert result.n_draws_used + result.n_empty_draws == 200


def test_the_same_seed_gives_the_same_result_and_another_seed_a_different_one():
    conf = {SEIZURE: 0.5, INTELLECT: 0.5, MYOPIA: 0.5}
    args = ([SEIZURE, INTELLECT, MYOPIA], [], conf, {}, CountingRanker())
    a = marginalise(*args, seed=11, n_draws=20)
    b = marginalise(*args, seed=11, n_draws=20)
    c = marginalise(*args, seed=12, n_draws=20)
    assert a == b and a.ranking != c.ranking


def test_with_many_draws_the_average_approaches_the_exact_expectation():
    present = [SEIZURE, INTELLECT]
    rank = CountingRanker()
    result = marginalise(present, [], {INTELLECT: 0.5}, {}, rank, seed=5, n_draws=4000)
    with_it, without_it = rank(present, []), rank([SEIZURE], [])
    for row in result.ranking.diseases:
        exact = 0.5 * {d.id: d.posterior for d in with_it.diseases}[row.id] + 0.5 * {d.id: d.posterior for d in without_it.diseases}[row.id]
        assert row.posterior == pytest.approx(exact, abs=0.02)


def test_a_draw_with_no_present_term_is_skipped_and_counted():
    result = marginalise([SEIZURE], [], {SEIZURE: 0.5}, {}, CountingRanker(), seed=2, n_draws=100)
    assert result.n_empty_draws > 0 and result.n_draws_used == 100 - result.n_empty_draws
    assert result.rank_stability == 1.0  # one term: every usable draw has the same top-1


def test_when_every_draw_is_empty_the_whole_profile_is_used_and_the_counts_say_so():
    result = marginalise([SEIZURE], [], {SEIZURE: 1e-9}, {}, CountingRanker(), seed=2, n_draws=5)
    assert result.n_empty_draws == 5 and result.n_draws_used == 1 and result.rank_stability == 1.0


def test_the_averaged_posteriors_are_a_distribution_sorted_by_posterior():
    result = marginalise([SEIZURE, INTELLECT, MYOPIA], [], {SEIZURE: 0.7, MYOPIA: 0.4}, {}, CountingRanker(), seed=9, n_draws=30)
    posteriors = [d.posterior for d in result.ranking.diseases]
    assert math.isclose(sum(posteriors), 1.0, abs_tol=1e-9) and posteriors == sorted(posteriors, reverse=True)
    assert 0.0 <= result.rank_stability <= 1.0 and {d.id: d.genes for d in result.ranking.diseases}["D2"] == ("G2", "G3")


def test_a_ranking_that_misses_diseases_is_refused():
    def partial(present, absent):
        full = stub_ranking({"D1": 1.0, "D2": 1.0, "D3": 1.0})
        return type(full)(full.diseases[:2], full.n_universe)

    with pytest.raises(ValueError):
        marginalise([SEIZURE], [], {}, {}, partial, seed=1)
    with pytest.raises(ValueError):
        marginalise([SEIZURE, INTELLECT], [], {SEIZURE: 0.5}, {}, partial, seed=1, n_draws=10)


def test_at_least_one_draw_is_needed():
    with pytest.raises(ValueError):
        marginalise([SEIZURE], [], {SEIZURE: 0.5}, {}, CountingRanker(), seed=1, n_draws=0)


def test_the_default_draw_count_is_the_specification_value():
    assert C.DEFAULT_DRAWS == 50


def test_the_draw_seed_depends_on_the_case_and_the_root_seed():
    assert draw_seed(0, "case-a") == draw_seed(0, "case-a") != draw_seed(0, "case-b") != draw_seed(1, "case-b")


def test_excluded_terms_are_drawn_too():
    rank = CountingRanker()
    result = marginalise([SEIZURE, INTELLECT], [MYOPIA], {}, {MYOPIA: 0.5}, rank, seed=4, n_draws=30)
    assert result.n_uncertain_terms == 1 and {len(a) for _p, a in rank.calls} == {0, 1}


def test_the_engine_ranker_ranks_the_whole_universe_with_the_open_world_test_off_in_draws(mini_engine):
    ranker = EngineRanker(mini_engine)
    draw = ranker.draw([SEIZURE, INTELLECT], [])
    full, analysis = ranker.full([SEIZURE, INTELLECT], [])
    assert len(draw.diseases) == draw.n_universe == mini_engine.kb.n_diseases == len(full.diseases)
    assert [d.id for d in draw.diseases] == [d.id for d in full.diseases]
    assert analysis["uncertainty"]["open_world"]["samples"] == mini_engine.settings()["null_samples"]


def test_the_marginalised_ranking_matches_the_engine_when_nothing_is_uncertain(mini_engine):
    ranker = EngineRanker(mini_engine)
    result = marginalise([SEIZURE, INTELLECT], [], {}, {}, ranker.draw, seed=1)
    reference = ranker.draw([SEIZURE, INTELLECT], [])
    assert [(d.id, d.posterior) for d in result.ranking.diseases] == [(d.id, d.posterior) for d in reference.diseases]
