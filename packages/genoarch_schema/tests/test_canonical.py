import hashlib
import hmac
import json
import shutil
import struct
import subprocess
from decimal import Decimal

import pytest
from genoarch_schema.canonical import (
    MAX_DEPTH,
    MIN_HMAC_KEY_BYTES,
    canonical_bytes,
    canonical_float,
    canonical_json,
    hmac_sha256_hex,
    sha256_hex,
)

from ._golden import assert_golden

KEY = b"0123456789abcdef-test-key-not-secret"


def test_keys_are_sorted_and_no_whitespace():
    assert canonical_json({"b": 1, "a": [1, 2, {"d": None, "c": True}]}) == '{"a":[1,2,{"c":true,"d":null}],"b":1}'


def test_key_order_does_not_matter():
    assert canonical_json({"x": 1, "y": 2}) == canonical_json({"y": 2, "x": 1})


def test_keys_sort_by_utf16_code_units_not_code_points():
    # U+1F600 is the surrogate pair D83D DE00 in UTF-16, so it sorts before U+FFFF; by code point it would sort after.
    text = canonical_json({"\uffff": 1, "\U0001f600": 2})
    assert text.index("\U0001f600") < text.index("\uffff")


def test_non_ascii_is_written_as_raw_utf8():
    assert canonical_bytes({"k": "é"}) == '{"k":"é"}'.encode("utf-8")
    assert canonical_bytes("\U0001f600") == '"\U0001f600"'.encode("utf-8")


def test_string_escapes():
    assert canonical_json('a"b\\c\n\t\r\b\f\x01\x1f') == '"a\\"b\\\\c\\n\\t\\r\\b\\f\\u0001\\u001f"'
    assert canonical_json("\x7f") == '"\x7f"'


def test_no_unicode_normalisation():
    assert canonical_json("e\u0301") != canonical_json("\u00e9")


def test_lone_surrogate_is_rejected():
    with pytest.raises(ValueError, match="surrogate"):
        canonical_json("\ud800")
    with pytest.raises(ValueError, match="surrogate"):
        canonical_json({"\udfff": 1})


def test_ints_are_exact_beyond_two_to_the_53():
    assert canonical_json(2**64 - 1) == "18446744073709551615"
    assert canonical_json(-(2**63)) == "-9223372036854775808"
    assert canonical_json(3608779455517165899) == "3608779455517165899"


def test_bool_is_not_an_int():
    assert canonical_json([True, False, 1, 0]) == "[true,false,1,0]"


def test_integral_float_and_int_give_the_same_bytes():
    assert canonical_json(1.0) == canonical_json(1) == "1"
    assert sha256_hex({"n": 2.0}) == sha256_hex({"n": 2})
    assert canonical_json(-0.0) == "0"


FLOAT_VECTORS = [
    (0.1, "0.1"), (0.5, "0.5"), (1.5, "1.5"), (100.0, "100"), (4.35, "4.35"), (0.30000000000000004, "0.30000000000000004"),
    (1e-6, "0.000001"), (1e-7, "1e-7"), (1.5e-7, "1.5e-7"), (1e20, "100000000000000000000"), (1e21, "1e+21"), (1.5e21, "1.5e+21"),
    (123456789012345680000.0, "123456789012345680000"), (5e-324, "5e-324"), (1.7976931348623157e308, "1.7976931348623157e+308"),
    (9007199254740992.0, "9007199254740992"), (-2.5, "-2.5"), (-1e-7, "-1e-7"), (1e16, "10000000000000000"),
]


@pytest.mark.parametrize(("value", "expected"), FLOAT_VECTORS)
def test_float_vectors(value, expected):
    assert canonical_float(value) == expected


# Bit patterns and strings as recalled from RFC 8785 Appendix B (not re-read; UNVERIFIED as quotations; one recalled entry
# disagreed with Node and was dropped). The rule itself is checked against Node when Node is installed (test_float_rule_matches_node).
RFC_STYLE_VECTORS = [
    ("0000000000000000", "0"), ("8000000000000000", "0"), ("0000000000000001", "5e-324"), ("7fefffffffffffff", "1.7976931348623157e+308"),
    ("4340000000000000", "9007199254740992"), ("4430000000000000", "295147905179352830000"), ("44b52d02c7e14af5", "9.999999999999997e+22"),
    ("44b52d02c7e14af6", "1e+23"), ("44b52d02c7e14af7", "1.0000000000000001e+23"), ("444b1ae4d6e2ef4e", "999999999999999700000"),
    ("444b1ae4d6e2ef4f", "999999999999999900000"), ("444b1ae4d6e2ef50", "1e+21"), ("3eb0c6f7a0b5ed8c", "9.999999999999997e-7"),
    ("3eb0c6f7a0b5ed8d", "0.000001"), ("41b3de4355555553", "333333333.3333332"), ("41b3de4355555555", "333333333.3333333"),
    ("41b3de4355555557", "333333333.33333343"), ("43143ff3c1cb0959", "1424953923781206.2"),
]


