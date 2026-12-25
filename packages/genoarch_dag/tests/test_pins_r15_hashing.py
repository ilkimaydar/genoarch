"""R15 pins for the canonical hashing module (IMP102): rules that a mutation flip showed the existing suite does not hold.

Each test says what the rule is and whether the module states it. Every value here is SYNTHETIC (invented ids, throwaway keys, no network).
"""
import hashlib

import pytest
from genoarch_dag import KeyedHasher, canonical_json, derive_seed


@pytest.mark.parametrize("field", ["run_id", "stage", "attempt_group"])
@pytest.mark.parametrize("part", ["run.v2", "run:v2", "run-v2", "RunV2"])
def test_a_seed_part_may_carry_dot_colon_dash_and_capitals(field, part):
    """Each part of a seed (run id, stage, attempt group) is non-empty text of A-Z, a-z, 0-9, underscore, dot, colon and dash, so a dot, a colon, a dash
    and capital letters are valid (the parameters name the field and the part). Pins the current value: the refusal message names only the separator
    and the module states no character class. The old suite used lower-case letters, digits and underscores in valid parts (removing the dot, the
    colon, the dash or the capitals stayed green) and refused only an empty part, a bar, a line break and a space."""
    args = {"run_id": "run_x", "stage": "stage_a", "attempt_group": "g1", field: part}
    raw = hashlib.sha256(f"7|{args['run_id']}|{args['stage']}|{args['attempt_group']}".encode("utf-8")).digest()
    assert derive_seed(7, **args) == int.from_bytes(raw[:8], "big")


@pytest.mark.parametrize("size,accepted", [(15, False), (16, True)])
def test_a_keyed_hasher_needs_a_key_of_at_least_16_bytes(size, accepted):
    """An HMAC key of 16 bytes is the shortest accepted and one of 15 is refused. Source: the refusal message, "the HMAC key must be at least 16
    bytes". The old suite refused only a key of 5 bytes, a text key and None (a minimum of 15 bytes stayed green)."""
    key = b"k" * size
    if accepted:
        assert KeyedHasher(key).scheme == "hmac-sha256"
    else:
        with pytest.raises(ValueError, match="16 bytes"):
            KeyedHasher(key)


def test_nested_objects_may_be_64_levels_deep_and_not_65():
    """The module states that nesting deeper than 64 levels is refused; the old suite held that for arrays only. Objects count one level each too, so
    an object nested 64 levels (65 braces) is written and one more level is refused (counting an object as two levels stayed green)."""
    ok = bad = {}
    for _ in range(64):
        ok = {"a": ok}
    for _ in range(65):
        bad = {"a": bad}
    assert canonical_json(ok).count("{") == 65
    with pytest.raises(ValueError, match="deeper than 64"):
        canonical_json(bad)
