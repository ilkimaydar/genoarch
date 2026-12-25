"""Property tests (hypothesis): invariants of the marginalisation, the tertiles, the as-of rule and the ledger row."""
import math
from datetime import date, timedelta

from ext_helpers import stub_ranking
from genoarch_phenotyping.models import SelectionRecord
from genoarch_phenotyping_ext import ReleaseInfo, marginalise, releases_behind, snapshot_for, tertile_cuts, tertile_of
from hypothesis import given
from hypothesis import strategies as st

TERMS = ("HP:0000001", "HP:0000002", "HP:0000003")


def ranker(present, absent):
    weights = {d: 0.1 + sum(((i + 1) * (j + 2)) % 7 for j, t in enumerate(TERMS) if t in present) + i for i, d in enumerate(("D1", "D2", "D3", "D4"))}
    return stub_ranking(weights)


@given(
    st.lists(st.floats(min_value=0.05, max_value=1.0), min_size=3, max_size=3),
    st.integers(min_value=0, max_value=2**32),
    st.integers(min_value=1, max_value=60),
)
def test_the_average_is_a_sorted_distribution_and_the_counts_add_up(confs, seed, n_draws):
    conf = dict(zip(TERMS, confs))
    result = marginalise(list(TERMS), [], conf, {}, ranker, seed=seed, n_draws=n_draws)
    posteriors = [d.posterior for d in result.ranking.diseases]
    assert math.isclose(sum(posteriors), 1.0, abs_tol=1e-9) and posteriors == sorted(posteriors, reverse=True)
    assert 0.0 <= result.rank_stability <= 1.0
    if result.n_uncertain_terms and result.n_draws_requested:
        assert result.n_draws_used + result.n_empty_draws == n_draws or result.n_draws_used == 1
    assert marginalise(list(TERMS), [], conf, {}, ranker, seed=seed, n_draws=n_draws) == result


@given(st.lists(st.integers(min_value=0, max_value=500), min_size=1, max_size=60))
def test_every_depth_has_one_tertile_and_the_tertile_never_falls_as_depth_rises(depths):
    cuts = tertile_cuts(depths)
    assert cuts[0] <= cuts[1]
    order = {"low": 0, "mid": 1, "high": 2}
    ranks = [order[tertile_of(d, cuts)] for d in sorted(depths)]
    assert ranks == sorted(ranks) and ranks[0] == 0


days = st.integers(min_value=0, max_value=4000)


@given(st.lists(days, min_size=1, max_size=12, unique=True), days, days)
def test_the_snapshot_never_comes_from_the_future_and_never_moves_back_as_the_date_moves_on(offsets, a, b):
    base = date(2015, 1, 1)
    releases = [ReleaseInfo(f"v{n}", base + timedelta(days=o)) for n, o in enumerate(offsets)]
    early, late = sorted((base + timedelta(days=a), base + timedelta(days=b)))
    first, second = snapshot_for(releases, early), snapshot_for(releases, late)
    for chosen, when in ((first, early), (second, late)):
        if chosen is not None:
            assert chosen.published <= when and not any(chosen.published < r.published <= when for r in releases)
    if first is not None:
        assert second is not None and second.published >= first.published


@given(st.lists(days, min_size=2, max_size=12, unique=True), days)
def test_releases_behind_is_never_negative_and_falls_as_the_index_gets_newer(offsets, reference):
    base = date(2015, 1, 1)
    releases = sorted((ReleaseInfo(f"v{n}", base + timedelta(days=o)) for n, o in enumerate(offsets)), key=lambda r: r.published)
    counts = [releases_behind(releases, r.tag, base + timedelta(days=reference)) for r in releases]
    assert all(c >= 0 for c in counts) and counts == sorted(counts, reverse=True)


@given(st.floats(min_value=0.001, max_value=0.999), st.integers(min_value=100, max_value=5000), st.floats(min_value=0.0, max_value=1.0))
def test_the_ledger_row_carries_the_record_unchanged(alpha, n_cal, q_hat):
    from ext_helpers import NOTICE  # noqa: F401  (keeps the helper import list honest)
    from genoarch_phenotyping.models import S1dResult
    from genoarch_phenotyping_ext import risk_ledger_row

    record = SelectionRecord(stratum="terms|n1-3|low", n_cal=n_cal, q_hat=q_hat, alpha_spent=alpha)
    s1d = S1dResult(verdict="proceed", score=None, threshold=None, reason_code="SET_WITHIN_KMAX", message="", conformal_set=None, next_evidence=[],
                    selection_record=record)
    row = risk_ledger_row(s1d)
    assert (row["alpha_spent"], row["n_cal"], row["q_hat"], row["stratum"]) == (alpha, n_cal, q_hat, "terms|n1-3|low") and row["guarantee"] == "none"
