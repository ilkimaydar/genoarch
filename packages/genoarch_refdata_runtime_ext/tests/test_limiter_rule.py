"""Which rate-limit rule the limiter follows (VER20-06). SF6 section 4.3 gives halving, additive recovery and an overriding `Retry-After`; SF5 section 7 gives
a back-off of 2, 4, 8 and 16 seconds. The limiter follows the first and holds no fixed schedule; the README says so and names the open choice."""

from __future__ import annotations

from pathlib import Path

from genoarch_dag import FakeClock
from genoarch_refdata_runtime_ext import SharedLimiter

README = Path(__file__).resolve().parents[1] / "README.md"


def test_a_429_without_retry_after_halves_the_rate_and_sets_no_fixed_wait():
    limiter = SharedLimiter(FakeClock())
    for expected in (4.0, 2.0):  # two answers in a row stay under the block count of three
        limiter.report_response("ensembl_rest", 429)
        assert limiter.rate("ensembl_rest") == expected
        assert limiter.acquire("ensembl_rest").reason != "retry_after"  # a fixed 2, 4, 8, 16 second schedule would show here


def test_the_readme_names_both_rules_and_says_the_choice_is_open():
    text = README.read_text(encoding="utf-8")
    assert "back off 2, 4, 8, 16 seconds" in text and "SF6 section 4.3" in text and "holds no fixed 2, 4, 8, 16 second schedule" in text
    assert "UNVERIFIED and open" in text
