"""Property tests (hypothesis): circular interval arithmetic, heteroplasmy classes, identifier round trips, as-of monotonicity, order independence."""

from __future__ import annotations

from datetime import date, timedelta

from genoarch_mito_validity import (
    FunctionSource,
    LiteratureRecord,
    S4dInput,
    asof_eligible,
    contains,
    digest_of,
    extract_counts,
    find_forms,
    headline_of,
    hf_class,
    hgvs_m,
    interval_length,
    local_overlap,
    mt_id,
    normalise_term,
    pair_state,
    parse_hgvs_m,
    record_status,
    run_4d,
    shrink,
    span,
    triage_key,
)
from genoarch_mito_validity.validity import ORDER, UNMAPPED
from hypothesis import assume, given, settings
from hypothesis import strategies as st

LENGTH = 16569
position = st.integers(min_value=1, max_value=LENGTH)
base = st.sampled_from("ACGT")


@settings(max_examples=60)
@given(position, position, position, position)
def test_contains_is_set_containment_on_the_circle(a, b, c, d):
    assert contains((a, b), (c, d)) == (span(c, d) <= span(a, b))


@settings(max_examples=60)
@given(position, position)
def test_span_size_equals_interval_length(a, b):
    assert len(span(a, b)) == interval_length(a, b)


@settings(max_examples=60)
@given(position, position, st.integers(min_value=0, max_value=500), st.integers(min_value=0, max_value=500))
def test_shrink_stays_inside_and_loses_exactly_the_margins(a, b, left, right):
    inner = shrink(a, b, left, right)
    total = interval_length(a, b)
    if inner is None:
        assert total - left - right < 1
    else:
        assert span(*inner) <= span(a, b) and interval_length(*inner) == total - left - right


@settings(max_examples=60)
@given(st.floats(min_value=0.0, max_value=1.0, allow_nan=False))
def test_heteroplasmy_classes_partition_the_unit_interval(hf):
    expected = "below_floor" if hf < 0.10 else ("heteroplasmic" if hf <= 0.95 else "homoplasmic")
    assert hf_class(hf) == expected


@settings(max_examples=40)
@given(st.floats(min_value=0.0, max_value=1.0, allow_nan=False), st.floats(min_value=0.0, max_value=1.0, allow_nan=False))
def test_heteroplasmy_classes_are_monotone(x, y):
    rank = {"below_floor": 0, "heteroplasmic": 1, "homoplasmic": 2}
    low, high = sorted((x, y))
    assert rank[hf_class(low)] <= rank[hf_class(high)]


@settings(max_examples=60)
@given(position, base, base)
def test_hgvs_and_key_round_trip(pos, ref, alt):
    assume(ref != alt)
    assert parse_hgvs_m(hgvs_m(pos, ref, alt)) == (pos, ref, alt) and mt_id(pos, ref, alt) == f"MT-{pos}-{ref}-{alt}"


@settings(max_examples=40)
@given(st.dictionaries(st.text(min_size=1, max_size=5), st.integers(), max_size=6))
def test_digest_does_not_depend_on_key_order(mapping):
    assert digest_of(mapping) == digest_of(dict(reversed(list(mapping.items()))))


@settings(max_examples=60)
@given(st.lists(st.sampled_from(list(ORDER) + [UNMAPPED]), max_size=6))
def test_headline_is_the_lowest_graded_tier_and_conflict_needs_both_sides(terms):
    graded = [t for t in terms if t in ORDER]
    head = headline_of(terms)
    assert head is None if not graded else head == min(graded, key=ORDER.index)
    high = any(t in ("Moderate", "Strong", "Definitive") for t in graded)
    low = any(t in ORDER[:4] for t in graded)
    assert (pair_state(terms) == "CONFLICT") == (high and low)


@settings(max_examples=60)
@given(st.text(max_size=30))
def test_term_normalisation_lands_in_the_evidence_set_or_unmapped(text):
    assert normalise_term(text) in ORDER or normalise_term(text) == UNMAPPED


