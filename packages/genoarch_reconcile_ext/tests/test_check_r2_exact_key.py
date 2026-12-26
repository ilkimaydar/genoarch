"""VER31A-002: `check_r2` takes a variant id as a key only when the whole text is a canonical key (the same class as VER29B-001 in `is_canonical_key`).

`KEY_PATTERN` ends in a dollar sign, which `re.match` also lets stand before one final line feed, so the key 1-100-A-T plus a final line feed used to be
read as a key and request R2 came back MET. `fullmatch` refuses it. SYNTHETIC ids only; nothing reads a file or the network.
"""

import pytest
from genoarch_reconcile_ext import contract

KEY = "1-100-A-T"


@pytest.mark.parametrize(
    "tail,status,items",
    [("", "MET", []), ("\n", "NOT_MET", ["id_not_a_key:variants[0]"]), (" ", "NOT_MET", ["id_not_a_key:variants[0]"])],
    ids=["plain key", "final line feed", "trailing space"],
)
def test_r2_takes_the_whole_text_as_the_key(tail, status, items):
    """A plain key is MET; the same key with a final line feed or a trailing space is NOT_MET and is named by its place only."""
    out = contract.check_r2([KEY + tail], ["G1"], {"G1": ["AD"]})
    assert (out.status, out.items) == (status, items)
