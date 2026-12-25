"""Canonical JSON and digests (the provenance package's copy of the rule) and its agreement with the other packages."""
import hashlib
import hmac
import json
import random

import pytest
from genoarch_prov import (
    MAX_DEPTH,
    canonical_float,
    canonical_json,
    exceeds_depth,
    hmac_sha256_hex,
    is_hex64,
    is_iso_date,
    parse_utc_timestamp,
    sha256_hex,
)


def test_keys_are_sorted_and_the_text_is_compact():
    assert canonical_json({"b": 1, "a": [1, 2], "c": {"z": None, "y": True}}) == '{"a":[1,2],"b":1,"c":{"y":true,"z":null}}'


def test_unicode_text_is_written_raw_and_control_characters_are_escaped():
    assert canonical_json({"k": "\u00e9"}) == '{"k":"\u00e9"}'
    assert canonical_json("a\n\x1f") == '"a\\n\\u001f"'


def test_keys_are_ordered_by_utf16_code_units():
    assert canonical_json({"\uffff": 2, "\U0001f600": 1, "a": 0}) == '{"a":0,"\U0001f600":1,"\uffff":2}'


@pytest.mark.parametrize("value,text", [
    (0.1, "0.1"), (0.1 + 0.2, "0.30000000000000004"), (100.0, "100"), (1.0, "1"), (-0.0, "0"), (1e-6, "0.000001"), (1e-7, "1e-7"), (1.5e-7, "1.5e-7"),
    (1e20, "100000000000000000000"), (1e21, "1e+21"), (1.5e21, "1.5e+21"), (5e-324, "5e-324"), (1.7976931348623157e308, "1.7976931348623157e+308"),
    (-2.5, "-2.5"), (4.4027214273510625e-16, "4.4027214273510625e-16"),
])
def test_floats_follow_the_ecmascript_number_to_string_rule(value, text):
    assert canonical_float(value) == text and canonical_json(value) == text


def test_an_integral_float_and_an_int_are_the_same_bytes_and_big_ints_stay_exact():
    assert canonical_json(2.0) == canonical_json(2) and canonical_json(2**70) == str(2**70)


def test_tuples_are_arrays():
    assert sha256_hex((1, 2)) == sha256_hex([1, 2])


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), -float("inf")])
def test_non_finite_numbers_are_refused(bad):
    with pytest.raises(ValueError):
        canonical_json({"x": bad})
    with pytest.raises(ValueError):
        canonical_float(bad)


@pytest.mark.parametrize("bad", [{1, 2}, b"bytes", object(), 1 + 2j])
def test_unsupported_types_are_refused(bad):
    with pytest.raises(TypeError):
        canonical_json([bad])


def test_non_string_keys_are_refused_and_the_path_is_named():
    with pytest.raises(TypeError, match=r"\$\.a"):
        canonical_json({"a": {1: "x"}})


def test_a_lone_surrogate_and_excess_nesting_are_refused():
    with pytest.raises(ValueError):
        canonical_json("\ud800")
    deep = []
    for _ in range(65):
        deep = [deep]
    with pytest.raises(ValueError, match="deeper than 64"):
        canonical_json(deep)


def test_sha256_and_hmac_match_the_standard_library_on_the_canonical_bytes():
    assert sha256_hex({"a": 1}) == hashlib.sha256(b'{"a":1}').hexdigest()
    assert hmac_sha256_hex({"a": 1}, b"k" * 16) == hmac.new(b"k" * 16, b'{"a":1}', hashlib.sha256).hexdigest()


@pytest.mark.parametrize("value,expected", [("a" * 64, True), ("0123456789abcdef" * 4, True), ("A" * 64, False), ("a" * 63, False), ("a" * 65, False),
                                            ("a" * 63 + "\n", False), (None, False), (5, False), ("g" * 64, False)])
def test_is_hex64(value, expected):
    assert is_hex64(value) is expected


def random_value(rng, depth=0):
    kinds = ["int", "float", "str", "bool", "none"] + (["list", "dict"] if depth < 3 else [])
    kind = rng.choice(kinds)
    if kind == "int":
        return rng.randint(-10**20, 10**20)
    if kind == "float":
        return rng.choice([rng.random() * 10 ** rng.randint(-25, 25), float(rng.randint(-1000, 1000)), 0.1, 1e21, 1e-7])
    if kind == "str":
        return "".join(rng.choice("ab \u00e9\u4e2d\U0001f600\n\"\\\x01") for _ in range(rng.randint(0, 6)))
    if kind == "bool":
        return rng.random() < 0.5
    if kind == "none":
        return None
    if kind == "list":
        return [random_value(rng, depth + 1) for _ in range(rng.randint(0, 4))]
    return {rng.choice(["a", "b", "\u00e9", "\U0001f600", "z"]) + str(i): random_value(rng, depth + 1) for i in range(rng.randint(0, 4))}


@pytest.mark.parametrize("seed", range(40))
def test_canonical_text_is_valid_json_and_stable_under_a_round_trip(seed):
    value = random_value(random.Random(seed))
    text = canonical_json(value)
    again = json.loads(text)
    assert canonical_json(again) == text and sha256_hex(again) == sha256_hex(value)


def test_the_provenance_and_dag_copies_agree():
    dag = pytest.importorskip("genoarch_dag")
    rng = random.Random(7)
    for _ in range(200):
        value = random_value(rng)
        assert canonical_json(value) == dag.canonical_json(value)
        assert sha256_hex(value) == dag.sha256_hex(value)
    assert hmac_sha256_hex({"x": 1.5}, b"k" * 16) == dag.hmac_sha256_hex({"x": 1.5}, b"k" * 16)


