"""Property tests (hypothesis, derandomised by conftest.py): the arithmetic is monotone, the combiners never strengthen evidence, the calibration helpers keep
their guarantees, and the engine is deterministic, never issues a firm tier unaided and never echoes refused text."""

from __future__ import annotations

import json

import pytest

pytest.importorskip("hypothesis")

from genoarch_evidence import assess, calibration, combiners, points, wording  # noqa: E402
from genoarch_evidence.codes import ENTERED_CODES  # noqa: E402
from hypothesis import HealthCheck, given, settings  # noqa: E402
from hypothesis import strategies as st  # noqa: E402

from ._helpers import make_input, person_item, variant  # noqa: E402

ORDER = ["B", "LB", "VUS", "LP", "P"]
STRENGTHS = ["supporting", "moderate", "strong", "very_strong"]
SLOW = settings(max_examples=25, suppress_health_check=[HealthCheck.too_slow], deadline=None)


@given(st.integers(-40, 40), st.integers(-40, 40), st.floats(1e-12, 1 - 1e-12), st.one_of(st.floats(1.0000001, 2000.0), st.floats(2000.0, 1e300)))
def test_the_posterior_rises_with_points_and_stays_inside_the_open_interval(a, b, prior, c):
    low, high = sorted((a, b))
    p_low, p_high = points.posterior(low, prior, c), points.posterior(high, prior, c)
    assert 0.0 <= p_low <= p_high <= 1.0


@given(st.integers(-12, 12), st.floats(0.01, 0.98), st.floats(0.01, 0.98), st.floats(2.0, 2000.0))
def test_the_posterior_rises_with_the_prior(total, prior_a, prior_b, c):
    low, high = sorted((prior_a, prior_b))
    assert points.posterior(total, low, c) <= points.posterior(total, high, c)


@given(st.integers(-60, 60), st.integers(-60, 60))
def test_the_points_tier_never_goes_down_when_points_go_up(a, b):
    low, high = sorted((a, b))
    assert ORDER.index(points.tier_from_points(low)) <= ORDER.index(points.tier_from_points(high))


@given(st.floats(0.0, 1.0), st.floats(0.0, 1.0))
def test_the_posterior_tier_never_goes_down_when_the_posterior_goes_up(a, b):
    low, high = sorted((a, b))
    assert ORDER.index(points.tier_from_posterior(low)) <= ORDER.index(points.tier_from_posterior(high))


@given(st.integers(-40, 40))
def test_the_default_posterior_tier_matches_the_published_points_band_except_at_six_points(total):
    by_posterior = points.tier_from_posterior(points.round_p(points.posterior(total)))
    if total == 6:
        assert (by_posterior, points.tier_from_points(total)) == ("VUS", "LP")
    else:
        assert by_posterior == points.tier_from_points(total)


@given(st.integers(-8, 8), st.one_of(st.none(), st.integers(-8, 8)))
def test_a_second_predictor_can_only_weaken_the_primary(primary, second):
    result = combiners.concordant_points(primary, second)
    assert abs(result) <= abs(primary) and result * primary >= 0
    if second is None:
        assert result == primary
    if primary * (second or 0) < 0:
        assert result == 0


@given(st.floats(0.0, 1.0), st.floats(0.0, 1.0))
def test_splice_points_never_fall_when_the_delta_score_rises(a, b):
    low, high = sorted((a, b))
    assert combiners.splice_points(low) <= combiners.splice_points(high)
    assert combiners.splice_points(low) in (-1, 0, 1)


@given(st.integers(-8, 8), st.sampled_from(["LoF", "GoF", "DN", "unknown", "conflicting_or_other"]), st.sampled_from([None, "supporting"]))
def test_the_mechanism_cap_never_adds_points(total, mechanism, cap):
    result, reason = combiners.mechanism_cap(total, mechanism, cap)
    assert result <= total and (reason is None) == (result == total)
    if total <= 1:
        assert result == total


@given(st.integers(-4, 8), st.integers(0, 8))
def test_the_joint_pp3_pm1_cap_keeps_the_pair_at_or_below_four_points(pp3, pm1):
    result = combiners.pp3_pm1_cap(pp3, pm1)
    assert result <= pp3
    if pp3 > 0 and pm1 > 0:
        assert 0 <= result and result + pm1 <= max(4, pm1)


@settings(max_examples=25, deadline=None)
@given(st.integers(1, 120), st.data())
def test_the_clopper_pearson_bounds_bracket_the_observed_rate_and_rise_with_the_count(n, data):
    k = data.draw(st.integers(0, n))
    lower, upper = calibration.cp_lower(k, n), calibration.cp_upper(k, n)
    assert 0.0 <= lower <= k / n <= upper <= 1.0
    if k < n:
        assert lower <= calibration.cp_lower(k + 1, n) and upper <= calibration.cp_upper(k + 1, n)


@given(st.floats(0.5, 0.995))
def test_the_error_free_count_is_the_smallest_that_certifies_the_target(target):
    n = calibration.n_zero_error(target)
    assert calibration.cp_lower(n, n) >= target - 1e-12
    if n > 1:
        assert calibration.cp_lower(n - 1, n - 1) < target + 1e-12