@settings(max_examples=60)
@given(
    st.dates(min_value=date(2015, 1, 1), max_value=date(2030, 1, 1)),
    st.dates(min_value=date(2015, 1, 1), max_value=date(2030, 1, 1)),
    st.integers(min_value=0, max_value=2000),
)
def test_eligibility_never_flips_back_once_a_record_is_eligible(indexed, published, later_by):
    day = max(indexed, published)
    assert asof_eligible(published.isoformat(), indexed.isoformat(), day) == "eligible"
    assert asof_eligible(published.isoformat(), indexed.isoformat(), day + timedelta(days=later_by)) == "eligible"
    if indexed > date(2015, 1, 1):
        assert asof_eligible(published.isoformat(), indexed.isoformat(), indexed - timedelta(days=1)) == "excluded:FUTURE_INDEX"


@settings(max_examples=40)
@given(st.lists(st.sampled_from(["clear", "corrected", "unchecked", "retracted"]), min_size=1, max_size=4))
def test_a_later_retraction_notice_is_not_applied_in_a_replay(_kinds):
    from genoarch_mito_validity import UpdateNotice

    notice = [UpdateNotice(type="retraction", date="2022-03-01")]
    assert record_status(notice, [], date(2022, 2, 28)) == "clear" and record_status(notice, [], date(2022, 3, 1)) == "retracted"


@settings(max_examples=60)
@given(st.text(max_size=120))
def test_counts_are_unconfirmed_positive_and_inside_the_text(text):
    for count in extract_counts(text):
        assert count["status"] == "unconfirmed" and count["n"] >= 0 and 0 <= count["offset"] < len(text)


@settings(max_examples=60)
@given(st.text(alphabet="abcdefg .,pRG0123456789", max_size=60))
def test_a_form_is_reported_only_when_it_is_in_the_text(text):
    for found in find_forms(text, ["p.R34G", "p.Arg34Gly"]):
        assert found in text


@settings(max_examples=60)
@given(st.lists(st.sampled_from(["HP:1", "HP:2", "HP:3", "HP:4"]), max_size=6), st.lists(st.sampled_from(["HP:1", "HP:2", "HP:3", "HP:4"]), max_size=6))
def test_overlap_is_a_fraction(a, b):
    assert 0.0 <= local_overlap(a, b) <= 1.0


@settings(max_examples=60)
@given(
    st.sampled_from(["clear", "corrected", "unchecked", "retracted"]),
    st.sampled_from(["fulltext_results", "abstract", "gene_only"]),
    st.sampled_from(["case_report", "cohort", "functional", "review", "other"]),
    st.booleans(),
    st.floats(min_value=0, max_value=1, allow_nan=False),
)
def test_a_better_status_wins_whatever_the_other_fields_say(status, basis, design, oa, overlap):
    better = triage_key("clear", "gene_only", "other", False, 0.0, "2030-01-01", "SYN:9")
    worse = triage_key("retracted", basis, design, oa, overlap, "2015-01-01", "SYN:1")
    assert better < worse
    assert triage_key(status, basis, design, oa, overlap, "2020-01-01", "SYN:1") <= triage_key(status, basis, design, oa, overlap, "2020-01-01", "SYN:2")


@settings(max_examples=25)
@given(st.permutations(range(6)))
def test_reading_order_does_not_depend_on_the_order_records_arrive_in(order):
    records = [
        LiteratureRecord(
            id=f"SYN:{n}",
            first_index=f"20{10 + n}-01-01",
            first_pub=f"20{10 + n}-01-01",
            oa=bool(n % 2),
            design=("case_report", "cohort", "review")[n % 3],
            match_basis=("abstract", "fulltext_results", "gene_only")[n % 3],
            text="Two probands carried p.Arg34Gly.",
        )
        for n in range(6)
    ]
    shuffled = [records[i] for i in order]
    inp = S4dInput(
        case_id="syn_case_0001",
        targets=[{"gene": "GENE_A", "variant": {"hgvs": "p.Arg34Gly"}}],
        params={"egress": "E2", "max_records": 200},
        egress_consent={"ledger_id": "led_syn_0001", "level": "E2"},
        cgr_ceiling="E2",
    )
    reference = run_4d(inp, FunctionSource("synthetic_replay", lambda q: records))
    again = run_4d(inp, FunctionSource("synthetic_replay", lambda q: shuffled))
    assert [r.id for r in reference.reading_list] == [r.id for r in again.reading_list]


@settings(max_examples=30)
@given(position, base)
def test_a_change_to_the_same_base_is_refused_by_both_name_builders(pos, ref):
    import pytest

    with pytest.raises(ValueError):
        hgvs_m(pos, ref, ref)
    with pytest.raises(ValueError):
        mt_id(pos, ref, ref)
