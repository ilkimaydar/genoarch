import math

import pytest
from genoarch_core.engine import QueryError

TERMS = ["HP:0001166", "HP:0001083"]


@pytest.mark.parametrize("top_k", [0, -1])
def test_top_k_below_one_is_a_query_error(mini_engine, top_k):
    with pytest.raises(QueryError, match="top_k"):
        mini_engine.analyze(TERMS, null_samples=0, top_k=top_k)


@pytest.mark.parametrize("name", ["T", "beta", "alpha"])
@pytest.mark.parametrize("value", [math.nan, math.inf])
def test_non_finite_parameters_are_query_errors(mini_engine, name, value):
    with pytest.raises(QueryError):
        mini_engine.analyze(TERMS, null_samples=0, **{name: value})


@pytest.mark.parametrize("alpha", [0.0, 1.0, 1.5, -0.1])
def test_alpha_outside_open_unit_interval_is_a_query_error(mini_engine, alpha):
    with pytest.raises(QueryError, match="alpha"):
        mini_engine.analyze(TERMS, null_samples=0, alpha=alpha)


def test_valid_parameters_are_unchanged(mini_engine):
    r = mini_engine.analyze(TERMS, null_samples=0, top_k=1, alpha=0.5, T=0.3)
    assert len(r["diseases"]) == 1 and r["settings"]["alpha"] == 0.5
