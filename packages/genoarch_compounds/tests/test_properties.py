"""Property tests (hypothesis, derandomised by the conftest profile)."""

from genoarch_compounds import ActivityRow, no_leak, noise_floor, split_rows, tier_for
from genoarch_compounds.documents import resolve_document_keys, row_id
from genoarch_compounds.scope import lint
from genoarch_compounds.split import BY_CHOICES
from genoarch_compounds.treatment_reports import size_band, wilson_lower
from hypothesis import given
from hypothesis import strategies as st

DOCS = [{"doi": "10.0000/p.1"}, {"doi": "10.0000/p.2"}, {"pmid": "11"}, {"pmid": "11", "doi": "10.0000/p.1"}, {"aid": "7"}, {"chembl_document": "SYN-D1"}]
ASSAYS = ["a1", "a2", "a3", "a4"]


@st.composite
def row_sets(draw):
    n = draw(st.integers(min_value=0, max_value=12))
    rows = []
    for i in range(n):
        rows.append(
            ActivityRow.model_validate(
                dict(
                    ref=f"r{i}", source=draw(st.sampled_from(["chembl", "bindingdb"])), compound="SYN-A", document=draw(st.sampled_from(DOCS)), year=2010,
                    standard_type="Ki", relation="=", pchembl=7.0, assay=draw(st.sampled_from(ASSAYS)), licence_class="B", pin="SYN-1",
                )
            )
        )
    return rows


@given(row_sets(), st.sampled_from(BY_CHOICES), st.floats(min_value=0.05, max_value=0.95), st.text(alphabet="abcxyz012", min_size=1, max_size=6))
def test_a_split_never_leaks_and_covers_every_row_once(rows, by, fraction, seed):
    result = split_rows(rows, by=by, test_fraction=fraction, seed=seed)
    assert no_leak(rows, result, by)
    assert sorted(result.train + result.test) == sorted(row_id(r) for r in rows)


@given(row_sets(), st.sampled_from(BY_CHOICES), st.randoms(use_true_random=False))
def test_a_split_does_not_depend_on_the_order_of_the_rows(rows, by, rnd):
    shuffled = list(rows)
    rnd.shuffle(shuffled)
    assert split_rows(shuffled, by=by) == split_rows(rows, by=by)


@given(row_sets(), st.randoms(use_true_random=False))
def test_document_keys_do_not_depend_on_the_order_of_the_rows(rows, rnd):
    shuffled = list(rows)
    rnd.shuffle(shuffled)
    assert resolve_document_keys(shuffled) == resolve_document_keys(rows)


@given(st.floats(min_value=0.0, max_value=14.0), st.integers(min_value=1, max_value=50))
def test_the_noise_floor_is_a_probability_and_rises_with_the_median_when_the_median_clears_theta(median, n):
    p = noise_floor(median, n)
    assert 0.0 <= p <= 1.0
    assert noise_floor(min(median + 0.5, 14.0), n) >= p - 1e-12


@given(st.integers(min_value=0, max_value=200), st.integers(min_value=1, max_value=200))
def test_the_wilson_bound_lies_in_the_unit_interval_and_never_exceeds_the_rate(k, n):
    k = min(k, n)
    lower = wilson_lower(k, n)
    assert 0.0 <= lower <= 1.0 and lower <= k / n + 1e-12


@given(st.integers(min_value=1, max_value=10_000))
def test_size_band_is_monotone(n):
    order = ["n1", "n2_9", "n10_49", "n50_plus"]
    assert order.index(size_band(n)) <= order.index(size_band(n + 1))


@given(st.sampled_from(["compatible", "unknown"]), st.integers(min_value=0, max_value=100))
def test_tiers_are_a_function_of_direction_and_document_count_only(direction, docs):
    tier = tier_for(direction, docs)
    assert tier in {"T1", "T2", "T3"} and (direction == "unknown") == (tier == "T3")


@given(st.text(alphabet="abc xyz.,", max_size=60))
def test_text_with_no_forbidden_word_is_clean_and_a_zero_width_character_changes_nothing(text):
    assert lint(text) == lint(text.replace(" ", " \u200b"))
