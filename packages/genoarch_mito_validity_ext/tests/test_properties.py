"""Property tests (skipped as a file when hypothesis is not installed). SYNTHETIC data only."""

import genoarch_mito_validity_ext as ext
from genoarch_mito_validity import GenCCRow
from hypothesis import given
from hypothesis import strategies as st

BASES = st.sampled_from("ACGT")
POS = st.integers(min_value=1, max_value=16569)


@given(POS, BASES, BASES)
def test_all_forms_is_sorted_unique_and_holds_the_hgvs_form(pos, ref, alt):
    forms = ext.all_forms(f"MT-{pos}-{ref}-{alt}")
    assert forms == sorted(set(forms)) and f"m.{pos}{ref}>{alt}" in forms and f"NC_012920.1:m.{pos}{ref}>{alt}" in forms


@given(
    st.dates(min_value=__import__("datetime").date(2000, 1, 1), max_value=__import__("datetime").date(2030, 1, 1)),
    st.integers(min_value=0, max_value=3000),
    st.integers(min_value=2, max_value=40),
)
def test_spread_dates_is_sorted_has_both_ends_and_n_items(start, days, n):
    from datetime import timedelta

    end = start + timedelta(days=days)
    dates = ext.spread_dates(start.isoformat(), end.isoformat(), n)
    assert len(dates) == n and dates[0] == start.isoformat() and dates[-1] == end.isoformat() and list(dates) == sorted(dates)


ROW = st.builds(
    GenCCRow,
    gene=st.sampled_from(["GENE_A", "GENE_B", "GENE_C"]),
    disease=st.sampled_from(["DIS_1", "DIS_2"]),
    moi=st.sampled_from(["AD", "AR"]),
    submitter=st.sampled_from(["S1", "S2", "SYN_PANELAPP_LIKE"]),
    term=st.sampled_from(["Strong", "Moderate", "Limited", "Supportive"]),
    evaluated=st.sampled_from(["2021-01-01", "2022-06-01", "2023-03-01"]),
    pmids=st.just(()),
)


@given(st.lists(ROW, max_size=12))
def test_open_only_keeps_a_subset_conserves_rows_and_is_idempotent(rows):
    kept, report = ext.filter_open_only(rows)
    assert report.rows_in == len(rows) and report.rows_kept == len(kept) and all(r in rows for r in kept)
    again, _ = ext.filter_open_only(kept)
    assert again == kept and all("panelapp" not in r.submitter.lower() for r in kept)


@given(st.lists(ROW, max_size=12), st.randoms())
def test_the_pair_store_digest_ignores_row_order(rows, rnd):
    shuffled = list(rows)
    rnd.shuffle(shuffled)
    assert ext.PairStore(rows).digest() == ext.PairStore(shuffled).digest()


@given(st.sampled_from(sorted(ext.STATE_TO_HINT)), st.sampled_from(["flags_only", "hold_on_unknown"]))
def test_hint_is_total_and_only_the_unknown_state_depends_on_the_mapping(state, mapping):
    hint, reason = ext.hint_for_state(state, ext.Settings(gate_mapping=mapping))
    assert hint in ("PASS", "PASS_WITH_NOTICE", "HOLD") and reason
    if state != "UNKNOWN":
        assert hint == ext.STATE_TO_HINT[state]


@given(st.lists(st.floats(min_value=0, max_value=3, allow_nan=False), min_size=1, max_size=20), st.floats(min_value=0, max_value=2, allow_nan=False))
def test_the_limiter_never_lets_two_calls_closer_than_the_interval(gaps, interval):
    clock = {"t": 0.0}
    limiter = ext.RequestLimiter(interval, lambda: clock["t"], lambda s: clock.__setitem__("t", clock["t"] + s))
    times = []
    for gap in gaps:
        clock["t"] += gap
        limiter.wait()
        times.append(clock["t"])
    assert all(b - a >= interval - 1e-9 for a, b in zip(times, times[1:]))
