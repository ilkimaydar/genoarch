"""Property tests for the onset helper (hypothesis). Ages are generated numbers, not records."""
from fractions import Fraction

import yaml
from genoarch_intake.onset import (
    DEFAULT_TABLE_PATH,
    classify_age,
    classify_gestational_age,
    default_onset_table,
    gestational_age_days,
    not_yet_expected,
    parse_iso8601_duration,
    resolve_onset,
)
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

SETTINGS = settings(max_examples=200, deadline=None, suppress_health_check=[HealthCheck.too_slow])
TABLE = default_onset_table()
RAW = yaml.safe_load(DEFAULT_TABLE_PATH.read_text(encoding="utf-8"))
UNIT = {"day": Fraction(1), "week": Fraction(7), "month": Fraction(36525, 1200), "year": Fraction(36525, 100)}


def oracle_covering(domain, value):
    """Every class of a domain whose window holds the value, from the raw YAML and independent arithmetic."""
    found = []
    for row in RAW["classes"]:
        if row["domain"] != domain or row["lower"] is None:
            continue
        low = row["lower"]["value"] * UNIT[row["lower"]["unit"]]
        ok = value > low or (value == low and row["lower"]["inclusive"])
        if ok and row["upper"] is not None:
            high = row["upper"]["value"] * UNIT[row["upper"]["unit"]]
            ok = value < high or (value == high and row["upper"]["inclusive"])
        if ok:
            found.append(row["id"])
    return sorted(found)


PARTS = st.fixed_dictionaries(
    {"Y": st.integers(0, 130), "M": st.integers(0, 24), "W": st.integers(0, 60), "D": st.integers(0, 400)}
)


def duration_text(parts):
    text = "".join(f"{parts[k]}{k}" for k in ("Y", "M", "W", "D") if parts[k])
    return "P" + text if text else "P0D"


@SETTINGS
@given(PARTS)
def test_duration_value_matches_the_arithmetic(parts):
    days = parts["Y"] * UNIT["year"] + parts["M"] * UNIT["month"] + parts["W"] * 7 + parts["D"]
    text = duration_text(parts)
    if days > 130 * UNIT["year"]:
        assert classify_age(text).reason == "AGE_OUT_OF_RANGE"
    else:
        assert parse_iso8601_duration(text) == days


@SETTINGS
@given(st.integers(0, 47482))
def test_covering_matches_the_independent_oracle(days):
    result = classify_age(f"P{days}D")
    assert result.status == "CLASSIFIED"
    assert result.covering == oracle_covering("postnatal", Fraction(days))
    assert result.class_id in result.covering


@SETTINGS
@given(st.integers(0, 47482))
def test_chosen_class_is_covering_and_most_specific(days):
    result = classify_age(f"P{days}D")
    assert result.class_id in result.covering
    chosen = result.class_id
    # no other covering class is a descendant of the chosen one
    assert not any(chosen in TABLE.ancestors(other) for other in result.covering if other != chosen)
    # every covering class that is not the chosen one is an ancestor of it, or a sibling that is wider (or equal and later by id)
    chosen_row = TABLE.get(chosen)
    for other in result.covering:
        if other == chosen:
            continue
        row = TABLE.get(other)
        if other in TABLE.ancestors(chosen):
            continue
        assert row.span is not None
        assert (chosen_row.span is not None) and (chosen_row.span, chosen) <= (row.span, other)


@SETTINGS
@given(st.integers(0, 47482))
def test_every_age_gets_a_postnatal_class(days):
    result = classify_age(f"P{days}D")
    assert result.status == "CLASSIFIED" and TABLE.get(result.class_id).domain == "postnatal"
    assert result.covering and result.age_days == str(days)


@SETTINGS
@given(st.integers(0, 45), st.integers(0, 6))
def test_every_gestational_age_gets_a_gestational_class(weeks, days):
    result = classify_gestational_age(weeks, days)
    assert result.status == "CLASSIFIED" and TABLE.get(result.class_id).domain == "gestational"
    assert result.covering == oracle_covering("gestational", Fraction(gestational_age_days(weeks, days)))
    assert "HP:0030674" in result.covering


@SETTINGS
@given(st.integers(0, 47482))
def test_equal_ages_in_weeks_and_days_agree(days):
    weeks, rest = divmod(days, 7)
    assert classify_age(f"P{weeks}W{rest}D").class_id == classify_age(f"P{days}D").class_id


@SETTINGS
@given(st.text(max_size=50))
def test_any_text_is_handled(text):
    result = classify_age(text)
    assert result.status in ("CLASSIFIED", "NOT_CLASSIFIABLE")
    if result.status == "NOT_CLASSIFIABLE":
        assert result.reason in ("AGE_NOT_PARSEABLE", "AGE_OUT_OF_RANGE") and result.class_id is None and result.age_days is None


JSON_LIKE = st.recursive(
    st.none() | st.booleans() | st.integers() | st.text(max_size=10),
    lambda inner: st.lists(inner, max_size=3) | st.dictionaries(st.text(max_size=8), inner, max_size=3),
    max_leaves=6,
)


@SETTINGS
@given(JSON_LIKE)
def test_any_json_value_is_handled_by_resolve_onset(value):
    result = resolve_onset(value)
    assert result.kind in ("AGE", "GESTATIONAL_AGE", "ONTOLOGY_CLASS", "NONE", "UNSUPPORTED")
    assert (result.status == "NOT_CLASSIFIABLE") == (result.reason is not None)


POSTNATAL = [c.id for c in TABLE.classes if c.domain == "postnatal"]


def raw_lower(class_id):
    row = next(r for r in RAW["classes"] if r["id"] == class_id)
    return row["lower"]["value"] * UNIT[row["lower"]["unit"]], row["lower"]["inclusive"]


@SETTINGS
@given(st.sampled_from(POSTNATAL), st.integers(0, 47482))
def test_not_yet_expected_agrees_with_the_window(class_id, days):
    low, inclusive = raw_lower(class_id)
    assert not_yet_expected(class_id, days) is (days < low or (days == low and not inclusive))


@SETTINGS
@given(st.sampled_from([c for c in POSTNATAL if raw_lower(c)[0] >= 1]))
def test_window_opens_exactly_at_the_lower_limit(class_id):
    low, inclusive = raw_lower(class_id)
    assert not_yet_expected(class_id, low - Fraction(1, 1000)) is True
    assert not_yet_expected(class_id, low) is (not inclusive)
    assert not_yet_expected(class_id, low + Fraction(1, 1000)) is False
