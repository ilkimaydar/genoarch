"""Properties (hypothesis): the invariants that must hold for every input of the pure helpers."""

from __future__ import annotations

import math

from genoarch_mechanism_ext import fit_detail, junction_distance, tissue_specificity_tau
from genoarch_mechanism_ext.s06_expression import strip_version
from genoarch_mechanism_ext.s07_metabolite import normal_tail, stouffer
from genoarch_mechanism_ext.s07_prep import candidate_list_digest, raw_data_paths
from hypothesis import given
from hypothesis import strategies as st

text = st.text(alphabet=st.characters(min_codepoint=32, max_codepoint=126), min_size=0, max_size=1200)
finite = st.floats(min_value=-50, max_value=50, allow_nan=False, allow_infinity=False)


@given(text)
def test_fit_detail_never_exceeds_the_limit_and_is_idempotent(message):
    cut = fit_detail(message)
    assert len(cut) <= 300 and fit_detail(cut) == cut
    if len(message) <= 300:
        assert cut == message


@given(st.lists(st.floats(min_value=0, max_value=1e6, allow_nan=False, allow_infinity=False), min_size=0, max_size=30))
def test_tau_is_between_zero_and_one_or_undefined(values):
    tau = tissue_specificity_tau(values)
    assert tau is None or -1e-9 <= tau <= 1 + 1e-9


@given(
    st.lists(st.floats(min_value=0.001, max_value=1e6, allow_nan=False, allow_infinity=False), min_size=2, max_size=20), st.floats(min_value=0.1, max_value=100)
)
def test_tau_ignores_the_scale_of_the_values(values, scale):
    a, b = tissue_specificity_tau(values), tissue_specificity_tau([v * scale for v in values])
    assert a is not None and b is not None and math.isclose(a, b, abs_tol=1e-9)


@given(st.lists(finite, min_size=1, max_size=12))
def test_stouffer_does_not_depend_on_order(zs):
    assert math.isclose(stouffer(zs), stouffer(list(reversed(zs))), abs_tol=1e-9)


@given(finite)
def test_normal_tail_is_a_probability_and_decreasing(z):
    p = normal_tail(z)
    assert 0.0 <= p <= 1.0 and normal_tail(z + 1.0) <= p + 1e-12


@given(st.permutations([{"id": f"c{i}", "gene_symbol": f"G{i}", "prior": round(0.1 * i, 2), "mechanism": "unknown"} for i in range(1, 6)]))
def test_the_candidate_digest_ignores_order(rows):
    assert candidate_list_digest(list(rows)) == candidate_list_digest(sorted(rows, key=lambda r: r["id"]))


@given(st.integers(min_value=1, max_value=3000))
def test_junction_distance_is_positive_when_it_exists_and_the_kind_is_known(position):
    result = junction_distance(position, ((100, 200), (300, 400), (500, 600)))
    assert result.kind in ("exonic", "intronic", "outside") and (result.distance is None or result.distance >= 1)


@given(st.from_regex(r"[A-Z]{3,8}_[A-Z]{1,3}\.[0-9]{1,3}", fullmatch=True))
def test_strip_version_removes_one_suffix_and_is_idempotent(ensg):
    stripped = strip_version(ensg)
    assert "." not in stripped.rsplit("_", 1)[-1] and strip_version(stripped) == stripped


@given(st.dictionaries(st.sampled_from(["a", "b", "candidate_id", "p"]), st.integers(), max_size=4))
def test_clean_keys_never_look_like_raw_data(node):
    assert raw_data_paths(node) == []
