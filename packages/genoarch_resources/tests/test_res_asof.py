"""Tests for as-of selection: newest release dated on or before (or strictly before) a day, never substituting."""

from dataclasses import FrozenInstanceError
from datetime import date, timedelta

import pytest
from genoarch_resources import AmbiguousReleaseError, NoSnapshotError, Pin, Selection, pick_per_series, select_release
from genoarch_resources.asof import ON_OR_BEFORE, RULES, STRICTLY_BEFORE, check_rule, qualifies
from hypothesis import given, settings
from hypothesis import strategies as st

SETTINGS = settings(derandomize=True, database=None, deadline=None, max_examples=80)
DIGEST = "a" * 64


@pytest.fixture
def releases(make_resource):
    return [
        make_resource(id="R-1", series="s", release_date=date(2024, 1, 1)),
        make_resource(id="R-2", series="s", release_date=date(2025, 1, 1)),
        make_resource(id="R-3", series="s", release_date=date(2026, 1, 1)),
        make_resource(id="R-U", series="s"),
    ]


def test_a_selection_records_the_choice_and_cannot_be_changed(releases):
    chosen = select_release(releases, date(2025, 6, 1))
    assert isinstance(chosen, Selection)
    assert (chosen.resource.id, chosen.asof, chosen.rule, chosen.snapshot_gap_days) == ("R-2", date(2025, 6, 1), ON_OR_BEFORE, 151)
    with pytest.raises(FrozenInstanceError):
        chosen.rule = STRICTLY_BEFORE  # type: ignore[misc]


def test_picks_the_newest_release_not_after_the_day(releases):
    pick = select_release(releases, date(2025, 6, 1))
    assert pick.resource.id == "R-2"
    assert pick.snapshot_gap_days == (date(2025, 6, 1) - date(2025, 1, 1)).days
    assert pick.rule == ON_OR_BEFORE


def test_on_or_before_keeps_a_release_dated_on_the_day_and_strictly_before_does_not(releases):
    assert select_release(releases, date(2025, 1, 1)).resource.id == "R-2"
    assert select_release(releases, date(2025, 1, 1), STRICTLY_BEFORE).resource.id == "R-1"
    assert select_release(releases, date(2025, 1, 1)).snapshot_gap_days == 0


def test_undated_releases_are_never_eligible(releases):
    assert select_release(releases, date(2999, 1, 1)).resource.id == "R-3"
    assert not qualifies(None, date(2026, 1, 1), ON_OR_BEFORE)


def test_no_release_raises_the_sf5_code_and_names_the_earliest_held(releases):
    with pytest.raises(NoSnapshotError) as caught:
        select_release(releases, date(2023, 12, 31))
    error = caught.value
    assert error.code == "ASOF_NO_SNAPSHOT"
    assert "on or before" in str(error) and "2024-01-01" in str(error) and "2023-12-31" in str(error)
    assert error.earliest == date(2024, 1, 1) and error.resource == "s"


def test_strictly_before_message_says_before(releases):
    with pytest.raises(NoSnapshotError) as caught:
        select_release(releases, date(2024, 1, 1), STRICTLY_BEFORE)
    assert "dated before that day" in str(caught.value)


def test_no_dated_history_is_said_plainly(make_resource):
    with pytest.raises(NoSnapshotError) as caught:
        select_release([make_resource(id="R-U", series="s")], date(2026, 1, 1))
    assert caught.value.earliest is None and "keeps no dated history" in str(caught.value)


def test_empty_input_raises_no_snapshot_with_the_label():
    with pytest.raises(NoSnapshotError) as caught:
        select_release([], date(2026, 1, 1), label="thing")
    assert caught.value.resource == "thing"


def test_two_releases_with_the_newest_date_are_ambiguous(make_resource):
    rows = [make_resource(id="R-1", series="s", release_date=date(2025, 1, 1)), make_resource(id="R-2", series="s", release_date=date(2025, 1, 1))]
    with pytest.raises(AmbiguousReleaseError) as caught:
        select_release(rows, date(2026, 1, 1))
    assert "R-1" in str(caught.value) and "R-2" in str(caught.value)


def test_require_pins_skips_releases_that_cannot_be_fetched(make_resource):
    pin = Pin(path="a", sha256=DIGEST, size=1)
    rows = [make_resource(id="R-1", series="s", release_date=date(2024, 1, 1), pins=(pin,)), make_resource(id="R-2", series="s", release_date=date(2025, 1, 1))]
    assert select_release(rows, date(2026, 1, 1)).resource.id == "R-2"
    assert select_release(rows, date(2026, 1, 1), require_pins=True).resource.id == "R-1"
    with pytest.raises(NoSnapshotError):
        select_release(rows, date(2023, 1, 1), require_pins=True)


def test_rule_names_are_checked():
    assert RULES == (ON_OR_BEFORE, STRICTLY_BEFORE)
    assert check_rule(ON_OR_BEFORE) == ON_OR_BEFORE
    with pytest.raises(ValueError):
        check_rule("after")
    with pytest.raises(ValueError):
        select_release([], date(2026, 1, 1), "nearest")


def test_pick_per_series_reduces_each_series_and_drops_empty_ones(make_resource, releases):
    other = [make_resource(id="O-1", release_date=date(2030, 1, 1)), make_resource(id="P-1", series="p", release_date=date(2020, 1, 1))]
    picks = pick_per_series(releases + other, date(2026, 6, 1))
    assert [(p.resource.id) for p in picks] == ["R-3", "P-1"] or [(p.resource.id) for p in picks] == ["P-1", "R-3"]
    assert {p.resource.id for p in picks} == {"R-3", "P-1"}


@given(
    st.lists(st.dates(min_value=date(2000, 1, 1), max_value=date(2030, 12, 31)), min_size=1, max_size=8, unique=True),
    st.dates(min_value=date(2000, 1, 1), max_value=date(2030, 12, 31)),
    st.sampled_from(RULES),
)
@SETTINGS
def test_selection_is_the_maximum_eligible_date(dates, asof, rule):
    from genoarch_resources import Resource

    rows = [Resource(id=f"R-{i}", name="n", series="s", release_date=d) for i, d in enumerate(dates)]
    eligible = [d for d in dates if (d <= asof if rule == ON_OR_BEFORE else d < asof)]
    if not eligible:
        with pytest.raises(NoSnapshotError):
            select_release(rows, asof, rule)
        return
    pick = select_release(rows, asof, rule)
    assert pick.resource.release_date == max(eligible)
    assert pick.snapshot_gap_days == (asof - max(eligible)).days
    assert pick.snapshot_gap_days >= (0 if rule == ON_OR_BEFORE else 1)
    assert asof - timedelta(days=pick.snapshot_gap_days) == max(eligible)
