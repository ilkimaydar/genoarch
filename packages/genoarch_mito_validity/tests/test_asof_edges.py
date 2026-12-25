"""Sub-step 4c, the as-of views pinned at their three edges (SB3 section 5: "exact only from an archived pin on or before the date"). SYNTHETIC data only.

A flip of the comparator at the edge itself left the whole suite green for each of the three: the launch day of the database, an archive pinned on the as-of
day, and a row evaluated on the as-of day. Each test gives the day before, the day itself, and checks the view word or the rows.
"""

from __future__ import annotations

from datetime import date, timedelta

from genoarch_mito_validity import select_view
from genoarch_mito_validity.validity import GENCC_BETA

from ._helpers import make_archive, make_store, sb3_rows

ONE_DAY = timedelta(days=1)


def test_a_date_on_the_launch_day_of_the_database_is_not_refused_and_the_day_before_is():
    store = make_store(admitted=True)
    assert select_view(store, GENCC_BETA)[0] == "approximate"
    assert select_view(store, GENCC_BETA - ONE_DAY)[0] == "refused"


def test_an_archive_pinned_on_the_as_of_day_is_exact_and_the_day_before_it_is_not():
    store = make_store(archives=(make_archive("2023-06-01", sb3_rows()),))
    assert select_view(store, date(2023, 6, 1))[0] == "exact"
    assert select_view(store, date(2023, 5, 31))[0] == "refused"


def test_the_row_date_filter_keeps_a_row_evaluated_on_the_as_of_day_and_drops_it_the_day_before():
    rows = sb3_rows()
    day = date.fromisoformat(rows[0].evaluated)
    assert day > GENCC_BETA
    store = make_store(rows=rows, admitted=True)
    assert rows[0] in select_view(store, day)[1]
    assert rows[0] not in select_view(store, day - ONE_DAY)[1]
