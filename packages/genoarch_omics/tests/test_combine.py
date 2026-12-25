"""Combination rules and the posterior update against hand-computed values."""

import math

import pytest
from genoarch_omics import LaneVerdict, combine_lanes, entropy_bits, expected_information_gain, rank_order, strength_s07, update_posterior


def lane(outcome, lr, label="uninformative", name="expression", calibrated=True):
    return LaneVerdict(lane=name, outcome=outcome, lr=lr, label=label, calibrated=calibrated)


def test_posterior_by_hand():
    # priors 0.5, 0.3 and NOTA 0.2; LRs 4 and 0.5: numerators 2.0, 0.15 and 0.2 sum to 2.35
    post, nota = update_posterior({"a": 0.5, "b": 0.3}, 0.2, {"a": 4.0, "b": 0.5})
    assert post["a"] == pytest.approx(2.0 / 2.35) and post["b"] == pytest.approx(0.15 / 2.35) and nota == pytest.approx(0.2 / 2.35)
    assert sum(post.values()) + nota == pytest.approx(1.0)
    same, nota_same = update_posterior({"a": 0.5, "b": 0.3}, 0.2, {})  # no evidence leaves the priors unchanged
    assert same == pytest.approx({"a": 0.5, "b": 0.3}) and nota_same == pytest.approx(0.2)
    with pytest.raises(ValueError):
        update_posterior({"a": 0.0}, 0.0, {})


def test_rank_order_breaks_ties_by_id():
    assert rank_order({"b": 0.4, "a": 0.4, "c": 0.9}) == {"c": 1, "a": 2, "b": 3}


def test_hits_multiply_and_cap():
    combo = combine_lanes([lane("hit", 3.0, "corroborated"), lane("hit", 2.0, "corroborated", name="splicing")], 18.7)
    assert combo.lr_pos == pytest.approx(6.0) and combo.lr == pytest.approx(6.0) and combo.label == "corroborated"
    big = combine_lanes([lane("hit", 10.0, "corroborated"), lane("hit", 10.0, "corroborated", name="splicing")], 18.7)
    assert big.lr_pos == 18.7 and big.lr == 18.7


def test_the_single_strongest_contradiction_is_used_not_a_product():
    combo = combine_lanes(
        [lane("no_hit", 0.5, "weakly_against"), lane("no_hit", 0.3, "contradicted", name="allelic"), lane("no_hit", 0.4, "weakly_against", name="protein")],
        18.7,
    )
    assert combo.lr_neg == pytest.approx(0.3) and combo.lr == pytest.approx(0.3) and combo.label == "contradicted"


def test_untestable_and_uninformative_lanes_count_as_one():
    combo = combine_lanes([lane("not_testable", 1.0, calibrated=False), lane("no_hit", 1.0, calibrated=False)], 18.7)
    assert (combo.lr_pos, combo.lr_neg, combo.lr, combo.label) == (1.0, 1.0, 1.0, "uninformative")
    assert combine_lanes([], 18.7).lr == 1.0


def test_hit_with_contradiction_is_discordant():
    combo = combine_lanes([lane("hit", 8.0, "corroborated", name="splicing"), lane("no_hit", 0.25, "contradicted")], 18.7)
    assert combo.label == "discordant" and combo.lr_pos == 8.0 and combo.lr_neg == 0.25
    assert combo.lr == pytest.approx(2.0)  # the clipped product, a stated pick (UNVERIFIED)


def test_weak_hit_below_the_supporting_odds_is_not_corroborated():
    combo = combine_lanes([lane("hit", 1.5, "uninformative")], 18.7)
    assert combo.label != "corroborated"


def test_strength_words_follow_the_tavtigian_odds():
    # 350, 18.7, 4.3, 2.08 for; 0.48, 0.053 against (S07 section 4)
    assert (
        strength_s07(400) == "very_strong_for"
        and strength_s07(18.7) == "strong_for"
        and strength_s07(4.3) == "moderate_for"
        and strength_s07(2.08) == "supporting_for"
    )
    assert strength_s07(1.0) == "indeterminate" and strength_s07(2.0) == "indeterminate"
    assert strength_s07(0.48) == "supporting_against" and strength_s07(0.3114) == "supporting_against" and strength_s07(0.053) == "strong_against"
    assert strength_s07(0.6) == "indeterminate"


def test_entropy_and_information_gain_by_hand():
    assert entropy_bits([0.5, 0.25, 0.25]) == pytest.approx(1.5)
    # a perfect test (hit prob 1 for the target, 0 for everyone else) on {a: 0.5, b: 0.25, nota: 0.25} resolves whether it is a: gain = H(0.5) = 1 bit
    gain = expected_information_gain({"a": 0.5, "b": 0.25}, 0.25, "a", 1.0, 0.0)
    assert gain == pytest.approx(1.0) and expected_information_gain({"a": 0.5, "b": 0.25}, 0.25, "a", 0.3, 0.3) == pytest.approx(0.0, abs=1e-12)
    assert math.isfinite(expected_information_gain({"a": 0.5, "b": 0.25}, 0.25, "a", 0.9, 0.05))
