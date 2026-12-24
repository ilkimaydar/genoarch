"""Canonical JSON, digests, seeds and idempotency keys (SF6 sections 4.1 and 4.5)."""
import hashlib
import hmac

import pytest
from genoarch_dag import (
    Hasher,
    KeyedHasher,
    PlainHasher,
    canonical_float,
    canonical_json,
    derive_seed,
    hmac_sha256_hex,
    idempotency_key,
    normalise,
    sha256_hex,
)


def test_canonical_json_sorts_keys_and_is_compact():
    assert canonical_json({"b": 1, "a": [1, 2]}) == '{"a":[1,2],"b":1}'


def test_canonical_json_keeps_unicode_text():
    assert canonical_json({"k": "\u00e9"}) == '{"k":"\u00e9"}'


def test_an_integral_float_and_the_int_of_the_same_value_hash_alike_and_other_floats_differ():
    assert canonical_json(1.0) == canonical_json(1) == "1" and sha256_hex(2.0) == sha256_hex(2) and canonical_json(-0.0) == "0"
    assert canonical_json(1.5) != canonical_json(1) and canonical_json(1.0000000000000002) == "1.0000000000000002"


@pytest.mark.parametrize("value,text", [
    (0.1, "0.1"), (0.1 + 0.2, "0.30000000000000004"), (100.0, "100"), (123456.789, "123456.789"), (1e-6, "0.000001"), (1.5e-6, "0.0000015"),
    (1e-7, "1e-7"), (1.5e-7, "1.5e-7"), (2.5e-5, "0.000025"), (1e15, "1000000000000000"), (1e20, "100000000000000000000"),
    (1.2345678901234568e20, "123456789012345680000"), (1e21, "1e+21"), (1.5e21, "1.5e+21"), (5e-324, "5e-324"),
    (1.7976931348623157e308, "1.7976931348623157e+308"), (-2.5, "-2.5"), (-1e-7, "-1e-7"), (4.4027214273510625e-16, "4.4027214273510625e-16"),
])
def test_floats_are_written_by_the_ecmascript_number_to_string_rule(value, text):
    assert canonical_float(value) == text and canonical_json([value]) == f"[{text}]"


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), -float("inf")])
def test_canonical_float_refuses_non_finite_numbers(bad):
    with pytest.raises(ValueError):
        canonical_float(bad)


def test_keys_are_ordered_by_utf16_code_units_not_by_code_point():
    # U+1F600 is the surrogate pair D83D DE00 in UTF-16, which sorts before U+FFFF; by code point it would come after it
    assert canonical_json({"\uffff": 2, "\U0001f600": 1, "a": 0}) == '{"a":0,"\U0001f600":1,"\uffff":2}'


def test_control_characters_are_escaped_and_other_text_is_raw():
    assert canonical_json("a\n\x1f\x7f\u2028\"\\") == '"a\\n\\u001f\x7f\u2028\\"\\\\"'


def test_a_lone_surrogate_is_refused():
    with pytest.raises(ValueError):
        canonical_json("\ud800")


def test_nesting_is_limited_to_sixty_four_levels():
    ok = bad = []
    for _ in range(64):
        ok = [ok]
    for _ in range(65):
        bad = [bad]
    assert canonical_json(ok).count("[") == 65
    with pytest.raises(ValueError, match="deeper than 64"):
        canonical_json(bad)


def test_big_integers_stay_exact():
    assert canonical_json(2**70) == str(2**70) and canonical_json(-(2**63)) == str(-(2**63))


def test_hmac_matches_the_standard_library_on_the_canonical_bytes():
    assert hmac_sha256_hex({"a": 1}, b"k" * 16) == hmac.new(b"k" * 16, b'{"a":1}', hashlib.sha256).hexdigest()


def test_tuple_and_list_hash_alike():
    assert sha256_hex((1, 2)) == sha256_hex([1, 2])


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), -float("inf")])
def test_non_finite_numbers_are_refused(bad):
    with pytest.raises(ValueError):
        canonical_json({"x": bad})


def test_non_string_keys_are_refused():
    with pytest.raises(TypeError):
        canonical_json({1: "a"})


@pytest.mark.parametrize("bad", [{1, 2}, b"bytes", object()])
def test_unsupported_types_are_refused(bad):
    with pytest.raises(TypeError):
        canonical_json([bad])


def test_sha256_matches_hashlib_on_the_canonical_bytes():
    assert sha256_hex({"a": 1}) == hashlib.sha256(b'{"a":1}').hexdigest()


def test_plain_hasher_is_sha256():
    assert PlainHasher().scheme == "sha256"
    assert PlainHasher().digest([1]) == sha256_hex([1])


def test_keyed_hasher_differs_from_plain_and_depends_on_the_key():
    a, b = KeyedHasher(b"k" * 16), KeyedHasher(b"j" * 16)
    assert a.scheme == "hmac-sha256"
    assert a.digest({"x": 1}) == a.digest({"x": 1})
    assert len({a.digest({"x": 1}), b.digest({"x": 1}), PlainHasher().digest({"x": 1})}) == 3


