"""Dates and ages: written forms, parsing, the two-digit-year guess, invalid dates, bands and the way a band is never read as an age again."""
import datetime as dt
import json
import re

import pytest
from genoarch_privacy.temporal import (
    AGE_RULES,
    DATE_RULES,
    TWO_DIGIT_YEAR_PIVOT,
    band_text,
    find_ages,
    find_dates,
    month_number,
    temporal_manifest,
)

from ._golden import assert_golden

FULL = [
    ("seen 2026-03-14 at clinic", "2026-03-14", dt.date(2026, 3, 14)),
    ("2026-03-14T10:00:00Z", "2026-03-14T10:00:00Z", dt.date(2026, 3, 14)),
    ("2026-03-14 10:00", "2026-03-14 10:00", dt.date(2026, 3, 14)),
    ("on 14/03/2026", "14/03/2026", dt.date(2026, 3, 14)),
    ("on 03/14/2026", "03/14/2026", dt.date(2026, 3, 14)),
    ("on 14/03/26", "14/03/26", dt.date(2026, 3, 14)),
    ("March 14, 2026", "March 14, 2026", dt.date(2026, 3, 14)),
    ("Mar. 14th, 2026", "Mar. 14th, 2026", dt.date(2026, 3, 14)),
    ("14 March 2026", "14 March 2026", dt.date(2026, 3, 14)),
    ("14th of March 2026", "14th of March 2026", dt.date(2026, 3, 14)),
    ("on 2/29/2024", "2/29/2024", dt.date(2024, 2, 29)),
]


@pytest.mark.parametrize(("text", "surface", "expected"), FULL)
def test_a_full_date_is_read_and_becomes_an_offset(text, surface, expected):
    hits = [h for h in find_dates(text) if text[h.start:h.end] == surface]
    assert len(hits) == 1
    assert hits[0].cls == "DATE"
    assert hits[0].action == "offset"
    assert hits[0].value == ("date", expected)


@pytest.mark.parametrize(
    ("text", "surface", "year"),
    [("on 04/05/2026", "04/05/2026", 2026), ("on 05.04.2026", "05.04.2026", 2026), ("in March 2026", "March 2026", 2026)],
)
def test_a_date_that_is_ambiguous_or_has_no_day_keeps_only_the_year(text, surface, year):
    (hit,) = [h for h in find_dates(text) if text[h.start:h.end] == surface]
    assert (hit.action, hit.value) == ("replace", ("year", year))


@pytest.mark.parametrize("text", ["March 14", "14 March", "3 May", "Feb 29"])
def test_a_date_with_no_year_is_replaced_and_says_so(text):
    (hit,) = find_dates(text)
    assert (hit.cls, hit.action, hit.value) == ("DATE", "replace", ("none", None))


@pytest.mark.parametrize("text", ["2026-13-01", "2026-02-30", "31/04/2026", "13/13/2026", "Feb 30"])
def test_a_date_that_does_not_exist_is_unresolved_not_guessed(text):
    (hit,) = find_dates(text)
    assert (hit.cls, hit.action, hit.value) == ("UNRESOLVED", "review", None)
    assert hit.rule.endswith("-invalid")


@pytest.mark.parametrize("text", ["5 mg", "May 5 mg", "12 Marching", "1/2/3", "version 2.3", "a ratio of 3:4", "12 months"])
def test_text_that_is_not_a_date_is_left_alone(text):
    assert find_dates(text) == []


def test_two_digit_years_follow_the_stated_pivot():
    assert TWO_DIGIT_YEAR_PIVOT == 30
    assert find_dates("on 14/03/30")[0].value == ("date", dt.date(2030, 3, 14))
    assert find_dates("on 14/03/31")[0].value == ("date", dt.date(1931, 3, 14))
    assert find_dates("on 14/03/00")[0].value == ("date", dt.date(2000, 3, 14))


def test_a_time_is_dropped_with_its_date():
    text = "created 2026-03-14T10:00:00.250+01:00 ok"
    (hit,) = find_dates(text)
    assert text[hit.start:hit.end] == "2026-03-14T10:00:00.250+01:00"


def test_month_names_and_abbreviations_agree():
    names = ("January", "Feb", "march", "Apr.", "MAY", "June", "Jul", "August", "Sept", "Oct", "November", "Dec")
    assert [month_number(m) for m in names] == list(range(1, 13))