@given(st.dictionaries(st.integers(-12, 20), st.integers(1, 60).flatmap(lambda n: st.tuples(st.integers(0, n), st.just(n))), min_size=1, max_size=8))
def test_the_isotonic_fit_keeps_the_counts_and_never_decreases(counts):
    blocks = calibration.fit_isotonic(counts)
    values = [b.value for b in blocks]
    assert values == sorted(values)
    assert sum(b.k for b in blocks) == sum(k for k, _ in counts.values()) and sum(b.n for b in blocks) == sum(n for _, n in counts.values())
    assert all(a.hi < b.lo for a, b in zip(blocks, blocks[1:]))


codes_and_strengths = st.lists(st.tuples(st.sampled_from(ENTERED_CODES), st.sampled_from(STRENGTHS)), max_size=7)


def items_from(pairs):
    return [person_item(code, strength=strength) for code, strength in pairs]


@SLOW
@given(codes_and_strengths)
def test_the_engine_is_deterministic_and_its_output_is_canonical_json(pairs):
    data = make_input([variant(scores={})], user_evidence=items_from(pairs))
    first, second = assess(data), assess(data)
    assert first == second and json.dumps(first, sort_keys=True) == json.dumps(second, sort_keys=True)
    assert first["notice"] == wording.RUO_NOTICE and first["verdict"] in ("complete", "partial", "abstained")


@SLOW
@given(codes_and_strengths)
def test_without_a_calibration_table_only_the_middle_tier_is_ever_issued(pairs):
    out = assess(make_input([variant(scores={})], user_evidence=items_from(pairs)))
    for record in out["variants"]:
        call = record["call"]
        assert call["tier"] in (None, "VUS")
        if call["tier"] is None:
            assert call["status"] == "withheld" and record["abstention_codes"]
        assert call["points_tier"] in (None, "B", "LB", "VUS", "LP", "P")


@SLOW
@given(codes_and_strengths)
def test_every_abstention_carries_a_known_code_a_sentence_and_the_variant(pairs):
    out = assess(make_input([variant(scores={})], user_evidence=items_from(pairs)))
    for record in out["abstentions"]:
        assert record["code"] in wording.ABSTENTION_MESSAGES and record["message"].strip() and record["variant"]
        assert wording.find_forbidden(record["message"]) == []
    assert (out["verdict"] == "abstained") == (not any(r["call"]["status"] == "issued" for r in out["variants"]))


@SLOW
@given(codes_and_strengths)
def test_the_reported_total_is_the_sum_of_the_evidence_items(pairs):
    out = assess(make_input([variant(scores={})], user_evidence=items_from(pairs)))
    for record in out["variants"]:
        total = sum(item["points"] for item in record["evidence"])
        assert record["points"]["total"] == total == record["points"]["pathogenic"] + record["points"]["benign"]
        assert all(item["asserted_by"] in ("software_rule", "person") for item in record["evidence"])
        assert all(item["asserted_by"] == "person" for item in record["evidence"] if item["code"] in ENTERED_CODES)


@SLOW
@given(st.floats(0.0, 1.0), st.floats(-30.0, 5.0))
def test_adding_the_second_predictor_never_raises_the_size_of_the_in_silico_points(am, esm):
    scores = {"alphamissense": round(am, 3), "esm1b": round(esm, 2)}
    both = assess(make_input([variant(scores=scores)]))
    alone = assess(make_input([variant(scores=scores)], params={"second_predictor": None}))

    def insilico(out):
        return sum(item["points"] for item in out["variants"][0]["evidence"] if item["code"] in ("PP3", "BP4"))

    assert abs(insilico(both)) <= abs(insilico(alone))


json_values = st.recursive(
    st.one_of(st.none(), st.booleans(), st.integers(-(10**6), 10**6), st.floats(allow_nan=False, allow_infinity=False), st.text(max_size=20)),
    lambda inner: st.one_of(st.lists(inner, max_size=4), st.dictionaries(st.text(max_size=8), inner, max_size=5)),
    max_leaves=12,
)
MARK = "ZQ9"


@SLOW
@given(st.lists(json_values, max_size=6), st.text(alphabet="abcdefghijklmnop !?#", min_size=4, max_size=12))
def test_any_user_evidence_is_accepted_or_refused_without_an_error_and_refused_text_is_never_echoed(raw, tail):
    typed = MARK + tail
    hostile = [{"variant": typed, "code": typed, "strength": typed, "citation": typed, "as_of": typed, "origin": "person", "asserted_by_ref": typed}]
    out = assess(make_input(user_evidence=raw + hostile))
    accepted = sum(len([i for i in r["evidence"] if i["asserted_by"] == "person"]) for r in out["variants"])
    assert accepted + len(out["refused_evidence"]) == len(raw) + len(hostile)
    assert typed not in json.dumps(out["refused_evidence"]) and MARK not in json.dumps(out["abstentions"])
    for record in out["refused_evidence"]:
        assert record["refusal"] in wording.REFUSAL_MESSAGES and wording.find_forbidden(record["message"]) == []


GOOD_ITEM = person_item("PS3")


@SLOW
@given(
    st.fixed_dictionaries(
        {key: st.one_of(st.just(value), json_values) for key, value in GOOD_ITEM.items()},
        optional={"item_id": json_values, "points": json_values, "direction": json_values},
    )
)
def test_an_item_with_any_field_values_is_accepted_or_refused_and_never_raises(item):
    out = assess(make_input(user_evidence=[item]))
    accepted = sum(1 for r in out["variants"] for e in r["evidence"] if e["asserted_by"] == "person")
    assert accepted + len(out["refused_evidence"]) == 1