@pytest.mark.parametrize(("bits", "expected"), RFC_STYLE_VECTORS)
def test_float_rfc_style_vectors(bits, expected):
    assert canonical_float(struct.unpack(">d", bytes.fromhex(bits))[0]) == expected


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_float_rule_matches_node():
    import random

    rng = random.Random(20261223)
    values = [0.0, 1e-7, 1e21, 123456789.123, 5e-324, 1.7976931348623157e308, 295147905179352830000.0]
    values += [struct.unpack(">d", struct.pack(">Q", rng.getrandbits(64)))[0] for _ in range(400)]
    values += [float(f"{rng.randint(1, 10 ** rng.randint(1, 17))}e{rng.randint(-30, 30)}") for _ in range(400)]
    values = [v for v in values if v == v and abs(v) != float("inf")]
    script = (
        "const h=require('fs').readFileSync(0,'utf8').trim().split('\\n');"
        "process.stdout.write(h.map(x=>String(Buffer.from(x,'hex').readDoubleBE(0))).join('\\n'))"
    )
    stdin = "\n".join(struct.pack(">d", v).hex() for v in values)
    result = subprocess.run(["node", "-e", script], input=stdin, capture_output=True, text=True, timeout=60, check=True)
    assert result.stdout.split("\n") == [canonical_float(v) for v in values]


def test_json_string_escaping_matches_node():
    if shutil.which("node") is None:
        pytest.skip("node is not installed")
    samples = ['a"b', "back\\slash", "tab\tnl\nff\fbs\bcr\r", "\x01\x1f", "\x7f", "é\u2028\u2029", "\U0001f600", ""]
    script = "const s=JSON.parse(require('fs').readFileSync(0,'utf8'));process.stdout.write(JSON.stringify(s.map(x=>JSON.stringify(x))))"
    result = subprocess.run(["node", "-e", script], input=json.dumps(samples), capture_output=True, text=True, timeout=60, check=True)
    assert json.loads(result.stdout) == [canonical_json(s) for s in samples]


def test_non_finite_floats_are_rejected():
    for bad in (float("nan"), float("inf"), float("-inf")):
        with pytest.raises(ValueError, match="NaN"):
            canonical_json(bad)


@pytest.mark.parametrize("bad", [{1, 2}, b"bytes", Decimal("1.5"), object(), {"a": {1}}])
def test_unsupported_types_are_rejected(bad):
    with pytest.raises(TypeError):
        canonical_json(bad)


def test_non_string_keys_are_rejected():
    with pytest.raises(TypeError, match="keys"):
        canonical_json({1: "a"})


def test_depth_limit():
    deep = value = []
    for _ in range(MAX_DEPTH + 2):
        nxt = []
        value.append(nxt)
        value = nxt
    with pytest.raises(ValueError, match="deeper"):
        canonical_json(deep)
    ok = shallow = []
    for _ in range(MAX_DEPTH - 1):
        nxt = []
        shallow.append(nxt)
        shallow = nxt
    assert canonical_json(ok).startswith("[[")


def test_tuple_is_an_array_and_enum_is_its_value():
    from enum import Enum

    class Colour(str, Enum):
        RED = "red"

    assert canonical_json((1, Colour.RED)) == '[1,"red"]'


def test_sha256_hex_is_the_digest_of_the_canonical_bytes():
    assert sha256_hex({}) == hashlib.sha256(b"{}").hexdigest()
    assert sha256_hex({"b": [1, 2], "a": "x"}) == hashlib.sha256(b'{"a":"x","b":[1,2]}').hexdigest()
    assert len(sha256_hex([])) == 64


def test_hmac_matches_stdlib_and_depends_on_the_key():
    obj = {"terms": ["HP:0001250"]}
    expected = hmac.new(KEY, canonical_bytes(obj), hashlib.sha256).hexdigest()
    assert hmac_sha256_hex(obj, KEY) == expected
    assert hmac_sha256_hex(obj, KEY + b"x") != expected
    assert hmac_sha256_hex(obj, KEY) != sha256_hex(obj)
    assert hmac_sha256_hex(obj, bytearray(KEY)) == expected


def test_hmac_key_must_be_bytes_and_long_enough():
    with pytest.raises(TypeError, match="bytes"):
        hmac_sha256_hex({}, "a string key that is long enough")
    with pytest.raises(ValueError, match=str(MIN_HMAC_KEY_BYTES)):
        hmac_sha256_hex({}, b"short")


def test_canonical_golden_file_is_byte_stable():
    cases = {
        "empty_object": {},
        "mixed": {"z": [1, 2.5, None, True], "a": {"k": "v", "é": "\U0001f600"}, "n": -0.0, "big": 2**64 - 1, "tiny": 1e-7, "huge": 1e21},
        "float_zoo": [0.1, 1.0, 100.0, 1e-6, 1e-7, 1e21, 123456789012345680000.0, 5e-324],
        "case_like": {"present": ["HP:0001250", "HP:0001263"], "assembly": None, "inheritance_models": ["unknown"], "sex": "unknown"},
    }
    lines = [json.dumps({"name": name, "canonical": canonical_json(obj), "sha256": sha256_hex(obj)}, sort_keys=True) for name, obj in cases.items()]
    assert_golden("canonical_vectors.jsonl", "\n".join(lines) + "\n")