def test_keyed_hasher_refuses_short_or_non_bytes_keys():
    for bad in (b"short", "a" * 32, None):
        with pytest.raises(ValueError):
            KeyedHasher(bad)  # type: ignore[arg-type]


def test_keyed_hasher_repr_hides_the_key():
    assert "kkkk" not in repr(KeyedHasher(b"kkkkkkkkkkkkkkkk"))


def test_derive_seed_follows_the_sf6_rule():
    raw = hashlib.sha256(b"7|run_x|stage_a|g1").digest()
    assert derive_seed(7, "run_x", "stage_a", "g1") == int.from_bytes(raw[:8], "big")


def test_derive_seed_is_reused_by_a_retry_and_changes_with_each_input():
    base = derive_seed(7, "run_x", "stage_a", "g1")
    assert derive_seed(7, "run_x", "stage_a", "g1") == base
    assert len({base, derive_seed(8, "run_x", "stage_a", "g1"), derive_seed(7, "run_y", "stage_a", "g1"), derive_seed(7, "run_x", "stage_b", "g1"),
                derive_seed(7, "run_x", "stage_a", "g2")}) == 5


@pytest.mark.parametrize("field", ["run_id", "stage", "attempt_group"])
@pytest.mark.parametrize("bad", ["", "a|b", "g1\n", "has space"])
def test_derive_seed_refuses_bad_parts(field, bad):
    args = {"run_id": "run_x", "stage": "stage_a", "attempt_group": "g1", field: bad}
    with pytest.raises(ValueError):
        derive_seed(7, **args)


@pytest.mark.parametrize("bad", [True, 1.5, "7", None])
def test_derive_seed_refuses_a_non_integer_root(bad):
    with pytest.raises(ValueError):
        derive_seed(bad, "run_x", "stage_a", "g1")


def test_idempotency_key_is_sha256_of_stage_run_and_group():
    assert idempotency_key("run_x:a", "g1") == hashlib.sha256(b"run_x:a|g1").hexdigest()


def test_idempotency_key_is_stable_per_group_and_differs_across_stage_and_group():
    assert idempotency_key("run_x:a", "g1") == idempotency_key("run_x:a", "g1")
    assert len({idempotency_key("run_x:a", "g1"), idempotency_key("run_x:b", "g1"), idempotency_key("run_x:a", "g2")}) == 3


@pytest.mark.parametrize("args", [("", "g1"), ("run|x", "g1"), ("run_x:a", ""), ("run_x:a", "g|1")])
def test_idempotency_key_refuses_bad_parts(args):
    with pytest.raises(ValueError):
        idempotency_key(*args)


def test_normalise_turns_tuples_into_lists_and_refuses_unserialisable_values():
    assert normalise({"a": (1, (2, 3))}) == {"a": [1, [2, 3]]}
    with pytest.raises(TypeError):
        normalise({"a": {1}})


def test_normalise_gives_an_integral_float_back_as_an_int_and_keeps_other_floats():
    out = normalise({"a": 2.0, "b": 2.5, "c": 1e21})
    assert out == {"a": 2, "b": 2.5, "c": 1e21}
    assert type(out["a"]) is int and type(out["b"]) is float and type(out["c"]) is float  # noqa: E721 (the exact types are the point: a plain int, not a float or a bool)


CORPUS = ({"b": [1, 2.5, None, True, 1e-7, 1e21, 123456789012345680000.0], "a": "\u00e9"}, [], 3, 2.0, "x", {"n": {"m": [{}]}}, {"\U0001f600": 1, "\uffff": 2},
          {"k": "\x1f\x7f\u2028"}, 2**70, [0.1 + 0.2, 4.4027214273510625e-16, -0.0])


def test_dag_and_prov_hashing_agree():
    prov = pytest.importorskip("genoarch_prov")
    for value in CORPUS:
        assert canonical_json(value) == prov.canonical_json(value)
        assert sha256_hex(value) == prov.sha256_hex(value)
        assert hmac_sha256_hex(value, b"k" * 16) == prov.hmac_sha256_hex(value, b"k" * 16)
    for number in (0.1, 1e-7, 1e21, 5e-324, 123.456, -2.5e-9):
        assert canonical_float(number) == prov.canonical_float(number)


def test_dag_hashing_agrees_with_the_schema_package_when_it_is_present():
    schema = pytest.importorskip("genoarch_schema.canonical")
    for value in CORPUS:
        assert canonical_json(value) == schema.canonical_json(value)
        assert sha256_hex(value) == schema.sha256_hex(value)
        assert hmac_sha256_hex(value, b"k" * 16) == schema.hmac_sha256_hex(value, b"k" * 16)


@pytest.mark.parametrize("hasher,scheme", [(PlainHasher(), "sha256"), (KeyedHasher(b"k" * 16), "hmac-sha256")], ids=["plain", "keyed"])
def test_both_hashers_have_the_hasher_protocol_members(hasher, scheme):
    assert Hasher.__name__ == "Hasher" and hasher.scheme == scheme and len(hasher.digest({"a": 1})) == 64
    assert hasher.digest({"a": 1}) == hasher.digest({"a": 1.0})