def test_dates_inside_a_longer_token_are_still_found_but_not_cut_from_digits():
    text = "id 12026-03-141"
    assert find_dates(text) == []


AGES = [
    ("Age 7 y", "7 y", 7), ("7y", "7y", 7), ("7 yo", "7 yo", 7), ("7 y.o.", "7 y.o.", 7), ("7 years old", "7 years old", 7),
    ("7-year-old", "7-year-old", 7), ("7 YEARS OLD", "7 YEARS OLD", 7), ("18 months old", "18 months old", 1), ("a 24-month-old", "24-month-old", 2),
    ("3 weeks old", "3 weeks old", 0), ("5 days old", "5 days old", 0), ("at 3 years", "3 years", 3), ("aged 12 months", "12 months", 1),
    ("age: 12 months", "12 months", 1), ("age 7", "7", 7), ("aged: 7", "7", 7), ("Age 89", "89", 89), ("Age 90", "90", 90),
    ("95 years old", "95 years old", 95),
    ("0 years old", "0 years old", 0), ("at 24 months", "24 months", 2),
]


@pytest.mark.parametrize(("text", "surface", "years"), AGES)
def test_an_age_is_found_with_its_value_in_whole_years(text, surface, years):
    (hit,) = find_ages(text)
    assert text[hit.start:hit.end] == surface
    assert (hit.cls, hit.action, hit.value) == ("AGE", "band", ("age", years))


@pytest.mark.parametrize(
    "text", ["age 7 mg", "age 1.5", "aged 10-12", "126 years old", "10-15 y", "5-9 y", "90+ y", "by 6 weeks", "7 Y", "seizures 7 times", "at 3 pm"],
)
def test_text_that_is_not_an_age_is_left_alone(text):
    assert find_ages(text) == []


def test_the_span_of_an_age_is_the_number_and_unit_without_the_context_word():
    text = "She was seen at 3 years."
    (hit,) = find_ages(text)
    assert text[hit.start:hit.end] == "3 years"


def test_two_forms_of_one_age_start_together_and_resolve_to_the_longer_span():
    text = "She was seen at 3 years of age."
    surfaces = sorted(text[h.start:h.end] for h in find_ages(text))
    assert surfaces == ["3 years", "3 years of age"]
    from genoarch_privacy.detect import resolve

    (kept,) = resolve(find_ages(text))
    assert text[kept.start:kept.end] == "3 years of age"


@pytest.mark.parametrize(
    ("years", "band"),
    [(0, "0-4 y"), (4, "0-4 y"), (5, "5-9 y"), (9, "5-9 y"), (10, "10-14 y"), (44, "40-44 y"), (85, "85-89 y"), (89, "85-89 y"), (90, "90+ y"), (125, "90+ y")],
)
def test_band_boundaries(years, band):
    assert band_text(years) == band


@pytest.mark.parametrize("prefix", ["", "age ", "Age: ", "aged ", "at "])
def test_a_band_is_never_read_as_an_age_again(prefix):
    for years in range(130):
        text = prefix + band_text(years)
        assert find_ages(text) == [], text


def test_the_ninety_plus_band_is_not_read_again_after_the_word_age():
    assert find_ages("age 90+ y") == []


def test_ids_are_unique_and_every_pattern_compiles():
    for rules in (DATE_RULES, AGE_RULES):
        ids = [r.id for r in rules]
        assert len(ids) == len(set(ids))
        for rule in rules:
            compiled = re.compile(rule.pattern, re.IGNORECASE if "i" in rule.flags else 0)
            assert 0 <= rule.group <= compiled.groups
            assert r"\d" not in rule.pattern and "(?P" not in rule.pattern and "(?i" not in rule.pattern


def test_the_manifest_matches_the_golden_file():
    manifest = temporal_manifest()
    assert [r["id"] for r in manifest["date_rules"]] == [r.id for r in DATE_RULES]
    assert [r["id"] for r in manifest["age_rules"]] == [r.id for r in AGE_RULES]
    assert manifest["two_digit_year_pivot"] == TWO_DIGIT_YEAR_PIVOT
    assert_golden("temporal_manifest.json", json.dumps(manifest, indent=2, sort_keys=True, ensure_ascii=False) + "\n")


def test_detection_is_deterministic():
    text = "Seen 14 March 2026 and again 2026-04-02, aged 7, then 18 months old."
    assert find_dates(text) == find_dates(text)
    assert find_ages(text) == find_ages(text)