def test_the_provenance_copy_agrees_with_the_schema_package_when_it_is_present():
    schema = pytest.importorskip("genoarch_schema.canonical")
    rng = random.Random(8)
    for _ in range(200):
        value = random_value(rng)
        assert canonical_json(value) == schema.canonical_json(value)
    assert hmac_sha256_hex({"x": 1.5}, b"k" * 16) == schema.hmac_sha256_hex({"x": 1.5}, b"k" * 16)


def test_hypothesis_round_trips_arbitrary_json_like_values():
    hypothesis = pytest.importorskip("hypothesis")
    strategies = pytest.importorskip("hypothesis.strategies")
    leaf = (strategies.none() | strategies.booleans() | strategies.integers(min_value=-(2**70), max_value=2**70) | strategies.text(max_size=8)
            | strategies.floats(allow_nan=False, allow_infinity=False))
    values = strategies.recursive(
        leaf, lambda inner: strategies.lists(inner, max_size=4) | strategies.dictionaries(strategies.text(max_size=4), inner, max_size=4), max_leaves=12)

    @hypothesis.given(values)
    def check(value):
        text = canonical_json(value)
        assert canonical_json(json.loads(text)) == text

    check()


@pytest.mark.parametrize("text,expected", [
    ("2026-12-23T10:00:00Z", (2026, 12, 23, 10, 0, 0, 0)),
    ("2026-12-23T10:00:00.5Z", (2026, 12, 23, 10, 0, 0, 500000)),
    ("2026-12-23T10:00:00.123456Z", (2026, 12, 23, 10, 0, 0, 123456)),
    ("2028-02-29T23:59:59.999999Z", (2028, 2, 29, 23, 59, 59, 999999)),
    ("0001-01-01T00:00:00Z", (1, 1, 1, 0, 0, 0, 0)),
])
def test_parse_utc_timestamp_reads_real_times_into_comparable_tuples(text, expected):
    assert parse_utc_timestamp(text) == expected


@pytest.mark.parametrize("text", [
    "2026-12-23", "2026-12-23T10:00:00", "2026-12-23T10:00:00+00:00", "2026-12-23T10:00:00z", "2026-12-23t10:00:00Z", "2026-13-01T00:00:00Z",
    "2026-02-29T00:00:00Z", "2026-04-31T00:00:00Z", "2026-12-23T24:00:00Z", "2026-12-23T10:60:00Z", "2026-12-23T10:00:60Z", "0000-01-01T00:00:00Z",
    "2026-12-23T10:00:00.1234567Z", "2026-12-23T10:00:00.Z", "2026-12-23T10:00:00Z\n", " 2026-12-23T10:00:00Z", "\u0662\u0660\u0662\u0666-12-23T10:00:00Z",
    "", None, 5, b"2026-12-23T10:00:00Z", ["2026-12-23T10:00:00Z"],
])
def test_parse_utc_timestamp_refuses_anything_else(text):
    assert parse_utc_timestamp(text) is None


def test_parsed_timestamps_order_like_the_times_they_name():
    earlier, later = parse_utc_timestamp("2026-12-23T10:00:00.999999Z"), parse_utc_timestamp("2026-12-23T10:00:01Z")
    assert earlier < later and parse_utc_timestamp("2026-12-23T10:00:00Z") == parse_utc_timestamp("2026-12-23T10:00:00.000000Z")


@pytest.mark.parametrize("value", ["2026-12-23", "2028-02-29", "0001-01-01", "9999-12-31"])
def test_is_iso_date_accepts_real_calendar_dates(value):
    assert is_iso_date(value) is True


@pytest.mark.parametrize("value", ["2026-02-29", "2026-13-01", "2026-00-10", "2026-12-00", "2026-12-32", "26-12-23", "2026-1-5", "20261223", "2026-12-23\n",
                                   "2026-12-23T00:00:00Z", "\u0662\u0660\u0662\u0666-\u0661\u0662-\u0662\u0663", "", None, 20261223, ["2026-12-23"]])
def test_is_iso_date_refuses_anything_else(value):
    assert is_iso_date(value) is False


def nested(depth, leaf=None):
    value = {} if leaf is None else leaf
    for _ in range(depth):
        value = {"a": value}
    return value


def test_exceeds_depth_has_the_boundary_that_canonical_json_refuses():
    assert MAX_DEPTH == 64
    for leaf in (None, 1, "x", [], [1], {}, {"k": 1.5}):
        for depth in range(MAX_DEPTH - 3, MAX_DEPTH + 4):
            value = nested(depth, leaf)
            try:
                canonical_json(value)
                refused = False
            except ValueError:
                refused = True
            assert exceeds_depth(value) is refused, (leaf, depth)


def test_exceeds_depth_counts_lists_and_tuples_and_takes_a_limit():
    assert exceeds_depth([[[[1]]]], limit=3) is True and exceeds_depth([[[[1]]]], limit=4) is False
    assert exceeds_depth((((1,),),), limit=2) is True and exceeds_depth(5) is False and exceeds_depth([]) is False
    assert exceeds_depth({"a": [1, {"b": 2}]}) is False


def test_exceeds_depth_is_safe_on_a_huge_nesting_and_on_a_structure_that_contains_itself():
    assert exceeds_depth(nested(200_000)) is True
    loop: list = []
    loop.append(loop)
    assert exceeds_depth(loop) is True
    assert exceeds_depth([list(range(1000))] * 50) is False  # wide is fine
