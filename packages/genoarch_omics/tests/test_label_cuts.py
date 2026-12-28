"""VER13-023 (pin only): the ratio cuts that give a no-hit lane its label and strength word, pinned on both sides of every edge.

The finding says a lane at calibrated power 0.5 reads `uninformative` although its ratio is below 1. The label follows the size of the ratio (at most 0.48
counts against), not the power gate; the ratio sits in the lane record beside the label. Whether to rename the label is a vocabulary question for the owner
and is NOT changed here. These tests make today's behaviour explicit, so a moved cut or a rename is a deliberate change. SYNTHETIC data only.
"""

import math

import pytest
from genoarch_omics import engine, run_s07
from genoarch_omics.__main__ import worked_example
from genoarch_omics.rules import (
    MODERATE_FOR_ODDS,
    STRONG_AGAINST_ODDS,
    STRONG_FOR_ODDS,
    SUPPORTING_AGAINST_ODDS,
    SUPPORTING_FOR_ODDS,
    VERY_STRONG_FOR_ODDS,
    strength_s07,
    strength_sb6_negative,
    strength_sb6_positive,
)
from helpers import flat_calibration, load_bundle, load_calibration, single_lane_input


def below(x):
    return math.nextafter(x, 0.0)


def above(x):
    return math.nextafter(x, 1e9)


def c1_after(power):
    out = run_s07(load_bundle(single_lane_input()), load_calibration(flat_calibration(power)))
    return next(c for c in out.candidates if c.id == "c1")


def test_the_six_cuts_have_the_values_the_specification_text_gives():
    assert (VERY_STRONG_FOR_ODDS, STRONG_FOR_ODDS, MODERATE_FOR_ODDS, SUPPORTING_FOR_ODDS) == (350.0, 18.7, 4.3, 2.08)
    assert (SUPPORTING_AGAINST_ODDS, STRONG_AGAINST_ODDS) == (0.48, 0.053)


@pytest.mark.parametrize(
    ("lr", "s07_word", "sb6_for", "sb6_against"),
    [
        (350.0, "very_strong_for", "very_strong", "none"),
        (below(350.0), "strong_for", "strong", "none"),
        (18.7, "strong_for", "strong", "none"),
        (below(18.7), "moderate_for", "moderate", "none"),
        (4.3, "moderate_for", "moderate", "none"),
        (below(4.3), "supporting_for", "supporting", "none"),
        (2.08, "supporting_for", "supporting", "none"),
        (below(2.08), "indeterminate", "none", "none"),
        (1.0, "indeterminate", "none", "none"),
        (above(0.48), "indeterminate", "none", "none"),
        (0.48, "supporting_against", "none", "supporting"),
        (above(0.053), "supporting_against", "none", "supporting"),
        (0.053, "strong_against", "none", "strong"),
        (0.02, "strong_against", "none", "strong"),
    ],
)
def test_each_strength_word_changes_exactly_at_its_cut(lr, s07_word, sb6_for, sb6_against):
    assert strength_s07(lr) == s07_word
    assert strength_sb6_positive(lr) == sb6_for
    assert strength_sb6_negative(lr) == sb6_against


@pytest.mark.parametrize(
    ("power", "ratio", "label", "strength"),
    [
        (0.5, 0.5341, "uninformative", "indeterminate"),
        (0.55, 0.4863, "uninformative", "indeterminate"),
        (0.56, 0.4768, "weakly_against", "supporting_against"),
        (0.79, 0.2571, "weakly_against", "supporting_against"),
        (0.8, 0.2476, "contradicted", "supporting_against"),
    ],
)
def test_a_no_hit_label_follows_the_ratio_cut_and_then_the_contradiction_power(power, ratio, label, strength):
    c1 = c1_after(power)
    lane = c1.lanes[0]
    assert lane.outcome == "no_hit" and lane.lr == pytest.approx(ratio, abs=1e-4)
    assert lane.lr < 1.0  # VER13-023: even the `uninformative` lanes below move the posterior; the ratio is in the lane record beside the word
    assert (lane.label, c1.label, c1.strength) == (label, label, strength)


def test_a_ratio_of_exactly_the_cut_counts_against(monkeypatch):
    # the interval ends are made exact, so the engine's own arithmetic gives (1 - 0.52) / (1 - 0) = 0.48 as the ratio
    monkeypatch.setattr(engine, "cp_lower", lambda x, n: 1.0)
    monkeypatch.setattr(engine, "cp_upper", lambda x, n: 0.0)
    assert 1.0 - 0.52 == SUPPORTING_AGAINST_ODDS  # the arithmetic of this very case, shown, not assumed
    lane = c1_after(0.52).lanes[0]
    assert (lane.lr, lane.label) == (0.48, "weakly_against")


def test_the_summary_prints_the_ratio_right_beside_the_strength_and_label_of_every_candidate():
    text, output = worked_example()
    assert output["candidates"]
    for candidate in output["candidates"]:
        assert f"{candidate['id']} {candidate['gene_symbol']}" in text
        assert f"LR {candidate['lr']} ({candidate['strength']}; {candidate['label']})" in text
