import hashlib
import json

import pytest
from genoarch_dossier.canonical import canonical_json, decimal_of, format_number, pretty_json, sha256_hex


def test_canonical_json_is_compact_sorted_and_keeps_unicode():
    assert canonical_json({"b": 1, "a": ["\u2014", None, True]}) == '{"a":["\u2014",null,true],"b":1}'


def test_pretty_json_is_sorted_indented_and_ends_with_one_newline():
    text = pretty_json({"b": 1, "a": {"c": 2}})
    assert text == '{\n  "a": {\n    "c": 2\n  },\n  "b": 1\n}\n'
    assert not text.endswith("\n\n")


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf")])
def test_canonical_forms_refuse_non_finite_numbers(bad):
    with pytest.raises(ValueError):
        canonical_json({"x": bad})
    with pytest.raises(ValueError):
        pretty_json([bad])


def test_sha256_hex_of_text_and_of_json_values():
    assert sha256_hex("abc") == hashlib.sha256(b"abc").hexdigest()
    value = {"b": [1, 2], "a": "x"}
    assert sha256_hex(value) == hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()
    assert sha256_hex({"a": "x", "b": [1, 2]}) == sha256_hex(value)


@pytest.mark.parametrize(
    ("value", "text"),
    [
        (0, "0"),
        (7, "7"),
        (-3, "-3"),
        (0.5, "0.5"),
        (3.0, "3.0"),
        (0.00001, "0.00001"),
        (1e22, "10000000000000000000000"),
        (-0.08, "-0.08"),
        (0.1 + 0.2, "0.30000000000000004"),
        (73.88, "73.88"),
    ],
)
def test_format_number_is_exact_and_never_uses_an_exponent(value, text):
    assert format_number(value) == text
    assert "e" not in text.lower()


@pytest.mark.parametrize("bad", [True, False, "1", None, [1]])
def test_format_number_refuses_what_is_not_a_number(bad):
    with pytest.raises(TypeError):
        format_number(bad)


@pytest.mark.parametrize("bad", [float("nan"), float("inf")])
def test_format_number_refuses_non_finite(bad):
    with pytest.raises(ValueError):
        format_number(bad)


def test_decimal_of_treats_equal_values_as_equal():
    assert decimal_of(0.17) == decimal_of(0.170) == decimal_of(17) / 100
    assert decimal_of(100) == decimal_of(100.0)
    assert decimal_of(0.1) != decimal_of(0.2)


def test_canonical_json_round_trips():
    value = {"k": [1, 2.5, "x", None, {"z": False}]}
    assert json.loads(canonical_json(value)) == value
