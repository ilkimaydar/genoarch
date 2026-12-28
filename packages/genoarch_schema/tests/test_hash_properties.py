"""Property tests (hypothesis) for canonical JSON and hashing."""
import hashlib
import json
import random

from genoarch_schema.canonical import canonical_float, canonical_json, hmac_sha256_hex, sha256_hex
from hypothesis import given, settings
from hypothesis import strategies as st

KEY = b"0123456789abcdef-test-key-not-secret"
TEXT = st.text(alphabet=st.characters(blacklist_categories=("Cs",)), max_size=12)
SCALARS = st.none() | st.booleans() | st.integers(min_value=-(2**70), max_value=2**70) | st.floats(allow_nan=False, allow_infinity=False) | TEXT
VALUES = st.recursive(SCALARS, lambda inner: st.lists(inner, max_size=4) | st.dictionaries(TEXT, inner, max_size=4), max_leaves=12)
ASCII_TEXT = st.text(alphabet=st.characters(min_codepoint=32, max_codepoint=126), max_size=10)
ASCII_VALUES = st.recursive(
    st.none() | st.booleans() | st.integers(min_value=-(2**63), max_value=2**63) | ASCII_TEXT,
    lambda inner: st.lists(inner, max_size=4) | st.dictionaries(ASCII_TEXT, inner, max_size=4),
    max_leaves=12,
)
FAST = settings(max_examples=60, deadline=None)


def _shuffled(value, rng):
    if isinstance(value, dict):
        items = [(k, _shuffled(v, rng)) for k, v in value.items()]
        rng.shuffle(items)
        return dict(items)
    if isinstance(value, list):
        return [_shuffled(v, rng) for v in value]
    return value


@FAST
@given(VALUES, st.integers(min_value=0, max_value=1000))
def test_hash_does_not_depend_on_dict_insertion_order(value, seed):
    assert canonical_json(_shuffled(value, random.Random(seed))) == canonical_json(value)


@FAST
@given(VALUES)
def test_canonical_json_is_deterministic_valid_json_without_whitespace_tokens(value):
    text = canonical_json(value)
    assert canonical_json(value) == text
    json.loads(text)
    assert text == text.strip()


@FAST
@given(ASCII_VALUES)
def test_ascii_content_matches_python_json_dumps_with_sorted_keys(value):
    expected = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    assert canonical_json(value) == expected


@FAST
@given(st.floats(allow_nan=False, allow_infinity=False))
def test_float_text_round_trips_to_the_same_float(x):
    assert float(canonical_float(x)) == x


@FAST
@given(st.integers(min_value=-(2**53), max_value=2**53))
def test_integral_float_and_int_hash_alike(n):
    assert sha256_hex(float(n)) == sha256_hex(n)


@FAST
@given(VALUES, VALUES)
def test_equal_digests_mean_equal_canonical_text(a, b):
    if sha256_hex(a) == sha256_hex(b):
        assert canonical_json(a) == canonical_json(b)


@FAST
@given(VALUES)
def test_digest_shapes_and_keyed_digest_differs_from_plain(value):
    plain, keyed = sha256_hex(value), hmac_sha256_hex(value, KEY)
    assert len(plain) == len(keyed) == 64
    assert plain == hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()
    assert keyed != plain
    assert hmac_sha256_hex(value, KEY) == keyed
    assert hmac_sha256_hex(value, KEY[::-1]) != keyed
