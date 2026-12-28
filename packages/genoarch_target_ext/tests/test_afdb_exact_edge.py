"""VER22-013: an AlphaFold DB model created on the as-of day is exact for that day; one created the day after is not (section 6 of the S10 spec)."""

from datetime import date, timedelta

from genoarch_target_ext import retrieval

ASOF = date(2026, 6, 30)


def test_a_model_created_on_the_as_of_day_is_exact_and_one_created_the_day_after_is_not():
    assert retrieval.afdb_exact(ASOF, ASOF) is True
    assert retrieval.afdb_exact(ASOF - timedelta(days=1), ASOF) is True
    assert retrieval.afdb_exact(ASOF + timedelta(days=1), ASOF) is False
