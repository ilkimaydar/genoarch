"""VER20-24 (same class as VER20-01): the failure share of a lift is tested against the limit as a ratio, not after it was rounded to six places.

With the limit at 2 percent, 801 failures in 40,049 variants is 2.0000499 percent: above the limit, but it rounded to 0.02 and did not abstain."""

import pytest
from genoarch_variants import QcThresholds
from genoarch_variants_ext import lift_variants, parse_chains

CHAIN = "SYNTHETIC, not a real person\nchain 1000 chrSYN1 200 + 0 120 chrSYN1 300 + 50 170 1\n40 5 0\n75\n"
TARGET = {("SYN1", p): "ACGT"[p % 4] for p in range(51, 171)}
BASE = TARGET[("SYN1", 60)]
GOOD = {"contig": "SYN1", "pos": 10, "ref": BASE, "alt": "A" if BASE != "A" else "C"}  # lifts to 60
BAD = {"contig": "SYN1", "pos": 500, "ref": "A", "alt": "C"}  # no block holds it


def target(contig, pos):
    return TARGET.get((contig, pos))


def lift(good, bad, **kw):
    rows = [dict(GOOD) for _ in range(good)] + [dict(BAD) for _ in range(bad)]
    return lift_variants(rows, parse_chains(CHAIN), target, chain_sha256="0" * 64, source_build="GRCh37", **kw)


def test_the_premise_of_the_band_is_that_the_rounded_share_equals_the_limit_while_the_ratio_is_above_it():
    assert round(801 / 40049, 6) == 0.02 and 801 / 40049 > 0.02
    assert 800 / 40049 < 0.02 and 1 / 50 == 0.02


def test_a_share_just_above_two_percent_abstains_although_it_rounds_to_the_limit():
    out = lift(40049 - 801, 801)
    assert out["status"] == "abstained" and out["variants"] == [] and out["abstention"]["code"] == "LIFT_FAILURE"
    assert out["lift"]["rate"] == 0.02 and out["rates"]["total"] == 0.02  # what is reported stays rounded to six places
    assert out["counts"]["attempted"] == 40049 and out["counts"]["failed"] == 801


def test_exactly_two_percent_and_a_hair_under_it_still_lift():
    exact = lift(49, 1)  # 1 of 50
    assert exact["status"] == "lifted" and len(exact["variants"]) == 49
    under = lift(40049 - 800, 800)  # 1.9975 percent
    assert under["status"] == "lifted" and under["abstention"] is None


def test_the_limit_is_the_threshold_of_the_run_and_another_value_changes_the_answer():
    assert lift(40049 - 801, 801, th=QcThresholds(lift_fail_max=0.03))["status"] == "lifted"
    assert lift(2, 1, th=QcThresholds(lift_fail_max=0.333333))["status"] == "abstained"  # 1 of 3 is above 0.333333 though it rounds to it
    assert lift(2, 1, th=QcThresholds(lift_fail_max=0.34))["status"] == "lifted"


@pytest.mark.parametrize("good,bad", [(2, 1), (97, 3), (0, 1)])
def test_a_clear_excess_still_abstains_and_a_clean_set_still_lifts(good, bad):
    assert lift(good, bad)["status"] == "abstained"
    assert lift(60, 0)["status"] == "lifted"
