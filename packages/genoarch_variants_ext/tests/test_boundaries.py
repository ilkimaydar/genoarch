"""VER20-22: one test on each side of the edge of five constants and comparisons that no test pinned (tasks T-04, T-07, T-13 and SB1-09).

Each test names the flip it kills in a comment. The sixth edge of the finding, the 2 percent lift failure limit, is pinned by test_lift_limit_unrounded.py
since the fix of VER20-24. Every input is SYNTHETIC.
"""

import pytest
from ext_helpers import StandInCipher
from genoarch_variants_ext import Assumptions, IngestError, ledger_as_of, open_sealed, seal, select_chain
from genoarch_variants_ext.panel import RULE_OF_THREE_TRIALS, choose_eps0, eps0_upper_bound, simulate_valid_files
from genoarch_variants_ext.sealed import MIN_KEY_BYTES

OPEN = Assumptions(legal_review_record="REVIEW-SYN-1")
PANEL = {"GRCh38": {("1", 10 + i): "ACGT"[i % 4] for i in range(200)}, "GRCh37": {("1", 5000 + i): "ACGT"[i % 4] for i in range(200)}}


# --- T-04: the rule of three (RULE_OF_THREE_TRIALS 3000 -> 2999) -----------------------------------------------------------------------------------
def test_the_rule_of_three_flag_turns_on_at_exactly_3000_trials():
    # S02 section 8: no wrong build in n trials gives an upper bound of 3 / n; 0.1 percent needs n of 3000, and 2999 trials give a bound just above it.
    assert RULE_OF_THREE_TRIALS == 3000 and 3 / RULE_OF_THREE_TRIALS <= 0.001 < 3 / (RULE_OF_THREE_TRIALS - 1)
    for n_files, flag in ((2999, False), (3000, True), (3001, True)):
        out = simulate_valid_files(PANEL, "GRCh38", assay="WES", n_files=n_files, hits_per_file=10, eps_true=0.0, seed=1)
        assert out["enough_trials_for_rule_of_three"] is flag, n_files


# --- T-04: the grid pick (g >= upper -> g > upper) -----------------------------------------------------------------------------------------------
def test_a_grid_value_equal_to_the_upper_bound_is_the_one_chosen():
    bound = eps0_upper_bound(100, 0)
    chosen = choose_eps0(100, 0, grid=(0.9, bound))
    assert chosen["eps0"] == bound and chosen["offered"] is True and chosen["upper_bound"] == round(bound, 6)
    assert choose_eps0(100, 0, grid=(bound,))["offered"] is True
    assert choose_eps0(100, 0, grid=(bound - 1e-9,))["offered"] is False  # a grid value below the bound is never chosen


# --- T-13: the key length (MIN_KEY_BYTES 16 -> 8) -----------------------------------------------------------------------------------------------
def test_a_user_held_key_of_15_bytes_is_refused_and_one_of_16_is_not():
    assert MIN_KEY_BYTES == 16
    key15, key16 = bytes(range(32, 47)), bytes(range(32, 48))
    with pytest.raises(IngestError, match="KEY_TOO_SHORT"):
        seal([], {}, key15, StandInCipher(), build="GRCh38", settings=OPEN)
    bundle = seal([], {}, key16, StandInCipher(), build="GRCh38", settings=OPEN)
    assert bundle["manifest"]["n_variants"] == 0
    with pytest.raises(IngestError, match="KEY_TOO_SHORT"):
        open_sealed(bundle, key15, StandInCipher(), settings=OPEN)
    assert open_sealed(bundle, key16, StandInCipher(), settings=OPEN)["records"] == []


# --- SB1-09: the as-of year (year > as_of_year -> year >= as_of_year) -------------------------------------------------------------------------------
def test_a_ledger_row_of_the_as_of_year_is_kept_and_one_of_the_next_year_is_dropped():
    base = {"analysis_scope": "GENE_PANEL", "coverage": "REGION_FILE", "genome_build": "GRCh38", "method": "TARGETED_PANEL"}
    rows = [dict(base, test_id="T01", report_year=2021), dict(base, test_id="T02", report_year=2022), dict(base, test_id="T03", report_year=2023)]
    kept, dropped = ledger_as_of(rows, 2022)
    assert [r["test_id"] for r in kept] == ["T01", "T02"] and dropped == ["T03"]


# --- T-07: the as-of date of a chain (<= -> <, twice) --------------------------------------------------------------------------------------------
def test_a_pinned_chain_dated_on_the_as_of_date_is_the_exact_chain_even_when_another_one_has_the_same_date():
    # Flip `pinned date <= as_of` to `<`: the run falls to the archive branch, which takes the largest hash of the tied date and not the pinned chain.
    manifest = [{"chain_sha256": "a" * 64, "upstream_date": "2013-01-01"}, {"chain_sha256": "b" * 64, "upstream_date": "2013-01-01"}]
    assert select_chain(manifest, "a" * 64, "2013-01-01") == {"as_of": "exact", "chain_sha256": "a" * 64}
    assert select_chain(manifest, "a" * 64, "2012-12-31") == {"as_of": "approximate", "chain_sha256": "a" * 64}  # one day earlier: no chain existed yet


def test_an_archived_chain_dated_on_the_as_of_date_is_the_exact_chain():
    # Flip `archived date <= as_of` to `<`: the archived chain of that very day is not found and the run says approximate.
    manifest = [{"chain_sha256": "a" * 64, "upstream_date": "2013-01-01"}, {"chain_sha256": "b" * 64, "upstream_date": "2026-12-15"}]
    assert select_chain(manifest, "b" * 64, "2013-01-01") == {"as_of": "exact", "chain_sha256": "a" * 64}
    assert select_chain(manifest, "b" * 64, "2012-12-31") == {"as_of": "approximate", "chain_sha256": "b" * 64}
    assert select_chain(manifest, "b" * 64, "2026-12-15") == {"as_of": "exact", "chain_sha256": "b" * 64}
